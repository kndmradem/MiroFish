"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";

/** Açık/koyu tema düğmesi. Seçim tarayıcıda saklanır; ilk açılışta işletim sisteminin tercihi kullanılır. */
export function ThemeToggle() {
  const [dark, setDark] = useState(false);
  useEffect(() => setDark(document.documentElement.classList.contains("dark")), []);
  const toggle = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle("dark", next);
    try { localStorage.setItem("mw-theme", next ? "dark" : "light"); } catch {}
  };
  return (
    <button type="button" onClick={toggle} title={dark ? "Açık temaya geç" : "Koyu temaya geç"} aria-label="Tema değiştir"
      className="grid size-9 shrink-0 place-items-center rounded-md text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground">
      {dark ? <Sun className="size-4" /> : <Moon className="size-4" />}
    </button>
  );
}

/** Sayfa çizilmeden önce temayı uygular (beyaz parlama olmasın). */
export const THEME_SCRIPT = `try{var t=localStorage.getItem("mw-theme");if(t==="dark"||(!t&&window.matchMedia("(prefers-color-scheme: dark)").matches))document.documentElement.classList.add("dark")}catch(e){}`;
