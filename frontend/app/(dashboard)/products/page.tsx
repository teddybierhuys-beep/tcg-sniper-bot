"use client";

import { useMemo, useState } from "react";
import { Plus, Settings2, Trash2 } from "lucide-react";
import { Modal } from "@/components/Modal";
import { ProductForm } from "@/components/products/ProductForm";
import { ShopLinks } from "@/components/products/ShopLinks";
import { Identifiers } from "@/components/products/Identifiers";
import { Alert, Badge, Button, DemoBadge, EmptyState, Input, PageHeader, Select, Table } from "@/components/ui";
import { api, formatMoney } from "@/lib/api";
import { LANGUAGES, type Category, type PokemonSet, type Product, type Shop } from "@/lib/types";
import { useAuth } from "@/components/AuthProvider";
import { useApi, useSettled } from "@/lib/useApi";

type Tab = "details" | "shops" | "identifiers";

function CategoryManager({ categories, onChange }: { categories: Category[]; onChange: () => void }) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="space-y-3">
      <ul className="flex flex-wrap gap-2">
        {categories.map((c) => (
          <li key={c.id} className="flex items-center gap-1 rounded-md border border-zinc-200 px-2 py-1 text-sm dark:border-zinc-700">
            {c.name}
            {!c.is_builtin && (
              <button aria-label={`Delete ${c.name}`} className="text-zinc-400 hover:text-red-600" onClick={async () => {
                try { await api(`/api/categories/${c.id}`, { method: "DELETE" }); setError(null); onChange(); }
                catch (e) { setError(e instanceof Error ? e.message : "Could not delete"); }
              }}><Trash2 size={13} /></button>
            )}
          </li>
        ))}
      </ul>
      <form className="flex gap-2" onSubmit={async (e) => {
        e.preventDefault();
        try { await api("/api/categories", { method: "POST", body: JSON.stringify({ name }) }); setName(""); setError(null); onChange(); }
        catch (err) { setError(err instanceof Error ? err.message : "Could not add"); }
      }}>
        <div className="flex-1"><Input label="" aria-label="New product type" placeholder="New product type, e.g. Premium figure collection" value={name} onChange={(e) => setName(e.target.value)} required /></div>
        <Button type="submit" variant="secondary">Add type</Button>
      </form>
      {error && <Alert>{error}</Alert>}
    </div>
  );
}

export default function ProductsPage() {
  const admin = Boolean(useAuth().status?.is_platform_admin);
  const [q, setQ] = useState("");
  const search = useSettled(q.trim());
  const [setFilter, setSetFilter] = useState("");
  const [catFilter, setCatFilter] = useState("");
  const [langFilter, setLangFilter] = useState("");
  const [monFilter, setMonFilter] = useState("");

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
  const { data: sets } = useApi<PokemonSet[]>("/api/sets");
  const { data: categories, reload: reloadCats } = useApi<Category[]>("/api/categories");
  const { data: shops } = useApi<Shop[]>("/api/shops");

  const [openId, setOpenId] = useState<number | "new" | null>(null);
  const [tab, setTab] = useState<Tab>("details");
  const [showTypes, setShowTypes] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const { data: openProduct, reload: reloadOpen } = useApi<Product>(typeof openId === "number" ? `/api/products/${openId}` : null);

  async function toggleMonitored(p: Product) {
    await api(`/api/products/${p.id}`, { method: "PATCH", body: JSON.stringify({ is_monitored: !p.is_monitored }) });
    void reload();
  }

  async function remove(p: Product) {
    if (!window.confirm(`Delete "${p.name}"?`)) return;
    try {
      await api(`/api/products/${p.id}`, { method: "DELETE" });
      setMsg(null);
      setOpenId(null);
      void reload();
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Could not delete");
    }
  }

  const ready = sets && categories && shops;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Product Manager"
        description="The exact products you care about. Each language and variant is a separate product, and the EAN is the most reliable way to identify one."
        actions={<>
          {admin && <Button variant="secondary" onClick={() => setShowTypes(true)} className="flex items-center gap-1.5"><Settings2 size={15} /> Product types</Button>}
          <Button onClick={() => { setOpenId("new"); setTab("details"); }} className="flex items-center gap-1.5" disabled={!ready}><Plus size={15} /> New product</Button>
        </>}
      />

      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <Input label="" aria-label="Search" placeholder="Name, EAN or describe it…" maxLength={100} value={q} onChange={(e) => setQ(e.target.value)} />
        <Select aria-label="Filter by set" value={setFilter} onChange={(e) => setSetFilter(e.target.value)}>
          <option value="">All sets</option>
          {sets?.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.language})</option>)}
        </Select>
        <Select aria-label="Filter by type" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
          <option value="">All types</option>
          {categories?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select aria-label="Filter by language" value={langFilter} onChange={(e) => setLangFilter(e.target.value)}>
          <option value="">All languages</option>
          {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
        </Select>
        <Select aria-label="Filter by monitoring" value={monFilter} onChange={(e) => setMonFilter(e.target.value)}>
          <option value="">Monitored or not</option>
          <option value="true">Monitored only</option>
          <option value="false">Not monitored</option>
        </Select>
      </div>

      {error && <Alert>{error}</Alert>}
      {msg && <Alert>{msg}</Alert>}
      {products && products.length === 0 && <EmptyState>
        No products match. {search ? "Try other words, such as the set, the Pokémon or the type of box, or click" : "Click"} “New product” to add one.
      </EmptyState>}
      {products && products.length > 0 && (
        <Table>
          <thead>
            <tr><th>Product</th><th>Set</th><th>Type</th><th>Lang</th><th>EAN</th><th className="text-right">Target / max</th><th>Prio</th><th>Shops</th><th>Monitor</th><th></th></tr>
          </thead>
          <tbody>
            {products.map((p) => (
              <tr key={p.id} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/40" onClick={() => { setOpenId(p.id); setTab("details"); }}>
                <td>
                  <div className="flex items-center gap-1.5 font-medium">{p.is_demo && <DemoBadge />}{p.name}{p.own && <Badge title="Added by you. Other businesses can’t see it.">own</Badge>}</div>
                  {p.variant && <div className="text-xs text-zinc-500">{p.variant}</div>}
                </td>
                <td className="text-xs">{p.set_code ?? "—"}</td>
                <td className="text-xs">{p.category_name ?? "—"}</td>
                <td>{p.language}</td>
                <td className="font-mono text-xs">{p.ean ? p.ean.replace(/^0+(?=\d{13})/, "") : <span className="font-sans text-amber-600 dark:text-amber-400">missing</span>}</td>
                <td className="whitespace-nowrap text-right tabular-nums">{formatMoney(p.target_price_cents)} / {formatMoney(p.max_price_cents)}</td>
                <td>{p.priority}</td>
                <td>{p.watchlists.length}</td>
                <td onClick={(e) => e.stopPropagation()}>
                  {p.editable ? <button onClick={() => void toggleMonitored(p)} aria-pressed={p.is_monitored}
                    className={`relative h-5 w-9 rounded-full transition ${p.is_monitored ? "bg-blue-600" : "bg-zinc-300 dark:bg-zinc-700"}`}
                    aria-label={`Monitor ${p.name}`}>
                    <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition ${p.is_monitored ? "left-4" : "left-0.5"}`} />
                  </button> : <Badge tone={p.watchlists.some((w) => w.is_active) ? "green" : "gray"}>{p.watchlists.some((w) => w.is_active) ? "following" : "not followed"}</Badge>}
                </td>
                <td onClick={(e) => e.stopPropagation()}>
                  {p.editable && <button onClick={() => void remove(p)} className="p-1 text-zinc-500 hover:text-red-600" aria-label={`Delete ${p.name}`}><Trash2 size={15} /></button>}
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}

      {openId === "new" && ready && (
        <Modal title="New product" wide onClose={() => setOpenId(null)}>
          <ProductForm sets={sets} categories={categories} onCancel={() => setOpenId(null)}
            onSaved={(p) => { void reload(); setOpenId(p.id); setTab("shops"); }} />
        </Modal>
      )}
      {typeof openId === "number" && ready && openProduct && openProduct.id === openId && (
        <Modal title={openProduct.name} wide onClose={() => setOpenId(null)}>
          <div className="mb-4 flex gap-1 border-b border-zinc-200 dark:border-zinc-800" role="tablist">
            {([["details", "Details"], ["shops", `Shops & links (${openProduct.watchlists.length})`], ["identifiers", "Identifiers"]] as const).map(([k, label]) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === k ? "border-blue-600 font-medium text-blue-700 dark:text-blue-300" : "border-transparent text-zinc-500"}`}>
                {label}
              </button>
            ))}
            <div className="flex-1" />
            {openProduct.is_monitored ? <Badge tone="green">monitored</Badge> : <Badge>not monitored</Badge>}
          </div>
          {tab === "details" && (
            <ProductForm key={openProduct.id} product={openProduct} sets={sets} categories={categories}
              onCancel={() => setOpenId(null)} onSaved={() => { void reload(); void reloadOpen(); setMsg(null); setOpenId(null); }} />
          )}
          {tab === "shops" && <ShopLinks product={openProduct} shops={shops} onChange={() => { void reloadOpen(); void reload(); }} />}
          {tab === "identifiers" && <Identifiers product={openProduct} shops={shops} onChange={() => void reloadOpen()} />}
        </Modal>
      )}
      {showTypes && categories && (
        <Modal title="Product types" onClose={() => setShowTypes(false)}>
          <CategoryManager categories={categories} onChange={() => void reloadCats()} />
        </Modal>
      )}
    </div>
  );
}
