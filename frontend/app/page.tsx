"use client";
import {useEffect,useRef,useState} from "react";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {Ball,Match,chip,useMatch} from "./live";
import Fans from "./fans";
import PushAlerts from "./push";
import {FanPulse, InningsHighlights} from "./highlights";
import {ManhattanChart} from "./manhattan";
import {CricketNews} from "./news";
import {base} from "./session";

type Player={name:string;balls:number;runs:number;fours:number;sixes:number;out:boolean;wickets:number};
type Card={gameNumber:number;innings:number;asOfSeq:number;batting:Player[];bowling:Player[];striker:number|null;bowler:number|null};

function Crest({team}:{team:number}){
  return <svg viewBox="0 0 40 44" width="32" height="36" className={team===1?"comets":"tides"} aria-hidden="true">
    <path d="M20 2 37 8v13q-1 13-17 21Q4 34 3 21V8Z" fill="none" stroke="currentColor" strokeWidth="2.5"/>
    {team===1?<><path fill="currentColor" d="m7 13 19 7-8 9-8-7 8 2-10-7 11 3z"/><circle cx="24" cy="25" r="6" fill="currentColor"/></>:
    <path d="M7 24q8-17 23-8-12-1-10 6 4 6 13 0-6 14-18 5l-5-2Z" fill="currentColor"/>}</svg>
}

function ballToken(b:Ball){
  return b.isWicket?"W":b.extraType==="wide"?"Wd":b.extraType==="no_ball"?"Nb"+(b.totalRuns>1?"+"+(b.totalRuns-1):""):String(b.totalRuns);
}

function Scorecard({card,balls,error,retry}:{card?:Card;balls:Ball[];error:boolean;retry:()=>void}){
  const [tab,setTab]=useState(0);
  const rows=tab?card?.bowling:card?.batting;
  const active=tab?card?.bowler:card?.striker;

  // Derive Fall of Wickets & Active Partnership strictly from current innings deliveries.
  const fow:string[]=[];
  let partRuns=0, partBalls=0;
  for(const b of balls){
    partRuns+=b.totalRuns;
    if(b.isLegal)partBalls+=1;
    if(b.isWicket){
      fow.push(`${b.score.wickets}-${b.score.runs} (${b.batter})`);
      partRuns=0;partBalls=0;
    }
  }

  return <section className="panel card" id="card">
    <div className="title"><h2>Scorecard</h2><small>{card&&"#"+card.asOfSeq}</small></div>
    <div className="tabs" role="tablist" aria-label="Scorecard">
      {["Batting","Bowling"].map((name,i)=><button key={name} id={"tab"+i} role="tab" aria-selected={tab===i}
        aria-controls="players" tabIndex={tab===i?0:-1} onClick={()=>setTab(i)}
        onKeyDown={e=>{
          if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
          e.preventDefault();const n=e.key==="Home"?0:e.key==="End"?1:1-i;
          setTab(n);document.getElementById("tab"+n)?.focus();
        }}>{name}</button>)}
    </div>
    <div id="players" role="tabpanel" tabIndex={0} aria-labelledby={"tab"+tab}>
      {error&&<button onClick={retry}>Scorecard delayed. Retry</button>}
      {!rows?(!error&&<p>Loading players…</p>):<table>
        <thead><tr>{(tab?["Bowler","Overs","Runs","Wkts"]:["Batter","R","B","4s","6s"]).map(h=><th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.map((p,i)=><tr key={p.name} className={i===active?"mine":p.out?"out":""}>
          <th scope="row">{p.name}{i===active?" *":p.out?" (out)":""}</th>
          {tab?<><td>{Math.floor(p.balls/6)}.{p.balls%6}</td><td>{p.runs}</td><td>{p.wickets}</td></>:
            <><td>{p.runs}</td><td>{p.balls}</td><td>{p.fours}</td><td>{p.sixes}</td></>}
        </tr>)}</tbody>
      </table>}
      {active!=null&&<small>* {tab?"Current bowler":"On strike"}</small>}
      {!tab&&balls.length>0&&<div className="fow-strip">
        <small><strong>Partnership:</strong> {partRuns} runs ({partBalls} balls)</small>
        {fow.length>0&&<small><strong>FoW:</strong> {fow.join(", ")}</small>}
      </div>}
    </div>
  </section>
}

function Feed({balls}:{balls:Ball[]}){
  const list=useRef<HTMLDivElement>(null);
  const [previous,save]=useState<Ball[]>([]);
  const [busy,setBusy]=useState(false);
  const [problem,setProblem]=useState(false);
  const [paused,freeze]=useState<Ball[]>();
  const current=paused??balls;
  const unique=new Map([...previous,...current].map(b=>[b.seq,b]));
  const rows=Array.from(unique.values()).sort((a,b)=>b.seq-a.seq).slice(0,180);
  const first=rows.at(-1)?.seq??1;
  const newest=balls.at(-1)?.seq??0;
  const behind=newest-(paused?.at(-1)?.seq??newest);

  // Precompute runs per over so completed overs show an inline summary band.
  const overRuns=new Map<string,number>();
  for(const b of rows){
    const key=`${b.gameNumber}-${b.innings}-${b.over}`;
    overRuns.set(key,(overRuns.get(key)??0)+b.totalRuns);
  }

  async function older(){
    setBusy(true);setProblem(false);
    try{
      const r=await fetch(base+"/balls?since="+Math.max(0,first-31),{cache:"no-store",signal:AbortSignal.timeout(8000)});
      if(!r.ok)throw Error();
      const data:Ball[]=(await r.json()).balls;
      save(old=>[...data.filter(b=>b.seq<first),...old].slice(-180));
    }catch{setProblem(true)}finally{setBusy(false)}
  }
  return <section id="feed" className="panel feed">
    <div className="title"><h2>Ball by ball</h2>
      {paused?<button onClick={()=>{freeze(undefined);list.current?.scrollTo(0,0)}}>{behind?behind+" new":"Resume"}</button>:
        <button onClick={()=>freeze(balls)}>Pause feed</button>}</div>
    <div className="stream" tabIndex={0} role="region" aria-label="Commentary, newest first" ref={list}
      onScroll={e=>{if(!paused&&e.currentTarget.scrollTop>60)freeze(balls)}}>
      {!rows.length&&<p>Waiting for the first delivery</p>}
      {rows.map(b=>{
        const overEnd=b.isLegal&&b.ballInOver===6;
        const oRuns=overRuns.get(`${b.gameNumber}-${b.innings}-${b.over}`)??0;
        return <div key={b.seq} className="feed-item">
          {overEnd&&<div className="over-summary">
            <strong>End of over {b.over}</strong>
            <span>{oRuns} {oRuns===1?"run":"runs"}</span>
            <span>{b.score.runs}/{b.score.wickets}</span>
            <span>CRR {b.score.runRate.toFixed(2)}</span>
          </div>}
          <div className="row" data-seq={b.seq}
            data-outcome={b.isWicket?"W":b.extraType==="wide"?"Wd":b.extraType==="no_ball"?"Nb":String(b.totalRuns)}>
            <small>{b.over-1}.{b.ballInOver}</small>{chip(b)}
            <div>{(b.gameNumber!==balls.at(-1)?.gameNumber||b.innings!==balls.at(-1)?.innings)&&<div><small>Game {b.gameNumber} / Innings {b.innings}</small></div>}<b>{b.bowler} to {b.batter}</b><div>{b.commentary}</div>
            <small className="source" data-ai={b.commentarySource==="ai"}>
              {b.commentarySource==="ai"?"AI commentary":b.commentaryStatus==="failed"?"Fallback / AI unavailable":"Fallback / AI pending"}
            </small></div>
            <strong>{b.score.runs}/{b.score.wickets}</strong>
          </div>
        </div>;
      })}
      {first>1&&rows.length<180&&<button disabled={busy} onClick={older}>{busy?"Loading…":problem?"Retry earlier balls":"Earlier balls"}</button>}
    </div>
  </section>
}

function Dashboard({m,status,children}:{m:Match;status:string;children:React.ReactNode}){
  const [compact,setCompact]=useState(false);
  useEffect(()=>{
    const board=document.querySelector(".board");
    const observer=new IntersectionObserver(([entry])=>setCompact(entry.boundingClientRect.bottom<1));
    if(board)observer.observe(board);
    return ()=>observer.disconnect();
  },[]);
  const home=usePathname()==="/";
  const [card,setCard]=useState<Card>();
  const [error,fail]=useState(false);
  const [version,retry]=useState(0);
  const s=m.score;
  const balls=m.recentBalls.filter(b=>b.gameNumber===m.gameNumber&&b.innings===m.innings);
  const last=balls.at(-1);
  useEffect(()=>{
    const controller=new AbortController();
    async function sync(){
      const r=await fetch(base+"/scorecard",{cache:"no-store",signal:AbortSignal.any([controller.signal,AbortSignal.timeout(8000)])});
      if(!r.ok)throw Error();
      const v:Card=await r.json();
      if(!controller.signal.aborted){setCard(v);fail(false)}
    }
    sync().catch(()=>{if(!controller.signal.aborted)fail(true)});
    return ()=>controller.abort();
  },[m.lastSeq,status,version]);
  const stats=card?.gameNumber===m.gameNumber&&card.innings===m.innings?card:undefined;
  const active=stats?.asOfSeq===m.lastSeq?stats:undefined;
  const batter=active?.striker!=null?active.batting[active.striker]:null;
  const bowler=active?.bowler!=null?active.bowling[active.bowler]:null;
  const r=m.result;
  const result=r?r.tie?"Match tied":m.teams[(r.winner??1)-1].name+" won by "+
    (r.runs!=null?r.runs+" runs":r.wickets+" wickets"):m.status==="innings_end"?"Innings complete / Target "+(s.runs+1):"";

  // Chase progress equation for Innings 2
  const chaseActive=s.target!=null&&!result;
  const runsNeeded=s.target!=null?Math.max(0,s.target-s.runs):0;
  const ballsLeft=Math.max(0,120-s.legalBalls);
  const chasePct=s.target!=null&&s.target>0?Math.min(100,Math.round((s.runs/s.target)*100)):0;

  // Group last 4 overs from recent deliveries for quick horizontal scan
  const overMap=new Map<number,{tokens:string[];runs:number}>();
  for(const b of balls){
    const cur=overMap.get(b.over)??{tokens:[],runs:0};
    cur.tokens.push(ballToken(b));
    cur.runs+=b.totalRuns;
    overMap.set(b.over,cur);
  }
  const recentOvers=Array.from(overMap.entries()).sort((a,b)=>a[0]-b[0]).slice(-4);

  return <>
    <div className="context"><span>Simulated live demo</span><span>T20 / Game {m.gameNumber}</span>
      <span role="status" data-live={status==="Live"}>{status}</span>
      {last&&<time dateTime={last.occurredAt}>{new Date(last.occurredAt).toLocaleTimeString()}</time>}</div>
    {compact&&<div className="compact"><span>{m.teams[m.innings-1].name}</span><b>{s.runs}/{s.wickets}</b><span>{s.overs} ov</span><small>{status==="Live"?"Live":"Delayed"}</small></div>}
    <div className="dashboard">
      <div className="centre"><section className="panel board" aria-label="Live score">
        <div className="matchtitle"><h1>{m.teams[0].name} <span>vs</span> {m.teams[1].name}</h1>
          <small>Innings {m.innings}/2</small></div>
        {[m.innings,3-m.innings].map((n,i)=><div className={"team team"+i} key={n}>
          <Crest team={n}/><div>{m.teams[n-1].name}<small>Team {m.teams[n-1].id}</small></div>
          {i===0?<div className="score">{s.runs}/{s.wickets} <small>{s.overs} overs</small></div>:
            <small>{s.target!=null?(s.target-1)+" runs":"Yet to bat"}</small>}</div>)}
        <div className="rates"><span>CRR <b>{s.runRate.toFixed(2)}</b></span>
          {s.target!=null&&<><span>Target <b>{s.target}</b></span><span>RRR <b>{s.requiredRunRate?.toFixed(2)??"–"}</b></span></>}
          <small>#{m.lastSeq}</small></div>
        {chaseActive&&<div className="chase-bar" role="status">
          <div className="chase-text">{m.teams[m.innings-1].name} need <b>{runsNeeded}</b> runs in <b>{ballsLeft}</b> balls</div>
          <div className="chase-track" aria-hidden="true"><span style={{width:`${chasePct}%`}}/></div>
        </div>}
        <div role="status">{result}</div>
        {!result&&<div className="duel"><span>On strike <b>{batter?.name??"–"}</b></span><span>Bowling <b>{bowler?.name??"–"}</b></span></div>}
        <div className="recent"><small>Last six</small>{balls.slice(-6).map(b=><span key={b.seq}>{chip(b)}</span>)}</div>
        {recentOvers.length>0&&<div className="recent-overs" aria-label="Recent overs">
          {recentOvers.map(([ov,info])=><span key={ov} className="ov-pill">
            <b>OV {ov}</b> {info.tokens.join(" ")} <em>({info.runs})</em>
          </span>)}
        </div>}
        {home&&<Link href="/matches/demo">Open match centre</Link>}
      </section>
      <Feed key={m.gameNumber+"-"+m.innings} balls={balls}/></div>
      <nav className="jump" aria-label="Jump to panel">{[["feed","Live"],["card","Card"],["predict","Predict"],["ranks","Ranks"],["chat","Chat"],["ask","Ask"],["news","News"]].map(([id,name])=><a key={id} href={"#"+id}>{name}</a>)}</nav>
      <aside className="left">
        <Scorecard card={stats} balls={balls} error={error} retry={()=>retry(n=>n+1)}/>
        <ManhattanChart game={m.gameNumber} currentInnings={m.innings} lastSeq={m.lastSeq}/>
        <InningsHighlights game={m.gameNumber} currentInnings={m.innings} lastSeq={m.lastSeq}/>
        <FanPulse game={m.gameNumber}/>
        <PushAlerts/>
      </aside>
      {children}
    </div>
    <CricketNews game={m.gameNumber} currentInnings={m.innings} lastSeq={m.lastSeq} teams={m.teams}/>
    <a className="ask-fab" href="#ask">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/></svg>
      Ask the match
    </a>
  </>
}

export default function Home(){
  const {match:m,status,update,chat}=useMatch();
  const [now,setNow]=useState(Date.now);
  useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);return ()=>clearInterval(timer)},[]);
  const last=m?.recentBalls.at(-1);
  const stale=status==="Live"&&(!last||now-Date.parse(last.occurredAt)>6000);
  const state=stale?"Updates delayed":status;
  if(!m)return <section className="single panel"><h1>Match centre</h1><p role="status">{status.startsWith("Offline")?"Match unavailable. Reconnecting…":"Loading match…"}</p>
    {status.startsWith("Offline")&&<button onClick={()=>location.reload()}>Retry now</button>}</section>;
  return <Dashboard m={m} status={state}>
    <Fans game={m.gameNumber} target={m.predictionWindow} live={state==="Live"} update={update} chat={chat}/>
  </Dashboard>
}
