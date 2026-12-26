"use client";
import {useEffect, useState} from "react";
import {base} from "./session";

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = window.atob(base64);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export default function PushAlerts() {
  const [supported, setSupported] = useState(false);
  const [enabled, setEnabled] = useState(false);
  const [publicKey, setPublicKey] = useState<string | null>(null);
  const [subscribed, setSubscribed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  useEffect(() => {
    const ok =
      typeof window !== "undefined" &&
      "serviceWorker" in navigator &&
      "PushManager" in window &&
      "Notification" in window;
    setSupported(ok);
    if (!ok) return;
    fetch("/api/push/config", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then(async (cfg) => {
        if (!cfg) return;
        setEnabled(Boolean(cfg.enabled));
        setPublicKey(cfg.publicKey ?? null);
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.getSubscription();
        setSubscribed(Boolean(sub));
      })
      .catch(() => {});
  }, []);

  async function toggle() {
    if (busy || !supported || !enabled || !publicKey) return;
    setBusy(true);
    setNote("");
    try {
      const reg = await navigator.serviceWorker.ready;
      if (subscribed) {
        const sub = await reg.pushManager.getSubscription();
        if (sub) {
          await fetch(base + "/push/subscribe", {
            method: "DELETE",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ endpoint: sub.endpoint }),
          });
          await sub.unsubscribe();
        }
        setSubscribed(false);
        setNote("Wicket alerts turned off.");
        return;
      }
      const perm = await Notification.requestPermission();
      if (perm !== "granted") {
        setNote("Notification permission was not granted.");
        return;
      }
      const sub = await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(publicKey),
      });
      const json = sub.toJSON();
      const res = await fetch(base + "/push/subscribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          endpoint: json.endpoint,
          keys: { p256dh: json.keys?.p256dh, auth: json.keys?.auth },
        }),
      });
      if (!res.ok) throw Error();
      setSubscribed(true);
      setNote("Subscribed to wicket alerts.");
    } catch {
      setNote("Could not update wicket alerts. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel push-panel" aria-label="Wicket alerts">
      <div className="title">
        <h2>Wicket alerts</h2>
        <small>{subscribed ? "On" : enabled ? "Ready" : "Off"}</small>
      </div>
      {!supported ? (
        <small>Push notifications are not supported in this browser.</small>
      ) : !enabled ? (
        <small>Configure VAPID keys on the server to enable push wicket alerts.</small>
      ) : (
        <button type="button" className={subscribed ? "" : "primary"} disabled={busy} onClick={toggle}>
          {busy ? "Updating…" : subscribed ? "Disable wicket alerts" : "Enable wicket alerts"}
        </button>
      )}
      {note && <div role="status"><small>{note}</small></div>}
    </section>
  );
}
