"use client";
import {useEffect, useState} from "react";
import Link from "next/link";
import {base, useAccount} from "../session";
import type {Rank} from "../fans";

export default function LeaderboardPage() {
  const {auth} = useAccount();
  const [latestGame, setLatestGame] = useState<number>(1);
  const [selectedGame, setSelectedGame] = useState<number | null>(null);
  const [rows, setRows] = useState<Rank[]>();
  const [error, setError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch(base, { cache: "no-store", signal: controller.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((m) => {
        if (!controller.signal.aborted && m?.gameNumber) {
          setLatestGame(m.gameNumber);
          setSelectedGame((cur) => cur ?? m.gameNumber);
        }
      })
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (selectedGame === null) return;
    const controller = new AbortController();
    fetch(`${base}/leaderboard?gameNumber=${selectedGame}`, {
      cache: "no-store",
      signal: controller.signal,
    })
      .then((r) => { if (!r.ok) throw Error(); return r.json(); })
      .then((d: {leaderboard: Rank[]}) => {
        if (!controller.signal.aborted) {
          setRows(d.leaderboard);
          setError(false);
        }
      })
      .catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [selectedGame]);

  const gameOptions: number[] = [];
  for (let g = latestGame; g >= Math.max(1, latestGame - 9); g--) gameOptions.push(g);

  return (
    <section className="panel profile" aria-label="Leaderboard">
      <div className="title">
        <h1>Leaderboard</h1>
        {selectedGame !== null && <small>Game {selectedGame}</small>}
      </div>
      <div className="lb-controls">
        <label htmlFor="lb-game">Match game</label>
        <select
          id="lb-game"
          value={selectedGame ?? latestGame}
          onChange={(e) => setSelectedGame(Number(e.target.value))}
        >
          {gameOptions.map((g) => (
            <option key={g} value={g}>
              Game {g}{g === latestGame ? " (live)" : ""}
            </option>
          ))}
        </select>
      </div>
      {error ? (
        <p role="alert">Rankings unavailable right now.</p>
      ) : !rows ? (
        <p>Loading rankings…</p>
      ) : !rows.length ? (
        <p>No settled predictions for Game {selectedGame} yet. Pick an over in the match centre to join the standings.</p>
      ) : (
        <div className="tablebox">
          <table>
            <thead>
              <tr>
                <th>Fan</th>
                <th>Exact</th>
                <th>Pts</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.userId} className={r.userId === auth?.user.id ? "mine" : ""}>
                  <th scope="row">{r.rank}. {r.name}</th>
                  <td>{r.correctPredictions}</td>
                  <td>{r.points}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Link href="/matches/demo" className="primary">Open match centre</Link>
    </section>
  );
}
