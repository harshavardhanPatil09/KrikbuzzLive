import assert from "node:assert/strict";

const origin = process.argv[2] ?? "http://127.0.0.1:8080";
const wsOrigin = origin.replace(/^http/, "ws");
const PER_INSTANCE = 25;
const LIVE_SECONDS = 32;
const OFFLINE_SECONDS = 10;

async function json(path) {
  const r = await fetch(origin + path);
  assert.equal(r.ok, true, `${path} returned ${r.status}`);
  return r.json();
}

function connect(instance, since) {
  const ws = new WebSocket(`${wsOrigin}/_api${instance}/ws?matchId=demo&since=${since}`);
  const client = {
    instance,
    ws,
    balls: new Map(),
    latencies: [],
    lastSeq: since,
    dupes: 0,
    outOfOrder: 0,
    closed: false,
  };
  return new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error(`Timeout connecting api${instance}`)), 8000);
    ws.addEventListener("open", () => { clearTimeout(t); resolve(client); }, { once: true });
    ws.addEventListener("error", (e) => { clearTimeout(t); reject(e); }, { once: true });
    ws.addEventListener("close", () => { client.closed = true; });
    ws.addEventListener("message", ({ data }) => {
      const msg = JSON.parse(data);
      if (msg.type !== "ball") return;
      const receipt = Date.now();
      if (client.balls.has(msg.seq)) { client.dupes++; return; }
      if (msg.seq !== client.lastSeq + 1) client.outOfOrder++;
      client.lastSeq = Math.max(client.lastSeq, msg.seq);
      client.balls.set(msg.seq, receipt);
      const sent = Date.parse(msg.occurredAt);
      if (Number.isFinite(sent)) client.latencies.push(Math.max(0, receipt - sent));
    });
  });
}

function pct(sorted, p) {
  if (!sorted.length) return 0;
  return sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * p))];
}

const h1 = await json("/_api1/api/ready");
const h2 = await json("/_api2/api/ready");
assert.equal(h1.status, "ready", "api1 not ready");
assert.equal(h2.status, "ready", "api2 not ready");

const startSnap = await json("/api/matches/demo");
const baselineSeq = startSnap.lastSeq;

const clients = await Promise.all([
  ...Array.from({ length: PER_INSTANCE }, () => connect(1, baselineSeq)),
  ...Array.from({ length: PER_INSTANCE }, () => connect(2, baselineSeq)),
]);

await new Promise((r) => setTimeout(r, LIVE_SECONDS * 1000));

const endSnap = await json("/api/matches/demo");
const endSeq = endSnap.lastSeq;
await new Promise((r) => setTimeout(r, 1200));

let totalExpected = 0;
let totalReceived = 0;
let missing = 0;
let dupes = 0;
let outOfOrder = 0;
const allLat = [];

for (const c of clients) {
  dupes += c.dupes;
  outOfOrder += c.outOfOrder;
  allLat.push(...c.latencies);
  for (let s = baselineSeq + 1; s <= endSeq; s++) {
    totalExpected++;
    if (c.balls.has(s)) totalReceived++;
    else missing++;
  }
}

// Cross-instance reconnect: disconnect 5 from api1 -> reconnect to api2, and 5 from api2 -> reconnect to api1.
const moving = [...clients.slice(0, 5), ...clients.slice(PER_INSTANCE, PER_INSTANCE + 5)];
const checkpoints = moving.map((c) => {
  c.ws.close();
  return { from: c.instance, to: c.instance === 1 ? 2 : 1, since: c.lastSeq };
});

await new Promise((r) => setTimeout(r, OFFLINE_SECONDS * 1000));
const afterOffline = await json("/api/matches/demo");
const reconnected = await Promise.all(checkpoints.map((cp) => connect(cp.to, cp.since)));
await new Promise((r) => setTimeout(r, 3500));

let minReplay = Infinity;
for (let i = 0; i < reconnected.length; i++) {
  const cp = checkpoints[i];
  const rc = reconnected[i];
  let count = 0;
  for (let s = cp.since + 1; s <= afterOffline.lastSeq; s++) {
    assert.equal(rc.balls.has(s), true, `Cross-instance replay missing seq ${s} (api${cp.from} -> api${cp.to})`);
    count++;
  }
  assert.equal(rc.dupes, 0, "Cross-instance replay duplicate");
  assert.equal(rc.outOfOrder, 0, "Cross-instance replay out of order");
  minReplay = Math.min(minReplay, count);
}

for (const c of clients) c.ws.close();
for (const c of reconnected) c.ws.close();

allLat.sort((a, b) => a - b);
const report = {
  date: new Date().toISOString(),
  origin,
  api1Clients: PER_INSTANCE,
  api2Clients: PER_INSTANCE,
  seconds: LIVE_SECONDS,
  startExclusive: baselineSeq,
  end: endSeq,
  expected: totalExpected,
  received: totalReceived,
  missing,
  duplicates: dupes,
  outOfOrder,
  p50: pct(allLat, 0.5),
  p95: pct(allLat, 0.95),
  p99: pct(allLat, 0.99),
  maxMs: allLat.at(-1) ?? 0,
  crossInstanceReconnects: reconnected.length,
  offlineSeconds: OFFLINE_SECONDS,
  minReplayedAcrossInstances: minReplay,
};
console.log(JSON.stringify(report, null, 2));

assert.equal(missing, 0, `Missing deliveries: ${missing}`);
assert.equal(dupes, 0, `Duplicate deliveries: ${dupes}`);
assert.equal(outOfOrder, 0, `Out-of-order deliveries: ${outOfOrder}`);
assert.ok(report.maxMs < 1000, `maxMs ${report.maxMs} >= 1000`);
assert.ok(minReplay >= 3, `Expected >=3 replayed balls across instances, got ${minReplay}`);
