import type { Metadata } from "next";
import "./globals.css";
import { ModeTabs } from "@/components/mode-tabs";
import { AsistanProvider } from "@/components/asistan/asistan";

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
    <html lang="tr">
      <body className="antialiased">
        <AsistanProvider>
          <ModeTabs />
          {children}
        </AsistanProvider>
      </body>
    </html>
  );
}
