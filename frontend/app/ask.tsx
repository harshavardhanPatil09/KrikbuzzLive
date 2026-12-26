"use client";
import {useAccount} from "./session";
import {useEffect,useRef,useState} from "react";

type Reply={answer:string;asOfSeq:number;gameNumber:number;source:string;tool:string};
type SpeechRec={lang:string;interimResults:boolean;maxAlternatives:number;start:()=>void;stop:()=>void;
  onresult:((e:{results:ArrayLike<ArrayLike<{transcript:string}>>})=>void)|null;
  onerror:(()=>void)|null;onend:(()=>void)|null};
type SpeechCtor=new()=>SpeechRec;
const examples=["Who is the top scorer?","Last completed over","How many boundaries?","Chase status"];

function getSpeechCtor():SpeechCtor|null{
  if(typeof window==="undefined")return null;
  const w=window as unknown as {SpeechRecognition?:SpeechCtor;webkitSpeechRecognition?:SpeechCtor};
  return w.SpeechRecognition??w.webkitSpeechRecognition??null;
}

export default function Ask({token}:{token?:string}){
  const {expire}=useAccount();
  const [question,setQuestion]=useState("");
  const [busy,setBusy]=useState(false);
  const [reply,setReply]=useState<Reply>();
  const [error,setError]=useState("");
  const [voiceReady,setVoiceReady]=useState(false);
  const [listening,setListening]=useState(false);
  const [voiceNote,setVoiceNote]=useState("");
  const recRef=useRef<SpeechRec|null>(null);

  useEffect(()=>{
    setVoiceReady(Boolean(getSpeechCtor()));
    return ()=>{recRef.current?.stop()};
  },[]);

  function toggleVoice(){
    if(listening){recRef.current?.stop();setListening(false);return}
    const Ctor=getSpeechCtor();
    if(!Ctor){setVoiceNote("Voice input is not supported in this browser.");return}
    try{
      const rec=new Ctor();
      rec.lang="en-IN";
      rec.interimResults=false;
      rec.maxAlternatives=1;
      rec.onresult=e=>{
        const text=e.results?.[0]?.[0]?.transcript?.trim()??"";
        if(text){setQuestion(text.slice(0,500));setVoiceNote("Transcript ready — review and press Ask.");setError("");setReply(undefined)}
      };
      rec.onerror=()=>{setVoiceNote("Could not capture audio. Type your question instead.");setListening(false)};
      rec.onend=()=>setListening(false);
      recRef.current=rec;
      setVoiceNote("Listening… speak your match question.");
      setListening(true);
      rec.start();
    }catch{
      setVoiceNote("Could not start microphone. Type your question instead.");
      setListening(false);
    }
  }

  async function submit(q:string){
    if(busy||!q.trim())return;
    setQuestion(q);setReply(undefined);setError("");setVoiceNote("");setBusy(true);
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
          onChange={e=>{setQuestion(e.target.value);setError("");setVoiceNote("");setReply(undefined)}}/>
      </label>
      <div className="ask-actions">
        {voiceReady&&<button type="button" className="mic-btn" onClick={toggleVoice} disabled={busy}
          aria-pressed={listening} aria-label={listening?"Stop voice input":"Ask by voice"}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 19v3"/>
          </svg>
          <span>{listening?"Stop":"Voice"}</span>
        </button>}
        <button className="confirm" disabled={busy||!question.trim()}>Ask</button>
      </div>
    </form>
    <div aria-live="polite">{busy?"Checking the match record…":error||voiceNote}
      {reply&&<><p>{reply.answer}</p>
        <small>Game {reply.gameNumber} / As of #{reply.asOfSeq}
        {reply.source==="rules"&&reply.tool!=="refuse"?" / Direct lookup":""}</small></>}
    </div>
  </section>
}
