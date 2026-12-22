"use client";

import { Fragment, useState } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight, Pencil, Plus, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, DemoBadge, EmptyState, Input, LoadError, Loading, PageHeader, Select, Table, Textarea } from "@/components/ui";
import { api, formatDate, formatDateTime } from "@/lib/api";
import { LANGUAGES, type PokemonSet, type Product } from "@/lib/types";
import { useApi } from "@/lib/useApi";
import { confirmAction, toast } from "@/lib/feedback";

const STATUS_TONE = { announced: "gray", upcoming: "blue", released: "green", archived: "gray" } as const;
const SET_STATUS = { announced: "aangekondigd", upcoming: "komt eraan", released: "uitgekomen", archived: "gearchiveerd" } as const;const SCHEDULE_LABEL = { planned: "gepland", active: "loopt", paused: "gepauzeerd" } as const;const SCHEDULE_TONE = { planned: "amber", active: "green", paused: "gray" } as const;

type FormState = { name: string; code: string; language: string; region: string; release_date: string; description: string; status: PokemonSet["status"] };
const EMPTY: FormState = { name: "", code: "", language: "EN", region: "EU", release_date: "", description: "", status: "upcoming" };

function SetForm({ initial, onSaved, onCancel }: { initial?: PokemonSet; onSaved: () => void; onCancel: () => void }) {
  const [f, setF] = useState<FormState>(initial ? {
    name: initial.name, code: initial.code, language: initial.language, region: initial.region ?? "",
    release_date: initial.release_date ?? "", description: initial.description ?? "", status: initial.status,
  } : EMPTY);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof FormState) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const body = { ...f, region: f.region || null, release_date: f.release_date || null, description: f.description || null };
      await api(initial ? `/api/sets/${initial.id}` : "/api/sets", { method: initial ? "PUT" : "POST", body: JSON.stringify(body) });
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan is niet gelukt");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <Input label="Naam van de set" value={f.name} onChange={set("name")} required placeholder="Bijv. Prismatic Evolutions" />
      <div className="grid gap-3 sm:grid-cols-3">
        <Input label="Setcode" value={f.code} onChange={set("code")} required placeholder="Bijv. PRE" />
        <Select label="Taal" value={f.language} onChange={set("language")}>
          {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
        </Select>
        <Input label="Regio" value={f.region} onChange={set("region")} placeholder="EU" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Input label="Releasedatum" type="date" value={f.release_date} onChange={set("release_date")} />
        <Select label="Status" value={f.status} onChange={set("status")}>
          <option value="announced">Aangekondigd</option>
          <option value="upcoming">Komt eraan</option>
          <option value="released">Uitgekomen</option>
          <option value="archived">Gearchiveerd</option>
        </Select>
      </div>
      <p className="text-xs text-zinc-500">
        Vul je een releasedatum in, dan begint het volgen een dag van tevoren. Dat kun je aanpassen in de Releaseplanner.
      </p>
      <Textarea label="Omschrijving" value={f.description} onChange={set("description")} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Annuleren</Button>
        <Button type="submit" disabled={busy}>{busy ? "Opslaan…" : "Set opslaan"}</Button>
      </div>
    </form>
  );
}

function SetProducts({ setId }: { setId: number }) {
  const { data, error } = useApi<Product[]>(`/api/products?set_id=${setId}`);
  if (error) return <Alert>{error}</Alert>;
  if (!data) return <Loading />;
  if (!data.length) return <p className="text-sm text-zinc-500">Nog geen producten in deze set. Voeg ze toe bij <Link className="underline" href="/products">Producten</Link>.</p>;
  return (
    <ul className="grid gap-1 sm:grid-cols-2">
      {data.map((p) => (
        <li key={p.id} className="flex items-center gap-2 text-sm">
          <span className={`h-2 w-2 rounded-full ${p.is_monitored ? "bg-green-500" : "bg-zinc-300 dark:bg-zinc-700"}`} aria-hidden />
          <span className="truncate">{p.name}</span>
          <span className="text-xs text-zinc-500">{p.language}{p.category_name ? ` · ${p.category_name}` : ""}</span>
          {!p.is_monitored && <span className="sr-only">(niet gevolgd)</span>}
        </li>
      ))}
    </ul>
  );
}

export default function SetsPage() {
  const { data: sets, error, reload } = useApi<PokemonSet[]>("/api/sets");
  const [editing, setEditing] = useState<PokemonSet | "new" | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function remove(s: PokemonSet) {
    if (!(await confirmAction(`Set ${s.name} verwijderen?`))) return;
    try {
      await api(`/api/sets/${s.id}`, { method: "DELETE" });
      setMsg(null);
      toast(`${s.name} is verwijderd.`);
      void reload();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Verwijderen is niet gelukt");
    }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Sets"
        description="Alle sets, ook als ze nog niet uit zijn. Producten voeg je per set toe bij Producten; alleen wat jij kiest wordt gevolgd."
        actions={<Button onClick={() => setEditing("new")} className="flex items-center gap-1.5"><Plus size={15} /> Nieuwe set</Button>}
      />
      {error && <LoadError text={error} retry={reload} />}
      {!sets && !error && <Loading />}
      {msg && <Alert>{msg}</Alert>}
      {sets && !sets.length && <EmptyState>Nog geen sets. Klik op “Nieuwe set” om de eerste toe te voegen.</EmptyState>}
      {sets && sets.length > 0 && (
        <Table>
          <thead>
            <tr><th></th><th>Set</th><th>Taal</th><th>Release</th><th>Status</th><th>Producten</th><th>Volgen begint</th><th></th></tr>
          </thead>
          <tbody>
            {sets.map((s) => (
              <Fragment key={s.id}>
                <tr className="hover:bg-zinc-50 dark:hover:bg-zinc-800/40">
                  <td className="w-8">
                    <button onClick={() => setOpen(open === s.id ? null : s.id)} aria-label={open === s.id ? "Producten verbergen" : "Producten tonen"} className="p-1 text-zinc-500">
                      {open === s.id ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                    </button>
                  </td>
                  <td>
                    <div className="flex items-center gap-1.5 font-medium">{s.is_demo && <DemoBadge />}{s.name}</div>
                    <div className="text-xs text-zinc-500">{s.code}{s.region ? ` · ${s.region}` : ""}</div>
                  </td>
                  <td>{s.language}</td>
                  <td className="whitespace-nowrap">{formatDate(s.release_date)}</td>
                  <td><Badge tone={STATUS_TONE[s.status]}>{SET_STATUS[s.status]}</Badge></td>
                  <td className="whitespace-nowrap">{s.product_count} <span className="text-xs text-zinc-500">({s.monitored_count} gevolgd)</span></td>
                  <td className="whitespace-nowrap text-xs">
                    {s.schedule?.monitoring_start_at ? formatDateTime(s.schedule.monitoring_start_at) : "—"}
                    {s.schedule && <div className="mt-0.5"><Badge tone={SCHEDULE_TONE[s.schedule.status]}>{SCHEDULE_LABEL[s.schedule.status]}</Badge></div>}
                  </td>
                  <td className="whitespace-nowrap text-right">
                    {s.editable && <><button onClick={() => setEditing(s)} className="p-1.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100" aria-label={`${s.name} aanpassen`}><Pencil size={15} /></button>
                    <button onClick={() => void remove(s)} className="p-1.5 text-zinc-500 hover:text-red-600" aria-label={`${s.name} verwijderen`}><Trash2 size={15} /></button></>}
                  </td>
                </tr>
                {open === s.id && (
                  <tr>
                    <td></td>
                    <td colSpan={7} className="bg-zinc-50/60 dark:bg-zinc-950/40">
                      {s.description && <p className="mb-2 text-sm text-zinc-600 dark:text-zinc-400">{s.description}</p>}
                      <SetProducts setId={s.id} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </Table>
      )}
      {editing && (
        <Modal title={editing === "new" ? "Nieuwe set" : `${editing.name} aanpassen`} onClose={() => setEditing(null)}>
          <SetForm initial={editing === "new" ? undefined : editing} onCancel={() => setEditing(null)}
            onSaved={() => { setEditing(null); toast("Set opgeslagen."); void reload(); }} />
        </Modal>
      )}
    </div>
  );
}
