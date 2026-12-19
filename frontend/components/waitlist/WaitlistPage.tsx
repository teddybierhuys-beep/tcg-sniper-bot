"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Check, Copy, Crosshair, Share2 } from "lucide-react";
import { api } from "@/lib/api";
import { COUNTRIES, LANG_NAMES, PAGES, PLATFORMS, SALES, T, type Lang } from "./texts";

type Stats = {
  total: number; founder_places: number; founder_places_left: number; founder_discount_pct: number; founder_free_days: number;
  referral_bonus_every: number; referral_bonus_days: number; referral_bonus_max_days: number;
};
type Status = {
  code: string; position: number; total: number; referrals: number; bonus_days: number; max_bonus_days: number;
  next_bonus_in: number | null; share_url: string; status_url: string;
};

const STORE_KEY = "loottracker_waitlist_code";
const box = "rounded-xl border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-900";
const field = "w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950";

/** Public waiting list (no login), in Dutch, English or German. */
export function WaitlistPage({ lang }: { lang: Lang }) {
  const t = T[lang];
  const [stats, setStats] = useState<Stats | null>(null);
  const [me, setMe] = useState<Status | null>(null);
  const [ref, setRef] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [country, setCountry] = useState("");
  const [platforms, setPlatforms] = useState<string[]>([]);
  const [sales, setSales] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ kind: "error" | "info"; text: string } | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api<Stats>("/api/waitlist/stats").then(setStats).catch(() => undefined);
    const q = new URLSearchParams(window.location.search);
    const code = q.get("code") ?? window.localStorage.getItem(STORE_KEY);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read the referral code from the link once
    setRef(q.get("ref"));
    if (code) {
      api<Status>(`/api/waitlist/me/${encodeURIComponent(code)}`).then((s) => {
        setMe(s);
        window.localStorage.setItem(STORE_KEY, s.code);
      }).catch(() => window.localStorage.removeItem(STORE_KEY));
    }
  }, []);

  function toggle(p: string) {
    setPlatforms((cur) => (cur.includes(p) ? cur.filter((x) => x !== p) : [...cur, p]));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setMsg(null);
    try {
      const r = await api<{ already: boolean; email_sent: boolean } & Partial<Status>>("/api/waitlist", {
        method: "POST",
        body: JSON.stringify({ email, language: lang, country: country && country !== "other" ? country : null, platforms, monthly_sales: sales || null,
          ref, consent }),
      });
      if (r.already) setMsg({ kind: "info", text: t.already(r.email_sent) });
      else {
        setMe(r as Status);
        window.localStorage.setItem(STORE_KEY, r.code as string);
      }
    } catch {
      setMsg({ kind: "error", text: t.error });
    } finally {
      setBusy(false);
    }
  }

  async function copy() {
    if (!me) return;
    await navigator.clipboard.writeText(me.share_url);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  async function share() {
    if (!me) return;
    if (navigator.share) await navigator.share({ title: "LootTracker", text: t.shareMessage, url: me.share_url }).catch(() => undefined);
    else await copy();
  }

  const regions = new Intl.DisplayNames([lang], { type: "region" });
  const query = ref ? `?ref=${encodeURIComponent(ref)}` : "";

  return (
    <div className="mx-auto flex min-h-screen max-w-5xl flex-col gap-8 p-4 py-10">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-lg font-bold">
          <Crosshair className="text-blue-600 dark:text-blue-400" aria-hidden /> LootTracker
        </div>
        <nav className="flex gap-3 text-sm" aria-label="Language">
          {(Object.keys(PAGES) as Lang[]).map((l) => (
            <Link key={l} href={`${PAGES[l]}${query}`} lang={l}
              className={l === lang ? "font-semibold" : "text-zinc-500 hover:underline"}>{LANG_NAMES[l]}</Link>
          ))}
        </nav>
      </header>

      <div className="grid gap-8 md:grid-cols-2">
        <section className="space-y-4">
          <p className="text-sm font-medium uppercase tracking-wide text-blue-600 dark:text-blue-400">{t.tagline}</p>
          <h1 className="text-3xl font-bold leading-tight sm:text-4xl">{t.title}</h1>
          <p className="text-zinc-600 dark:text-zinc-400">{t.intro}</p>
          <ul className="space-y-2">
            {t.bullets.map((b) => (
              <li key={b} className="flex items-start gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-green-600" aria-hidden />{b}</li>
            ))}
          </ul>
          {stats && (
            <div className="space-y-1 text-sm">
              {stats.total > 0 && <p className="font-semibold">{t.waiting(stats.total)}</p>}
              {stats.founder_places_left > 0 && (
                <p className="text-zinc-600 dark:text-zinc-400">
                  {t.founderLeft(stats.founder_places_left, stats.founder_places, stats.founder_free_days, stats.founder_discount_pct)}
                </p>
              )}
            </div>
          )}
        </section>

        {me ? (
          <section className={`${box} space-y-4`}>
            <div>
              <p className="text-sm text-zinc-500">{t.youAre}</p>
              <p className="text-4xl font-bold">#{me.position} <span className="text-base font-normal text-zinc-500">{t.of(me.total)}</span></p>
            </div>
            <p className="text-sm">{t.referrals(me.referrals)}. {t.earned(me.bonus_days)}</p>
            <div className="space-y-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
              <h2 className="font-semibold">{t.shareTitle}</h2>
              {stats && <p className="text-sm text-zinc-600 dark:text-zinc-400">
                {t.shareText(stats.referral_bonus_every, stats.referral_bonus_days, stats.referral_bonus_max_days)}</p>}
              {me.next_bonus_in !== null && <p className="text-sm">{t.nextBonus(me.next_bonus_in)}</p>}
              <input readOnly value={me.share_url} className={field} aria-label={t.copy} onFocus={(e) => e.target.select()} />
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => void copy()}
                  className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700">
                  <Copy className="h-4 w-4" aria-hidden />{copied ? t.copied : t.copy}
                </button>
                <button type="button" onClick={() => void share()}
                  className="inline-flex items-center gap-2 rounded-lg border border-zinc-300 px-4 py-2 text-sm font-medium hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">
                  <Share2 className="h-4 w-4" aria-hidden />{t.share}
                </button>
              </div>
            </div>
          </section>
        ) : (
          <form onSubmit={submit} className={`${box} space-y-4`}>
            {ref && <p className="rounded-lg bg-blue-50 p-2 text-sm text-blue-800 dark:bg-blue-950 dark:text-blue-200">{t.invited}</p>}
            <label className="block space-y-1 text-sm font-medium">
              <span>{t.email}</span>
              <input type="email" required maxLength={254} autoComplete="email" value={email}
                onChange={(e) => setEmail(e.target.value)} className={field} />
            </label>
            <label className="block space-y-1 text-sm font-medium">
              <span>{t.country}</span>
              <select value={country} onChange={(e) => setCountry(e.target.value)} className={field}>
                <option value="">—</option>
                {COUNTRIES.map((c) => <option key={c} value={c}>{regions.of(c)}</option>)}
                <option value="other">{t.countryOther}</option>
              </select>
            </label>
            <fieldset className="space-y-2">
              <legend className="text-sm font-medium">{t.platforms}</legend>
              <div className="flex flex-wrap gap-2">
                {PLATFORMS.map((p) => (
                  <button key={p} type="button" aria-pressed={platforms.includes(p)} onClick={() => toggle(p)}
                    className={`rounded-full border px-3 py-1 text-sm ${platforms.includes(p)
                      ? "border-blue-600 bg-blue-600 text-white" : "border-zinc-300 dark:border-zinc-700"}`}>
                    {t.platformNames[p]}
                  </button>
                ))}
              </div>
            </fieldset>
            <label className="block space-y-1 text-sm font-medium">
              <span>{t.sales}</span>
              <select value={sales} onChange={(e) => setSales(e.target.value)} className={field}>
                <option value="">—</option>
                {SALES.map((s) => <option key={s} value={s}>{t.salesNames[s]}</option>)}
              </select>
            </label>
            <label className="flex items-start gap-2 text-sm">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-1" required />
              <span>{t.consent} <Link href="/privacy" target="_blank" className="text-blue-600 hover:underline dark:text-blue-400">{t.privacy}</Link></span>
            </label>
            {msg && <p role="status" className={msg.kind === "error" ? "text-sm text-red-600" : "text-sm text-blue-700 dark:text-blue-300"}>{msg.text}</p>}
            <button type="submit" disabled={busy || !consent}
              className="w-full rounded-lg bg-blue-600 px-4 py-2.5 font-medium text-white hover:bg-blue-700 disabled:opacity-50">
              {busy ? t.busy : t.join}
            </button>
          </form>
        )}
      </div>

      <footer className="mt-auto space-y-1 text-xs text-zinc-500">
        <p>{t.disclaimer}</p>
        <p><Link href="/login" className="hover:underline">{t.login}</Link> · <Link href="/privacy" className="hover:underline">{t.privacy}</Link></p>
      </footer>
    </div>
  );
}
