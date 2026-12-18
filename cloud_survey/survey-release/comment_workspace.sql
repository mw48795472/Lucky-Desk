-- Run after the account and survey migrations. A NULL event key holds
-- just this account's optional settings. NULL account denotes the owner.
CREATE TABLE lucky_private.comment_workspace (
  account_id uuid REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  event_key text,
  revision bigint NOT NULL CHECK (revision>0),
  payload jsonb NOT NULL CHECK (jsonb_typeof(payload)='object' AND octet_length(payload::text)<=12288),
  CONSTRAINT comment_scope UNIQUE NULLS NOT DISTINCT(account_id, event_key)
);
ALTER TABLE lucky_private.comment_workspace ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE lucky_private.comment_workspace FROM PUBLIC, anon, authenticated;

CREATE FUNCTION public.lucky_comment(
  sid text, actor text, guard text, event_id text, operation text,
  expected_rev bigint DEFAULT NULL, document jsonb DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $comment$
DECLARE
  scope_id uuid;
  owner_workspace boolean;
  current_uid uuid := auth.uid();
  denied CONSTANT jsonb := '{"status":401}';
  invalid CONSTANT jsonb := '{"status":422}';
  is_prefs boolean := operation IN ('prefs','savePrefs');
  row_data lucky_private.comment_workspace%ROWTYPE;
  items jsonb;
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

  IF operation IS NULL OR operation NOT IN ('load','save','analyze','prefs','savePrefs')
    OR (is_prefs AND event_id IS NOT NULL)
    OR (NOT is_prefs AND (event_id IS NULL OR event_id !~ '^[A-Za-z0-9_.:-]{1,128}$'))
  THEN RETURN invalid; END IF;

  -- Keep member visibility in sync with lucky_private.member_sync: public
  -- feed sources plus the current member's private event rows, never another's.
  IF NOT is_prefs AND NOT EXISTS (
    SELECT 1 FROM lucky_private.events e WHERE e.id=event_id AND
      (owner_workspace OR e.body->'info'->>'source' IN
        ('프리티켓','이벤트하우스','다나와 이벤트','문화포털','경기도 여론조사','내 손안에 서울','티핑'))
  ) AND NOT EXISTS (
    SELECT 1 FROM lucky_private.account_items i
      WHERE i.account_id=scope_id AND i.bucket='events' AND i.item=event_id
  ) THEN RETURN invalid; END IF;

  IF operation IN ('save','savePrefs') THEN
    IF expected_rev IS NULL OR expected_rev NOT BETWEEN 0 AND 9007199254740990
      OR jsonb_typeof(document) IS DISTINCT FROM 'object' OR octet_length(document::text)>12288
    THEN RETURN invalid; END IF;

    IF is_prefs THEN
      IF document - ARRAY['instagram','facebook','friends','tone','interests','emoji'] <> '{}'::jsonb
        OR jsonb_typeof(document->'instagram') IS DISTINCT FROM 'string'
        OR jsonb_typeof(document->'facebook') IS DISTINCT FROM 'string'
        OR jsonb_typeof(document->'tone') IS DISTINCT FROM 'string'
        OR jsonb_typeof(document->'interests') IS DISTINCT FROM 'string'
        OR jsonb_typeof(document->'emoji') IS DISTINCT FROM 'boolean'
        OR jsonb_typeof(document->'friends') IS DISTINCT FROM 'array'
        OR (document->>'instagram') !~ '^[a-z0-9_.]{0,30}$'
        OR (document->>'facebook') !~ '^(https://www[.]facebook[.]com/([a-z0-9.]{1,100}|profile[.]php[?]id=[0-9]{1,30}))?$'
        OR length(document->>'interests')>150
        OR document->>'tone' NOT IN ('자연스럽게','다정하게','간결하게','유쾌하게')
      THEN RETURN invalid; END IF;
      items := document->'friends';
      IF jsonb_array_length(items)>10 OR EXISTS (
          SELECT 1 FROM jsonb_array_elements_text(items) AS t(v) WHERE v !~ '^[a-z0-9_.]{1,30}$'
      ) THEN RETURN invalid; END IF;
    ELSE
      IF document - ARRAY['url','text','checked'] <> '{}'::jsonb
        OR jsonb_typeof(document->'url') IS DISTINCT FROM 'string'
        OR jsonb_typeof(document->'text') IS DISTINCT FROM 'string'
        OR jsonb_typeof(document->'checked') IS DISTINCT FROM 'array'
        OR length(document->>'text')>1000 OR length(document->>'url')>2048
        OR (document->>'url'<>'' AND (document->>'url') !~ '^https://www[.](instagram|facebook)[.]com/')
      THEN RETURN invalid; END IF;
      items := document->'checked';
      IF NOT (items <@ '["follow","like","share","comment","tag","hashtag","proof","form"]'::jsonb)
        OR jsonb_array_length(items)>8 THEN RETURN invalid; END IF;
    END IF;
    IF EXISTS (SELECT 1 FROM jsonb_array_elements(items) AS t(v) WHERE jsonb_typeof(v)<>'string')
      OR (SELECT count(DISTINCT v) FROM jsonb_array_elements(items) AS t(v))<>jsonb_array_length(items)
    THEN RETURN invalid; END IF;

    -- Keep an empty revision when clearing a saved draft, blocking stale restores.
    IF expected_rev=0 THEN
      INSERT INTO lucky_private.comment_workspace(account_id,event_key,revision,payload)
        VALUES(scope_id,event_id,1,document)
        ON CONFLICT ON CONSTRAINT comment_scope DO NOTHING
        RETURNING * INTO row_data;
    ELSE
      UPDATE lucky_private.comment_workspace w SET revision=w.revision+1,payload=document
        WHERE w.account_id IS NOT DISTINCT FROM scope_id AND w.event_key IS NOT DISTINCT FROM event_id
          AND w.revision=expected_rev
        RETURNING * INTO row_data;
    END IF;
    IF NOT FOUND THEN RETURN '{"status":409}'::jsonb; END IF;
  ELSE
    IF expected_rev IS NOT NULL OR document IS NOT NULL THEN RETURN invalid; END IF;
    IF operation='analyze' THEN RETURN '{"ok":true}'::jsonb; END IF;
    SELECT w.* INTO row_data FROM lucky_private.comment_workspace w
      WHERE w.account_id IS NOT DISTINCT FROM scope_id AND w.event_key IS NOT DISTINCT FROM event_id;
    IF NOT FOUND THEN
      row_data.revision := 0;
      row_data.payload := CASE WHEN is_prefs THEN
        '{"instagram":"","facebook":"","friends":[],"tone":"자연스럽게","interests":"","emoji":false}'::jsonb
        ELSE '{"url":"","text":"","checked":[]}'::jsonb END;
    END IF;
  END IF;
  RETURN jsonb_build_object('rev',row_data.revision,'document',row_data.payload);
END
$comment$;
REVOKE ALL ON FUNCTION public.lucky_comment(text,text,text,text,text,bigint,jsonb)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.lucky_comment(text,text,text,text,text,bigint,jsonb)
  TO anon, authenticated;
NOTIFY pgrst, 'reload schema';
