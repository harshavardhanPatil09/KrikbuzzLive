"use client";

import { useEffect, useState } from "react";

export default function Home() {
  const [status, setStatus] = useState("Checking services");
  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function check() {
      try {
        const res = await fetch("/api/ready", {cache: "no-store", signal: controller.signal});
        const data = await res.json();
        setStatus(res.ok && data.status === "ready" ? "Simulator running" : "Waiting for services");
      } catch {
        if (!controller.signal.aborted) setStatus("Connection unavailable");
      }
      if (!controller.signal.aborted) timer = setTimeout(check, 3000);
    }
    check();
    return () => {controller.abort(); clearTimeout(timer);};
  }, []);
  return <main>
    <header><strong>Krikbuzz <em>Live</em></strong><span>T20</span></header>
    <section>
      <small>SIMULATED MATCH · DEMO</small>
      <h1>Match service</h1>
      <p role="status">{status}</p>
    </section>
  </main>;
}
