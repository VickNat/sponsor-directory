import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Inter, Newsreader } from "next/font/google";

import { ApplyNudge } from "@/components/ApplyNudge";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { SITE_URL } from "@/lib/site";

import "./globals.css";

// Self-hosted by next/font (no requests to Google from the browser). Exposed as CSS variables,
// mapped to Tailwind's font-sans / font-serif in globals.css.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const newsreader = Newsreader({
  subsets: ["latin"],
  style: ["normal", "italic"],
  axes: ["opsz"],
  variable: "--font-newsreader",
  display: "swap",
});
const plexMono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-plex-mono", display: "swap" });

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "Landfall · Jobs at employers that can sponsor your visa",
    template: "%s · Landfall",
  },
  description:
    "Search companies that can sponsor work visas in the UK, the Netherlands, Denmark and the US, from official government data, plus open roles from their own job boards.",
  applicationName: "Landfall",
  openGraph: { siteName: "Landfall", type: "website" },
  twitter: { card: "summary_large_image" },
};

export const viewport: Viewport = {
  themeColor: "#f6f4ee", // the site is light unless the visitor picks dark
};

// Applies a saved light/dark choice before first paint, so there is no flash of the wrong theme.
const themeScript = `try{var t=localStorage.getItem("theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

const CF_BEACON = process.env.NEXT_PUBLIC_CF_BEACON_TOKEN;

// Tells search engines the site's name ("Landfall", not the domain) and who publishes it.
const siteJsonLd = JSON.stringify({
  "@context": "https://schema.org",
  "@graph": [
    { "@type": "WebSite", name: "Landfall", alternateName: "landfall.works", url: `${SITE_URL}/` },
    { "@type": "Organization", name: "Landfall", url: `${SITE_URL}/`, logo: `${SITE_URL}/icon.svg` },
  ],
});

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning className={`${inter.variable} ${newsreader.variable} ${plexMono.variable}`}>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: siteJsonLd }} />
      </head>
      <body className="flex min-h-screen flex-col bg-bg font-sans text-[15px] text-fg antialiased">
        <SiteHeader />
        <main className="flex-1">{children}</main>
        <SiteFooter />
        <ApplyNudge />
        {CF_BEACON && (
          // Cloudflare Web Analytics: free, cookie-free page views (no consent banner needed).
          <script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon={JSON.stringify({ token: CF_BEACON })} />
        )}
      </body>
    </html>
  );
}
