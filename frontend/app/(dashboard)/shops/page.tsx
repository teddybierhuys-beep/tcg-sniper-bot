"use client";

import Link from "next/link";
import { useState, Suspense } from "react";
import { ExternalLink, Pencil, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { Alert, Badge, Button, Card, DemoBadge, EmptyState, Input, LoadError, Loading, PageHeader, Select, Textarea } from "@/components/ui";
import { api, centsToEuros, eurosToCents, formatDate, formatMoney, timeAgo } from "@/lib/api";
import type { Shop } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { useApi } from "@/lib/useApi";
import { confirmAction, toast } from "@/lib/feedback";
import { useSearchParams } from "next/navigation";
import { FilterSummary, SearchBox } from "@/components/List";
import { matches, useSaved } from "@/lib/list";

const METHOD: Record<Shop["monitoring_method"], string> = {
  official_api: "Officiële koppeling", product_feed: "Productlijst van de winkel", public_page: "Openbare productpagina's",
  manual: "Zelf controleren", unsupported: "Kan niet",
};
const STATUS: Record<Shop["connection_status"], { label: string; tone: "gray" | "green" | "amber" | "red"; help: string }> = {
  unverified: { label: "Nog niet nagekeken", tone: "amber", help: "De voorwaarden zijn nog niet nagekeken. Controleer deze winkel zelf via de link." },
  active: { label: "Actief", tone: "green", help: "Automatisch controleren werkt." },
  paused: { label: "Gepauzeerd", tone: "gray", help: "Automatisch controleren staat uit." },
  error: { label: "Fout", tone: "red", help: "De laatste controle is mislukt. De reden staat hieronder." },
  unsupported: { label: "Alleen zelf", tone: "red", help: "Deze winkel staat automatisch controleren niet toe. Kijk zelf via de link." },
};
const RESTRICTION_LABEL: Record<string, string> = {
  max_per_order: "Max per bestelling", max_per_customer: "Max per klant", no_automation: "Niet automatisch lezen",
  no_resale: "Doorverkopen mag niet", business_only: "Alleen zakelijk", other: "Anders",
};

function ShopForm({ shop, onSaved, onCancel }: { shop?: Shop; onSaved: () => void; onCancel: () => void }) {
  const [f, setF] = useState({
    name: shop?.name ?? "", website: shop?.website ?? "https://", country: shop?.country ?? "NL",
    monitoring_method: shop?.monitoring_method ?? "manual", connection_status: shop?.connection_status ?? "unverified",
    terms_notes: shop?.terms_notes ?? "", terms_checked: shop?.terms_checked_at?.slice(0, 10) ?? "",
    shipping: centsToEuros(shop?.default_shipping_cents), free_from: centsToEuros(shop?.free_shipping_from_cents),
  });
  const [error, setError] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        const { terms_checked, shipping, free_from, ...rest } = f;
        const ship = eurosToCents(shipping), free = eurosToCents(free_from);
        if (Number.isNaN(ship) || Number.isNaN(free)) { setError("Vul bedragen in zoals 4,95"); return; }
        await api(shop ? `/api/shops/${shop.id}` : "/api/shops", {
          method: shop ? "PUT" : "POST",
          body: JSON.stringify({ ...rest, terms_notes: f.terms_notes || null, terms_checked_at: terms_checked ? `${terms_checked}T00:00:00Z` : null,
            default_shipping_cents: ship, free_shipping_from_cents: free }),
        });
        onSaved();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <div className="grid gap-3 sm:grid-cols-[2fr_1fr]">
        <Input label="Naam van de winkel" value={f.name} onChange={set("name")} required />
        <Input label="Land (2 letters)" value={f.country} onChange={set("country")} maxLength={2} required />
      </div>
      <Input label="Website" type="url" value={f.website} onChange={set("website")} required />
      <div className="grid gap-3 sm:grid-cols-2">
        <Select label="Manier van controleren" value={f.monitoring_method} onChange={set("monitoring_method")}>
          {Object.entries(METHOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </Select>
        <Select label="Status" value={f.connection_status} onChange={set("connection_status")}>
          {Object.entries(STATUS).filter(([k]) => k !== "active" && k !== "error").map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </Select>
      </div>
      <p className="text-xs text-zinc-500">“Actief” verschijnt vanzelf na een gelukte controle. Dat kun je niet zelf kiezen.</p>
      <Textarea label="Notities over de voorwaarden" value={f.terms_notes} onChange={set("terms_notes")} placeholder="Wat staat er in de voorwaarden over automatisch lezen, maximum aantallen en doorverkopen?" />
      <Input label="Voorwaarden nagekeken op" type="date" value={f.terms_checked} onChange={set("terms_checked")} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Verzendkosten per bestelling (€, mag leeg)" inputMode="decimal" value={f.shipping} onChange={set("shipping")} placeholder="4,95" />
        <Input label="Gratis verzending vanaf (€, mag leeg)" inputMode="decimal" value={f.free_from} onChange={set("free_from")} placeholder="50,00" />
      </div>
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onCancel}>Annuleren</Button>
        <Button type="submit">Winkel opslaan</Button>
      </div>
    </form>
  );
}

function RestrictionForm({ shop, onSaved }: { shop: Shop; onSaved: () => void }) {
  const [kind, setKind] = useState("max_per_order");
  const [qty, setQty] = useState("");
  const [desc, setDesc] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form className="space-y-3" onSubmit={async (e) => {
      e.preventDefault();
      try {
        await api(`/api/shops/${shop.id}/restrictions`, { method: "POST", body: JSON.stringify({
          kind, max_quantity: qty ? Number(qty) : null, description: desc || null, source_url: url || null,
          verified_at: new Date().toISOString() }) });
        onSaved();
      } catch (err) { setError(err instanceof Error ? err.message : "Opslaan is niet gelukt"); }
    }}>
      <Select label="Regel" value={kind} onChange={(e) => setKind(e.target.value)}>
        {Object.entries(RESTRICTION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
      </Select>
      {(kind === "max_per_order" || kind === "max_per_customer") && <Input label="Maximum aantal" type="number" min={1} value={qty} onChange={(e) => setQty(e.target.value)} required />}
      <Textarea label="Uitleg" value={desc} onChange={(e) => setDesc(e.target.value)} />
      <Input label="Bron (link naar de voorwaarden)" type="url" value={url} onChange={(e) => setUrl(e.target.value)} />
      {error && <Alert>{error}</Alert>}
      <div className="flex justify-end"><Button type="submit">Regel toevoegen</Button></div>
    </form>
  );
}

/** Long notes start short, so the next shop stays in view. */
function Notes({ text }: { text: string }) {
  const [all, setAll] = useState(false);
  const long = text.length > 180;
  return (
    <p className="mt-2 whitespace-pre-line rounded-md bg-zinc-50 p-2 text-sm dark:bg-zinc-950/50">
      {long && !all ? `${text.slice(0, 160).trimEnd()}… ` : text}{" "}
      {long && <button className="text-xs font-medium text-blue-600 hover:underline dark:text-blue-400" onClick={() => setAll(!all)}>{all ? "Minder" : "Lees meer"}</button>}
    </p>
  );
}

function Shops() {
  const params = useSearchParams();
  const { data: shops, error, reload } = useApi<Shop[]>("/api/shops");
  const admin = Boolean(useAuth().status?.is_platform_admin); // shops are shared: only the app owner changes them
  const [editing, setEditing] = useState<Shop | "new" | null>(null);
  const [ruleFor, setRuleFor] = useState<Shop | null>(null);
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);

  const [query, setQuery] = useState(params.get("zoek") ?? "");
  const [status, setStatus] = useSaved("winkels-status", "");
  const found = (shops ?? []).filter((s) => (params.has("zoek") && query === params.get("zoek") ? s.name === query : (!status || s.connection_status === status) && matches(query, s.name, s.website, s.country)));

  async function addKnown() {
    const r = await api<{ added: string[] }>("/api/shops/known", { method: "POST" });
    setMsg({ kind: "success", text: r.added.length ? `Toegevoegd: ${r.added.join(", ")}. Kijk eerst de voorwaarden na voordat je automatisch laat controleren.` : "Alle bekende winkels staan al in je lijst." });
    void reload();
  }

  async function remove(s: Shop) {
    if (!(await confirmAction(`Winkel ${s.name} verwijderen?`))) return;
    try { await api(`/api/shops/${s.id}`, { method: "DELETE" }); setMsg(null); toast(`${s.name} is verwijderd.`); void reload(); }
    catch (e) { setMsg({ kind: "error", text: e instanceof Error ? e.message : "Verwijderen is niet gelukt" }); }
  }

  return (
    <div className="space-y-5">
      <PageHeader
        title="Winkels"
        description="Winkels en hun regels. De app controleert een winkel alleen vanzelf als de voorwaarden dat toestaan en een echte controle is gelukt."
        actions={admin && <>
          <Button variant="secondary" onClick={() => void addKnown()}>Bekende winkels toevoegen</Button>
          <Button onClick={() => setEditing("new")} className="flex items-center gap-1.5"><Plus size={15} /> Nieuwe winkel</Button>
        </>}
      />
      {error && <LoadError text={error} retry={reload} />}
      {!shops && !error && <Loading />}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {shops && !shops.length && <EmptyState>{admin ? "Nog geen winkels. Begin met de bekende winkels of voeg er zelf een toe." : "Nog geen winkels. De beheerder van de app voegt ze toe."}</EmptyState>}
      {shops && shops.length > 1 && <>
        <div className="flex flex-wrap gap-2">
          <SearchBox value={query} onChange={setQuery} placeholder="Naam of website…" className="w-full sm:w-64" />
          <div className="min-w-36 flex-1 sm:w-56 sm:flex-none"><Select aria-label="Filter op status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Elke status</option>{Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </Select></div>
        </div>
        <FilterSummary shown={found.length} total={shops.length} one="winkel" many="winkels" clear={query || status ? () => { setQuery(""); setStatus(""); } : undefined} />
        {!found.length && <EmptyState>Geen winkels met deze filters.</EmptyState>}
      </>}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        {found.map((s) => {
          const st = STATUS[s.connection_status];
          return (
            <Card key={s.id}>
              <div className="flex items-start gap-3">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    {s.is_demo && <DemoBadge />}
                    <h2 className="font-semibold">{s.name}</h2>
                    <span className="text-xs text-zinc-500">{s.country}</span>
                    <Badge tone={st.tone} title={st.help}>{st.label}</Badge>
                    <Badge>{METHOD[s.monitoring_method]}</Badge>
                  </div>
                  <a href={s.website} target="_blank" rel="noopener noreferrer" className="mt-0.5 inline-flex items-center gap-1 text-xs text-blue-600 hover:underline dark:text-blue-400">
                    {s.website} <ExternalLink size={11} />
                  </a>
                </div>
                {admin && <><button onClick={() => setEditing(s)} className="p-1.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100" aria-label={`${s.name} aanpassen`}><Pencil size={15} /></button>
                <button onClick={() => void remove(s)} className="p-1.5 text-zinc-500 hover:text-red-600" aria-label={`${s.name} verwijderen`}><Trash2 size={15} /></button></>}
              </div>
              <p className="mt-2 text-xs text-zinc-500">{st.help}</p>
              {s.terms_notes && <Notes text={s.terms_notes} />}
              <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-xs">
                <dt className="text-zinc-500">Gekoppelde producten</dt><dd>{s.watched_products > 0 ? <Link className="text-blue-600 hover:underline dark:text-blue-400" href="/stock">{s.watched_products}</Link> : 0}</dd>
                <dt className="text-zinc-500">Voorwaarden nagekeken</dt><dd>{s.terms_checked_at ? formatDate(s.terms_checked_at) : "nog niet"}</dd>
                <dt className="text-zinc-500">Laatste controle</dt><dd>{timeAgo(s.last_successful_scan_at)}</dd>
                {s.last_error && <><dt className="text-zinc-500">Laatste fout</dt><dd className="break-words text-red-700 dark:text-red-400">{s.last_error}</dd></>}
                <dt className="text-zinc-500">Verzendkosten</dt><dd>{s.default_shipping_cents == null ? "onbekend" : formatMoney(s.default_shipping_cents)}{s.free_shipping_from_cents != null ? ` (gratis vanaf ${formatMoney(s.free_shipping_from_cents)})` : ""}</dd>
              </dl>
              <div className="mt-3 border-t border-zinc-100 pt-3 dark:border-zinc-800">
                <div className="mb-1 flex items-center justify-between">
                  <span className="flex items-center gap-1 text-xs font-semibold uppercase tracking-wide text-zinc-500"><ShieldAlert size={13} /> Regels en limieten</span>
                  {admin && <button onClick={() => setRuleFor(s)} className="text-xs text-blue-600 hover:underline dark:text-blue-400">+ Regel toevoegen</button>}
                </div>
                {s.restrictions.length === 0 ? <p className="text-xs text-zinc-500">Nog geen regels vastgelegd.</p> : (
                  <ul className="space-y-1">
                    {s.restrictions.map((r) => (
                      <li key={r.id} className="flex items-start gap-2 text-sm">
                        <Badge tone="amber">{RESTRICTION_LABEL[r.kind] ?? r.kind}{r.max_quantity ? `: ${r.max_quantity}` : ""}</Badge>
                        <span className="flex-1 text-xs text-zinc-600 dark:text-zinc-400">
                          {r.description}
                          {r.source_url && <> · <a className="underline" href={r.source_url} target="_blank" rel="noopener noreferrer">bron</a></>}
                        </span>
                        {admin && <button aria-label="Regel verwijderen" className="text-zinc-400 hover:text-red-600"
                          onClick={async () => { if (!(await confirmAction("Deze regel van de winkel verwijderen?"))) return; await api(`/api/shops/${s.id}/restrictions/${r.id}`, { method: "DELETE" }); void reload(); }}>
                          <Trash2 size={13} />
                        </button>}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </Card>
          );
        })}
      </div>
      {editing && (
        <Modal title={editing === "new" ? "Nieuwe winkel" : `${editing.name} aanpassen`} onClose={() => setEditing(null)}>
          <ShopForm shop={editing === "new" ? undefined : editing} onCancel={() => setEditing(null)} onSaved={() => { setEditing(null); toast("Winkel opgeslagen."); void reload(); }} />
        </Modal>
      )}
      {ruleFor && (
        <Modal title={`Regel voor ${ruleFor.name}`} onClose={() => setRuleFor(null)}>
          <RestrictionForm shop={ruleFor} onSaved={() => { setRuleFor(null); toast("Regel toegevoegd."); void reload(); }} />
        </Modal>
      )}
    </div>
  );
}

function FromLink() {
  // Opened from the search window: another link starts the page afresh.
  return <Shops key={useSearchParams().toString()} />;
}

export default function ShopsPage() {
  return <Suspense fallback={<Loading />}><FromLink /></Suspense>;
}
