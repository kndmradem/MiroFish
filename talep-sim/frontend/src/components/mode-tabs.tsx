"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Globe2, Layers, LayoutGrid, Shirt, Store } from "lucide-react";

import { ThemeToggle } from "@/components/theme-toggle";
import { cn } from "@/lib/utils";

const TABS = [
  { href: "/", label: "Tekli ürün", hint: "Tek bir tasarımı ayrıntılı simüle et", icon: Shirt },
  { href: "/koleksiyon", label: "Koleksiyon", hint: "Koleksiyonun bütün ürünlerini toplu değerlendir", icon: Layers },
  { href: "/toplu", label: "Toplu ürün", hint: "Koleksiyonu olmayan ürünleri toplu yükle, her biri ayrı değerlendirilsin", icon: LayoutGrid },
  { href: "/yeni-magaza", label: "Yeni mağaza", hint: "Yeni bölgede mağaza öngörüsü", icon: Store },
  { href: "/pazara-giris", label: "Pazara giriş", hint: "Güncel piyasa verisiyle hangi ülkeden başlanacağı", icon: Globe2 },
];

/** Üst çubuk: ürün adı + mod sekmeleri. Her mod kendi sayfasıdır, sonuçları birbirini etkilemez. */
export function ModeTabs() {
  const path = usePathname();
  return (
    <header className="no-print sticky top-0 z-20 border-b bg-card/90 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-7xl items-center gap-6 px-4 md:px-8">
        <Link href="/" className="flex shrink-0 items-center gap-2">
          <span className="grid size-7 place-items-center rounded-lg bg-primary text-[11px] font-bold tracking-tight text-primary-foreground shadow-sm">MW</span>
          <span className="hidden text-sm font-semibold tracking-tight sm:inline">Mirror Worlds</span>
        </Link>
        <nav className="flex items-center gap-1 overflow-x-auto">
          {TABS.map((t) => {
            const active = t.href === "/" ? path === "/" : path.startsWith(t.href);
            const Icon = t.icon;
            return (
              <Link key={t.href} href={t.href} title={t.hint}
                className={cn("inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm whitespace-nowrap transition-colors",
                  active ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-secondary hover:text-foreground")}>
                <Icon className="size-4" />
                {t.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto"><ThemeToggle /></div>
      </div>
    </header>
  );
}
