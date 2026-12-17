'use strict';
// Run with node test_insights.js
const assert=require('node:assert/strict');
const {chance,summary,records,trend,breakdown,percent,shift}=require('./static/insights.js');
const pending={state:'entered',applied:'2026-12-12',method:'설문',winners:10,applicants:100};
const rows=[
  {...pending,state:'won',applied:'2026-12-31T23:59:59+09:00'},
  {...pending,state:'lost',applied:'2026-12-29'},
  {...pending,state:'open',saved:true},
  pending,{...pending,drawWinners:20},{...pending,method:'기타',applicants:null}
];
const data=summary(rows);
assert.equal(data.rate,.5);
assert.equal(data.total,5);
assert.equal(data.pending,3);
assert.equal(data.known,2);
assert.ok(Math.abs(data.atLeastOne-.28)<1e-12);
assert.equal(summary([pending]).rate,null);
assert.equal(summary([rows[1]]).rate,0);
assert.equal(summary([]).atLeastOne,null);
assert.equal(summary([{...pending,applicants:10}]).atLeastOne,1);
assert.equal(percent(summary(Array(500).fill(pending)).atLeastOne),'99.99% 초과');
assert.equal(percent(null),'—');
assert.equal(percent(1e-6),'0.01% 미만');
assert.equal(percent(.002),'0.2%');
assert.equal(chance({...pending,drawWinners:4}),.04);
for(const n of [0,9,null,'500',Infinity,500.5,1e9])assert.equal(chance({...pending,applicants:n}),null);
assert.equal(breakdown(rows,'method')[1].rate,null);
assert.equal(breakdown(rows,'method')[0].rate,.5);
const year='2027-01-10';
assert.equal(records(rows,year,30).length,5);
assert.equal(records(rows,shift(year,1),30).length,2);
assert.equal(records([...rows,{state:'won',applied:''}],year,0).length,6);
assert.equal(shift('2024-03-01',-1),'2024-02-29');
for(const period of [0,30,90]){
  const bins=trend(rows,year,period);
  assert.equal(bins.length,6);
  assert.equal(bins.at(-1).to,year);
  assert.equal(bins[0].rate,null);
  assert.equal(bins.reduce((n,b)=>n+b.decided,0),2);
  for(let i=1;i<bins.length;i++)assert.equal(shift(bins[i-1].to,1),bins[i].from);
}
console.log('Win rates, independent draws, missing results and date boundaries OK');

const {estimates,estimateLabel,explanation}=require('./static/insights.js');
const hostEvent={...pending,host:'가을 재단',source:'딸깍',id:'current'};
const settled=(i,overrides={})=>({...hostEvent,state:i===0?'won':'lost',id:'event'+i,...overrides});
const history=[settled(0,{host:'가을재단'}),settled(1,{winners:30,applicants:300})];
const estimate=estimates([...history,history[0],{...pending,host:'가을재단',applicants:99999},
  {...hostEvent,id:'future',state:'won',applied:'2099-01-01'},
  settled(2,{host:'봄 재단',applicants:1000})],year);
const result=estimate(hostEvent);
assert.equal(result.host.known,2);
assert.equal(result.host.slots,40);
assert.equal(result.host.applicants,400);
assert.equal(result.history.n,2);
assert.equal(result.history.won,1);
assert.equal(result.scope,'같은 주최사');
assert.equal(result.direct,.1);
assert.equal(result.expected,.2);
assert.equal(result.factor,1.25);
assert.ok(Math.abs(result.probability-.125/1.025)<1e-12);
assert.equal(estimateLabel(result),'내 예상 12.2%');
assert.ok(explanation(result).includes('10 대 1'));
assert.ok(explanation(result).includes('5건 미만'));
const noCounts={...hostEvent,applicants:null,state:'open'};
assert.equal(estimate(noCounts).probability,result.probability);
assert.equal(estimate(noCounts).kind,'주최사 기준');
assert.equal(estimate({...hostEvent,applicants:200}).base,.05);
assert.ok(estimate({...hostEvent,applicants:200}).probability<result.probability);
assert.equal(estimate({...hostEvent,drawWinners:100}).probability,1);
assert.equal(estimate({...hostEvent,closed:true}).kind,'인원 기준');
for(const other of history.concat([{...noCounts,closed:true},{...noCounts,end:'2025-01-01'}])){
  assert.equal(estimate(other),null);
}
assert.equal(estimate({...hostEvent,host:'다른 재단'}).scope,'같은 참여 방식');
assert.equal(estimate({...hostEvent,host:'',method:'퀴즈'}).scope,'전체');
assert.equal(estimate({...hostEvent,source:hostEvent.host}).host,undefined);
const empty=estimates([],year);
assert.equal(empty(noCounts).probability,null);
assert.equal(empty(hostEvent).probability,.1);
assert.equal(empty(hostEvent).kind,'추첨 기준');
assert.equal(estimates([settled(0,{applicants:10})],year)(noCounts).probability,null);
const personal=Array.from({length:5},(_,i)=>settled(i,{applicants:null}));
assert.equal(estimates(personal.slice(0,4),year)(noCounts).probability,null);
const only=estimates(personal,year)(noCounts);
assert.equal(only.kind,'기록만 반영');
assert.equal(only.probability,1.5/6);
for(const [state,bound] of [['won',2],['lost',.5]]){
  const group=Array.from({length:100},(_,i)=>settled(i,{state}));
  const info=estimates(group,year)(hostEvent);
  assert.equal(info.factor,bound);
  assert.ok(info.probability>0&&info.probability<1);
}
console.log('Organizer competition, separate draw odds, personal estimates and fallback checks OK');
