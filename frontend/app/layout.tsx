import "./style.css";

export const metadata = { title: "Krikbuzz Live | Match service" };

export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>;
}
