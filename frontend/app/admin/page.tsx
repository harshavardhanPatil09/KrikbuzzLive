"use client";
import {useEffect,useState} from "react";
import Link from "next/link";
import {base,useAccount} from "../session";

export default function Admin(){
  const {auth,request}=useAccount();
  const [health,setHealth]=useState("Checking services…");
  const [allowed,allow]=useState(false);
  const [busy,wait]=useState(false);
  const [status,report]=useState("");
  useEffect(()=>{
    if(auth?.user.role!=="admin")return;
    let active=true;
    async function refresh(){
      try{
        const who=await request("/api/auth/me");
        const admin=who.ok&&(await who.json()).user.role==="admin";
        if(!active)return;
        allow(admin);
        if(!admin){setHealth("Administrator access required");return}
        const [ready,match]=await Promise.all([request("/api/ready"),request(base)]);
        if(!match.ok)throw Error();
        const m=await match.json();
        const at=m.recentBalls.at(-1)?.occurredAt;
        if(active)setHealth((ready.ok?"Services ready":"Readiness unavailable")+" / Latest delivery #"+m.lastSeq+
          (at?" at "+new Date(at).toLocaleTimeString():""));
      }catch{if(active){allow(false);setHealth("Unable to verify access. Retrying…")}}
    }
    refresh();const id=setInterval(refresh,5000);
    return ()=>{active=false;clearInterval(id)};
  },[auth,request]);
  async function simulate(){
    if(!allowed||busy)return;
    wait(true);
    try{
      const r=await request(base+"/simulate",{method:"POST"});
      if(!r.ok){if(r.status===403)allow(false);throw Error()}
      report("Delivery #"+(await r.json()).ball.seq+" committed");
    }catch{report("Delivery unconfirmed. Check the match before retrying.")}
    finally{wait(false)}
  }
  return <section className="single panel"><h1>Match controls</h1>
    {auth?.user.role==="admin"?<><p>{health}</p><button className="primary" disabled={!allowed||busy} onClick={simulate}>Simulate one delivery</button>
    <p role="status">{status}</p></>:<p>Administrator access required</p>}
    <Link href={auth?"/matches/demo":"/login"}>{auth?"Back to match":"Sign in"}</Link></section>
}
