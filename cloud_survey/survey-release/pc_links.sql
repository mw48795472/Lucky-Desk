-- PostgreSQL 15+. These tables contain only account-local jobs. They never
-- change public events, agent_results, entries or user-saved destinations.
CREATE TABLE lucky_private.pc_connections (
  device uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id uuid REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  binding bytea NOT NULL,
  seen timestamptz NOT NULL,
  active boolean NOT NULL DEFAULT true,
  requests timestamptz[] NOT NULL DEFAULT '{}' CHECK (cardinality(requests)<=10),
  CONSTRAINT pc_one_per_account UNIQUE NULLS NOT DISTINCT (account_id)
);
CREATE TABLE lucky_private.pc_link_jobs (
  device uuid NOT NULL REFERENCES lucky_private.pc_connections(device) ON DELETE CASCADE,
  item text NOT NULL,
  request_id uuid NOT NULL DEFAULT gen_random_uuid(),
  fingerprint bytea NOT NULL,
  state text NOT NULL CHECK (state IN ('queued','running','verified','review','missing','error','offline','expired')),
  checked timestamptz NOT NULL,
  deadline timestamptz NOT NULL,
  binding bytea,
  verified_url text,
  provider text,
  hops smallint,
  PRIMARY KEY (device,item)
);
ALTER TABLE lucky_private.pc_connections ENABLE ROW LEVEL SECURITY;
ALTER TABLE lucky_private.pc_link_jobs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON lucky_private.pc_connections, lucky_private.pc_link_jobs FROM PUBLIC, anon, authenticated;

-- Feed dates are Korean calendar days. An explicit timestamp can close the
-- notice earlier. Never pass arbitrary private event fields to a worker.
CREATE FUNCTION lucky_private.pc_notice(info jsonb)
RETURNS jsonb LANGUAGE plpgsql STABLE STRICT SET search_path='' AS $notice$
BEGIN
  IF NOT coalesce(
    (info->>'end') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
    AND (info->>'end')::date >= (statement_timestamp() AT TIME ZONE 'Asia/Seoul')::date
    AND (coalesce(info->>'until','')='' OR
      ((info->>'until') ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T.*(Z|[+-][0-9]{2}:[0-9]{2})$'
        AND (info->>'until')::timestamptz > statement_timestamp()))
    AND ((info->>'source'='프리티켓' AND (info->>'url') ~ '^https://freeticket[.]co[.]kr/deal/[A-Za-z0-9%_-]+/$')
      OR (info->>'source'='이벤트하우스' AND (info->>'url') ~ '^https://www[.]eventhouse[.]kr/sites/fgo[.]php[?]fnum=[0-9]+-[a-zA-Z0-9]+&go=2$')), false)
  THEN RETURN NULL; END IF;
  RETURN (SELECT jsonb_object_agg(key,value) FROM jsonb_each(info)
          WHERE key IN ('source','title','host','url','end','until','steps','method','platform',
                        'details','announcement','winners','prize','entryUrl','entryUrls','sns','conditions'));
EXCEPTION WHEN invalid_datetime_format OR datetime_field_overflow THEN
  RETURN NULL;
END
$notice$;
REVOKE ALL ON FUNCTION lucky_private.pc_notice(jsonb) FROM PUBLIC, anon, authenticated;

CREATE FUNCTION public.lucky_pc_links(
  sid text, actor text, guard text, operation text, event_id text DEFAULT NULL,
  job_id text DEFAULT NULL, result jsonb DEFAULT NULL, worker_key text DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $pc$
DECLARE
  denied CONSTANT jsonb := '{"status":401}';
  invalid CONSTANT jsonb := '{"status":422}';
  conflict CONSTANT jsonb := '{"status":409}';
  ok CONSTANT jsonb := '{"ok":true}';
  current_uid uuid := auth.uid();
  scope_id uuid;
  is_owner_login boolean;
  worker bytea;
  pc lucky_private.pc_connections%ROWTYPE;
  job lucky_private.pc_link_jobs%ROWTYPE;
  moment timestamptz;
  connected boolean;
  jobs jsonb;
  notice jsonb;
  signature bytea;
BEGIN
  -- Same proof and session checks as lucky_profile. NULL is reserved for the
  -- two verified owner login paths. Do not accept an account ID from the app.
  IF guard IS NULL OR guard !~ '^[a-f0-9]{64}$' OR actor IS NULL THEN RETURN denied; END IF;
  BEGIN
    PERFORM public.lucky_account('prepare',guard,'{}'::jsonb);
  EXCEPTION WHEN insufficient_privilege THEN RETURN denied;
  END;
  IF sid IS NULL THEN
    IF actor <> '@email' OR current_uid IS NULL OR NOT EXISTS (
      SELECT 1 FROM auth.users u JOIN lucky_private.control c
        ON c.owner_hash=encode(sha256(convert_to(lower(u.email),'UTF8')),'hex')
      WHERE u.id=current_uid AND u.email_confirmed_at IS NOT NULL
    ) THEN RETURN denied; END IF;
  ELSE
    IF current_uid IS NOT NULL OR sid !~ '^[a-f0-9]{64}$' THEN RETURN denied; END IF;
    SELECT a.id, a.is_owner INTO scope_id, is_owner_login
      FROM lucky_private.account_sessions s JOIN lucky_private.accounts a ON a.id=s.account_id
      WHERE s.digest=sid AND s.expires_at>clock_timestamp() AND a.username=actor
      FOR SHARE OF s,a;
    IF NOT FOUND OR is_owner_login IS NULL THEN RETURN denied; END IF;
    IF is_owner_login THEN scope_id := NULL; END IF;
  END IF;

  IF operation IS NULL OR operation NOT IN ('connect','queue','claim','complete','list','disconnect')
    OR (operation='queue' AND event_id IS NULL)
    OR (event_id IS NOT NULL AND (operation NOT IN ('queue','complete') OR event_id !~ '^[A-Za-z0-9_.:-]{1,128}$'))
    OR (operation<>'complete' AND (job_id IS NOT NULL OR result IS NOT NULL))
  THEN RETURN invalid; END IF;
  IF operation IN ('connect','claim','complete','disconnect') THEN
    IF worker_key IS NULL OR worker_key !~ '^[a-f0-9]{64}$' THEN RETURN denied; END IF;
    worker := sha256(convert_to(worker_key||coalesce(sid,current_uid::text),'UTF8'));
  ELSIF worker_key IS NOT NULL THEN RETURN invalid;
  END IF;

  IF operation='connect' THEN
    INSERT INTO lucky_private.pc_connections(account_id,binding,seen)
      VALUES(scope_id,worker,clock_timestamp())
      ON CONFLICT ON CONSTRAINT pc_one_per_account DO UPDATE SET binding=worker,seen=clock_timestamp(),active=true;
    RETURN ok;
  END IF;
  -- Serialize writes per account to make deduplication, rate limits and leases atomic.
  IF operation='list' THEN
    SELECT c.* INTO pc FROM lucky_private.pc_connections c WHERE c.account_id IS NOT DISTINCT FROM scope_id;
  ELSE
    SELECT c.* INTO pc FROM lucky_private.pc_connections c WHERE c.account_id IS NOT DISTINCT FROM scope_id FOR UPDATE;
  END IF;
  moment := clock_timestamp();
  connected := pc.device IS NOT NULL AND pc.active AND pc.seen>moment-interval '3 minutes';

  IF operation='list' THEN
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'id',j.item, 'jobId',j.request_id, 'checked',j.checked,
      'state',CASE WHEN j.state IN ('queued','running') AND j.deadline<=moment THEN 'expired' ELSE j.state END,
      'url',j.verified_url, 'provider',j.provider, 'hops',j.hops) ORDER BY j.checked DESC),'[]'::jsonb)
      INTO jobs FROM lucky_private.pc_link_jobs j JOIN lucky_private.events e ON e.id=j.item
      WHERE j.device=pc.device AND j.fingerprint=sha256(convert_to(lucky_private.pc_notice(e.body->'info')::text,'UTF8'));
    RETURN jsonb_build_object('connected',connected,'lastSeen',pc.seen,'jobs',jobs);
  END IF;

  IF operation='queue' THEN
    IF NOT connected THEN RETURN conflict; END IF;
    SELECT lucky_private.pc_notice(e.body->'info') INTO notice FROM lucky_private.events e WHERE e.id=event_id FOR SHARE;
    IF notice IS NULL THEN RETURN invalid; END IF;
    signature := sha256(convert_to(notice::text,'UTF8'));
    SELECT j.* INTO job FROM lucky_private.pc_link_jobs j WHERE j.device=pc.device AND j.item=event_id;
    IF job.fingerprint=signature AND job.state IN ('queued','running') AND job.deadline>moment THEN
      RETURN jsonb_build_object('ok',true,'jobId',job.request_id,'state',job.state);
    END IF;
    pc.requests := ARRAY(SELECT t FROM unnest(pc.requests) t WHERE t>moment-interval '1 minute');
    IF cardinality(pc.requests)>=10 THEN RETURN '{"status":429}'::jsonb; END IF;
    UPDATE lucky_private.pc_connections SET requests=array_append(pc.requests,moment) WHERE device=pc.device;
    INSERT INTO lucky_private.pc_link_jobs AS old(device,item,fingerprint,state,checked,deadline)
      VALUES(pc.device,event_id,signature,'queued',moment,moment+interval '15 minutes')
      ON CONFLICT (device,item) DO UPDATE SET
        request_id=excluded.request_id, fingerprint=signature, state='queued', checked=moment, deadline=excluded.deadline,
        binding=NULL, provider=NULL, hops=NULL, verified_url=CASE WHEN old.fingerprint=signature THEN old.verified_url END
      RETURNING * INTO job;
    -- Remove stale rows first, never evict live results to admit another event.
    IF (SELECT count(*) FROM lucky_private.pc_link_jobs j WHERE j.device=pc.device)>100 THEN
      DELETE FROM lucky_private.pc_link_jobs j WHERE j.device=pc.device AND NOT EXISTS (
        SELECT 1 FROM lucky_private.events e WHERE e.id=j.item AND
        j.fingerprint=sha256(convert_to(lucky_private.pc_notice(e.body->'info')::text,'UTF8')));
      IF (SELECT count(*) FROM lucky_private.pc_link_jobs j WHERE j.device=pc.device)>100 THEN
        DELETE FROM lucky_private.pc_link_jobs j WHERE j.device=pc.device AND j.item=event_id;
        RETURN '{"status":429}'::jsonb;
      END IF;
    END IF;
    RETURN jsonb_build_object('ok',true,'jobId',job.request_id,'state',job.state);
  END IF;

  IF pc.device IS NULL OR NOT pc.active OR worker IS DISTINCT FROM pc.binding THEN RETURN denied; END IF;
  IF operation='disconnect' THEN
    UPDATE lucky_private.pc_connections SET active=false,seen=moment WHERE device=pc.device;
    UPDATE lucky_private.pc_link_jobs SET state='expired',checked=moment,binding=NULL
      WHERE device=pc.device AND state='running' AND binding=worker;
    RETURN ok;
  END IF;
  IF operation='claim' THEN
    UPDATE lucky_private.pc_connections SET seen=moment WHERE device=pc.device;
    FOR job IN SELECT j.* FROM lucky_private.pc_link_jobs j WHERE j.device=pc.device
               AND j.state='queued' AND j.deadline>moment ORDER BY j.checked
    LOOP
      SELECT lucky_private.pc_notice(e.body->'info') INTO notice FROM lucky_private.events e WHERE e.id=job.item FOR SHARE;
      IF job.fingerprint IS DISTINCT FROM sha256(convert_to(notice::text,'UTF8')) THEN
        UPDATE lucky_private.pc_link_jobs SET state='expired',verified_url=NULL WHERE device=pc.device AND item=job.item;
        CONTINUE;
      END IF;
      UPDATE lucky_private.pc_link_jobs SET state='running',binding=worker,checked=moment,deadline=moment+interval '5 minutes'
        WHERE device=pc.device AND item=job.item;
      RETURN jsonb_build_object('ok',true,'jobId',job.request_id,'id',job.item,'end',notice->>'end',
        'event',notice||jsonb_build_object('id',job.item,'state','open','closed',false));
    END LOOP;
    RETURN ok;
  END IF;

  IF job_id IS NULL OR jsonb_typeof(result) IS DISTINCT FROM 'object' OR octet_length(result::text)>2048
    OR result-'state'-'url'-'provider'-'hops'<>'{}'::jsonb
    OR coalesce(result->>'state','') NOT IN ('verified','review','missing','error','offline')
    OR (result ? 'provider' AND (jsonb_typeof(result->'provider')<>'string' OR result->>'provider' !~ '^[a-z0-9_-]{1,32}$'))
    OR (result ? 'hops' AND (jsonb_typeof(result->'hops')<>'number' OR result->>'hops' !~ '^([0-9]|10)$'))
  THEN RETURN invalid; END IF;
  IF result->>'state'='verified' THEN
    IF coalesce(result->>'url','') !~ '^https://(docs[.]google[.]com/forms/d/(e/)?[A-Za-z0-9_-]{12,180}/viewform|form[.]naver[.]com/response/[A-Za-z0-9_-]{5,100}|forms[.]gle/[A-Za-z0-9_-]{5,80}|bizformplus[.]kakao[.]com[?]formId=MA-[0-9]{1,12}|(www[.])?instagram[.]com/([A-Za-z0-9_.]{1,40}/)?(p|reel|tv)/[A-Za-z0-9_-]{1,100}/?|(www[.])?facebook[.]com/[A-Za-z0-9_.-]{1,100}/(posts|videos)/[A-Za-z0-9_-]{1,200}/?|www[.]youtube[.]com/watch[?]v=[A-Za-z0-9_-]{11}|blog[.]naver[.]com/[A-Za-z0-9_.-]{1,64}/[0-9]{1,30}/?|(x|twitter)[.]com/[a-zA-Z0-9_]{1,40}/status/[0-9]{1,32}/?)$'
      OR result->>'url' ~ '/[.][.]?/'
    THEN RETURN invalid; END IF;
  ELSIF coalesce(result->>'url','')<>'' THEN RETURN invalid;
  END IF;
  SELECT j.* INTO job FROM lucky_private.pc_link_jobs j WHERE j.device=pc.device AND j.request_id::text=job_id;
  IF NOT FOUND OR job.state<>'running' OR job.binding IS DISTINCT FROM worker OR job.deadline<=moment
    OR (event_id IS NOT NULL AND job.item<>event_id) THEN RETURN conflict; END IF;
  SELECT lucky_private.pc_notice(e.body->'info') INTO notice FROM lucky_private.events e WHERE e.id=job.item FOR SHARE;
  IF job.fingerprint IS DISTINCT FROM sha256(convert_to(notice::text,'UTF8')) THEN RETURN conflict; END IF;
  UPDATE lucky_private.pc_connections SET seen=moment WHERE device=pc.device;
  UPDATE lucky_private.pc_link_jobs SET state=result->>'state',checked=moment,binding=NULL,
    verified_url=CASE WHEN result->>'state'='verified' THEN result->>'url' ELSE verified_url END,
    provider=result->>'provider',hops=(result->>'hops')::smallint WHERE device=pc.device AND item=job.item;
  RETURN ok;
END
$pc$;
REVOKE ALL ON FUNCTION public.lucky_pc_links(text,text,text,text,text,text,jsonb,text) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.lucky_pc_links(text,text,text,text,text,text,jsonb,text) TO anon, authenticated;
NOTIFY pgrst,'reload schema';
