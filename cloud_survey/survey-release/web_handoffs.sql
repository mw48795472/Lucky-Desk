-- One-time codes that let a signed-in Android app open the web app signed in.
-- Only a SHA-256 digest of the code is stored. A code lives 60 seconds, is
-- single use and belongs to one member account. No session token is stored.
CREATE TABLE lucky_private.web_handoffs (
  code_digest text PRIMARY KEY CHECK (code_digest ~ '^[a-f0-9]{64}$'),
  account_id uuid NOT NULL REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz
);
CREATE INDEX web_handoffs_account ON lucky_private.web_handoffs(account_id);
ALTER TABLE lucky_private.web_handoffs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE lucky_private.web_handoffs FROM PUBLIC, anon, authenticated;

-- issue: needs the server proof and an active member session (sid, actor).
-- redeem: needs the server proof only; the code itself is the credential.
CREATE FUNCTION public.lucky_web_handoff(
  sid text, actor text, guard text, operation text, code_digest text
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $handoff$
DECLARE
  scope_id uuid;
  name text;
  denied CONSTANT jsonb := '{"status":401}';
  invalid CONSTANT jsonb := '{"status":422}';
BEGIN
  IF guard IS NULL OR guard !~ '^[a-f0-9]{64}$' OR code_digest IS NULL
    OR code_digest !~ '^[a-f0-9]{64}$' THEN
    RETURN invalid;
  END IF;
  BEGIN
    PERFORM public.lucky_account('prepare',guard,'{}'::jsonb);
  EXCEPTION WHEN insufficient_privilege THEN
    RETURN denied;
  END;
  DELETE FROM lucky_private.web_handoffs h WHERE h.expires_at < clock_timestamp() - interval '1 day';

  IF operation='issue' THEN
    -- The legacy owner email login has no member session to hand over.
    IF auth.uid() IS NOT NULL OR sid IS NULL OR sid !~ '^[a-f0-9]{64}$' OR actor IS NULL THEN
      RETURN '{"status":403}'::jsonb;
    END IF;
    SELECT a.id INTO scope_id
      FROM lucky_private.account_sessions s JOIN lucky_private.accounts a ON a.id=s.account_id
      WHERE s.digest=sid AND s.expires_at>clock_timestamp() AND a.username=actor
      FOR SHARE OF s,a;
    IF NOT FOUND THEN RETURN denied; END IF;
    IF (SELECT count(*) FROM lucky_private.web_handoffs h
        WHERE h.account_id=scope_id AND h.used_at IS NULL AND h.expires_at>clock_timestamp()) >= 5 THEN
      RETURN '{"status":429}'::jsonb;
    END IF;
    INSERT INTO lucky_private.web_handoffs(code_digest,account_id,expires_at)
      VALUES (code_digest,scope_id,clock_timestamp()+interval '60 seconds');
    RETURN '{"ok":true}'::jsonb;
  ELSIF operation='redeem' THEN
    IF sid IS NOT NULL OR actor IS NOT NULL THEN RETURN invalid; END IF;
    UPDATE lucky_private.web_handoffs h SET used_at=clock_timestamp()
      WHERE h.code_digest=lucky_web_handoff.code_digest AND h.used_at IS NULL
        AND h.expires_at>clock_timestamp()
      RETURNING h.account_id INTO scope_id;
    IF NOT FOUND THEN RETURN denied; END IF;
    SELECT a.username INTO name FROM lucky_private.accounts a WHERE a.id=scope_id;
    IF name IS NULL THEN RETURN denied; END IF;
    RETURN jsonb_build_object('account',name);
  END IF;
  RETURN invalid;
END
$handoff$;
REVOKE ALL ON FUNCTION public.lucky_web_handoff(text,text,text,text,text)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.lucky_web_handoff(text,text,text,text,text)
  TO anon, authenticated;
NOTIFY pgrst, 'reload schema';
