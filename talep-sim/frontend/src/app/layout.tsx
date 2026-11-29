import type { Metadata } from "next";
import { GeistSans } from "geist/font/sans";
import { GeistMono } from "geist/font/mono";
import "./globals.css";
import { ModeTabs } from "@/components/mode-tabs";
import { AsistanProvider } from "@/components/asistan/asistan";
import { THEME_SCRIPT } from "@/components/theme-toggle";

export const metadata: Metadata = {
  title: "Talep Simülasyonu",
  description: "Ürün talep, fiyat ve üretim dağıtımı simülasyonu",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="tr" className={`${GeistSans.variable} ${GeistMono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body className="antialiased">
        <AsistanProvider>
          <ModeTabs />
          {children}
        </AsistanProvider>
      </body>
    </html>
  );
}
