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
