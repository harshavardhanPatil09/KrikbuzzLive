"use client";
import {useState,useEffect} from "react";
import Link from "next/link";
import {base,useAccount} from "../session";
import type {Pick} from "../fans";

export default function Profile(){
  const {auth,request}=useAccount();
  const [picks,set]=useState<Pick[]>();
  const [error,fail]=useState(false);
  const [version,retry]=useState(0);
  useEffect(()=>{
    if(!auth)return;
    let active=true;
    async function refresh(){
      try{
        const [me,r]=await Promise.all([request("/api/auth/me"),request(base+"/predictions/me")]);
        if(!r.ok||!me.ok||(await me.json()).user.id!==auth?.user.id)throw Error();
        const data=await r.json();
        if(active){set(data.predictions);fail(false)}
      }catch{if(active)fail(true)}
    }
    refresh();const timer=setInterval(refresh,6000);
    return ()=>{active=false;clearInterval(timer)};
  },[auth,request,version]);
  if(!auth)return <section className="single panel"><h1>Profile</h1><Link href="/login">Sign in to view your predictions</Link></section>;
  const settled=picks?.filter(p=>p.status==="settled")??[];
  const correct=settled.filter(p=>p.points===10).length;
  return <section className="panel profile"><h1>{auth.user.name}</h1><p>{auth.user.email}</p>
    <h2>My predictions</h2>
    {error&&<button onClick={()=>retry(n=>n+1)}>Retry history</button>}
    {!picks?(!error&&"Loading predictions…"):!picks.length?<p>No predictions yet</p>:<>
      <p>{settled.length?correct+" of "+settled.length+" exact ("+Math.round(correct*100/settled.length)+"% accuracy)":"No settled predictions yet"}</p>
      {picks.map(p=><div className="history" key={p.id}><b>Game {p.gameNumber} / Innings {p.innings} / Over {p.over}</b>
        <span>Pick {p.bucket} {p.actualBucket?" / Actual "+p.actualBucket:""}</span>
        <span>{p.status==="settled"?p.points+" pts":p.status}</span></div>)}</>}
    <Link href="/matches/demo">Back to match</Link></section>
}
