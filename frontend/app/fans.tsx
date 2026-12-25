"use client";
import Link from "next/link";
import Ask from "./ask";
import Chat, {ChatMessage} from "./chat";
import {FormEvent,useEffect,useState} from "react";
import {base,useAccount} from "./session";

export type WindowInfo = {gameNumber:number; innings:number; over:number} | null;
export type Rank = {rank:number; userId:string; name:string; points:number; correctPredictions:number};
export type Pick = NonNullable<WindowInfo> & {id:string;bucket:string;actualBucket?:string; points:number|null; status:string};
const choices=["0-5","6-10","11+"];

export default function Fans({game,target,live,update,chat}:{
  chat:ChatMessage[];game:number;target:WindowInfo;live:boolean;update?:{gameNumber:number;leaderboard:Rank[]}
}){
  const {auth,request,expire}=useAccount();
  const [message,setMessage]=useState("");
  const [waiting,setWaiting]=useState(false);
  const [picks,setPicks]=useState<Pick[]>([]);
  const [board,setBoard]=useState<Rank[]>();
  const [bucket,setBucket]=useState("");
  const [version,refresh]=useState(0);
  const [error,fail]=useState(false);
  const over=target?.over, innings=target?.innings;
  useEffect(()=>{setBucket("");setMessage("")},[game,innings,over,auth]);
  useEffect(()=>{setPicks([])},[auth]);
  useEffect(()=>{setBoard(undefined)},[game]);
  useEffect(()=>{
    const controller=new AbortController();
    const signal=controller.signal;
    if(update?.gameNumber===game)setBoard(update.leaderboard);
    async function sync(){
      const result=await request(base+"/leaderboard?gameNumber="+game,{signal});
      if(!result.ok)throw Error();
      const ranks=await result.json();
      if(!signal.aborted){setBoard(ranks.leaderboard);fail(false)}
      if(!auth)return;
      const history=await request(base+"/predictions/me",{signal});
      if(!history.ok)throw Error();
      const data=await history.json();
      if(!signal.aborted)setPicks(data.predictions);
    }
    sync().catch(()=>{if(!signal.aborted)fail(true)});
    return ()=>controller.abort();
  },[game,innings,over,auth,live,update,version,request]);

  async function submit(e:FormEvent){
    e.preventDefault();
    if(!auth||waiting||!target||!bucket||!live)return;
    setWaiting(true);setMessage("");
    try{
      const res=await request(base+"/predictions",{method:"POST",headers:{
        "Content-Type":"application/json","X-Game-Number":String(game)},
        body:JSON.stringify({innings,over,bucket})});
      if(res.status===409){setMessage("Window closed or already picked. Check your picks.");return}
      if(!res.ok)throw Error();
      setMessage("Prediction saved for over "+over);
    }catch{setMessage("Unable to confirm. Check your profile before retrying.")}
    finally{refresh(n=>n+1);setWaiting(false)}
  }
  const pick=picks.find(p=>p.gameNumber===game&&p.innings===innings&&p.over===over);
  const latest=picks.find(p=>p.gameNumber===game&&p.status==="settled");
  const mine=board?.find(r=>r.userId===auth?.user.id);
  return <>
    <div className="right"><section id="predict" className="panel predict">
      <div className="title"><h2>Predict the over</h2><small>10 pts exact</small></div>
      {!target?<p>Prediction window closed</p>:pick?<p>Your pick is {pick.bucket} for over {over}</p>:
        <form onSubmit={submit}>
          <fieldset disabled={waiting||!live}>
            <legend>How many runs in over {over}?</legend>
            <div className="options">{choices.map(c=><label key={c}>
              <input type="radio" name="bucket" value={c} checked={bucket===c} onChange={()=>setBucket(c)}/>{c}
            </label>)}</div>
          </fieldset>
          {auth?<button className="primary" disabled={waiting||!bucket||!live}>
            {waiting?"Saving…":live?"Submit prediction":"Waiting for live play"}</button>:
            <Link href="/login" className="primary">Sign in to predict</Link>}
        </form>}
      <small>3 pts for an adjacent range. Virtual points only.</small>
      <div role="status">{message}</div>
      {latest&&<p>Over {latest.over} / Pick {latest.bucket} / Actual {latest.actualBucket} / {latest.points} pts</p>}
      {error&&<button onClick={()=>refresh(n=>n+1)}>Retry picks and standings</button>}
    </section>
    <div className="side" id="social">
      <div id="chat"><Chat key={auth?.user.id??"guest"} token={auth?.token} live={live} incoming={chat} expired={expire}/></div>
      <div id="ask"><Ask token={auth?.token}/></div>
    </div></div>
    <section className="panel ranks" id="ranks">
      <div className="title"><h2>Leaderboard</h2><small>Game {game}</small></div>
      {mine&&<p>Your rank is #{mine.rank}</p>}
      {!board?<small>{error?"Rankings unavailable":"Loading rankings…"}</small>:!board.length?<p>Standings appear when the first picks settle.</p>:
      <div className="tablebox"><table><thead><tr><th>Fan</th><th>Exact</th><th>Pts</th></tr></thead>
        <tbody>{board.map(r=><tr key={r.userId} className={r===mine?"mine":""}><th scope="row">{r.rank}. {r.name}</th>
          <td>{r.correctPredictions}</td><td>{r.points}</td></tr>)}</tbody></table></div>}
    </section>
  </>
}
