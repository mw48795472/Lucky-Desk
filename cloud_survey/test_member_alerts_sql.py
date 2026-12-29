"""Offline check of member_alerts.sql. Set PGLITE_ROOT to a folder containing
node_modules/@electric-sql/pglite. Uses an empty, in-memory PostgreSQL only.

ALERTS_SETUP may name a SQL file with the real account schema to use instead of
the short stand-in below; the checks are the same.
"""
import json
import os
from pathlib import Path
import subprocess

MIGRATION = Path(__file__).with_name('survey-release') / 'member_alerts.sql'
# member_sync here returns what a member sees: public events plus their own rows.
SETUP = r"""
CREATE ROLE anon; CREATE ROLE authenticated;
CREATE SCHEMA extensions; CREATE SCHEMA lucky_private;
CREATE EXTENSION pgcrypto WITH SCHEMA extensions;
CREATE TABLE lucky_private.accounts(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), is_owner bool NOT NULL DEFAULT false,
  username text UNIQUE NOT NULL, salt text, verifier text);
CREATE TABLE lucky_private.account_sessions(digest text PRIMARY KEY,
  account_id uuid NOT NULL REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  expires_at timestamptz NOT NULL DEFAULT now()+interval '30 days');
CREATE TABLE lucky_private.account_items(account_id uuid NOT NULL REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
  bucket text, item text, body jsonb, PRIMARY KEY(account_id,bucket,item));
CREATE TABLE lucky_private.events(id text PRIMARY KEY, body jsonb);
CREATE TABLE lucky_private.entries(id text PRIMARY KEY, body jsonb);
CREATE TABLE lucky_private.alerts(id text PRIMARY KEY, body jsonb);
CREATE TABLE lucky_private.talk(singleton bool PRIMARY KEY DEFAULT true, guard_hash text NOT NULL, rev bigint DEFAULT 0, payload bytea);
CREATE FUNCTION lucky_private.member_sync(uid uuid, op text, expected bigint, changes jsonb)
  RETURNS jsonb LANGUAGE sql SECURITY DEFINER SET search_path='' AS $$
  SELECT jsonb_build_object('rows', jsonb_build_object('events',
      coalesce((SELECT jsonb_object_agg(id,body) FROM lucky_private.events WHERE body->'info'->>'source'='프리티켓'),'{}')
      || coalesce((SELECT jsonb_object_agg(item,body) FROM lucky_private.account_items WHERE account_id=uid AND bucket='events'),'{}'))
    || coalesce((SELECT jsonb_object_agg(bucket,part) FROM (SELECT bucket, jsonb_object_agg(item,body) AS part
      FROM lucky_private.account_items WHERE account_id=uid AND bucket<>'events' GROUP BY bucket) b),'{}'))
$$;
REVOKE ALL ON FUNCTION lucky_private.member_sync(uuid,text,bigint,jsonb) FROM PUBLIC;
"""
RUNNER = r"""
import { PGlite } from '@electric-sql/pglite'
import { pgcrypto } from '@electric-sql/pglite/contrib/pgcrypto'
import assert from 'node:assert/strict'
const db = new PGlite({ extensions: { pgcrypto } })
const guard='c'.repeat(64)
try {
await db.exec(__SETUP__)
const one = async (sql,p=[]) => Object.values((await db.query(sql,p)).rows[0])[0]
await assert.rejects(db.exec('BEGIN; ALTER TABLE lucky_private.talk RENAME TO gone;'+__MIGRATION__.replace('BEGIN;','')),/owner alerts first/)
await db.exec('ROLLBACK')
await db.query("insert into lucky_private.talk(guard_hash) values (encode(sha256(convert_to($1,'UTF8')),'hex')) on conflict(singleton) do update set guard_hash=excluded.guard_hash",[guard])
const person = async (name,owner=false) => one("insert into lucky_private.accounts(username,salt,verifier,is_owner) values ($1,repeat('0',32),repeat('0',64),$2) returning id",[name,owner])
const A=await person('member_a'), Z=await person('member_b'), O=await person('desk_owner',true)
const sid={a:'a'.repeat(64),b:'b'.repeat(64),o:'d'.repeat(64),old:'e'.repeat(64)}
for (const [key,id] of [['a',A],['b',Z],['o',O],['old',A]])
  await db.query("insert into lucky_private.account_sessions(digest,account_id,expires_at) values ($1,$2,now()+$3::interval)",[sid[key],id,key==='old'?'-1 minute':'1 hour'])
const event = (info) => JSON.stringify({info:{source:'프리티켓',host:'카페',title:'커피 쿠폰',end:'2026-12-29',until:'',announcement:'2026-12-31',...info}})
for (const [id,info] of [['e1',{}],['e2',{title:'영화 예매권'}],['hidden',{source:'직접 등록',title:'관리자 전용'}]])
  await db.query('insert into lucky_private.events values ($1,$2)',[id,event(info)])
await db.query(`insert into lucky_private.alerts values ('1','{"event_id":"e1","seq":7}'),('2','{"event_id":"hidden","seq":9}')`)
// The owner has entered e2. That must not show up in a member's counts.
await db.query(`insert into lucky_private.entries values ('e2','{"state":"won"}')`)
const item=(who,bucket,id,body)=>db.query('insert into lucky_private.account_items values ($1,$2,$3,$4)',[who,bucket,id,body])
await item(A,'entries','e1','{"state":"entered","memo":"비밀 메모"}')
await item(A,'watchlist','1','{"term":"커피"}')
await item(A,'events','mine',event({source:'직접 등록',title:'내가 등록'}))
await item(Z,'watchlist','1','{"term":"영화"}')
const migration=__MIGRATION__
const result=(await db.exec(migration)).at(-1).rows[0]
assert.deepEqual(result,{table_ready:true,server_can_call:true,table_is_private:true})

await db.exec('SET ROLE anon')
const call=(op,who=null,expected=null,changes=null,key=guard)=>one('select public.lucky_member_talk($1,$2,$3,$4,$5::jsonb)',
  [op,key,who,expected,changes&&JSON.stringify(changes)])
const refused=(code,...args)=>assert.rejects(call(...args),e=>e.code===code,JSON.stringify(args))
await refused('42501','read',sid.a,null,null,'f'.repeat(64))
await refused('42501','list',null,null,null,null)
await assert.rejects(db.query('select * from lucky_private.member_talk'),e=>e.code==='42501')
// Only an active session or id of a member. The owner has a separate store.
for (const who of [null,'',sid.old,sid.o,O,'9'.repeat(64),'member_a',A+'x','00000000-0000-0000-0000-000000000000'])
  await refused('PT401','read',who)
assert.deepEqual(await call('read',sid.a),{id:A,rev:0,config:{}})
const cfg={client:'k'.repeat(32),refresh:'secret-token',enabled:true,choices:['new'],cursor:0}
assert.deepEqual(await call('save',sid.a,0,cfg),{rev:1})
await refused('PT409','save',sid.a,0,cfg)
await refused('PT409','save',A,5,cfg)
for (const [rev,data] of [[null,cfg],[-1,cfg],[1,['x']],[1,{x:'y'.repeat(33000)}]]) await refused('42501','save',A,rev,data)
assert.deepEqual(await call('read',A),{id:A,rev:1,config:cfg})
assert.deepEqual(await call('read',sid.b),{id:Z,rev:0,config:{}})
assert.deepEqual(await call('list'),[A])
// Waiting for consent, or connected but paused: nobody to send to.
await call('save',sid.b,0,{enabled:true,challenge:{state:'x'}})
assert.deepEqual(await call('list'),[A])
await call('save',A,1,{...cfg,enabled:false})
assert.deepEqual(await call('list'),[])

const sorted=(rows)=>rows.sort((x,y)=>JSON.stringify(x).localeCompare(JSON.stringify(y)))
const row=(seq,state,watch)=>({seq,state,watch,end:'2026-12-29',until:'',announcement:'2026-12-31'})
assert.deepEqual(sorted(await call('summary',A)),sorted([row(7,'entered',true),row(0,'open',false),row(0,'open',false)]))
assert.deepEqual(sorted(await call('summary',sid.b)),sorted([row(7,'open',false),row(0,'open',true)]))
assert.doesNotMatch(JSON.stringify(await call('summary',A)),/메모|커피|카페/)

await db.exec('RESET ROLE')
const stored=await one("select encode(payload,'escape') from lucky_private.member_talk where account_id=$1",[A])
assert.doesNotMatch(stored,/secret-token|kkkk/)
await db.exec('SET ROLE anon')
await call('save',A,2,{})
assert.deepEqual(await call('read',A),{id:A,rev:3,config:{}})
await db.exec('RESET ROLE')
assert.equal(await one('select payload is null from lucky_private.member_talk where account_id=$1',[A]),true)
await db.query('delete from lucky_private.accounts where id=$1',[A])
assert.equal(await one('select count(*)::int from lucky_private.member_talk'),1)
await assert.rejects(db.exec(migration))   // a second run stops and keeps the data
await db.exec('ROLLBACK')
assert.equal(await one('select count(*)::int from lucky_private.member_talk'),1)
console.log('member alerts SQL OK')
} finally { await db.close() }
"""


def main():
    root = os.environ['PGLITE_ROOT']
    setup = os.environ.get('ALERTS_SETUP')
    script = (RUNNER.replace('__SETUP__', json.dumps(Path(setup).read_text('utf8') if setup else SETUP))
              .replace('__MIGRATION__', json.dumps(MIGRATION.read_text('utf8'))))
    subprocess.run(['node', '--input-type=module', '-'], input=script, text=True, encoding='utf8', cwd=root, check=True)


if __name__ == '__main__':
    main()
