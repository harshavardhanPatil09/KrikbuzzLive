"use client";

import Ask from "./ask";
import Chat, {ChatMessage} from "./chat";
import {FormEvent, useEffect, useState} from "react";

export type WindowInfo = {gameNumber:number; innings:number; over:number} | null;
export type Rank = {rank:number; userId:string; name:string; points:number; correctPredictions:number};
type Session = {token:string; user:{name:string; id:string; role:string}};
type Pick = NonNullable<WindowInfo> & {bucket:string; points:number|null; status:string};
const base="/api/matches/demo";
const choices=["0-5","6-10","11+"];

export default function Fans({game,target,live,update,chat}:{
  chat:ChatMessage[];game:number;target:WindowInfo;live:boolean;update?:{gameNumber:number;leaderboard:Rank[]}
}){
  const [auth,setAuth]=useState<Session>();
  const [signup,setSignup]=useState(false);
  const [message,setMessage]=useState("");
  const [waiting,setWaiting]=useState(false);
  const [picks,setPicks]=useState<Pick[]>([]);
  const [board,setBoard]=useState<Rank[]>([]);
  const [bucket,setBucket]=useState("");
  const [version,refresh]=useState(0);
  const over=target?.over, innings=target?.innings;

  useEffect(()=>{setBucket("");setMessage("")},[game,innings,over]);
  useEffect(()=>{setBoard([])},[game]);
  useEffect(()=>{
    const controller=new AbortController();
    const signal=controller.signal;
    if(update?.gameNumber===game)setBoard(update.leaderboard);
    async function sync(){
      const result=await fetch(base+"/leaderboard?gameNumber="+game,{signal,cache:"no-store"});
      if(!result.ok)throw Error();
      const ranks=await result.json();
      if(!signal.aborted)setBoard(ranks.leaderboard);
      if(!auth)return;
      const history=await fetch(base+"/predictions/me",{signal,cache:"no-store",
        headers:{Authorization:"Bearer "+auth.token}});
      if(history.status===401){setAuth(undefined);setPicks([]);setMessage("Session expired. Sign in again.");return}
      if(!history.ok)throw Error();
      const data=await history.json();
      if(!signal.aborted)setPicks(data.predictions);
    }
    sync().catch(()=>{if(!signal.aborted)setMessage("Could not refresh rankings or picks.")});
    return ()=>controller.abort();
  },[game,innings,over,auth,live,update,version]);

  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(waiting)return;
    const data=Object.fromEntries(new FormData(e.currentTarget));
    const headers:Record<string,string>={"Content-Type":"application/json"};
    let url="/api/auth/"+(signup?"signup":"login");
    if(auth){
      if(!target||!bucket||!live)return;
      url=base+"/predictions";
      headers.Authorization="Bearer "+auth.token;
      headers["X-Game-Number"]=String(game);
    }
    setWaiting(true);setMessage("");
    try{
      const res=await fetch(url,{method:"POST",headers,
        body:JSON.stringify(auth?{innings,over,bucket}:data)});
      const value=await res.json();
      if(!res.ok){
        if(auth&&res.status===401){setAuth(undefined);setPicks([])}
        if(auth&&res.status===409)refresh(n=>n+1);
        setMessage(typeof value.detail==="string"?value.detail:"Check your details and try again.");
      }else if(auth){
        refresh(n=>n+1);
        setMessage("Prediction saved for over "+over+".");
      }else setAuth(value);
    }catch{setMessage("Connection unavailable. Please retry.")}
    finally{setWaiting(false)}
  }
  const pick=picks.find(p=>p.gameNumber===game&&p.innings===innings&&p.over===over);
  return <><section className="fans">
    <div className="title"><h2>Predict the over</h2>
      {auth&&<button disabled={waiting} onClick={()=>{setAuth(undefined);setPicks([]);setMessage("");setBucket("")}}>Sign out</button>}</div>
    {!auth?<form onSubmit={submit} key={signup?"signup":"login"}>
      <small>Sign in to chat, predict runs and earn virtual points.</small>
      {signup&&<input name="name" aria-label="Display name" placeholder="Display name" maxLength={80} required/>}
      <input name="email" aria-label="Email" placeholder="Email" type="email" autoComplete="email" required/>
      <input name="password" aria-label="Password" placeholder="Password" type="password" minLength={8}
        maxLength={256} autoComplete={signup?"new-password":"current-password"} required/>
      <div className="actions"><button disabled={waiting} className="confirm">{signup?"Create account":"Sign in"}</button>
      <button type="button" disabled={waiting} onClick={()=>{setSignup(!signup);setMessage("")}}>{signup?"Back to sign in":"Sign up"}</button></div>
    </form>:<form onSubmit={submit}>
      <small>Signed in as {auth.user.name}</small>
      {!target?<p>Predictions closed for this innings.</p>:pick?
        <p>Over {over} · Your pick is {pick.bucket} runs</p>:
        <><b>How many runs in over {over}?</b>
          <div className="actions">{choices.map(v=><button type="button" key={v} aria-pressed={bucket===v}
            onClick={()=>setBucket(v)} disabled={waiting||!live}>{v}</button>)}</div>
          <small>10 points for an exact range, 3 for an adjacent range.</small>
          <button className="confirm" disabled={waiting||!live||!bucket}>{live?"Submit prediction":"Waiting for live feed"}</button></>}
      {picks.length>0&&<details><summary>My predictions ({picks.length})</summary>
        {picks.map(p=><p key={[p.gameNumber,p.innings,p.over].join("-")}>Game {p.gameNumber} · Innings {p.innings} · Over {p.over} · {p.bucket} · {p.status==="settled"?p.points+" pts":p.status}</p>)}</details>}
    </form>}
    <div aria-live="polite">{message}</div>
    <h2>Leaderboard</h2>
    {!board.length?<small>Rankings appear after the first prediction settles.</small>:
      board.map(r=><div className="standing" key={r.userId}><span>{r.rank}. {r.name}{auth?.user.id===r.userId?" (you)":""}</span><b>{r.points} pts</b></div>)}
  </section>
  <Ask token={auth?.token}/>
  <Chat key={auth?.token?"member":"guest"} token={auth?.token} live={live} incoming={chat}
    expired={()=>{setAuth(undefined);setPicks([]);setMessage("Session expired. Sign in again.")}}/>
  </>
}
