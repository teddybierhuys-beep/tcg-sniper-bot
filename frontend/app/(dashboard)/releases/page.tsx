"use client";

import { useState } from "react";
import Link from "next/link";
import { BellRing, CalendarDays, ChevronLeft, ChevronRight, List, Pause, Play, Settings2, Zap } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, DemoBadge, EmptyState, Input, LoadError, Loading, PageHeader, Table, Textarea } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatDate, formatDateTime, isoToLocalInput, localInputToIso, parseTime } from "@/lib/api";
import type { Release } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { toast } from "@/lib/feedback";
import { SearchBox } from "@/components/List";
import { matches, useSaved } from "@/lib/list";

const SCHEDULE_TONE = { planned: "amber", active: "green", paused: "gray" } as const;
const SCHEDULE_TEXT = {
  planned: "Wacht op de starttijd",
  active: "Volgen staat aan",
  paused: "Gepauzeerd: start niet vanzelf",
};

function ScheduleForm({ r, onSaved, onCancel }: { r: Release; onSaved: () => void; onCancel: () => void }) {
  const s = r.schedule;
  const [start, setStart] = useState(isoToLocalInput(s?.monitoring_start_at));
  const [auto, setAuto] = useState(s?.auto_activate ?? true);
  const [notify, setNotify] = useState(String(s?.notify_days_before ?? 3));
  const [notes, setNotes] = useState(s?.notes ?? "");
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api(`/api/releases/${r.set_id}/schedule`, { method: "PUT", body: JSON.stringify({
          monitoring_start_at: localInputToIso(start), auto_activate: auto, notify_days_before: Number(notify), notes: notes || null }) });
        onSaved();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <Input label="Beginnen met volgen op" type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
      <p className="text-xs text-zinc-500">Standaard: de dag voor de release ({formatDate(r.release_date)}), om middernacht.</p>
      <Checkbox label="Automatisch beginnen op dit moment" checked={auto} onChange={(e) => setAuto(e.target.checked)}
        hint="Staat dit uit, dan begin je zelf met “Nu beginnen”." />
      <Input label="Aantal dagen vooraf waarschuwen met “bijna uit”" type="number" min={0} max={60} value={notify} onChange={(e) => setNotify(e.target.value)} />
      <Textarea label="Notities" value={notes} onChange={(e) => setNotes(e.target.value)} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Annuleren</Button>
        <Button type="submit">Planning opslaan</Button>
      </div>
    </form>
  );
}

function MoneyCell({ cents, onSave, label }: { cents: number | null; onSave: (v: number | null) => Promise<void>; label: string }) {
  const [v, setV] = useState(centsToEuros(cents));
  const [bad, setBad] = useState(false);
  return (
    <input aria-label={label} value={v} inputMode="decimal" placeholder="—"
      onChange={(e) => setV(e.target.value)}
      onBlur={async () => {
        const c = eurosToCents(v);
        if (Number.isNaN(c)) return setBad(true);
        setBad(false);
        if (c !== cents) {
          try { await onSave(c); toast("Opgeslagen."); } catch { setBad(true); }
        }
      }}
      className={`w-20 rounded border bg-transparent px-1.5 py-1 text-right text-sm tabular-nums ${bad ? "border-red-500" : "border-zinc-200 dark:border-zinc-700"}`} />
  );
}

function ReleaseCard({ r, reload }: { r: Release; reload: () => void }) {
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const status = r.schedule?.status ?? "planned";
  const selected = r.products.filter((p) => p.monitor_on_release).length;

  async function act(action: "activate" | "pause" | "resume") {
    try { await api(`/api/releases/${r.set_id}/${action}`, { method: "POST" }); setError(null); reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Dat is niet gelukt"); }
  }
  async function all(on: boolean) {
    const change = r.products.filter((p) => (admin || p.own) && p.monitor_on_release !== on);
    try {
      for (const p of change) await api(`/api/products/${p.id}`, { method: "PATCH", body: JSON.stringify({ monitor_on_release: on }) });
      setError(null);
      toast(on ? "Alles wordt gevolgd bij de release." : "Niets wordt gevolgd bij de release.");
    } catch (e) { setError(e instanceof Error ? e.message : "Dat is niet gelukt"); }
    reload();
  }
  async function patch(id: number, body: object) {
    try { await api(`/api/products/${id}`, { method: "PATCH", body: JSON.stringify(body) }); setError(null); reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Dat is niet gelukt"); throw e; }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-start gap-3">
        <div className="flex h-14 w-14 shrink-0 flex-col items-center justify-center rounded-lg bg-blue-50 text-blue-700 dark:bg-blue-950/50 dark:text-blue-300">
          <span className="text-[11px] uppercase">{new Date(r.release_date + "T00:00:00").toLocaleDateString("nl-NL", { month: "short" })}</span>
          <span className="text-lg font-bold leading-none">{new Date(r.release_date + "T00:00:00").getDate()}</span>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {r.is_demo && <DemoBadge />}
            <h2 className="font-semibold">{r.name}</h2>
            <span className="text-xs text-zinc-500">{r.code} · {r.language}{r.region ? ` · ${r.region}` : ""}</span>
            {r.release_soon && <Badge tone="blue"><BellRing size={11} /> bijna uit</Badge>}
          </div>
          <div className="mt-0.5 text-sm text-zinc-500">
            {r.days_until === 0 ? "Komt vandaag uit" : r.days_until === 1 ? "Komt morgen uit" : r.days_until > 0 ? `Komt uit over ${r.days_until} dagen` : r.days_until === -1 ? "Gisteren uitgekomen" : `${-r.days_until} dagen geleden uitgekomen`}
          </div>
        </div>
        <div className="text-right text-sm">
          <Badge tone={SCHEDULE_TONE[status]}>{SCHEDULE_TEXT[status]}</Badge>
          <div className="mt-1 text-xs text-zinc-500">
            {r.schedule?.monitoring_start_at ? `Start: ${formatDateTime(r.schedule.monitoring_start_at)}` : "Geen starttijd"}
            {r.schedule && !r.schedule.auto_activate && status === "planned" && " (begin je zelf)"}
          </div>
          {r.schedule?.activated_at && <div className="text-xs text-zinc-500">Begonnen {formatDateTime(r.schedule.activated_at)}</div>}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => setEditing(true)} className="flex items-center gap-1.5"><Settings2 size={14} /> Planning</Button>
        {status !== "active" && <Button variant="secondary" onClick={() => void act("activate")} className="flex items-center gap-1.5"><Zap size={14} /> Nu beginnen</Button>}
        {status !== "paused" && <Button variant="secondary" onClick={() => void act("pause")} className="flex items-center gap-1.5"><Pause size={14} /> Pauzeren</Button>}
        {status === "paused" && <Button variant="secondary" onClick={() => void act("resume")} className="flex items-center gap-1.5"><Play size={14} /> Hervatten</Button>}
      </div>
      {error && <div className="mt-2"><Alert>{error}</Alert></div>}

      <div className="mt-4">
        {r.products.length === 0 ? (
          <p className="text-sm text-zinc-500">Nog geen producten in deze set. Voeg ze toe bij <Link className="underline" href="/products">Producten</Link>.</p>
        ) : (
          <Table label={`Producten in ${r.name}`}>
            <thead>
              <tr><th>Volgen</th><th>Product</th><th className="text-right">Doel €</th><th className="text-right">Max €</th><th>Max aantal</th><th>Winkels</th><th>Nu</th></tr>
            </thead>
            <tbody>
              {r.products.map((p) => (
                <tr key={p.id} className="border-t border-zinc-100 dark:border-zinc-800">
                  <td><input type="checkbox" className="h-4 w-4 accent-blue-600" aria-label={`${p.name} volgen bij de release`}
                    disabled={!admin && !p.own} title={!admin && !p.own ? "De beheerder van de app kiest dit: het product is van alle bedrijven samen" : undefined}
                    checked={p.monitor_on_release} onChange={() => void patch(p.id, { monitor_on_release: !p.monitor_on_release }).catch(() => {})} /></td>
                  <td>
                    <div>{p.name}</div>
                    <div className="text-xs text-zinc-500">{[p.category, p.language, p.variant].filter(Boolean).join(" · ")}</div>
                  </td>
                  <td className="text-right"><MoneyCell label={`Doelprijs ${p.name}`} cents={p.target_price_cents} onSave={(v) => patch(p.id, { target_price_cents: v })} /></td>
                  <td className="text-right"><MoneyCell label={`Maximumprijs ${p.name}`} cents={p.max_price_cents} onSave={(v) => patch(p.id, { max_price_cents: v })} /></td>
                  <td><input aria-label={`Maximum aantal ${p.name}`} type="number" min={0} defaultValue={p.max_quantity ?? ""}
                    onBlur={(e) => { const n = e.target.value === "" ? null : Number(e.target.value); if (n !== p.max_quantity) void patch(p.id, { max_quantity: n }).then(() => toast("Opgeslagen.")).catch(() => {}); }}
                    className="w-16 rounded border border-zinc-200 bg-transparent px-1.5 py-1 text-sm dark:border-zinc-700" /></td>
                  <td className="text-xs">
                    {p.shops.length ? p.shops.map((s) => s.shop).join(", ") : <Link href={`/products?open=${p.id}`} className="text-amber-700 underline dark:text-amber-400">koppel een winkel</Link>}
                  </td>
                  <td>{p.is_monitored ? <Badge tone="green">gevolgd</Badge> : <Badge>uit</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
        {r.products.length > 1 && (admin || r.products.some((p) => p.own)) && (
          <button className="mt-2 text-xs font-medium text-blue-600 hover:underline dark:text-blue-400" onClick={() => void all(selected < r.products.length)}>
            {selected < r.products.length ? "Alles aanvinken" : "Alles uitvinken"}</button>
        )}
        {r.products.length > 0 && (
          <p className="mt-2 text-xs text-zinc-500">
            {selected} van {r.products.length} producten worden gevolgd zodra deze planning begint. Winkels koppel je per product bij Producten.
          </p>
        )}
      </div>
      {editing && (
        <Modal title={`Planning voor ${r.name}`} onClose={() => setEditing(false)}>
          <ScheduleForm r={r} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); toast("Planning opgeslagen."); reload(); }} />
        </Modal>
      )}
    </Card>
  );
}

function CalendarView({ releases }: { releases: Release[] }) {
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const first = new Date(month);
  const offset = (first.getDay() + 6) % 7; // Monday first
  const daysInMonth = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  const cells = Array.from({ length: Math.ceil((offset + daysInMonth) / 7) * 7 }, (_, i) => i - offset + 1);
  const key = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const events: Record<string, { label: string; kind: "release" | "start"; demo: boolean }[]> = {};
  for (const r of releases) {
    (events[r.release_date] ??= []).push({ label: r.name, kind: "release", demo: r.is_demo });
    if (r.schedule?.monitoring_start_at) {
      (events[key(parseTime(r.schedule.monitoring_start_at))] ??= []).push({ label: `Start: ${r.name}`, kind: "start", demo: r.is_demo });
    }
  }
  const todayKey = key(new Date());
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between">
        <button aria-label="Vorige maand" className="rounded p-2 hover:bg-zinc-100 dark:hover:bg-zinc-800" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft size={18} /></button>
        <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1">
          <h2 className="font-semibold">{month.toLocaleDateString("nl-NL", { month: "long", year: "numeric" })}</h2>
          {(month.getMonth() !== new Date().getMonth() || month.getFullYear() !== new Date().getFullYear()) &&
            <button className="rounded border border-zinc-300 px-2 py-0.5 text-xs dark:border-zinc-700" onClick={() => setMonth(new Date(new Date().getFullYear(), new Date().getMonth(), 1))}>Vandaag</button>}
        </div>
        <button aria-label="Volgende maand" className="rounded p-2 hover:bg-zinc-100 dark:hover:bg-zinc-800" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight size={18} /></button>
      </div>
      <div className="grid grid-cols-7 gap-px overflow-hidden rounded-lg border border-zinc-200 bg-zinc-200 text-xs dark:border-zinc-800 dark:bg-zinc-800">
        {["ma", "di", "wo", "do", "vr", "za", "zo"].map((d) => <div key={d} className="bg-zinc-50 p-1.5 text-center font-medium text-zinc-500 dark:bg-zinc-900">{d}</div>)}
        {cells.map((day, i) => {
          const inMonth = day >= 1 && day <= daysInMonth;
          const k = inMonth ? key(new Date(month.getFullYear(), month.getMonth(), day)) : "";
          return (
            <div key={i} className={`min-h-14 bg-white p-1 sm:min-h-20 sm:p-1.5 dark:bg-zinc-900 ${inMonth ? "" : "opacity-40"}`}>
              {inMonth && <div className={`mb-1 ${k === todayKey ? "inline-block rounded bg-blue-600 px-1 font-semibold text-white" : "text-zinc-500"}`}>{day}</div>}
              {(events[k] ?? []).map((e, j) => (
                <div key={j} className={`mb-0.5 truncate rounded px-1 py-0.5 ${e.kind === "release" ? "bg-blue-100 text-blue-800 dark:bg-blue-900/50 dark:text-blue-200" : "border border-dashed border-amber-400 text-amber-800 dark:text-amber-300"}`} title={e.label}>
                  {e.demo ? "(voorbeeld) " : ""}{e.label}
                </div>
              ))}
            </div>
          );
        })}
      </div>
      <div className="mt-2 flex gap-4 text-xs text-zinc-500">
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded bg-blue-100 dark:bg-blue-900/50" /> Releasedag</span>
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded border border-dashed border-amber-400" /> Volgen begint</span>
      </div>
    </Card>
  );
}

export default function ReleasesPage() {
  const [view, setView] = useSaved<"list" | "calendar">("release-weergave", "list");
  const [query, setQuery] = useSaved("release-zoek", "");
  const [past, setPast] = useSaved("release-oud", false);
  const { data, error, reload } = useApi<Release[]>(`/api/releases?include_past=${past}`);
  const found = (data ?? []).filter((r) => matches(query, r.name, r.code, r.language));
  return (
    <div className="space-y-5">
      <PageHeader
        title="Releaseplanner"
        description="Komende sets en wanneer het volgen begint. Wat je aanvinkt, wordt vanaf een dag voor de release vanzelf gevolgd."
        actions={<>
          <Button variant={view === "list" ? "primary" : "secondary"} onClick={() => setView("list")} className="flex items-center gap-1.5"><List size={15} /> Lijst</Button>
          <Button variant={view === "calendar" ? "primary" : "secondary"} onClick={() => setView("calendar")} className="flex items-center gap-1.5"><CalendarDays size={15} /> Kalender</Button>
        </>}
      />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <SearchBox value={query} onChange={setQuery} placeholder="Naam of code van de set…" className="w-full sm:w-64" />
        <Checkbox label="Ook sets tonen die al uit zijn" checked={past} onChange={(e) => setPast(e.target.checked)} />
      </div>
      {error && <LoadError text={error} retry={reload} />}
      {!data && !error && <Loading />}
      {data && data.length === 0 && (
        <EmptyState>Geen releases. Voeg een set met een releasedatum toe bij <Link className="underline" href="/sets">Sets</Link>.</EmptyState>
      )}
      {data && data.length > 0 && !found.length && <EmptyState>Geen sets gevonden met “{query}”.</EmptyState>}
      {data && data.length > 0 && view === "calendar" && <CalendarView releases={found} />}
      {data && view === "list" && found.map((r) => <ReleaseCard key={r.set_id} r={r} reload={() => void reload()} />)}
    </div>
  );
}
