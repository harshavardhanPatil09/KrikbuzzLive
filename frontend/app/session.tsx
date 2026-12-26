"use client";
import Link from "next/link";
import {usePathname,useRouter} from "next/navigation";
import {createContext,useContext,useCallback,useEffect,useState,FormEvent,ReactNode} from "react";

type User={id:string;name:string;email:string;role:string};
type Session={user:User;token:string};
type Account={auth?:Session;start:(s:Session)=>void;expire:()=>void;request:(url:string,init?:RequestInit)=>Promise<Response>};
const Context=createContext<Account|null>(null);
export function useAccount(){return useContext(Context)!}
export const base="/api/matches/demo";

function ThemeToggle(){
  const [dark,setDark]=useState(false);
  useEffect(()=>{
    const saved=document.documentElement.dataset.theme;
    const isDark=saved?saved==="dark":window.matchMedia("(prefers-color-scheme: dark)").matches;
    setDark(isDark);
  },[]);
  function toggle(){
    const next=dark?"light":"dark";
    document.documentElement.dataset.theme=next;
    try{localStorage.setItem("krikbuzz-theme",next)}catch{}
    setDark(next==="dark");
  }
  return <button type="button" className="theme-toggle" onClick={toggle}
    aria-label={dark?"Switch to light mode":"Switch to dark mode"} aria-pressed={dark}>
    {dark?<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41"/></svg>:
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>}
    <span>{dark?"Light":"Dark"}</span>
  </button>;
}

export function Shell({children}:{children:ReactNode}){
  const path=usePathname();
  const router=useRouter();
  const [auth,start]=useState<Session>();
  const [notice,setNotice]=useState("");
  const expire=useCallback(()=>{
    start(old=>old?.token===auth?.token?undefined:old);
    setNotice("Your session expired. Sign in again.");
  },[auth]);
  const request=useCallback(async(url:string,init:RequestInit={})=>{
    if(!url.startsWith("/api/"))throw Error();
    const headers=new Headers(init.headers);
    if(auth)headers.set("Authorization","Bearer "+auth.token);
    const r=await fetch(url,{cache:"no-store",signal:AbortSignal.timeout(10000),...init,headers});
    if(auth&&r.status===401)expire();
    return r;
  },[auth,expire]);
  return <Context.Provider value={{auth,start:s=>{start(s);setNotice("")},expire,request}}>
    <a className="skip" href="#main">Skip to content</a>
    <header><div className="shell">
      <Link href="/" className="brand" aria-label="Krikbuzz Live home">
        <img src="/icon-mark.png" alt="" className="brand-mark brand-mark-light" width="32" height="29" />
        <img src="/icon-mark-dark.png" alt="" className="brand-mark brand-mark-dark" width="32" height="29" />
        <span className="brand-word">Krikbuzz</span><span className="brand-live">Live</span>
        <svg className="brand-waves" width="16" height="16" viewBox="0 0 20 20" aria-hidden="true" fill="none" strokeWidth="2.2" strokeLinecap="round">
          <path d="M3 12a5 5 0 0 1 5 5"/>
          <path d="M3 7.5a9.5 9.5 0 0 1 9.5 9.5"/>
          <path d="M3 3a14 14 0 0 1 14 14"/>
        </svg>
      </Link>
      <nav aria-label="Main">
        <Link href="/" aria-current={path==="/"?"page":undefined}>Home</Link>
        <Link href="/matches/demo" aria-current={path==="/matches/demo"?"page":undefined}>Match centre</Link>
        <Link href="/leaderboard" aria-current={path==="/leaderboard"?"page":undefined}>Leaderboard</Link>
        {auth?.user.role==="admin"&&<Link href="/admin">Admin</Link>}
      </nav>
      <div className="account"><ThemeToggle/>{auth?<><Link href="/profile">Profile</Link><button onClick={()=>{start(undefined);router.replace("/")}}>Sign out</button></>:
        <><Link href="/login">Sign in</Link><button className="primary" onClick={()=>router.push("/signup")}>Sign up</button></>}</div>
    </div></header>
    <div role="status" className="notice">{notice}</div>
    <main id="main" tabIndex={-1}>{children}</main>
    <noscript>Enable JavaScript to receive live scores and use match controls.</noscript>
  </Context.Provider>
}

export function Auth({signup=false}:{signup?:boolean}){
  const router=useRouter();
  const {start,auth}=useAccount();
  const [visible,toggle]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(busy)return;
    const body=JSON.stringify(Object.fromEntries(new FormData(e.currentTarget)));
    setBusy(true);setError("");
    try{
      const r=await fetch("/api/auth/"+(signup?"signup":"login"),{method:"POST",headers:{"Content-Type":"application/json"},body,signal:AbortSignal.timeout(12000)});
      if(!r.ok){setError(r.status===429?"Too many attempts. Try again in a minute.":signup?"Could not register. Check your details or sign in.":"Check your email and password.");return}
      start(await r.json());router.replace("/matches/demo");
    }catch{setError("Connection unavailable. Try again.")}
    finally{setBusy(false)}
  }
  return <section className="single panel"><h1>{signup?"Create an account":"Sign in"}</h1>
    {auth?<Link href="/profile">View profile</Link>:<form onSubmit={submit}>
      {signup&&<label>Display name<input name="name" autoComplete="nickname" maxLength={80} required pattern=".*\S.*"/></label>}
      <label>Email<input type="email" name="email" autoComplete="email" required/></label>
      <label htmlFor="password">Password{signup?" (8 characters minimum)":""}</label>
      <div className="password"><input id="password" type={visible?"text":"password"} name="password" required
        autoComplete={signup?"new-password":"current-password"} minLength={signup?8:1} maxLength={256}/>
        <button type="button" aria-controls="password" onClick={()=>toggle(!visible)}>{visible?"Hide":"Show"}</button></div>
      <div role="alert">{error}</div>
      <button className="primary" disabled={busy}>{busy?"Please wait…":signup?"Create account":"Sign in"}</button>
      <Link href={signup?"/login":"/signup"}>{signup?"Already registered? Sign in":"Create an account"}</Link>
    </form>}
  </section>
}
