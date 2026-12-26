"use client";
import {useEffect, useState} from "react";
import {base} from "./session";

type OverStat = {
  over: number;
  runs: number;
  wickets: number;
  legal: number;
};

type BallRow = {
  gameNumber: number;
  innings: number;
  over: number;
  totalRuns: number;
  isWicket: boolean;
  isLegal: boolean;
};

export function ManhattanChart({game, currentInnings, lastSeq}: {
  game: number; currentInnings: number; lastSeq: number;
}) {
  const [overs, setOvers] = useState<OverStat[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState(false);

  // Refresh every 3 deliveries to keep the chart live with minimal overhead.
  const tick = Math.floor(lastSeq / 3);
  useEffect(() => {
    const controller = new AbortController();
    const startSeq = Math.max(0, lastSeq - 260);
    fetch(`${base}/balls?since=${startSeq}`, {
      cache: "no-store",
      signal: controller.signal,
    })
      .then((r) => { if (!r.ok) throw Error(); return r.json(); })
      .then((data: {balls: BallRow[]}) => {
        if (controller.signal.aborted) return;
        const map = new Map<number, OverStat>();
        for (const b of data.balls) {
          if (b.gameNumber !== game || b.innings !== currentInnings) continue;
          const entry = map.get(b.over) ?? { over: b.over, runs: 0, wickets: 0, legal: 0 };
          entry.runs += b.totalRuns;
          if (b.isWicket) entry.wickets += 1;
          if (b.isLegal) entry.legal += 1;
          map.set(b.over, entry);
        }
        const sorted = Array.from(map.values()).sort((a, b) => a.over - b.over);
        setOvers(sorted);
        setError(false);
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [game, currentInnings, tick]);

  const maxRuns = Math.max(6, ...overs.map((o) => o.runs));
  const active = overs.find((o) => o.over === selected) ?? overs.at(-1) ?? null;

  return (
    <section className="panel manhattan-panel" aria-label="Runs per over chart">
      <div className="title">
        <h2>Runs per over</h2>
        <small>Innings {currentInnings}</small>
      </div>
      {error ? (
        <small>Over chart unavailable right now.</small>
      ) : !overs.length ? (
        <small>Waiting for over data…</small>
      ) : (
        <>
          <div className="manhattan-bars" role="list" aria-label="Overs">
            {overs.map((o) => {
              const pct = Math.max(8, Math.round((o.runs / maxRuns) * 100));
              const isSelected = active?.over === o.over;
              return (
                <button
                  key={o.over}
                  type="button"
                  role="listitem"
                  className="m-col"
                  data-selected={isSelected}
                  data-wicket={o.wickets > 0}
                  onClick={() => setSelected(o.over)}
                  aria-label={`Over ${o.over}: ${o.runs} runs, ${o.wickets} wicket${o.wickets === 1 ? "" : "s"}`}
                >
                  <span className="m-track">
                    <span className="m-bar" style={{ height: `${pct}%` }}>
                      {o.wickets > 0 && <span className="m-wkt" aria-hidden="true">W</span>}
                    </span>
                  </span>
                  <span className="m-lbl">{o.over}</span>
                </button>
              );
            })}
          </div>
          {active && (
            <div className="m-detail" role="status">
              <strong>Over {active.over}</strong>
              <span>{active.runs} runs</span>
              <span>{active.wickets} {active.wickets === 1 ? "wicket" : "wickets"}</span>
              <span>{active.legal}/6 legal</span>
            </div>
          )}
        </>
      )}
    </section>
  );
}
