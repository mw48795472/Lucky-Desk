-- The profile follows the existing member/owner session model. No contact
-- details in login records, event snapshots, survey payloads or auth metadata.
CREATE TABLE lucky_private.member_profiles (
  account_id uuid REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  revision bigint NOT NULL CHECK (revision > 0),
  display_name text NOT NULL CHECK (length(display_name) <= 40 AND display_name !~ '[[:cntrl:]]'),
  phone_digits text NOT NULL CHECK (phone_digits = '' OR phone_digits ~ '^0[0-9]{8,10}$'),
  CONSTRAINT member_profile_scope UNIQUE NULLS NOT DISTINCT(account_id)
);
ALTER TABLE lucky_private.member_profiles ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE lucky_private.member_profiles FROM PUBLIC, anon, authenticated;

-- Entry requires the server proof AND an active member session or confirmed
-- owner JWT. The owner has exactly one card across both owner login methods.
CREATE FUNCTION public.lucky_profile(
  sid text, actor text, guard text, operation text, expected_rev bigint DEFAULT NULL,
  full_name text DEFAULT NULL, phone_number text DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $profile$
DECLARE
  scope_id uuid;
  is_owner_login boolean;
  current_uid uuid := auth.uid();
  row_data lucky_private.member_profiles%ROWTYPE;
  denied CONSTANT jsonb := '{"status":401}';
  invalid CONSTANT jsonb := '{"status":422}';
BEGIN
  IF guard IS NULL OR guard !~ '^[a-f0-9]{64}$' OR actor IS NULL THEN
    RETURN denied;
  END IF;
  BEGIN
    PERFORM public.lucky_account('prepare',guard,'{}'::jsonb);
  EXCEPTION WHEN insufficient_privilege THEN
    RETURN denied;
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

  IF operation='load' THEN
    IF expected_rev IS NOT NULL OR full_name IS NOT NULL OR phone_number IS NOT NULL
    THEN RETURN invalid; END IF;
    SELECT p.* INTO row_data FROM lucky_private.member_profiles p
      WHERE p.account_id IS NOT DISTINCT FROM scope_id;
    IF NOT FOUND THEN RETURN '{"rev":0,"name":"","phone":""}'::jsonb; END IF;
  ELSIF operation='save' THEN
    IF expected_rev IS NULL OR expected_rev NOT BETWEEN 0 AND 9007199254740990
      OR full_name IS NULL OR length(full_name)>40 OR full_name ~ '[[:cntrl:]]'
      OR phone_number IS NULL OR (phone_number<>'' AND phone_number !~ '^0[0-9]{8,10}$')
    THEN RETURN invalid; END IF;
    -- Clearing both fields leaves only an empty revision so that another
    -- device cannot silently restore removed details from a stale screen.
    IF expected_rev=0 THEN
      INSERT INTO lucky_private.member_profiles(account_id,revision,display_name,phone_digits)
        VALUES (scope_id,1,full_name,phone_number)
        ON CONFLICT ON CONSTRAINT member_profile_scope DO NOTHING
        RETURNING * INTO row_data;
    ELSE
      UPDATE lucky_private.member_profiles p
        SET revision=p.revision+1, display_name=full_name, phone_digits=phone_number
        WHERE p.account_id IS NOT DISTINCT FROM scope_id AND p.revision=expected_rev
        RETURNING * INTO row_data;
    END IF;
    IF NOT FOUND THEN RETURN '{"status":409}'::jsonb; END IF;
  ELSE
    RETURN invalid;
  END IF;
  RETURN jsonb_build_object('rev',row_data.revision,'name',row_data.display_name,'phone',row_data.phone_digits);
END
$profile$;
REVOKE ALL ON FUNCTION public.lucky_profile(text,text,text,text,bigint,text,text)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.lucky_profile(text,text,text,text,bigint,text,text)
  TO anon, authenticated;
NOTIFY pgrst, 'reload schema';
