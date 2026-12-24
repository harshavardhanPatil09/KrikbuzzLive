"use client";

import {ChatMessage,mergeMessages} from "./chat";
import Fans, {Rank, WindowInfo} from "./fans";
import {useEffect, useState} from "react";

type Score = {runs:number; wickets:number; overs:string; runRate:number; target:number|null; requiredRunRate:number|null};
type Result = {tie?:boolean; winner?:number; runs?:number; wickets?:number};
type Frame = {predictionWindow:WindowInfo;score:Score; gameNumber:number; innings:number; status:string; result:Result|null};
type Ball = Frame & {seq:number; type:"ball"; over:number; ballInOver:number; batter:string; bowler:string;
  isWicket:boolean; extraType:string|null; totalRuns:number; commentary:string; commentarySource:string; commentaryStatus?:string; occurredAt:string};
type Match = Frame & {lastSeq:number; teams:{name:string}[]; recentBalls:Ball[]};

function useMatch() {
  const [chat,setChat]=useState<ChatMessage[]>([]);
  const [update,setUpdate]=useState<{gameNumber:number;leaderboard:Rank[]}>();
  const [match,setMatch] = useState<Match>();
  const [status,setStatus] = useState("Connecting");
  useEffect(()=>{
    let closed=false, ws:WebSocket|undefined, cursor:number|undefined, failures=0;
    let timer:ReturnType<typeof setTimeout>, watchdog:ReturnType<typeof setTimeout>;
    const controller=new AbortController();
    const pending=new Map<number,Partial<Ball>>();
    async function restore(socket:WebSocket){
      try{
        const response=await fetch("/api/matches/demo",{cache:"no-store",
          signal:AbortSignal.any([controller.signal,AbortSignal.timeout(8000)])});
        if(!response.ok)throw Error();
        const data:Match=await response.json();
        if(closed||ws!==socket)return;
        setMatch(old=>old&&({...old,recentBalls:old.recentBalls.map(b=>{
          const saved=data.recentBalls.find(v=>v.seq===b.seq);
          return saved&&(saved.commentarySource==="ai"||saved.commentaryStatus==="failed")?saved:b;
        })}));
      }catch{if(!closed&&ws===socket)socket.close()}
    }
    function retry(){
      clearTimeout(watchdog);
      if(closed)return;
      setStatus("Offline · reconnecting");
      clearTimeout(timer);
      timer=setTimeout(connect,Math.min(10000,500*2**Math.min(failures++,5))+Math.random()*300);
    }
    async function connect(){
      if(closed)return;
      try{
        if(cursor===undefined){
          const reply=await fetch("/api/matches/demo",{cache:"no-store",
            signal:AbortSignal.any([controller.signal,AbortSignal.timeout(8000)])});
          if(!reply.ok) throw Error();
          const data:Match=await reply.json();
          if(closed)return;
          cursor=data.lastSeq;
          setMatch(data);
        }
        setStatus("Replaying");
        const socket=new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+
          "/ws?matchId=demo&since="+cursor);
        ws=socket;
        let restored=false;
        const arm=()=>{clearTimeout(watchdog); watchdog=setTimeout(()=>socket.close(),12000)};
        arm();
        socket.onclose=retry;
        socket.onmessage=({data})=>{
          if(closed || socket.readyState!==WebSocket.OPEN)return;
          arm();
          const e=JSON.parse(data);
          if(e.type==="error"){cursor=undefined;socket.close();return}
          if(e.type==="commentary"){
            const fields={commentary:e.text,commentarySource:e.source,commentaryStatus:e.status};
            if(cursor!==undefined&&e.seq>cursor){
              pending.set(e.seq,fields);
              if(pending.size>128)pending.delete(pending.keys().next().value!);
            }
            setMatch(old=>old&&({...old,recentBalls:old.recentBalls.map(b=>b.seq===e.seq?{...b,...fields}:b)}));
            return;
          }
          if(e.type==="chat"){setChat(prev=>mergeMessages(prev,[e.message]).slice(-100));return}
          if(e.type==="leaderboard"){setUpdate(e);return}
          if(e.type==="heartbeat"){
            if(e.lastSeq!==cursor){socket.close();return}
            if(!restored){restored=true;void restore(socket)}
            failures=0;
            setStatus("Live");
          }
          if(e.type!=="ball" || cursor===undefined || e.seq<=cursor)return;
          if(e.seq!==cursor+1){socket.close();return}
          cursor=e.seq;
          const ball={...e,...pending.get(e.seq)};
          pending.delete(e.seq);
          setMatch(old=>old && ({...old,score:e.score,gameNumber:e.gameNumber,innings:e.innings,
            status:e.status,result:e.result,predictionWindow:e.predictionWindow,lastSeq:e.seq,recentBalls:[...old.recentBalls.slice(-11),ball]}));
        };
      }catch{retry()}
    }
    const offline=()=>{setStatus("Offline");ws?.close()};
    const online=()=>{if(ws?.readyState===WebSocket.CLOSED){clearTimeout(timer);connect()}};
    window.addEventListener("offline",offline);
    window.addEventListener("online",online);
    connect();
    return ()=>{closed=true;controller.abort();clearTimeout(timer);clearTimeout(watchdog);ws?.close();
      window.removeEventListener("offline",offline);window.removeEventListener("online",online)};
  },[]);
  return {match,status,update,chat};
}

function token(b:Ball){
  return b.isWicket?"W":b.extraType==="wide"?"Wd":b.extraType==="no_ball"?"Nb"+(b.totalRuns>1?"+"+(b.totalRuns-1):""):String(b.totalRuns)
}
function chip(b:Ball){
  return <span className="chip" data-ball={token(b)}>{token(b)}</span>
}

export default function Home(){
  const {match:m,status,update,chat}=useMatch();
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{const t=setInterval(()=>setNow(Date.now()),1000);return ()=>clearInterval(t)},[]);
  const balls=m?.recentBalls.filter(b=>b.gameNumber===m.gameNumber && b.innings===m.innings)??[];
  const last=balls.at(-1);
  const stale=status==="Live" && (!last || now-Date.parse(last.occurredAt)>6000);
  const state=stale?"Updates delayed":status;
  const s=m?.score;
  const result=m?.result;
  return <main>
    <header><strong>Krikbuzz <em>Live</em></strong>
      <span role="status" data-live={state==="Live"}>{state}</span></header>
    <div className="meta">SIMULATED T20 <span>DEMO MATCH</span></div>
    {!m || !s?<section><h1>{status.startsWith("Offline")?"Waiting for connection":"Loading match…"}</h1></section>:
    <>
      <div className="rail">
      <section className="board">
        <div className="meta">GAME {m.gameNumber} <span>INNINGS {m.innings} / 2</span></div>
        <h1>{m.teams[m.innings-1].name}</h1>
        <div className="opponent">vs {m.teams[2-m.innings].name}</div>
        <div className="score">{s.runs}<i>/</i>{s.wickets} <small>{s.overs} overs</small></div>
        <div className="rates">CRR <b>{s.runRate.toFixed(2)}</b>
          {s.target!=null && <>Target <b>{s.target}</b> RRR <b>{s.requiredRunRate?.toFixed(2)??"—"}</b></>}</div>
        {result?<p>{result.tie?"Match tied":m.teams[(result.winner??1)-1].name+" won by "+
            (result.runs!=null?result.runs+" runs":result.wickets+" wickets")}</p>:
          m.status==="innings_end"?<p>Innings complete · Target {s.runs+1}</p>:null}
        <div className="recent"><span>Last six deliveries</span>
          <div>{balls.slice(-6).map(b=><span key={b.seq}>{chip(b)}</span>)}</div>
        </div>
      </section>
      <Fans game={m.gameNumber} target={m.predictionWindow} live={state==="Live"} update={update} chat={chat}/>
      </div>
      <article>
        <div className="title"><h2>Ball by ball</h2><small>Latest first</small></div>
        {!last && <p>Waiting for the first delivery</p>}
        {balls.slice().reverse().map(b=><div className="row" key={b.seq}>
          <small>{b.over-1}.{b.ballInOver}</small>{chip(b)}
          <div><b>{b.bowler} to {b.batter}</b><div>{b.commentary}</div>
            <small className="source" data-ai={b.commentarySource==="ai"}>
              {b.commentarySource==="ai"?"AI commentary":b.commentaryStatus==="failed"?"Fallback · AI unavailable":"Fallback · AI pending"}
            </small></div>
        </div>)}
      </article>
    </>}
  </main>
}
