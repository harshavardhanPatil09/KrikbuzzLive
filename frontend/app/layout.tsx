import "./style.css";
import {Shell} from "./session";

export const metadata = { title: "Krikbuzz Live | T20 Match Centre" };
export const viewport = { themeColor: "#0f1a11" };

export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body><Shell>{children}</Shell></body></html>;
}
