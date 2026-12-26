"use client";
import {useEffect, useState} from "react";

type Article = {
  source: string;
  title: string;
  summary: string;
  url: string;
  image: string | null;
  publishedAt: string | null;
};

type NewsResponse = {
  articles: Article[];
  source: string;
  updatedAt: string | null;
};

function formatTime(iso: string | null): string {
  if (!iso) return "";
  const ms = Date.parse(iso);
  if (!Number.isFinite(ms)) return "";
  const diffMin = Math.max(0, Math.round((Date.now() - ms) / 60000));
  if (diffMin < 1) return "Just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.round(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return new Date(ms).toLocaleDateString([], { month: "short", day: "numeric" });
}

export function CricketNews(_props: {
  game: number;
  currentInnings: number;
  lastSeq: number;
  teams: {id: string; name: string}[];
}) {
  const [articles, setArticles] = useState<Article[]>();
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/news?limit=8", { cache: "no-store", signal: controller.signal })
      .then((r) => { if (!r.ok) throw Error(); return r.json(); })
      .then((data: NewsResponse) => {
        if (controller.signal.aborted) return;
        setArticles(data.articles);
        setUnavailable(data.articles.length === 0);
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setArticles([]);
          setUnavailable(true);
        }
      });
    return () => controller.abort();
  }, []);

  return (
    <section className="panel news-section" id="news" aria-label="Latest cricket news">
      <div className="title">
        <h2>Cricket news</h2>
        <small>BBC Sport · ESPNcricinfo</small>
      </div>
      {!articles ? (
        <small>Loading latest cricket news…</small>
      ) : unavailable ? (
        <small>Live cricket news feeds are temporarily unavailable.</small>
      ) : (
        <div className="news-grid">
          {articles.map((item) => (
            <article key={item.url} className="news-card" data-source={item.source}>
              <a
                href={item.url}
                target="_blank"
                rel="noopener noreferrer"
                className="news-link"
              >
                <img
                  src={item.image || "/news-report.svg"}
                  alt=""
                  className="news-img"
                  loading="lazy"
                  referrerPolicy="no-referrer"
                  onError={(e) => {
                    const el = e.currentTarget;
                    if (!el.src.endsWith("/news-report.svg")) el.src = "/news-report.svg";
                  }}
                />
                <div className="news-body">
                  <div className="news-top">
                    <span className="news-tag">{item.source}</span>
                    {item.publishedAt && <small>{formatTime(item.publishedAt)}</small>}
                  </div>
                  <h3>{item.title}</h3>
                  {item.summary && <p>{item.summary}</p>}
                </div>
              </a>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
