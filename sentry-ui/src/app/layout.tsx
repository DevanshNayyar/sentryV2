import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import { Instrument_Serif, Newsreader } from "next/font/google";
import "./globals.css";
import "@/components/shell/shell.css";
import "@/components/ui/ui.css";
import "@/components/observatory/observatory.css";
import "@/components/triage/triage.css";
import "@/components/finding/finding.css";
import "@/components/graph/graph.css";
import "@/components/ask/ask.css";
import "@/components/scans/scans.css";
import "@/components/system/system.css";
import { Sidebar } from "@/components/shell/Sidebar";
import { ContextBar } from "@/components/shell/ContextBar";

const newsreader = Newsreader({
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-newsreader",
  display: "swap",
});

const instrument = Instrument_Serif({
  weight: "400",
  subsets: ["latin"],
  style: ["normal", "italic"],
  variable: "--font-instrument",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Sentry — verdicts behind the Wall",
  description:
    "The interaction plane of a static-code security engine. Collectors write facts, deterministic queries decide, the model only narrates.",
};

/** Set the theme before first paint: saved choice, else OS preference. */
const themeBoot = `(function(){try{var t=localStorage.getItem("sentry-theme");if(t!=="dark"&&t!=="light"){t=window.matchMedia("(prefers-color-scheme: light)").matches?"light":"dark";}document.documentElement.dataset.theme=t;}catch(e){document.documentElement.dataset.theme="dark";}})();`;

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${GeistSans.variable} ${GeistMono.variable} ${newsreader.variable} ${instrument.variable}`}
    >
      <body>
        <script dangerouslySetInnerHTML={{ __html: themeBoot }} />
        <a className="skip-link" href="#main">
          Skip to content
        </a>
        <div className="app-shell">
          <Sidebar />
          <div className="app-main">
            <ContextBar />
            <main id="main" className="app-view" tabIndex={-1}>
              {children}
            </main>
          </div>
        </div>
      </body>
    </html>
  );
}
