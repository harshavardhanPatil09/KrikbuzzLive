import "./style.css";

export const metadata = { title: "Krikbuzz Live | T20 Match Centre" };

export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>;
}
