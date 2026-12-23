"use client";

import {FormEvent, useEffect, useRef, useState} from "react";

export type ChatMessage={id:string;matchId:string;userId:string;name:string;text:string;createdAt:string};
const url="/api/matches/demo/chat";
const order=(a:ChatMessage,b:ChatMessage)=>a.id.length-b.id.length||a.id.localeCompare(b.id);

export function mergeMessages(prior:ChatMessage[], extra:ChatMessage[]){
  const byId=new Map([...prior,...extra].map(m=>[m.id,m]));
  return Array.from(byId.values()).sort(order);
}

export default function Chat({token,live,incoming,expired}:{
  token?:string;live:boolean;incoming:ChatMessage[];expired:()=>void
}){
  const [history,setHistory]=useState<ChatMessage[]>([]);
  const [more,setMore]=useState(false);
  const [loading,setLoading]=useState(true);
  const [problem,setProblem]=useState(false);
  const [retry,setRetry]=useState(0);
  const [draft,setDraft]=useState("");
  const [pending,setPending]=useState(false);
  const [feedback,setFeedback]=useState("");
  const [cooldown,setCooldown]=useState(0);
  const latest=useRef<string|undefined>(undefined);
  const request=useRef<AbortController|null>(null);
  const list=useRef<HTMLDivElement>(null);
  const follow=useRef(true);

  function add(rows:ChatMessage[]){
    if(!rows.length)return;
    setHistory(old=>mergeMessages(old,rows).slice(-300));
  }
  useEffect(()=>{add(incoming)},[incoming]);
  useEffect(()=>{
    const controller=new AbortController();
    request.current=controller;
    async function sync(){
      setLoading(true);setProblem(false);
      let cursor=latest.current;
      do {
        const initial=cursor===undefined;
        const response=await fetch(url+(cursor?"?after="+cursor:""),{cache:"no-store",signal:controller.signal});
        if(!response.ok)throw Error();
        const page=await response.json();
        if(controller.signal.aborted)return;
        if(!cursor)setMore(page.hasMore);
        add(page.messages);
        cursor=page.messages.at(-1)?.id??cursor??"0";
        latest.current=cursor;
        if(initial||!page.hasMore||!page.messages.length)break;
      }while(!controller.signal.aborted);
    }
    sync().catch(()=>{if(!controller.signal.aborted)setProblem(true)})
      .finally(()=>{if(!controller.signal.aborted)setLoading(false)});
    return ()=>controller.abort();
  },[live,retry]);
  useEffect(()=>{
    const box=list.current;
    if(box && follow.current)box.scrollTop=box.scrollHeight;
  },[history]);
  useEffect(()=>{
    if(!cooldown)return;
    const t=setTimeout(()=>setCooldown(n=>Math.max(0,n-1)),1000);
    return ()=>clearTimeout(t);
  },[cooldown]);

  async function older(){
    const box=list.current, signal=request.current?.signal;
    if(!history.length||loading||!box)return;
    setLoading(true);follow.current=false;
    try{
      const response=await fetch(url+"?before="+history[0].id,{cache:"no-store",signal});
      if(!response.ok)throw Error();
      const page=await response.json();
      if(signal?.aborted)return;
      const height=box.scrollHeight;
      setHistory(old=>mergeMessages(old,page.messages).slice(-300));
      setMore(page.hasMore);setProblem(false);
      requestAnimationFrame(()=>{box.scrollTop+=box.scrollHeight-height});
    }catch{if(!signal?.aborted)setProblem(true)}
    finally{if(!signal?.aborted)setLoading(false)}
  }
  async function send(event:FormEvent){
    event.preventDefault();
    if(!token||!live||pending||cooldown||!draft.trim()||Array.from(draft).length>300)return;
    setPending(true);setFeedback("");
    try{
      const response=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json",
        Authorization:"Bearer "+token},body:JSON.stringify({text:draft}),signal:AbortSignal.timeout(35000)});
      if(response.status===401){expired();return}
      if(response.status===429){setCooldown(Number(response.headers.get("Retry-After"))||10);return}
      if(response.status===422){setFeedback("Message rejected. Keep it respectful and on topic.");return}
      if(!response.ok)throw Error();
      const value=await response.json();
      follow.current=true;
      add([value.message]);setDraft("");setFeedback("Sent");
    }catch{setFeedback("Delivery unconfirmed. Check chat before retrying.")}
    finally{setPending(false)}
  }
  const length=Array.from(draft).length;
  return <section className="fans chat" aria-label="Fan chat">
    <div className="title"><h2>Fan chat</h2><small>Moderated</small></div>
    {problem&&<button onClick={()=>setRetry(v=>v+1)}>Retry history</button>}
    {more&&history.length<300&&<button disabled={loading} onClick={older}>Earlier messages</button>}
    <div className="messages" role="log" aria-label="Match messages" tabIndex={0} ref={list}
      onScroll={e=>{const box=e.currentTarget;follow.current=box.scrollHeight-box.scrollTop-box.clientHeight<40}}>
      {!history.length&&<small>{loading?"Loading chat…":problem?"Chat history unavailable.":"No messages yet. Start the conversation."}</small>}
      {history.map(m=><div key={m.id} className="bubble">
        <b>{m.name}</b> <time dateTime={m.createdAt}>{new Date(m.createdAt).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"})}</time>
        <div>{m.text}</div></div>)}
    </div>
    {token?<form onSubmit={send}>
      <textarea aria-label="Chat message" rows={2} placeholder="Share your take on the match"
        value={draft} disabled={pending} onChange={e=>{setDraft(e.target.value);setFeedback("")}}/>
      <div className="actions"><small>{length}/300</small><button className="confirm"
        disabled={!live||pending||cooldown>0||!draft.trim()||length>300}>
        {pending?"Checking…":!live?"Reconnecting":cooldown?"Wait "+cooldown+"s":"Send"}</button></div>
      <small>Messages are reviewed by AI before posting. Avoid personal information.</small>
      <div aria-live="polite">{feedback}</div>
    </form>:<small>Sign in above to join the conversation.</small>}
  </section>
}
