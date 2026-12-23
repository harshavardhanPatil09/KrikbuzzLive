import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const contract = JSON.parse(readFileSync(new URL('../contracts/openapi.json',import.meta.url),'utf8'));
const origin=process.argv[2] || 'http://127.0.0.1:8080';
const base=origin+'/api/matches';
async function get(path,status=200){
  const r=await fetch(base+path);assert.equal(r.status,status,path);return r.json();
}
function required(name,data){
  for(const key of contract.components.schemas[name].required) assert(key in data,name+' missing '+key);
}
const demo=(await get('')).matches.find(m=>m.id==='demo');
required('MatchSnapshot',demo);
const m=await get('/demo');
required('MatchSnapshot',m);
assert(m.lastSeq>0);
const scorecard=await get('/demo/scorecard');
assert(scorecard.asOfSeq>=m.lastSeq);
assert.equal(scorecard.batting.length,11);
assert.equal(scorecard.bowling.length,11);
const {balls}=await get('/demo/balls?since=0');
assert(balls.length>=m.lastSeq);
balls.forEach((event,i)=>{
  required('Ball',event);required('Score',event.score);
  assert.equal(event.seq,i+1);assert.equal(event.type,'ball');
});
assert.deepEqual(balls[m.lastSeq-1].score,m.score);
await get('/invalid',404);
await get('/demo/balls?since=-1',422);
await get('/demo/balls?since=foo',422);
await get('/demo/balls?since=999999999999',400);
console.log('REST checks passed at seq',m.lastSeq);

await new Promise((resolve,reject)=>{
  const ws=new WebSocket(origin.replace(/^http/,'ws')+'/ws?matchId=demo&since=0');
  let last=0;
  const timeout=setTimeout(()=>reject(Error('replay timeout')),30000);
  ws.onmessage=({data})=>{
    const event=JSON.parse(data);
    if(event.type==='ball'){
      assert.equal(event.seq,++last);
      if(last<=balls.length)assert.deepEqual(event,balls[last-1]);
    }else if(event.type==='heartbeat'){
      assert.equal(last,event.lastSeq);
      assert(last>=balls.length);
      clearTimeout(timeout);
      ws.close();
      console.log('Native replay matched REST through',last);
      resolve();
    }
  };
  ws.onerror=reject;
});
