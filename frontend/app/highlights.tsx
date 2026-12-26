"use client";
import {useEffect, useState} from "react";
import Link from "next/link";
import {base, useAccount} from "./session";
import type {Pick} from "./fans";

type Summary = {
  matchId: string;
  gameNumber: number;
  innings: number;
  status: string;
  sourceSeq: number;
  highlights: string[];
};

export function InningsHighlights({game, currentInnings, lastSeq}: {
  game: number; currentInnings: number; lastSeq: number;
}) {
  const [selected, setSelected] = useState(currentInnings);
  const [data, setData] = useState<Summary>();
  const [error, setError] = useState(false);

  useEffect(() => { setSelected(currentInnings); }, [game, currentInnings]);

  // Refresh every 6 deliveries or when switching game/innings to stay fresh without spamming.
  const bucket = Math.floor(lastSeq / 6);
  useEffect(() => {
    const controller = new AbortController();
    fetch(`${base}/summary?gameNumber=${game}&innings=${selected}`, {
      cache: "no-store",
      signal: controller.signal,
    })
      .then((r) => { if (!r.ok) throw Error(); return r.json(); })
      .then((v: Summary) => { if (!controller.signal.aborted) { setData(v); setError(false); } })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [game, selected, bucket]);

  return (
    <section className="panel highlights-panel" aria-label="Innings highlights">
      <div className="title">
        <h2>Innings highlights</h2>
        <small>{data && data.sourceSeq > 0 ? `#${data.sourceSeq}` : `Game ${game}`}</small>
      </div>
      <div className="tabs" role="tablist" aria-label="Innings summary">
        {[1, 2].map((inn) => (
          <button
            key={inn}
            type="button"
            role="tab"
            aria-selected={selected === inn}
            disabled={inn > currentInnings}
            onClick={() => setSelected(inn)}
          >
            Innings {inn}
          </button>
        ))}
      </div>
      {error ? (
        <small>Highlights unavailable right now.</small>
      ) : !data ? (
        <small>Loading highlights…</small>
      ) : (
        <ul className="highlights-list">
          {data.highlights.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      )}
    </section>
  );
}

const REACTIONS = [
  { id: "four", label: "4", title: "Four" },
  { id: "six", label: "6", title: "Six" },
  { id: "wicket", label: "W", title: "Wicket" },
  { id: "pressure", label: "!", title: "Pressure" },
] as const;

export function FanPulse({game}: {game: number}) {
  const {auth, request} = useAccount();
  const [picks, setPicks] = useState<Pick[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({ four: 0, six: 0, wicket: 0, pressure: 0 });
  const [pulse, setPulse] = useState("");

  useEffect(() => {
    setCounts({ four: 0, six: 0, wicket: 0, pressure: 0 });
  }, [game]);

  useEffect(() => {
    if (!auth) { setPicks([]); return; }
    let active = true;
    request(`${base}/predictions/me`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (active && d?.predictions) setPicks(d.predictions); })
      .catch(() => {});
    return () => { active = false; };
  }, [auth, request, game]);

  const settled = picks.filter((p) => p.status === "settled");
  let streak = 0;
  for (const p of settled) {
    if (p.points && p.points > 0) streak++;
    else break;
  }
  const scored = settled.filter((p) => p.points === 10).length;
  const accuracy = settled.length ? Math.round((scored * 100) / settled.length) : 0;

  function react(id: string) {
    setCounts((prev) => ({ ...prev, [id]: (prev[id] ?? 0) + 1 }));
    setPulse(id);
    setTimeout(() => setPulse((cur) => (cur === id ? "" : cur)), 220);
  }

  return (
    <section className="panel pulse-panel" aria-label="Prediction streak and reactions">
      <div className="title">
        <h2>Fan pulse</h2>
        <small>Game {game}</small>
      </div>
      {auth ? (
        <div className="streak-row">
          <div>
            <strong>{streak}</strong>
            <small>Hot streak</small>
          </div>
          <div>
            <strong>{settled.length ? `${accuracy}%` : "–"}</strong>
            <small>Exact rate</small>
          </div>
          <div>
            <strong>{settled.length}</strong>
            <small>Settled</small>
          </div>
        </div>
      ) : (
        <div className="streak-guest">
          <small><Link href="/login">Sign in</Link> to track your prediction streak and exact rate.</small>
        </div>
      )}
      <div className="reactions" role="group" aria-label="Quick match reactions">
        {REACTIONS.map((r) => (
          <button
            key={r.id}
            type="button"
            className="react-btn"
            data-react={r.id}
            data-active={pulse === r.id}
            onClick={() => react(r.id)}
            aria-label={`React ${r.title} (${counts[r.id] ?? 0})`}
          >
            <span className="react-badge">{r.label}</span>
            <span className="react-name">{r.title}</span>
            <span className="react-count">{counts[r.id] ?? 0}</span>
          </button>
        ))}
      </div>
      <small className="react-note">Session reactions stay local to your browser.</small>
    </section>
  );
}
