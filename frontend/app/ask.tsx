"use client";
import {useAccount} from "./session";
import {useState} from "react";

type Reply={answer:string;asOfSeq:number;gameNumber:number;source:string;tool:string};
const examples=["Who is the top scorer?","Last completed over","How many boundaries?","Chase status"];

export default function Ask({token}:{token?:string}){
  const {expire}=useAccount();
  const [question,setQuestion]=useState("");
  const [busy,setBusy]=useState(false);
  const [reply,setReply]=useState<Reply>();
  const [error,setError]=useState("");
  async function submit(q:string){
    if(busy||!q.trim())return;
    setQuestion(q);setReply(undefined);setError("");setBusy(true);
    try{
      const headers:Record<string,string>={"Content-Type":"application/json"};
      if(token)headers.Authorization="Bearer "+token;
      const r=await fetch("/api/matches/demo/ask",{method:"POST",headers,
        body:JSON.stringify({question:q}),signal:AbortSignal.timeout(35000)});
      if(r.status===429){setError("Please wait "+(r.headers.get("Retry-After")||60)+" seconds before asking again.");return}
      if(r.status===401){expire();setError("Session expired. Ask again as a guest.");return}
      if(!r.ok)throw Error();
      setReply(await r.json());
    }catch{setError("Match data unavailable. Please try again.")}
    finally{setBusy(false)}
  }
  return <section className="fans ask" aria-label="Ask the Match">
    <h2>Ask the Match</h2>
    <div className="suggestions">{examples.map(q=>
      <button key={q} disabled={busy} onClick={()=>submit(q)}>{q}</button>)}</div>
    <form onSubmit={e=>{e.preventDefault();submit(question)}}>
      <label>Question about recorded play
        <input maxLength={500} disabled={busy} value={question} placeholder="What is the score?"
          onChange={e=>{setQuestion(e.target.value);setError("");setReply(undefined)}}/>
      </label>
      <button className="confirm" disabled={busy||!question.trim()}>Ask</button>
    </form>
    <div aria-live="polite">{busy?"Checking the match record…":error}
      {reply&&<><p>{reply.answer}</p>
        <small>Game {reply.gameNumber} / As of #{reply.asOfSeq}
        {reply.source==="rules"&&reply.tool!=="refuse"?" / Direct lookup":""}</small></>}
    </div>
  </section>
}
