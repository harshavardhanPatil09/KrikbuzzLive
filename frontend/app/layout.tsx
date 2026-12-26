import "./style.css";
import {Shell} from "./session";

export const metadata = {
  title: "Krikbuzz Live | Live Cricket Match Centre",
  manifest: "/manifest.json",
  icons: { icon: "/icon.png", apple: "/icon.png" },
};
export const viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#fff8f6" },
    { media: "(prefers-color-scheme: dark)", color: "#1c100e" },
  ],
};

export default function Layout({children}: {children: React.ReactNode}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem("krikbuzz-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t;}catch(e){}if("serviceWorker"in navigator){window.addEventListener("load",function(){navigator.serviceWorker.register("/sw.js").catch(function(){});});}})();`,
          }}
        />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Geist+Mono:wght@500;600;700&family=Geist:wght@400;500;600&family=Space+Grotesk:wght@600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body><Shell>{children}</Shell></body>
    </html>
  );
}
