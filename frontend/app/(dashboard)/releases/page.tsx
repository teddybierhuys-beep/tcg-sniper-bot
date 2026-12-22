"use client";

import { useState } from "react";
import Link from "next/link";
import { BellRing, CalendarDays, ChevronLeft, ChevronRight, List, Pause, Play, Settings2, Zap } from "lucide-react";
import { useAuth } from "@/components/AuthProvider";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, Checkbox, DemoBadge, EmptyState, Input, PageHeader, Textarea } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatDate, formatDateTime, isoToLocalInput, localInputToIso } from "@/lib/api";
import type { Release } from "@/lib/types";
import { useApi } from "@/lib/useApi";

const SCHEDULE_TONE = { planned: "amber", active: "green", paused: "gray" } as const;
const SCHEDULE_TEXT = {
  planned: "Waiting for start time",
  active: "Monitoring is on",
  paused: "Paused: will not start automatically",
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
      } catch (err) { setError(err instanceof Error ? err.message : "Could not save"); }
    }}>
      <Input label="Start monitoring at (your local time)" type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
      <p className="text-xs text-zinc-500">Default: the day before release ({formatDate(r.release_date)}), at midnight.</p>
      <Checkbox label="Start automatically at this time" checked={auto} onChange={(e) => setAuto(e.target.checked)}
        hint="When off, you start monitoring yourself with “Start now”." />
      <Input label="Flag as “release soon” this many days before" type="number" min={0} max={60} value={notify} onChange={(e) => setNotify(e.target.value)} />
      <Textarea label="Notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Cancel</Button>
        <Button type="submit">Save schedule</Button>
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
          try { await onSave(c); } catch { setBad(true); }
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
    catch (e) { setError(e instanceof Error ? e.message : "Failed"); }
  }
  async function patch(id: number, body: object) {
    try { await api(`/api/products/${id}`, { method: "PATCH", body: JSON.stringify(body) }); setError(null); reload(); }
    catch (e) { setError(e instanceof Error ? e.message : "Failed"); throw e; }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-start gap-3">
        <div className="flex h-14 w-14 shrink-0 flex-col items-center justify-center rounded-lg bg-blue-50 text-blue-700 dark:bg-blue-950/50 dark:text-blue-300">
          <span className="text-[11px] uppercase">{new Date(r.release_date + "T00:00:00").toLocaleDateString("en-GB", { month: "short" })}</span>
          <span className="text-lg font-bold leading-none">{new Date(r.release_date + "T00:00:00").getDate()}</span>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {r.is_demo && <DemoBadge />}
            <h2 className="font-semibold">{r.name}</h2>
            <span className="text-xs text-zinc-500">{r.code} · {r.language}{r.region ? ` · ${r.region}` : ""}</span>
            {r.release_soon && <Badge tone="blue"><BellRing size={11} /> releases soon</Badge>}
          </div>
          <div className="mt-0.5 text-sm text-zinc-500">
            {r.days_until === 0 ? "Releases today" : r.days_until > 0 ? `Releases in ${r.days_until} days` : `Released ${-r.days_until} days ago`}
          </div>
        </div>
        <div className="text-right text-sm">
          <Badge tone={SCHEDULE_TONE[status]}>{SCHEDULE_TEXT[status]}</Badge>
          <div className="mt-1 text-xs text-zinc-500">
            {r.schedule?.monitoring_start_at ? `Start: ${formatDateTime(r.schedule.monitoring_start_at)}` : "No start time"}
            {r.schedule && !r.schedule.auto_activate && status === "planned" && " (manual start)"}
          </div>
          {r.schedule?.activated_at && <div className="text-xs text-zinc-500">Started {formatDateTime(r.schedule.activated_at)}</div>}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => setEditing(true)} className="flex items-center gap-1.5"><Settings2 size={14} /> Schedule</Button>
        {status !== "active" && <Button variant="secondary" onClick={() => void act("activate")} className="flex items-center gap-1.5"><Zap size={14} /> Start now</Button>}
        {status !== "paused" && <Button variant="secondary" onClick={() => void act("pause")} className="flex items-center gap-1.5"><Pause size={14} /> Pause</Button>}
        {status === "paused" && <Button variant="secondary" onClick={() => void act("resume")} className="flex items-center gap-1.5"><Play size={14} /> Resume schedule</Button>}
      </div>
      {error && <div className="mt-2"><Alert>{error}</Alert></div>}

      <div className="mt-4 overflow-x-auto">
        {r.products.length === 0 ? (
          <p className="text-sm text-zinc-500">No products in this set yet. Add them in the <Link className="underline" href="/products">Product Manager</Link>.</p>
        ) : (
          <table className="w-full text-sm [&_td]:px-2 [&_td]:py-1.5 [&_th]:px-2 [&_th]:py-1 [&_th]:text-left [&_th]:text-xs [&_th]:font-medium [&_th]:text-zinc-500">
            <thead>
              <tr><th>Watch at release</th><th>Product</th><th className="text-right">Target €</th><th className="text-right">Max €</th><th>Max qty</th><th>Shops</th><th>Now</th></tr>
            </thead>
            <tbody>
              {r.products.map((p) => (
                <tr key={p.id} className="border-t border-zinc-100 dark:border-zinc-800">
                  <td><input type="checkbox" className="h-4 w-4 accent-blue-600" aria-label={`Watch ${p.name} at release`}
                    disabled={!admin && !p.own} title={!admin && !p.own ? "Chosen by the app owner: this product is shared by all businesses" : undefined}
                    checked={p.monitor_on_release} onChange={() => void patch(p.id, { monitor_on_release: !p.monitor_on_release }).catch(() => {})} /></td>
                  <td>
                    <div>{p.name}</div>
                    <div className="text-xs text-zinc-500">{[p.category, p.language, p.variant].filter(Boolean).join(" · ")}</div>
                  </td>
                  <td className="text-right"><MoneyCell label={`Target price ${p.name}`} cents={p.target_price_cents} onSave={(v) => patch(p.id, { target_price_cents: v })} /></td>
                  <td className="text-right"><MoneyCell label={`Max price ${p.name}`} cents={p.max_price_cents} onSave={(v) => patch(p.id, { max_price_cents: v })} /></td>
                  <td><input aria-label={`Max quantity ${p.name}`} type="number" min={0} defaultValue={p.max_quantity ?? ""}
                    onBlur={(e) => { const n = e.target.value === "" ? null : Number(e.target.value); if (n !== p.max_quantity) void patch(p.id, { max_quantity: n }).catch(() => {}); }}
                    className="w-16 rounded border border-zinc-200 bg-transparent px-1.5 py-1 text-sm dark:border-zinc-700" /></td>
                  <td className="text-xs">
                    {p.shops.length ? p.shops.map((s) => s.shop).join(", ") : <span className="text-amber-600 dark:text-amber-400">none linked</span>}
                  </td>
                  <td>{p.is_monitored ? <Badge tone="green">monitored</Badge> : <Badge>off</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {r.products.length > 0 && (
          <p className="mt-2 text-xs text-zinc-500">
            {selected} of {r.products.length} products will be monitored when this schedule starts. Shops are linked per product in the Product Manager.
          </p>
        )}
      </div>
      {editing && (
        <Modal title={`Schedule for ${r.name}`} onClose={() => setEditing(false)}>
          <ScheduleForm r={r} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); }} />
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
      (events[key(new Date(r.schedule.monitoring_start_at))] ??= []).push({ label: `Start: ${r.name}`, kind: "start", demo: r.is_demo });
    }
  }
  const todayKey = key(new Date());
  return (
    <Card>
      <div className="mb-3 flex items-center justify-between">
        <button aria-label="Previous month" className="rounded p-1 hover:bg-zinc-100 dark:hover:bg-zinc-800" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft size={18} /></button>
        <h2 className="font-semibold">{month.toLocaleDateString("en-GB", { month: "long", year: "numeric" })}</h2>
        <button aria-label="Next month" className="rounded p-1 hover:bg-zinc-100 dark:hover:bg-zinc-800" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight size={18} /></button>
      </div>
      <div className="grid grid-cols-7 gap-px overflow-hidden rounded-lg border border-zinc-200 bg-zinc-200 text-xs dark:border-zinc-800 dark:bg-zinc-800">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="bg-zinc-50 p-1.5 text-center font-medium text-zinc-500 dark:bg-zinc-900">{d}</div>)}
        {cells.map((day, i) => {
          const inMonth = day >= 1 && day <= daysInMonth;
          const k = inMonth ? key(new Date(month.getFullYear(), month.getMonth(), day)) : "";
          return (
            <div key={i} className={`min-h-20 bg-white p-1.5 dark:bg-zinc-900 ${inMonth ? "" : "opacity-40"}`}>
              {inMonth && <div className={`mb-1 ${k === todayKey ? "inline-block rounded bg-blue-600 px-1 font-semibold text-white" : "text-zinc-500"}`}>{day}</div>}
              {(events[k] ?? []).map((e, j) => (
                <div key={j} className={`mb-0.5 truncate rounded px-1 py-0.5 ${e.kind === "release" ? "bg-blue-100 text-blue-800 dark:bg-blue-900/50 dark:text-blue-200" : "border border-dashed border-amber-400 text-amber-800 dark:text-amber-300"}`} title={e.label}>
                  {e.demo ? "[DEMO] " : ""}{e.label}
                </div>
              ))}
            </div>
          );
        })}
      </div>
      <div className="mt-2 flex gap-4 text-xs text-zinc-500">
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded bg-blue-100 dark:bg-blue-900/50" /> Release day</span>
        <span className="flex items-center gap-1"><span className="h-3 w-3 rounded border border-dashed border-amber-400" /> Monitoring starts</span>
      </div>
    </Card>
  );
}

export default function ReleasesPage() {
  const [view, setView] = useState<"list" | "calendar">("list");
  const [past, setPast] = useState(false);
  const { data, error, reload } = useApi<Release[]>(`/api/releases?include_past=${past}`);
  return (
    <div className="space-y-5">
      <PageHeader
        title="Release Planner"
        description="Upcoming sets and when monitoring starts. By default, the products you tick start being monitored automatically one day before release."
        actions={<>
          <Button variant={view === "list" ? "primary" : "secondary"} onClick={() => setView("list")} className="flex items-center gap-1.5"><List size={15} /> List</Button>
          <Button variant={view === "calendar" ? "primary" : "secondary"} onClick={() => setView("calendar")} className="flex items-center gap-1.5"><CalendarDays size={15} /> Calendar</Button>
        </>}
      />
      <Checkbox label="Show releases that are already out" checked={past} onChange={(e) => setPast(e.target.checked)} />
      {error && <Alert>{error}</Alert>}
      {data && data.length === 0 && (
        <EmptyState>No releases. Add a set with a release date in the <Link className="underline" href="/sets">Set Manager</Link>.</EmptyState>
      )}
      {data && data.length > 0 && view === "calendar" && <CalendarView releases={data} />}
      {data && view === "list" && data.map((r) => <ReleaseCard key={r.set_id} r={r} reload={() => void reload()} />)}
    </div>
  );
}
