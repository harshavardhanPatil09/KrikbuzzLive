// Node 22+. Use a single origin with clocks synchronized to the producer.
import assert from 'node:assert/strict';
import { setTimeout as wait } from 'node:timers/promises';
const origin = process.argv[2] || 'http://127.0.0.1:8080';
const base = origin + '/api/matches/demo';
async function read(path=''){
  const response=await fetch(base+path);
  assert.equal(response.status,200);
  return response.json();
}
const deadline = setTimeout(()=>{throw Error('test timeout')},130000);
const first=(await read()).lastSeq;
const clients=Array.from({length:50},()=>({seq:first, times:new Map()}));
function connect(c){
  return new Promise((resolve,reject)=>{
    const ws=c.ws=new WebSocket(origin.replace(/^http/,'ws')+'/ws?matchId=demo&since='+c.seq);
    ws.onmessage=({data})=>{
      const now=Date.now(), e=JSON.parse(data);
      if(e.type==='heartbeat'){
        assert.equal(c.seq,e.lastSeq);
        resolve(c.seq);
      }
      if(e.type!=='ball')return;
      assert.equal(e.matchId,'demo');
      assert.equal(e.seq,c.seq+1,'duplicate or non-contiguous ball');
      c.seq=e.seq;
      c.times.set(e.seq,now-Date.parse(e.occurredAt));
    };
    ws.onerror=reject;
    ws.onclose=()=>{if(!ws.intentional)throw Error('unexpected disconnect')};
  });
}
await Promise.all(clients.map(connect));
const start=(await read()).lastSeq, began=performance.now();
await wait(61000);
const end=(await read()).lastSeq, elapsed=performance.now()-began;
await wait(1100);
assert(end>start);
const delays=[];
for(const client of clients){
  for(let seq=start+1;seq<=end;seq++){
    assert(client.times.has(seq),'missing delivery '+seq);
    delays.push(client.times.get(seq));
  }
}
function close(c){c.ws.intentional=true;c.ws.close()}
const subset=clients.slice(0,10);
subset.forEach(close);
await wait(12000);
const target=(await read()).lastSeq;
const before=subset.map(c=>c.seq);
const caught=await Promise.all(subset.map(connect));
assert(caught.every((seq,i)=>seq>=target && seq>before[i]));
await wait(3500);
const final=(await read()).lastSeq;
await wait(1100);
assert(final>target && clients.every(c=>c.seq>=final));
const {balls}=await read('/balls?since='+start);
assert(balls.length>=final-start);
balls.forEach((b,i)=>assert.equal(b.seq,start+i+1));
clients.forEach(close);
delays.sort((a,b)=>a-b);
const pct=p=>delays[Math.ceil(delays.length*p)-1];
const gaps=balls.slice(1,end-start).map((b,i)=>Date.parse(b.occurredAt)-Date.parse(balls[i].occurredAt));
console.log(JSON.stringify({date:new Date(),origin,clients:50,seconds:elapsed/1000,startExclusive:start,end,
  expected:50*(end-start),received:delays.length,missing:0,duplicates:0,outOfOrder:0,
  p50:pct(.5),p95:pct(.95),p99:pct(.99),maxMs:pct(1),maxGapMs:Math.max(...gaps),
  reconnected:10,offlineSeconds:12,replayedAtLeast:target-Math.max(...before)},null,2));
clearTimeout(deadline);
assert(delays[0]>=0 && pct(1)<1000,'clock offset or latency outside target');
assert(gaps.length>0 && Math.max(...gaps)<=3000 && end-start>=20,'cadence outside target');
