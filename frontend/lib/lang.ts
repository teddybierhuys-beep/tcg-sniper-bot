// Languages for the guided tour and the help pages.
export type Lang = "nl" | "en" | "de";
export const LANGS: Lang[] = ["nl", "en", "de"];
export const LANG_LABEL: Record<Lang, string> = { nl: "Nederlands", en: "English", de: "Deutsch" };

const STORAGE_KEY = "lt-lang";

/** The language someone picked before, otherwise their browser language (Dutch, German, else English). */
export function preferredLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "nl" || saved === "en" || saved === "de") return saved;
  } catch { /* storage blocked */ }
  const browser = (typeof navigator !== "undefined" ? navigator.language : "nl").toLowerCase();
  if (browser.startsWith("nl")) return "nl";
  if (browser.startsWith("de")) return "de";
  return "en";
}

export function saveLang(lang: Lang) {
  try { localStorage.setItem(STORAGE_KEY, lang); } catch { /* storage blocked */ }
}

/** Address of the help page in a language. */
export function helpHref(lang: Lang): string {
  return lang === "nl" ? "/help" : `/help/${lang}`;
}
