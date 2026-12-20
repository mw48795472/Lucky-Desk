"""Offline migration regression. Set PGLITE_ROOT to a folder containing
node_modules/@electric-sql/pglite. Uses an empty, in-memory PostgreSQL only.
"""
import json
import os
from pathlib import Path
import subprocess

MIGRATION = Path(__file__).with_name('survey-release') / 'survey_drafts.sql'
PROFILE = MIGRATION.with_name('member_profiles.sql')
COMMENT = MIGRATION.with_name('comment_workspace.sql')
PC_LINKS = MIGRATION.with_name('pc_links.sql')
PC_CLOUD = MIGRATION.with_name('pc_cloud.sql')
RUNNER = r"""
import { PGlite } from '@electric-sql/pglite'
import assert from 'node:assert/strict'

const db = new PGlite()
const scalar = async (sql, params = []) => Object.values((await db.query(sql, params)).rows[0])[0]
const migration = __MIGRATION__
const A='11111111-2222-3333-4444-555555555555'
const B='22222222-2222-3333-4444-555555555555'
const O='33333333-2222-3333-4444-555555555555'
const guard='c'.repeat(64)
const a={sid:'a'.repeat(64),actor:'member_a'}
const b={sid:'b'.repeat(64),actor:'member_b'}
const owner={sid:'d'.repeat(64),actor:'desk_owner'}
const legacy={sid:null,actor:'@email'}
const empty={url:'',answers:[]}
const doc={url:'https://docs.google.com/forms/d/e/abcdefABCDEF_123/viewform',answers:[
  {question:'참여한 이유는?',answer:'관심이 많아요.',field:'1234567'},
]}
const call = async (op, {user=a, event='public', rev=null, data=null, key=guard}={}) =>
  scalar('select public.lucky_survey($1::text,$2::text,$3::text,$4::text,$5::bigint,$6::jsonb,$7::text)',
    [user.sid,user.actor,event,op,rev,data==null?null:JSON.stringify(data),key])
const ok = async (op, arg={}) => assert.deepEqual(await call(op,arg),{ok:true})
const reject = async (status, op, arg={}) => assert.deepEqual(await call(op,arg),{status})
const fresh = async (arg={}) => assert.deepEqual(await call('load',arg),{rev:0,document:empty})
const save = async (rev, data, opt={}) =>
  assert.deepEqual(await call('save',{...opt,rev,data}),{rev:rev+1,document:data})
const jwt = async (id='') => db.exec(`RESET ROLE; SET ROLE ${id?'authenticated':'anon'};
    SELECT set_config('mock.user_id','${id}',false);`)

try {
await db.exec(`
  CREATE ROLE anon;
  CREATE ROLE authenticated;
  CREATE ROLE unrelated;
  CREATE SCHEMA auth;
  CREATE SCHEMA lucky_private;
  CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql AS $$
    SELECT NULLIF(current_setting('mock.user_id',true),'')::uuid;
  $$;
  CREATE TABLE auth.users(id uuid PRIMARY KEY,email text,email_confirmed_at timestamptz);
  INSERT INTO auth.users VALUES ('${O}','Mock@example.test',now()),('${B}','other@example.test',now());
  CREATE TABLE lucky_private.control(owner_hash text);
  INSERT INTO lucky_private.control VALUES(encode(sha256(convert_to('mock@example.test','UTF8')),'hex'));
  CREATE FUNCTION public.lucky_account(op text,guard text,p jsonb)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path='' AS $stub$
  BEGIN
    IF guard IS DISTINCT FROM '${guard}' OR op<>'prepare' OR p<>'{}'::jsonb
    THEN RAISE insufficient_privilege; END IF;
    RETURN '{"ready":false,"registered":true}'::jsonb;
  END
  $stub$;
  REVOKE ALL ON FUNCTION public.lucky_account FROM PUBLIC, authenticated;
  GRANT EXECUTE ON FUNCTION public.lucky_account TO anon;
  CREATE TABLE lucky_private.accounts(id uuid PRIMARY KEY,username text NOT NULL,is_owner bool NOT NULL);
  INSERT INTO lucky_private.accounts VALUES ('${A}','member_a',false),('${B}','member_b',false),('${O}','desk_owner',true);
  CREATE TABLE lucky_private.account_sessions(
    digest text PRIMARY KEY,account_id uuid NOT NULL REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL);
  INSERT INTO lucky_private.account_sessions VALUES ('${a.sid}','${A}',now()+interval '1 hour'),
    ('${b.sid}','${B}',now()+interval '1 hour'),('${owner.sid}','${O}',now()+interval '1 hour'),
    (repeat('e',64),'${A}',now()-interval '1 minute');
  CREATE TABLE lucky_private.events(id text PRIMARY KEY, body jsonb);
  INSERT INTO lucky_private.events VALUES ('public','{"info":{"source":"프리티켓"}}'),
    ('owner-private','{"info":{"source":"기타"}}');
  CREATE TABLE lucky_private.account_items(
    account_id uuid NOT NULL REFERENCES lucky_private.accounts(id) ON DELETE CASCADE,
    bucket text, item text, body jsonb, PRIMARY KEY(account_id,bucket,item));
  INSERT INTO lucky_private.account_items VALUES ('${A}','events','private','{}'),
    ('${B}','entries','not-an-event','{}');
`)
await db.exec(migration)
const worker='4'.repeat(64)
const pc = (op,{user=a,proof=guard, event=null,jobId=null,result=null,
                w=['list','queue'].includes(op)?null:worker}={}) =>
  scalar('select public.lucky_pc_links($1,$2,$3,$4,$5,$6,$7::jsonb,$8)',
         [user.sid,user.actor,proof,op,event,jobId,result===null?null:JSON.stringify(result),w])
const noneConnected = {connected:false,cloud:false,lastSeen:null,jobs:[]}
const pcOk = {ok:true}
const verified = {state:'verified',url:'https://form.naver.com/response/ABCDEF',provider:'duck',hops:2}
const info={source:'이벤트하우스',host:'시청',title:'공개 이벤트',end:'2099-12-30',until:'',
            url:'https://www.eventhouse.kr/sites/fgo.php?fnum=12-abc&go=2', memo:'must never leave the database'}
const event='pc-e'
const store = async (extra={},id=event) => db.query(
  'insert into lucky_private.events values ($1,$2::jsonb) on conflict(id) do update set body=excluded.body',
  [id, JSON.stringify({info:{...info,...extra}})])
await store()
await db.exec(`insert into lucky_private.account_sessions values
   (repeat('7',64),'${A}',now()+interval '1 hour'); set role unrelated`)
await assert.rejects(pc('list'),e=>e.code==='42501')
await jwt()
await assert.rejects(db.query('select * from lucky_private.pc_link_jobs'),e=>e.code==='42501')
for (const auth of [{proof:'f'.repeat(64)},{user:{...a,actor:b.actor}},{w:null},{user:legacy}])
  assert.deepEqual(await pc('connect',auth),{status:401})
assert.deepEqual(await pc('list'),noneConnected)
assert.deepEqual(await pc('queue',{event}),{status:409})
assert.deepEqual(await pc('connect'),pcOk)
assert.deepEqual(await pc('list',{user:b}),noneConnected)
assert.deepEqual(await pc('list',{user:owner}),noneConnected)
assert.equal((await pc('list')).connected,true)
for(const id of ['private','owner-private','not-an-event','public'])
  assert.deepEqual(await pc('queue',{event:id}),{status:422})
const queued = await pc('queue',{event})
assert.equal(queued.state,'queued')
assert.deepEqual(await pc('queue',{event}),queued)
const jobId=queued.jobId
assert.deepEqual(await pc('claim',{w:'8'.repeat(64)}),{status:401})
assert.deepEqual(await pc('claim',{user:{...a,sid:'7'.repeat(64)}}),{status:401})
const claim = await pc('claim')
assert.equal(claim.id,event)
assert.equal(claim.jobId,jobId)
assert.equal(claim.event.memo,undefined)
assert.equal(claim.event.closed,false)
assert.equal(claim.event.state,'open')
assert.equal(claim.event.url,info.url)
assert.deepEqual(await pc('claim'), pcOk)
assert.equal((await pc('queue',{event})).state,'running')
const finish = (result=verified,options={}) => pc('complete',{result,jobId,...options})
assert.deepEqual(await finish(verified,{event:'wrong'}),{status:409})
assert.deepEqual(await finish(verified,{user:b}),{status:401})
assert.deepEqual(await finish(verified,{w:'f'.repeat(64)}),{status:401})
for(const bad of [{url:'http://form.naver.com/response/ABCDEF'}, {url:'https://evil.com/'},
                  {url:'https://form.naver.com/response/ABCDEF?token=private'}, {state:'review'},
                  {hops:1.5},{state:1},{extra:'untrusted'},{url:null},{provider:'😈'}])
  assert.deepEqual(await finish({...verified,...bad}),{status:422})
assert.deepEqual(await finish(),pcOk)
assert.deepEqual(await finish(),{status:409})
assert.equal((await pc('list')).jobs[0].url,verified.url)
assert.deepEqual(await pc('disconnect'),pcOk)
assert.deepEqual(await pc('claim'),{status:401})
const offline=await pc('list')
assert.equal(offline.connected,false)
assert.ok(offline.lastSeen)
assert.equal(offline.jobs[0].url,verified.url)
assert.deepEqual(await pc('connect'),pcOk)
await pc('queue',{event})
const again=await pc('claim')
assert.notEqual(again.jobId,jobId)
assert.deepEqual(await finish({state:'error'},{jobId:again.jobId}),pcOk)
assert.equal((await pc('list')).jobs[0].url,verified.url)
await pc('queue',{event})
const stale=await pc('claim')
await db.exec('reset role')
await store({title:'changed'})
await jwt()
assert.deepEqual(await finish(verified,{jobId:stale.jobId}),{status:409})
assert.deepEqual((await pc('list')).jobs,[])
for(const bad of [{source:'비공개'},{url:'https://example.test/fgo'},{end:'2020-01-01'},
                  {until:'2020-05-28T00:00:00+09:00'},{end:'2099-02-31'}]) {
  await db.exec('reset role')
  await store(bad)
  await jwt()
  assert.deepEqual(await pc('queue',{event}),{status:422})
}
await db.exec('reset role')
await store({source:'프리티켓',url:'https://freeticket.co.kr/deal/%EA%BD%83-2099/',until:'2099-12-31T00:00:00+09:00'})
await jwt()
assert.deepEqual(await pc('connect',{user:owner}),pcOk)
await pc('queue',{user:owner,event})
await jwt(O)
assert.equal((await pc('list',{user:legacy})).jobs[0].state,'queued')
assert.deepEqual(await pc('claim',{user:legacy}),{status:401})
await jwt()
const ownerClaim=await pc('claim',{user:owner})
await db.exec(`reset role; update lucky_private.pc_link_jobs set deadline=now()-interval '1 minute';
  update lucky_private.pc_connections set seen=now()-interval '8 minutes';`)
await jwt()
assert.deepEqual(await finish(verified,{user:owner,jobId:ownerClaim.jobId}),{status:409})
assert.equal((await pc('list',{user:owner})).jobs[0].state,'expired')
assert.equal((await pc('list',{user:owner})).connected,false)
assert.deepEqual(await pc('connect',{user:b}),pcOk)
for(let i=0;i<10;i++){
  await pc('queue',{user:b,event})
  const c=await pc('claim',{user:b})
  assert.deepEqual(await finish({...verified,url:doc.url},{user:b,jobId:c.jobId}),pcOk)
}
assert.deepEqual(await pc('queue',{user:b,event}),{status:429})
assert.deepEqual(await pc('connect',{user:b,w:'8'.repeat(64)}),pcOk)
assert.deepEqual(await pc('disconnect',{user:b}),{status:401})
assert.equal((await pc('list',{user:b})).jobs[0].url,doc.url)
await db.exec('reset role')
console.log('PASS: PC job isolation, signed-in worker lease, stale notices, safe URLs, deduplication and limits')

const C='44444444-2222-3333-4444-555555555555'
const c={sid:'5'.repeat(64),actor:'member_c'}
const cloudKey='9'.repeat(64)
const cloud=(op,{proof=guard,key=cloudKey,jobId=null,result=null}={})=>
  scalar('select public.lucky_pc_cloud($1,$2,$3,$4,$5::jsonb)',
         [proof,key,op,jobId,result===null?null:JSON.stringify(result)])
await db.exec(`reset role; insert into lucky_private.accounts values ('${C}','member_c',false);
  insert into lucky_private.account_sessions values ('${c.sid}','${C}',now()+interval '1 hour');`)
await store({},'cloud-e')
await jwt()
assert.deepEqual(await pc('disconnect'),pcOk)
assert.deepEqual(await pc('queue',{event:'cloud-e'}),{status:409})
assert.deepEqual(await pc('queue',{user:c,event:'cloud-e'}),{status:409})
assert.deepEqual(await cloud('claim',{proof:'f'.repeat(64)}),{status:401})
assert.deepEqual(await cloud('claim',{key:'x'}),{status:401})
assert.deepEqual(await cloud('poll'),{status:422})
assert.deepEqual(await cloud('claim'),pcOk)
const viaCloud=await pc('list')
assert.equal(viaCloud.connected,true)
assert.equal(viaCloud.cloud,true)
assert.equal((await pc('queue',{event:'cloud-e'})).state,'queued')
const newcomer=await pc('list',{user:c})
assert.deepEqual([newcomer.connected,newcomer.cloud,newcomer.jobs],[true,true,[]])
const cq=await pc('queue',{user:c,event:'cloud-e'})
assert.equal(cq.state,'queued')
await db.exec('reset role')
assert.ok(await scalar(`select deadline-checked>interval '30 minutes' from lucky_private.pc_link_jobs
  where request_id='${cq.jobId}'`))
assert.equal(await scalar(`select active from lucky_private.pc_connections where account_id='${C}'`),false)
await jwt()
const first=await cloud('claim')
assert.equal(first.id,'cloud-e')
assert.equal(first.event.memo,undefined)
assert.equal(first.event.state,'open')
const second=await cloud('claim')
assert.notEqual(second.jobId,first.jobId)
assert.deepEqual(await cloud('claim'),pcOk)
assert.deepEqual(await pc('connect'),pcOk)
assert.deepEqual(await pc('claim'),pcOk)
const forA=[first,second].find(j=>j.jobId!==cq.jobId), forC=[first,second].find(j=>j.jobId===cq.jobId)
assert.deepEqual(await finish(verified,{jobId:forA.jobId}),{status:409})
assert.deepEqual(await cloud('complete',{jobId:forA.jobId,result:verified,key:'8'.repeat(64)}),{status:409})
assert.deepEqual(await cloud('complete',{jobId:forA.jobId,result:{...verified,url:'https://evil.com/'}}),{status:422})
assert.deepEqual(await cloud('complete',{jobId:forA.jobId,result:verified}),pcOk)
assert.deepEqual(await cloud('complete',{jobId:forA.jobId,result:verified}),{status:409})
assert.deepEqual(await cloud('complete',{jobId:forC.jobId,result:{state:'review',provider:'ollama',hops:1}}),pcOk)
assert.equal((await pc('list')).jobs.find(j=>j.id==='cloud-e').url,verified.url)
assert.equal((await pc('list',{user:c})).jobs[0].state,'review')
await pc('queue',{event:'cloud-e'})
assert.deepEqual(await cloud('claim'),pcOk)
const own=await pc('claim')
assert.equal(own.id,'cloud-e')
assert.deepEqual(await finish({state:'review'},{jobId:own.jobId}),pcOk)
assert.equal((await pc('list')).cloud,false)
assert.deepEqual(await pc('connect',{user:c}),pcOk)
assert.equal((await pc('list',{user:c})).jobs[0].state,'review')
await db.exec('reset role')
console.log('PASS: shared cloud worker serves accounts with no online PC, never an online PC, server proof only')

const comments = async (op, {user=a,event='public',rev=null,payload=null,proof=guard}={}) =>
  scalar('select public.lucky_comment($1,$2,$3,$4,$5,$6,$7::jsonb)',
    [user.sid,user.actor,proof,event,op,rev,payload===null?null:JSON.stringify(payload)])
const post={url:'https://www.instagram.com/p/Example044',text:'봄꽃이 기다려져요! @friend',checked:['comment','tag']}
const clear={url:'',text:'',checked:[]}
const preferences={instagram:'lucky',facebook:'https://www.facebook.com/profile.php?id=123',
  friends:['ami','friend'],tone:'간결하게',interests:'꽃',emoji:true}
await db.exec('SET ROLE unrelated')
await assert.rejects(comments('load'),e=>e.code==='42501')
await jwt()
await assert.rejects(db.query('select * from lucky_private.comment_workspace'),e=>e.code==='42501')
for (const obj of [{proof:null},{proof:'e'.repeat(64)}, {user:{...a,actor:b.actor}},
                   {user:{...a,sid:'e'.repeat(64)}},{user:legacy}])
  assert.deepEqual(await comments('load',obj),{status:401})
assert.deepEqual(await comments('save',{rev:0,payload:post}),{rev:1,document:post})
assert.deepEqual(await comments('load',{user:b}),{rev:0,document:clear})
assert.deepEqual(await comments('load',{user:owner}),{rev:0,document:clear})
assert.deepEqual(await comments('analyze',{event:'private'}),{ok:true})
assert.deepEqual(await comments('analyze',{event:'private',user:b}),{status:422})
assert.deepEqual(await comments('load',{event:null}),{status:422})
assert.deepEqual(await comments('prefs'),{status:422})
assert.deepEqual(await comments('savePrefs',{event:null,payload:preferences,rev:0}),{rev:1,document:preferences})
assert.deepEqual((await comments('prefs',{event:null,user:b})).document.friends,[])
assert.deepEqual(await comments('load'),{rev:1,document:post})
await jwt(O)
assert.deepEqual(await comments('save',{user:legacy,rev:0,payload:post}),{rev:1,document:post})
await jwt()
assert.deepEqual(await comments('load',{user:owner}),{rev:1,document:post})
for (const invalid of [{extra:1},{text:'a'.repeat(1001)},{checked:['tag','tag']},{checked:['other']},
                       {checked:[1]},{url:'https://example.com/'},{checked:{}}])
  assert.deepEqual(await comments('save',{rev:1,payload:{...post,...invalid}}),{status:422})
for (const invalid of [{friends:['same','same']},{friends:[42]},{tone:'invalid'},{emoji:0}])
  assert.deepEqual(await comments('savePrefs',{event:null,rev:1,payload:{...preferences,...invalid}}),{status:422})
assert.deepEqual(await comments('save',{rev:1,payload:clear}),{rev:2,document:clear})
for (const rev of [0,1]) assert.deepEqual(await comments('save',{rev,payload:post}),{status:409})
assert.deepEqual(await comments('load'),{rev:2,document:clear})
await db.exec('RESET ROLE')
console.log('PASS: comment authorization, account isolation, preferences, checklist, deletion and conflicts')
const profile = async (user=a, opts={}) =>
  scalar('select public.lucky_profile($1,$2,$3,$4,$5,$6,$7)', [
    user.sid,user.actor,opts.key ?? guard,opts.rev == null?'load':'save',
    opts.rev ?? null,opts.name ?? null,opts.phone ?? null])
const none={name:'',phone:'',rev:0}
const card={name:'봄토끼',phone:'01000000000',rev:0}
const expectProfile = async (expected,user,opts) => assert.deepEqual(await profile(user,opts),expected)
await db.exec('SET ROLE unrelated')
await assert.rejects(profile(),e=>e.code==='42501')
await jwt()
await assert.rejects(db.query('select * from lucky_private.member_profiles'),e=>e.code==='42501')
await expectProfile(none)
await expectProfile({status:401},legacy)
await expectProfile({status:401},{...a,actor:b.actor})
await expectProfile({status:401},{...a,sid:'e'.repeat(64)})
await expectProfile({status:401},a,{key:'f'.repeat(64)})
for(const invalid of [{phone:'010'}, {name:'x'.repeat(41)}, {name:'x\n'}, {phone:null}, {rev:-1}])
  await expectProfile({status:422},a,{...card,...invalid})
await expectProfile({...card,rev:1},a,card)
await expectProfile({status:409},a,card)
await expectProfile(none,b)
await expectProfile(none,owner)
await expectProfile({...card,rev:1},owner,card)
await jwt(B)
await expectProfile({status:401},legacy)
await expectProfile({status:401},a)
await jwt(O)
await expectProfile({...card,rev:1},legacy)
await expectProfile({...none,rev:2},legacy,{...none,rev:1})
await jwt()
await expectProfile({...none,rev:2},owner)
await expectProfile({...card,rev:1},a)
await expectProfile({...none,rev:2},a,{...none,rev:1})
await expectProfile({status:409},a,{...card,rev:1})
await expectProfile({...none,rev:2},a)
await db.exec('RESET ROLE')
console.log('PASS: private profile, verified sessions, owner aliases, revision checks and clearing')
await db.exec('SET ROLE unrelated')
await assert.rejects(call('load'),e=>e.code==='42501')
await jwt()
await assert.rejects(db.query('select * from lucky_private.survey_drafts'),e=>e.code==='42501')
await assert.rejects(db.query('delete from lucky_private.survey_limits'),e=>e.code==='42501')
for (const key of [null,'f'.repeat(64)]) await reject(401,'load',{key})
for (const user of [legacy,{...a,actor:b.actor},{...a,sid:'e'.repeat(64)},
                    {...a,sid:'f'.repeat(64)},{...a,actor:null}]) await reject(401,'save',{user,rev:0,data:doc})
await jwt(B)
await reject(401,'load',{user:legacy})
await reject(401,'load')
await jwt(O)
await reject(401,'load',{user:legacy,key:null})
await reject(401,'load',{user:legacy,key:'f'.repeat(64)})
await db.exec('RESET ROLE; UPDATE auth.users SET email_confirmed_at=null')
await jwt(O)
await reject(401,'load',{user:legacy})
await db.exec('RESET ROLE; UPDATE auth.users SET email_confirmed_at=now()')
await jwt()
console.log('PASS: RPC grants, guard, session expiry/identity, confirmed owner only')

await fresh()
await fresh({event:'private'})
for (const event of [null,'','absent','not-an-event','owner-private']) {
  await reject(422,'save',{event,rev:0,data:doc})
  await reject(422,'draft',{event})
}
await reject(422,'load',{event:'private',user:b})
await fresh({user:owner,event:'owner-private'})
await save(0,doc)
await fresh({user:b})
await fresh({user:owner})
await reject(409,'save',{rev:0,data:empty})
await reject(409,'save',{rev:5,data:empty})
await reject(409,'prepare',{rev:0})
assert.deepEqual(await call('prepare',{rev:1}),{rev:1,document:doc})
await save(1,empty)
await reject(409,'save',{rev:1,data:doc})
await reject(409,'save',{rev:0,data:doc})
assert.deepEqual(await call('load'),{rev:2,document:empty})
await save(2,doc)
await save(0,doc,{user:owner})
await jwt(O)
assert.deepEqual(await call('load',{user:legacy}),{rev:1,document:doc})
await save(1,empty,{user:legacy})
await jwt()
assert.deepEqual(await call('load',{user:owner}),{rev:2,document:empty})
assert.deepEqual(await call('load'),{rev:3,document:doc})
console.log('PASS: event authorization, member isolation, owner sharing, CAS and deletion tombstones')
"""
RUNNER += r"""
const row=doc.answers[0]
for (const data of [
  null,[],true,'oops',{}, {...doc,notes:'x'}, {...doc,url:'https://forms.gle/abcdEF'},
  {...doc,url:'https://form.naver.com/response/abcdef?x=1'}, {...doc,answers:42},
  {...doc,answers:[null]}, {...doc,answers:[{...row,notes:'extra'}]},
  {...doc,answers:[row,row]}, {...doc,answers:[{...row,field:''},{...row,field:''}]},
  {...doc,answers:[{...row,field:5}]}, {...doc,answers:[{...row,field:'123&entry'}]},
  {...doc,answers:[{...row,answer:'   '}]}, {...doc,answers:[{...row,answer:'x'.repeat(1001)}]},
  {...doc,answers:[{...row,question:'x'.repeat(601)}]},
  {...doc,answers:Array.from({length:13},(_,i)=>({...row,field:String(i+1)}))},
]) await reject(422,'save',{data,rev:3})
const boundary={url:'https://form.naver.com/response/abcde',answers:
  Array.from({length:12},(_,i)=>({question:'생각',answer:'봄'.repeat(300),field:String(i+1)}))}
let offset=12288-Buffer.byteLength(JSON.stringify(boundary))
for (const record of boundary.answers) {
  const more=Math.min(offset,700)
  record.answer+='a'.repeat(more)
  offset-=more
}
assert.equal(offset,0)
await save(3,boundary)
boundary.answers[11].answer+='b'
await reject(422,'save',{data:boundary,rev:4})
await reject(422,'prepare',{rev:-1})
await reject(422,'unsupported')
console.log('PASS: document/URL/field validation, 12 answers and exact 12288-byte boundary')

for (let i=0;i<5;i++) await ok('draft',{event:i%2?'public':'private'})
await reject(429,'draft')
await ok('draft',{user:b})
for(let i=0;i<5;i++)await ok('draft',{user:owner})
await jwt(O)
await reject(429,'draft',{user:legacy})
await db.exec(`RESET ROLE; UPDATE lucky_private.survey_limits
    SET hits=array_fill(now()-interval '1 hour',ARRAY[30]) WHERE account_id='${A}' AND action='draft'`)
await jwt()
await reject(429,'draft')
await db.exec(`RESET ROLE; UPDATE lucky_private.survey_limits
    SET hits=array_fill(now()-interval '25 hours',ARRAY[30]) WHERE account_id='${A}' AND action='draft'`)
await jwt()
await ok('draft')
for(let i=0;i<15;i++) {
  await ok('read',{user:b})
  assert.deepEqual(await call('prepare',{user:b,rev:0}),{rev:0,document:empty})
}
await reject(429,'read',{user:b})
await reject(429,'prepare',{user:b,rev:0})
for(let i=0;i<30;i++)await save(i,doc,{user:b})
await reject(429,'save',{user:b,data:doc,rev:30})
console.log('PASS: sliding quotas shared across events/sessions, isolated per account and action')

await db.exec('reset role')
const ownDevice=await scalar('select device from lucky_private.pc_connections where account_id=$1',[A])
const deviceJobs=()=>scalar('select count(*)::int from lucky_private.pc_link_jobs where device=$1',[ownDevice])
assert.ok(await deviceJobs()>0)
await db.exec(`DELETE FROM lucky_private.accounts WHERE id='${A}'`)
assert.equal(await deviceJobs(),0)
for(const table of ['survey_limits','survey_drafts','member_profiles','comment_workspace','pc_connections']) {
  assert.equal(await scalar(`select count(*)::int from lucky_private.${table} where account_id='${A}'`),0)
  assert.equal(await scalar(`select count(*)::int from lucky_private.${table} where account_id is null`)>0,true)
}
await jwt()
await reject(401,'load')
assert.deepEqual(await call('load',{user:b}),{rev:30,document:doc})
assert.equal((await pc('list',{user:b})).jobs[0].url,doc.url)
console.log('PASS: member deletion cascades only its own drafts, limits, profiles, comments and PC jobs')
} catch (error) {
  console.error(error.message,error.where||'',error.detail||'',error.stack?.split('\n').slice(0,6))
  process.exitCode=1
} finally {
  await db.close()
}
"""

if __name__ == '__main__':
    subprocess.run(['node','--input-type=module'], check=True,
                   cwd=os.getenv('PGLITE_ROOT') or Path(__file__).parent,
                   input=RUNNER.replace('__MIGRATION__',json.dumps(MIGRATION.read_text()+'\n'+PROFILE.read_text()+'\n'+COMMENT.read_text()+'\n'+PC_LINKS.read_text()+'\n'+PC_CLOUD.read_text())),text=True)
