"use client";

import { Moon, Sun } from "lucide-react";
import { useEffect, useSyncExternalStore } from "react";

function subscribe(cb: () => void) {
  const obs = new MutationObserver(cb);
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => obs.disconnect();
}
const isDarkNow = () => document.documentElement.classList.contains("dark");

export type ThemeChoice = "dark" | "light" | "system";
const systemDark = () => window.matchMedia("(prefers-color-scheme: dark)").matches;

/** What the user picked; "system" follows the phone or computer. */
export function savedTheme(): ThemeChoice {
  try {
    const t = localStorage.getItem("theme");
    return t === "light" || t === "system" ? t : "dark";
  } catch { return "dark"; }
}

export function setTheme(theme: ThemeChoice) {
  document.documentElement.classList.toggle("dark", theme === "dark" || (theme === "system" && systemDark()));
  try {
    localStorage.setItem("theme", theme);
  } catch {
    /* storage unavailable */
  }
}

export function useTheme(): "dark" | "light" {
  return useSyncExternalStore(subscribe, isDarkNow, () => true) ? "dark" : "light";
}

export function ThemeToggle() {
  const theme = useTheme();
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const follow = () => { if (savedTheme() === "system") setTheme("system"); };
    media.addEventListener("change", follow);
    return () => media.removeEventListener("change", follow);
  }, []);
  return (
    <button
      type="button"
      onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
      className="rounded-md p-2 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
      title={theme === "dark" ? "Licht thema" : "Donker thema"}
      aria-label={theme === "dark" ? "Licht thema" : "Donker thema"}
    >
      {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}
