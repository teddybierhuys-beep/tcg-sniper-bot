"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Plus, Settings2, Trash2 } from "lucide-react";
import { CopyButton, ExportButton, SearchBox, SortSelect, SortTh } from "@/components/List";
import { Modal } from "@/components/Modal";
import { ProductForm } from "@/components/products/ProductForm";
import { ShopLinks } from "@/components/products/ShopLinks";
import { Identifiers } from "@/components/products/Identifiers";
import { Alert, Badge, Button, DemoBadge, EmptyState, Input, LoadError, Loading, PageHeader, Select, Table } from "@/components/ui";
import { api, categoryLabel, formatMoney } from "@/lib/api";
import { LANGUAGES, type Category, type PokemonSet, type Product, type Shop } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { useApi, useSettled } from "@/lib/useApi";
import { confirmAction, toast } from "@/lib/feedback";
import { openFollow, useFollowed } from "@/lib/follow";
import { excelDate, inEuros, useSaved, useSort } from "@/lib/list";

type Tab = "details" | "shops" | "identifiers";

/** A small photo in front of the name. Hides itself when the link no longer works. */
function Thumb({ url }: { url: string }) {
  const [broken, setBroken] = useState(false);
  // eslint-disable-next-line @next/next/no-img-element -- photos come from any shop, so they can't go through the image optimizer
  return broken ? null : <img src={url} alt="" loading="lazy" referrerPolicy="no-referrer" onError={() => setBroken(true)} className="h-9 w-9 shrink-0 rounded bg-white object-contain" />;
}

function CategoryManager({ categories, onChange }: { categories: Category[]; onChange: () => void }) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-3">
      <ul className="flex flex-wrap gap-2">
        {categories.map((c) => (
          <li key={c.id} className="flex items-center gap-1 rounded-md border border-zinc-200 px-2 py-1 text-sm dark:border-zinc-700">
            {categoryLabel(c.name)}
            {!c.is_builtin && (
              <button aria-label={`${c.name} verwijderen`} className="text-zinc-400 hover:text-red-600" onClick={async () => {
                try { await api(`/api/categories/${c.id}`, { method: "DELETE" }); setError(null); onChange(); }
                catch (e) { setError(e instanceof Error ? e.message : "Verwijderen is niet gelukt"); }
              }}><Trash2 size={13} /></button>
            )}
          </li>
        ))}
      </ul>
      <form className="flex gap-2" onSubmit={async (e) => {
        e.preventDefault();
        try { await api("/api/categories", { method: "POST", body: JSON.stringify({ name }) }); setName(""); setError(null); onChange(); }
        catch (err) { setError(err instanceof Error ? err.message : "Toevoegen is niet gelukt"); }
      }}>
        <div className="flex-1"><Input label="" aria-label="Nieuw producttype" placeholder="Nieuw type, bijv. Premium figure collection" value={name} onChange={(e) => setName(e.target.value)} required /></div>
        <Button type="submit" variant="secondary">Toevoegen</Button>
      </form>
      {error && <Alert>{error}</Alert>}
    </div>
  );
}

function Products() {
  const params = useSearchParams();
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const [q, setQ] = useSaved("producten-zoek", "");
  const search = useSettled(q.trim());
  const [setFilter, setSetFilter] = useSaved("producten-set", "");
  const [catFilter, setCatFilter] = useSaved("producten-type", "");
  const [langFilter, setLangFilter] = useSaved("producten-taal", "");
  const [monFilter, setMonFilter] = useSaved("producten-volgen", "");

  const query = useMemo(() => {
    const p = new URLSearchParams();
    if (search) p.set("q", search);
    if (setFilter) p.set("set_id", setFilter);
    if (catFilter) p.set("category_id", catFilter);
    if (langFilter) p.set("language", langFilter);
    if (monFilter) p.set("monitored", monFilter);
    return `/api/products?${p.toString()}`;
  }, [search, setFilter, catFilter, langFilter, monFilter]);

  const { data: products, error, reload } = useApi<Product[]>(query);
  useFollowed(reload);
  const { data: sets } = useApi<PokemonSet[]>("/api/sets");
  const { data: categories, reload: reloadCats } = useApi<Category[]>("/api/categories");
  const { data: shops } = useApi<Shop[]>("/api/shops");

  const [openId, setOpenId] = useState<number | "new" | null>(params.has("nieuw") ? "new" : Number(params.get("open")) || null);
  const [tab, setTab] = useState<Tab>("details");
  const [showTypes, setShowTypes] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const { data: openProduct, reload: reloadOpen } = useApi<Product>(typeof openId === "number" ? `/api/products/${openId}` : null);

  async function toggleMonitored(p: Product) {
    await api(`/api/products/${p.id}`, { method: "PATCH", body: JSON.stringify({ is_monitored: !p.is_monitored }) });
    toast(p.is_monitored ? `${p.name} wordt niet meer gevolgd.` : `${p.name} wordt nu gevolgd.`);
    void reload();
  }

  async function remove(p: Product) {
    if (!(await confirmAction(`${p.name} verwijderen? Dit kun je niet terugdraaien.`))) return;
    try {
      await api(`/api/products/${p.id}`, { method: "DELETE" });
      toast(`${p.name} is verwijderd.`);
      setMsg(null);
      setOpenId(null);
      void reload();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Verwijderen is niet gelukt");
    }
  }

  const [rows, sort] = useSort("producten", products ?? [], {
    name: (p) => p.name, set: (p) => p.set_code, type: (p) => (p.category_name ? categoryLabel(p.category_name) : null), language: (p) => p.language,
    target: (p) => p.target_price_cents, priority: (p) => -p.priority, shops: (p) => p.watchlists.length, watched: (p) => Number(p.is_monitored),
  });
  const ready = sets && categories && shops;
  const filtered = Boolean(q || setFilter || catFilter || langFilter || monFilter);
  const clearFilters = () => { setQ(""); setSetFilter(""); setCatFilter(""); setLangFilter(""); setMonFilter(""); };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Producten"
        description="De producten die voor jou belangrijk zijn. Elke taal en variant is een apart product. Met de EAN (barcode) herkent de app een product het zekerst."
        actions={<>
          {admin && <Button variant="secondary" onClick={() => setShowTypes(true)} className="flex items-center gap-1.5"><Settings2 size={15} /> Producttypes</Button>}
          <Button variant="secondary" onClick={() => { setOpenId("new"); setTab("details"); }} disabled={!ready}>Zelf invullen</Button>
          <Button onClick={openFollow} className="flex items-center gap-1.5"><Plus size={15} /> Product volgen</Button>
        </>}
      />

      <div className="grid grid-cols-2 gap-2 lg:grid-cols-5 [&>:first-child]:col-span-2 lg:[&>:first-child]:col-span-1">
        <SearchBox value={q} onChange={setQ} placeholder="Naam, EAN of omschrijving…" />
        <Select aria-label="Filter op set" value={setFilter} onChange={(e) => setSetFilter(e.target.value)}>
          <option value="">Alle sets</option>
          {sets?.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.language})</option>)}
        </Select>
        <Select aria-label="Filter op type" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
          <option value="">Alle types</option>
          {categories?.map((c) => <option key={c.id} value={c.id}>{categoryLabel(c.name)}</option>)}
        </Select>
        <Select aria-label="Filter op taal" value={langFilter} onChange={(e) => setLangFilter(e.target.value)}>
          <option value="">Alle talen</option>
          {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
        </Select>
        <Select aria-label="Filter op volgen" value={monFilter} onChange={(e) => setMonFilter(e.target.value)}>
          <option value="">Gevolgd of niet</option>
          <option value="true">Alleen gevolgd</option>
          <option value="false">Niet gevolgd</option>
        </Select>
      </div>

      {error && <LoadError text={error} retry={reload} />}
      {!products && !error && <Loading />}
      {msg && <Alert>{msg}</Alert>}
      {products && (
        <div className="flex flex-wrap items-center gap-2">
        <p className="flex flex-1 items-center gap-3 text-xs text-zinc-500" role="status">
          {products.length} {products.length === 1 ? "product" : "producten"}{filtered ? " gevonden" : ""}
          {filtered && <button onClick={clearFilters} className="font-medium text-blue-600 hover:underline dark:text-blue-400">Filters wissen</button>}
        </p>
        <SortSelect sort={sort} options={[["name", false, "Naam A-Z"], ["priority", true, "Belangrijkste eerst"], ["target", false, "Laagste doelprijs"], ["shops", true, "Meeste winkels"]]} />
        <ExportButton name="producten" rows={rows} columns={[
          ["Product", (p) => p.name], ["Variant", (p) => p.variant], ["Set", (p) => p.set_name], ["Setcode", (p) => p.set_code], ["Type", (p) => (p.category_name ? categoryLabel(p.category_name) : "")],
          ["Taal", (p) => p.language], ["EAN", (p) => p.ean], ["Releasedatum", (p) => (p.release_date ? excelDate(p.release_date) : "")], ["Doelprijs", (p) => inEuros(p.target_price_cents)],
          ["Maximumprijs", (p) => inEuros(p.max_price_cents)], ["Verwachte verkoopprijs", (p) => inEuros(p.expected_resale_cents)], ["Prioriteit", (p) => p.priority],
          ["Winkels", (p) => p.watchlists.map((w) => w.shop_name).join(", ")], ["Notities", (p) => p.notes]]} />
        </div>
      )}
      {products && products.length === 0 && <EmptyState action={<Button onClick={openFollow}>Product volgen</Button>}>
        Geen producten gevonden. {search ? "Probeer andere woorden, zoals de set, de Pokémon of het soort doos, of klik op" : "Klik op"} “Product volgen” om er een toe te voegen.
      </EmptyState>}
      {products && products.length > 0 && (
        <Table>
          <thead>
            <tr><SortTh by="name" sort={sort}>Product</SortTh><SortTh by="set" sort={sort}>Set</SortTh><SortTh by="type" sort={sort}>Type</SortTh><SortTh by="language" sort={sort}>Taal</SortTh><th>EAN</th><SortTh by="target" sort={sort} right>Doel / max</SortTh><SortTh by="priority" sort={sort}>Prio</SortTh><SortTh by="shops" sort={sort}>Winkels</SortTh><SortTh by="watched" sort={sort}>Volgen</SortTh><th></th></tr>
          </thead>
          <tbody>
            {rows.map((p) => (
              <tr key={p.id} tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter" && e.target === e.currentTarget) { setOpenId(p.id); setTab("details"); } }} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40" onClick={() => { setOpenId(p.id); setTab("details"); }}>
                <td>
                  <div className="flex flex-wrap items-center gap-1.5 font-medium">{p.image_url && <Thumb url={p.image_url} />}{p.is_demo && <DemoBadge />}{p.name}{p.own && <Badge title="Door jou toegevoegd. Andere bedrijven zien dit niet.">eigen</Badge>}</div>
                  {p.variant && <div className="text-xs text-zinc-500">{p.variant}</div>}
                </td>
                <td className="text-xs">{p.set_code ?? "—"}</td>
                <td className="text-xs">{p.category_name ? categoryLabel(p.category_name) : "—"}</td>
                <td>{p.language}</td>
                <td className="font-mono text-xs max-sm:hidden!">{p.ean ? <span className="whitespace-nowrap">{p.ean.replace(/^0+(?=\d{13})/, "")}<CopyButton text={p.ean.replace(/^0+(?=\d{13})/, "")} what="EAN" /></span> : <span className="font-sans text-amber-600 dark:text-amber-400">ontbreekt</span>}</td>
                <td className="whitespace-nowrap text-right tabular-nums">{formatMoney(p.target_price_cents)} / {formatMoney(p.max_price_cents)}</td>
                <td className="max-sm:hidden!">{p.priority}</td>
                <td>{p.watchlists.length || <span className="text-xs text-amber-600 dark:text-amber-400">nog geen</span>}</td>
                <td onClick={(e) => e.stopPropagation()}>
                  {p.editable ? <button onClick={() => void toggleMonitored(p)} aria-pressed={p.is_monitored}
                    className={`relative h-5 w-9 rounded-full transition ${p.is_monitored ? "bg-blue-600" : "bg-zinc-300 dark:bg-zinc-700"}`}
                    aria-label={`${p.name} volgen`}>
                    <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition ${p.is_monitored ? "left-4" : "left-0.5"}`} />
                  </button> : <Badge tone={p.watchlists.some((w) => w.is_active) ? "green" : "gray"}>{p.watchlists.some((w) => w.is_active) ? "gevolgd" : "niet gevolgd"}</Badge>}
                </td>
                <td className="phone-corner" onClick={(e) => e.stopPropagation()}>
                  {p.editable && <button onClick={() => void remove(p)} className="p-1 text-zinc-500 hover:text-red-600" aria-label={`${p.name} verwijderen`}><Trash2 size={15} /></button>}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}

      {openId === "new" && ready && (
        <Modal title="Nieuw product" wide onClose={() => setOpenId(null)}>
          <ProductForm sets={sets} categories={categories} onCancel={() => setOpenId(null)}
            onSaved={(p) => { void reload(); setOpenId(p.id); setTab("shops"); }} />
        </Modal>
      )}
      {typeof openId === "number" && ready && openProduct && openProduct.id === openId && (
        <Modal title={openProduct.name} wide onClose={() => setOpenId(null)}>
          <div className="mb-4 flex gap-1 border-b border-zinc-200 dark:border-zinc-800" role="tablist">
            {([["details", "Gegevens"], ["shops", `Winkels (${openProduct.watchlists.length})`], ["identifiers", "Artikelnummers"]] as const).map(([k, label]) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === k ? "border-blue-600 font-medium text-blue-700 dark:text-blue-300" : "border-transparent text-zinc-500"}`}>
                {label}
              </button>
            ))}
            <div className="flex-1" />
            {openProduct.is_monitored ? <Badge tone="green">gevolgd</Badge> : <Badge>niet gevolgd</Badge>}
          </div>
          {tab === "details" && (
            <ProductForm key={openProduct.id} product={openProduct} sets={sets} categories={categories}
              onCancel={() => setOpenId(null)} onSaved={() => { void reload(); void reloadOpen(); setMsg(null); setOpenId(null); toast("Product opgeslagen."); }} />
          )}
          {tab === "shops" && <ShopLinks product={openProduct} shops={shops} onChange={() => { void reloadOpen(); void reload(); }} />}
          {tab === "identifiers" && <Identifiers product={openProduct} shops={shops} onChange={() => void reloadOpen()} />}
        </Modal>
      )}
      {showTypes && categories && (
        <Modal title="Producttypes" onClose={() => setShowTypes(false)}>
          <CategoryManager categories={categories} onChange={() => void reloadCats()} />
        </Modal>
      )}
    </div>
  );
}

function FromLink() {
  // Opened from the search window: another link starts the page afresh.
  return <Products key={useSearchParams().toString()} />;
}

export default function ProductsPage() {
  return <Suspense fallback={<Loading />}><FromLink /></Suspense>;
}
