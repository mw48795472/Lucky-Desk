-- KakaoTalk alerts for member accounts. Run once, after the account service and
-- the owner's alerts. Adds one private table and one function and changes no
-- existing data. No keys here: settings are encrypted with the server-only
-- LUCKY_TALK_KEY, whose SHA-256 is already kept with the owner's alerts.
BEGIN;
DO $check$
BEGIN
  IF to_regclass('lucky_private.talk') IS NULL
    OR to_regprocedure('lucky_private.member_sync(uuid,text,bigint,jsonb)') IS NULL
    OR to_regprocedure('extensions.pgp_sym_encrypt(text,text,text)') IS NULL
  THEN RAISE EXCEPTION 'Install the account service and the owner alerts first'; END IF;
END
$check$;

CREATE TABLE lucky_private.member_talk (
  account_id uuid PRIMARY KEY REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  rev bigint NOT NULL CHECK (rev > 0),
  -- Connected and switched on. Lets the hourly run skip everyone else.
  active boolean NOT NULL,
  payload bytea
);
ALTER TABLE lucky_private.member_talk ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE lucky_private.member_talk FROM PUBLIC, anon, authenticated;

-- "who" is the digest of an active member session, or a member's account id that
-- the server got from an earlier call. The owner keeps using lucky_talk.
CREATE FUNCTION public.lucky_member_talk(
  op text, guard text, who text DEFAULT NULL, expected bigint DEFAULT NULL, changes jsonb DEFAULT NULL
) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $talk$
DECLARE
  uid uuid;
  t lucky_private.member_talk;
  found_rows jsonb;
  items jsonb;
  is_on boolean;
BEGIN
  IF guard IS NULL OR length(guard)<>64 OR NOT EXISTS (
    SELECT 1 FROM lucky_private.talk
      WHERE guard_hash=encode(sha256(convert_to(guard,'UTF8')),'hex'))
  THEN RAISE insufficient_privilege USING MESSAGE='private'; END IF;

  IF op='list' THEN
    RETURN (SELECT coalesce(jsonb_agg(account_id ORDER BY account_id),'[]'::jsonb)
      FROM lucky_private.member_talk WHERE active);
  END IF;

  IF who ~ '^[a-f0-9]{64}$' THEN
    SELECT a.id INTO uid FROM lucky_private.account_sessions s
      JOIN lucky_private.accounts a ON a.id=s.account_id
      WHERE s.digest=who AND s.expires_at>clock_timestamp() AND NOT a.is_owner;
  ELSIF who ~ '^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$' THEN
    SELECT a.id INTO uid FROM lucky_private.accounts a WHERE a.id=who::uuid AND NOT a.is_owner;
  END IF;
  IF uid IS NULL THEN RAISE SQLSTATE 'PT401' USING MESSAGE='expired'; END IF;

  IF op='read' THEN
    SELECT * INTO t FROM lucky_private.member_talk WHERE account_id=uid;
    RETURN jsonb_build_object('id',uid,'rev',coalesce(t.rev,0),'config',
      coalesce(extensions.pgp_sym_decrypt(t.payload,guard)::jsonb,'{}'::jsonb));
  ELSIF op='save' AND expected>=0 AND jsonb_typeof(changes)='object'
      AND octet_length(changes::text)<=32000 THEN
    is_on := coalesce(changes->'enabled'='true'::jsonb,false) AND changes ? 'refresh';
    IF expected=0 THEN
      INSERT INTO lucky_private.member_talk(account_id,rev,active,payload)
        VALUES (uid,1,is_on,extensions.pgp_sym_encrypt(changes::text,guard,'cipher-algo=aes256'))
        ON CONFLICT(account_id) DO NOTHING RETURNING * INTO t;
    ELSE
      UPDATE lucky_private.member_talk SET rev=rev+1, active=is_on,
          payload=CASE WHEN changes='{}'::jsonb THEN NULL
            ELSE extensions.pgp_sym_encrypt(changes::text,guard,'cipher-algo=aes256') END
        WHERE account_id=uid AND rev=expected RETURNING * INTO t;
    END IF;
    IF NOT FOUND THEN RAISE SQLSTATE 'PT409' USING MESSAGE='changed'; END IF;
    RETURN jsonb_build_object('rev',t.rev);
  ELSIF op='summary' THEN
    -- Exactly the events this member sees, with this member's own records.
    -- Dates, states and flags only: no titles, memos, checklists or links.
    found_rows := lucky_private.member_sync(uid,'read',NULL,'{}'::jsonb)->'rows';
    SELECT coalesce(jsonb_agg(jsonb_build_object(
        'seq',coalesce(a.seq,0),
        'state',coalesce(found_rows->'entries'->e.key->>'state','open'),
        'end',e.value->'info'->>'end','until',e.value->'info'->>'until',
        'announcement',e.value->'info'->>'announcement',
        'watch',EXISTS(SELECT 1 FROM jsonb_each(coalesce(found_rows->'watchlist','{}'::jsonb)) w
          WHERE position(lower(w.value->>'term') IN lower(concat_ws(' ',e.value->'info'->>'host',
            e.value->'info'->>'title',e.value->'info'->>'platform',e.value->'info'->>'source',
            e.value->'info'->>'prize',e.value->'info'->>'details',e.value->'info'->>'steps')))>0)
      )),'[]'::jsonb) INTO items
      FROM jsonb_each(coalesce(found_rows->'events','{}'::jsonb)) e
      LEFT JOIN (SELECT body->>'event_id' AS event_id, max((body->>'seq')::bigint) AS seq
        FROM lucky_private.alerts GROUP BY 1) a ON a.event_id=e.key;
    RETURN items;
  END IF;
  RAISE insufficient_privilege;
END
$talk$;
REVOKE ALL ON FUNCTION public.lucky_member_talk(text,text,text,bigint,jsonb)
  FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.lucky_member_talk(text,text,text,bigint,jsonb) TO anon;
NOTIFY pgrst, 'reload schema';
COMMIT;
SELECT to_regclass('lucky_private.member_talk') IS NOT NULL AS table_ready,
  has_function_privilege('anon','public.lucky_member_talk(text,text,text,bigint,jsonb)','EXECUTE') AS server_can_call,
  NOT has_table_privilege('anon','lucky_private.member_talk','SELECT') AS table_is_private;
