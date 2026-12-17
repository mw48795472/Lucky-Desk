-- Luck Bunny survey v1. Apply once in a single migration (PostgreSQL 15+).
-- NULL denotes the shared owner workspace. Only the verified owner paths
-- below may select it. New tables do not change lucky_account or lucky_web.
CREATE TABLE lucky_private.survey_drafts (
  account_id uuid REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  event_key text NOT NULL,
  revision bigint NOT NULL CHECK (revision > 0),
  payload jsonb NOT NULL,
  CONSTRAINT survey_drafts_scope_event UNIQUE NULLS NOT DISTINCT (account_id, event_key)
);

-- One bounded sliding window per account/action, never per event or browser.
CREATE TABLE lucky_private.survey_limits (
  account_id uuid REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  action text NOT NULL CHECK (action IN ('draft','read','prepare','save')),
  hits timestamptz[] NOT NULL DEFAULT '{}' CHECK (cardinality(hits) <= 30),
  CONSTRAINT survey_limits_scope_action UNIQUE NULLS NOT DISTINCT (account_id, action)
);
ALTER TABLE lucky_private.survey_drafts ENABLE ROW LEVEL SECURITY;
ALTER TABLE lucky_private.survey_limits ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE lucky_private.survey_drafts, lucky_private.survey_limits
  FROM PUBLIC, anon, authenticated;

CREATE FUNCTION public.lucky_survey(
  sid text, actor text, event_id text, operation text,
  expected_rev bigint DEFAULT NULL, document jsonb DEFAULT NULL, guard text DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $survey$
DECLARE
  scope_id uuid;
  current_uid uuid := auth.uid();
  owner_workspace boolean;
  empty_doc CONSTANT jsonb := '{"url":"","answers":[]}';
  invalid CONSTANT jsonb := '{"status":422}';
  denied CONSTANT jsonb := '{"status":401}';
  conflict CONSTANT jsonb := '{"status":409}';
  form_url text;
  n integer;
  pair jsonb;
  field_key text;
  used_keys text[] := '{}';
  result_doc jsonb;
  result_rev bigint;
  moment timestamptz;
  recent timestamptz[];
  minute_limit integer;
  horizon interval;
BEGIN
  -- Account RPC validates the existing server-side HMAC before its read-only
  -- prepare query. No browser/account fields are sent, no permit is consumed.
  IF guard IS NULL OR guard !~ '^[a-f0-9]{64}$' OR actor IS NULL THEN
    RETURN denied;
  END IF;
  BEGIN
    PERFORM public.lucky_account('prepare',guard,'{}'::jsonb);
  EXCEPTION WHEN insufficient_privilege THEN
    RETURN denied;
  END;

  IF sid IS NULL THEN
    -- Mirror lucky_sync: a valid Supabase JWT alone is insufficient.
    IF actor <> '@email' OR current_uid IS NULL OR NOT EXISTS (
      SELECT 1 FROM auth.users u JOIN lucky_private.control c
        ON c.owner_hash=encode(sha256(convert_to(lower(u.email),'UTF8')),'hex')
      WHERE u.id=current_uid AND u.email_confirmed_at IS NOT NULL
    ) THEN RETURN denied; END IF;
    owner_workspace := true;
  ELSE
    IF current_uid IS NOT NULL OR sid !~ '^[a-f0-9]{64}$' THEN RETURN denied; END IF;
    SELECT a.id, a.is_owner INTO scope_id, owner_workspace
      FROM lucky_private.account_sessions s JOIN lucky_private.accounts a ON a.id=s.account_id
      WHERE s.digest=sid AND s.expires_at>clock_timestamp() AND a.username=actor
      FOR SHARE OF s,a;
    IF NOT FOUND OR owner_workspace IS NULL THEN RETURN denied; END IF;
    IF owner_workspace THEN scope_id := NULL; END IF;
  END IF;

  IF operation IS NULL OR operation NOT IN ('load','save','draft','read','prepare')
    OR event_id IS NULL OR length(event_id) NOT BETWEEN 1 AND 256
    OR btrim(event_id)='' OR event_id ~ '[[:cntrl:]]'
    OR (operation <> 'save' AND document IS NOT NULL)
    OR (operation IN ('save','prepare') AND
        (expected_rev IS NULL OR expected_rev NOT BETWEEN 0 AND 9007199254740990))
  THEN RETURN invalid; END IF;

  -- Keep member visibility in sync with lucky_private.member_sync: public
  -- feed sources plus the current member's private event rows, never another's.
  IF NOT EXISTS (
    SELECT 1 FROM lucky_private.events e WHERE e.id=event_id AND
      (owner_workspace OR e.body->'info'->>'source' IN
        ('프리티켓','이벤트하우스','다나와 이벤트','문화포털','경기도 여론조사','내 손안에 서울','티핑'))
  ) AND NOT EXISTS (
    SELECT 1 FROM lucky_private.account_items i
      WHERE i.account_id=scope_id AND i.bucket='events' AND i.item=event_id
  ) THEN RETURN invalid; END IF;

  IF operation='save' THEN
    IF jsonb_typeof(document) IS DISTINCT FROM 'object' THEN RETURN invalid; END IF;
    IF jsonb_typeof(document->'url') IS DISTINCT FROM 'string'
      OR jsonb_typeof(document->'answers') IS DISTINCT FROM 'array'
      OR document - 'url' - 'answers' <> '{}'::jsonb
    THEN RETURN invalid; END IF;
    form_url := document->>'url';
    IF form_url<>'' AND form_url !~ '^https://(docs[.]google[.]com/forms/d/(e/)?[A-Za-z0-9_-]{12,180}/viewform|form[.]naver[.]com/response/[A-Za-z0-9_-]{5,100})$'
    THEN RETURN invalid; END IF;
    n := jsonb_array_length(document->'answers');
    -- jsonb::text adds 3 spaces to the outer object, 5 to each answer,
    -- and 1 per array separator. Enforce compact, unescaped-Unicode JSON bytes.
    IF n>12 OR octet_length(document::text) - 3 - 5*n - greatest(n-1,0) > 12288
    THEN RETURN invalid; END IF;
    FOR pair IN SELECT value FROM jsonb_array_elements(document->'answers') LOOP
      IF jsonb_typeof(pair) IS DISTINCT FROM 'object' THEN RETURN invalid; END IF;
      IF pair - 'question' - 'answer' - 'field' <> '{}'::jsonb
        OR jsonb_typeof(pair->'question') IS DISTINCT FROM 'string'
        OR jsonb_typeof(pair->'answer') IS DISTINCT FROM 'string'
        OR jsonb_typeof(pair->'field') IS DISTINCT FROM 'string'
        OR length(pair->>'question')>600 OR (pair->>'question') !~ '[^[:space:]]'
        OR length(pair->>'answer')>1000 OR (pair->>'answer') !~ '[^[:space:]]'
        OR (pair->>'field') !~ '^([1-9][0-9]{0,9})?$'
      THEN RETURN invalid; END IF;
      field_key := CASE WHEN pair->>'field'='' THEN 'q:' || btrim(pair->>'question')
                        ELSE 'f:' || (pair->>'field') END;
      IF field_key=ANY(used_keys) THEN RETURN invalid; END IF;
      used_keys := array_append(used_keys,field_key);
    END LOOP;
  END IF;

  IF operation<>'load' THEN
    minute_limit := CASE operation WHEN 'draft' THEN 5 WHEN 'save' THEN 30 ELSE 15 END;
    horizon := CASE WHEN operation='draft' THEN interval '24 hours' ELSE interval '1 minute' END;
    INSERT INTO lucky_private.survey_limits(account_id,action) VALUES (scope_id,operation)
      ON CONFLICT ON CONSTRAINT survey_limits_scope_action DO NOTHING;
    SELECT l.hits INTO STRICT recent FROM lucky_private.survey_limits l
      WHERE l.account_id IS NOT DISTINCT FROM scope_id AND l.action=operation FOR UPDATE;
    moment := clock_timestamp();
    recent := ARRAY(SELECT hit FROM unnest(recent) hit WHERE hit>moment-horizon);
    IF cardinality(recent)>=30 OR
       (SELECT count(*) FROM unnest(recent) hit WHERE hit>moment-interval '1 minute')>=minute_limit
    THEN RETURN '{"status":429}'::jsonb; END IF;
    UPDATE lucky_private.survey_limits l SET hits=array_append(recent,moment)
      WHERE l.account_id IS NOT DISTINCT FROM scope_id AND l.action=operation;
    IF operation IN ('read','draft') THEN RETURN '{"ok":true}'::jsonb; END IF;
  END IF;

  IF operation='save' THEN
    -- Empty answers clear the content but retain the revision. A stale client
    -- cannot restore a deleted document, even from its initial rev=0 view.
    IF expected_rev=0 THEN
      INSERT INTO lucky_private.survey_drafts(account_id,event_key,revision,payload)
        VALUES (scope_id,event_id,1,document)
        ON CONFLICT ON CONSTRAINT survey_drafts_scope_event DO NOTHING
        RETURNING revision,payload INTO result_rev,result_doc;
    ELSE
      UPDATE lucky_private.survey_drafts d SET revision=d.revision+1,payload=document
        WHERE d.account_id IS NOT DISTINCT FROM scope_id AND d.event_key=event_id
          AND d.revision=expected_rev
        RETURNING d.revision,d.payload INTO result_rev,result_doc;
    END IF;
    IF NOT FOUND THEN RETURN conflict; END IF;
  ELSE
    SELECT d.revision,d.payload INTO result_rev,result_doc FROM lucky_private.survey_drafts d
      WHERE d.account_id IS NOT DISTINCT FROM scope_id AND d.event_key=event_id;
    IF NOT FOUND THEN result_rev:=0; result_doc:=empty_doc; END IF;
    IF operation='prepare' AND result_rev<>expected_rev THEN RETURN conflict; END IF;
  END IF;
  RETURN jsonb_build_object('rev',result_rev,'document',result_doc);
END
$survey$;
REVOKE ALL ON FUNCTION public.lucky_survey(text,text,text,text,bigint,jsonb,text)
  FROM PUBLIC, anon, authenticated;
-- App uses a publishable key and either a hashed username session or the
-- verified owner JWT. Both must also pass the server-only HMAC check above.
GRANT EXECUTE ON FUNCTION public.lucky_survey(text,text,text,text,bigint,jsonb,text)
  TO anon, authenticated;
NOTIFY pgrst, 'reload schema';
