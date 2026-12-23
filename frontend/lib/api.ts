export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

/** Fired when the server says the login has ended (expired, or logged out everywhere). */
export const LOGGED_OUT = "lt-logged-out";

/** Readable text for answers that carry no explanation of their own. */
function statusMessage(status: number): string {
  if (status === 401) return "Je bent niet meer ingelogd. Log opnieuw in.";
  if (status === 403) return "Hier heb je geen toegang toe.";
  if (status === 404) return "Dit bestaat niet (meer). Vernieuw de pagina.";
  if (status === 413) return "Dit bestand of bericht is te groot.";
  if (status === 429) return "Dat waren even te veel verzoeken. Wacht een minuut en probeer het opnieuw.";
  if (status === 502 || status === 503 || status === 504) return "De app start net op of is even niet bereikbaar. Probeer het over een minuut opnieuw.";
  return `Er ging iets mis (code ${status}). Probeer het zo nog eens.`;
}

async function readError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return body.detail.map((d: { msg: string }) => d.msg).join(", ");
  } catch {
    /* not JSON */
  }
  return statusMessage(res.status);
}

const RETRY_AFTER_MS = [800, 2500];   // reading is safe to repeat: hides a short hiccup or restart
const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

async function request<T>(path: string, init: RequestInit): Promise<T> {
  const reading = !init.method || init.method === "GET";
  for (let attempt = 0; ; attempt++) {
    const mayRetry = reading && attempt < RETRY_AFTER_MS.length;
    let res: Response;
    try {
      res = await fetch(path, {
        ...init,
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", ...(init.headers ?? {}) },
        cache: "no-store",
      });
    } catch {
      if (mayRetry) { await wait(RETRY_AFTER_MS[attempt]); continue; }
      throw new ApiError(0, "Geen verbinding met de server. Controleer je internet en probeer het opnieuw.");
    }
    if (mayRetry && [502, 503, 504].includes(res.status)) { await wait(RETRY_AFTER_MS[attempt]); continue; }
    if (!res.ok) {
      const message = await readError(res);
      if (res.status === 401 && !path.startsWith("/api/auth/")) window.dispatchEvent(new Event(LOGGED_OUT));
      throw new ApiError(res.status, message);
    }
    if (res.status === 204) return undefined as T;  // "No Content" (e.g. after a delete)
    return res.json() as Promise<T>;
  }
}

const running = new Map<string, Promise<unknown>>();

/** Calls the backend through the /api proxy. Throws ApiError with a readable message.
 *  The same change sent twice at the same moment (a double click) is sent only once. */
export function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (!init.method || init.method === "GET") return request<T>(path, init);
  const key = `${init.method} ${path} ${typeof init.body === "string" ? init.body : ""}`;
  const same = running.get(key);
  if (same) return same as Promise<T>;
  const call = request<T>(path, init).finally(() => running.delete(key));
  running.set(key, call);
  return call;
}

export function formatMoney(cents: number | null | undefined, currency = "EUR"): string {
  if (cents === null || cents === undefined) return "—";
  // "-€ 10,39" as on a Dutch bank statement; the browser would write "€ -10,39".
  return (cents < 0 ? "-" : "") + new Intl.NumberFormat("nl-NL", { style: "currency", currency }).format(Math.abs(cents) / 100);
}

/** Axis label without cents: 8500 -> "€ 85". */
export function formatEuro(cents: number): string {
  return (cents < 0 ? "-" : "") + new Intl.NumberFormat("nl-NL", { style: "currency", currency: "EUR", maximumFractionDigits: 0 }).format(Math.abs(cents) / 100);
}

/** 12.5 -> "12,5%". */
export function formatPct(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${new Intl.NumberFormat("nl-NL", { maximumFractionDigits: 1 }).format(value)}%`;
}

/** The server's times are in UTC, but some arrive without a time zone. Without this they would be
 *  read as local time and show one or two hours off. */
export function parseTime(iso: string): Date {
  return new Date(/[zZ]$|[+-]\d\d:?\d\d$/.test(iso) || iso.length === 10 ? iso : `${iso}Z`);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "nooit";
  return new Intl.DateTimeFormat("nl-NL", { dateStyle: "medium", timeStyle: "short" }).format(parseTime(iso));
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return "nooit";
  const s = Math.round((Date.now() - parseTime(iso).getTime()) / 1000);
  if (s < 60) return "zojuist";
  if (s < 3600) return `${Math.floor(s / 60)} min geleden`;
  if (s < 86400) return `${Math.floor(s / 3600)} uur geleden`;
  const days = Math.floor(s / 86400);
  return days === 1 ? "gisteren" : days < 60 ? `${days} dagen geleden` : `${Math.floor(days / 30)} maanden geleden`;
}

/** A date compared with today: "morgen", "over 12 dagen", "3 dagen geleden". */
export function daysAway(date: string): string {
  const now = new Date();
  const days = Math.round((new Date(`${date}T00:00:00`).getTime() - new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()) / 86_400_000);
  if (days === 0) return "vandaag";
  if (days === 1) return "morgen";
  if (days === -1) return "gisteren";
  if (Math.abs(days) > 60) return days > 0 ? `over ${Math.round(days / 30)} maanden` : `${Math.round(-days / 30)} maanden geleden`;
  return days > 0 ? `over ${days} dagen` : `${-days} dagen geleden`;
}

/** "2026-12" -> "december 2026". */
export function formatMonth(month: string): string {
  return new Date(`${month}-01T00:00:00`).toLocaleDateString("nl-NL", { month: "long", year: "numeric" });
}

const PLATFORM_LABELS: Record<string, string> = {
  whatnot: "Whatnot", cardmarket: "Cardmarket", ebay: "eBay", vinted: "Vinted", marktplaats: "Marktplaats", local: "Lokaal", other: "Anders",
};

export function platformLabel(key: string): string {
  return PLATFORM_LABELS[key] ?? key;
}

const CATEGORY_LABELS: Record<string, string> = { Other: "Anders" };

/** Most product types have the same name in every language; the rest is translated for the screen only. */
export function categoryLabel(name: string): string {
  return CATEGORY_LABELS[name] ?? name;
}

/** "54,99", "54.99", "54", "€ 1.250,00" or "1.250" (Dutch thousands) -> cents. Empty -> null. Invalid -> NaN. */
export function eurosToCents(input: string): number | null {
  let s = input.trim().replace(/\s|€/g, "");
  if (s === "") return null;
  if (/^\d{1,3}(\.\d{3})+(,\d{0,2})?$/.test(s)) s = s.replace(/\./g, "");
  else if (/^\d{1,3}(,\d{3})+\.\d{0,2}$/.test(s)) s = s.replace(/,/g, "");
  s = s.replace(",", ".");
  if (!/^\d+(\.\d{0,2})?$/.test(s)) return NaN;
  return Math.round(parseFloat(s) * 100);
}

/** "2,9" or "2.9" -> 2.9. Empty -> 0. Anything else -> NaN. */
export function parsePct(input: string): number {
  const s = input.trim().replace("%", "").replace(",", ".");
  return s === "" ? 0 : /^\d+(\.\d+)?$/.test(s) ? Number(s) : NaN;
}

/** 2.9 -> "2,9", for in a text field. */
export const pctToInput = (value: number) => String(value).replace(".", ",");

export function centsToEuros(cents: number | null | undefined): string {
  return cents === null || cents === undefined ? "" : (cents / 100).toFixed(2).replace(".", ",");
}

/** ISO string -> value for <input type="datetime-local"> in the browser's time zone. */
export function isoToLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = parseTime(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function localInputToIso(value: string): string | null {
  return value ? new Date(value).toISOString() : null;
}

export function formatDate(d: string | null | undefined): string {
  if (!d) return "—";
  return new Intl.DateTimeFormat("nl-NL", { dateStyle: "medium" }).format(d.length === 10 ? new Date(d + "T00:00:00") : parseTime(d));
}
