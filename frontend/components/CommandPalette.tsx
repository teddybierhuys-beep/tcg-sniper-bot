"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Building2, Layers, Package, Plus, Search, Store, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { matches } from "@/lib/list";
import { pagesFor } from "@/lib/navigation";
import type { PokemonSet, Product, Shop } from "@/lib/types";

type Item = { key: string; label: string; sub: string; href: string; icon: LucideIcon; words?: string };
type Lists = { products: Product[]; sets: PokemonSet[]; shops: Shop[] };

const MAX = 12;
// Other words people may type for a page.
const WORDS: Record<string, string> = {
  "/": "dashboard start home", "/inventory": "stock verkopen verkocht winst lots", "/stock": "restock meldingen winkelvoorraad", "/profit": "calculator marge",
  "/platformen": "ebay whatnot cardmarket vinted commissie kosten", "/settings": "thema wachtwoord telegram tweestap kosten", "/team": "account collega login telegram",
  "/purchases": "bestellingen orders kopen", "/budget": "geld limiet maand", "/deals": "geschiedenis overgeslagen", "/wholesale": "leverancier offerte groothandel",
  "/abonnement": "betalen factuur opzeggen prijs", "/feedback": "contact vraag idee probleem", "/market": "cardmarket ebay verkocht", "/prices": "grafiek geschiedenis",
};

/** Search the whole app from one place: pages, products, sets, shops and the things you do most. */
export function CommandPalette({ simple, admin, onClose }: { simple: boolean; admin: boolean; onClose: () => void }) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const [lists, setLists] = useState<Lists>({ products: [], sets: [], shops: [] });

  useEffect(() => {
    dialog.current?.showModal();
    // Searching pages keeps working when a list can't be loaded.
    const load = <K extends keyof Lists>(key: K) => api<Lists[K]>(`/api/${key}`).then((v) => setLists((old) => ({ ...old, [key]: v }))).catch(() => undefined);
    void load("products");
    if (!simple) { void load("sets"); void load("shops"); }
  }, [simple]);

  const items = useMemo<Item[]>(() => {
    const actions: Item[] = [
      { key: "a0", label: "Product volgen", sub: "Actie", href: "/volgen", icon: Plus, words: "toevoegen nieuw link voorraad scannen melding" },
      { key: "a1", label: "Voorraad toevoegen", sub: "Actie", href: "/inventory?nieuw=1", icon: Plus, words: "inkoop gekocht" },
      ...(simple ? [] : [
        { key: "a2", label: "Product zelf invullen", sub: "Actie", href: "/products?nieuw=1", icon: Plus, words: "nieuw toevoegen ean" },
        { key: "a3", label: "Aankoop klaarzetten", sub: "Actie", href: "/purchases?nieuw=1", icon: Plus, words: "kopen bestellen" },
        { key: "a4", label: "Beslissing vastleggen", sub: "Actie", href: "/deals?nieuw=1", icon: Plus, words: "overslaan" },
        { key: "a5", label: "Groothandel toevoegen", sub: "Actie", href: "/wholesale?nieuw=1", icon: Building2, words: "leverancier" },
      ]),
    ];
    const pages = pagesFor(simple, admin).map((p) => ({ key: p.href, label: p.label, sub: "Pagina", href: p.href, icon: p.icon, words: WORDS[p.href] }));
    const products = lists.products.map((p) => ({ key: `p${p.id}`, label: p.name, icon: Package,
      sub: ["Product", p.language, p.set_code].filter(Boolean).join(" · "), words: [p.ean, p.product_code, p.variant, p.set_name, p.category_name].filter(Boolean).join(" "),
      href: simple ? `/inventory?zoek=${encodeURIComponent(p.name)}` : `/products?open=${p.id}` }));
    const sets = lists.sets.map((s) => ({ key: `s${s.id}`, label: s.name, sub: `Set · ${s.code} · ${s.language}`, href: `/sets?open=${s.id}`, icon: Layers }));
    const shops = lists.shops.map((s) => ({ key: `w${s.id}`, label: s.name, sub: "Winkel", href: `/shops?zoek=${encodeURIComponent(s.name)}`, icon: Store }));
    return [...pages, ...actions, ...products, ...sets, ...shops];
  }, [lists, simple, admin]);

  const found = query.trim() ? items.filter((i) => matches(query, i.label, i.sub, i.words)) : items.slice(0, MAX);
  const shown = found.slice(0, MAX);
  const current = Math.min(active, shown.length - 1);
  const go = (item: Item | undefined) => { if (!item) return; onClose(); router.push(item.href); };

  return (
    <dialog ref={dialog} aria-label="Snel zoeken" onCancel={(e) => { e.preventDefault(); onClose(); }}
      onMouseDown={(e) => { if (e.target === dialog.current) onClose(); }}
      className="mx-auto mt-[8vh] w-[calc(100%-1rem)] max-w-xl rounded-xl border border-zinc-200 bg-white p-0 text-zinc-900 shadow-2xl backdrop:bg-black/50 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100">
      <div className="flex items-center gap-2 border-b border-zinc-200 px-4 dark:border-zinc-800">
        <Search size={17} aria-hidden className="shrink-0 text-zinc-400" />
        <input autoFocus value={query} maxLength={100} placeholder="Zoek een pagina, product, set of winkel…" aria-label="Snel zoeken"
          role="combobox" aria-expanded aria-controls="lt-found" aria-activedescendant={shown[current] ? `lt-found-${current}` : undefined}
          onChange={(e) => { setQuery(e.target.value); setActive(0); }}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown") { e.preventDefault(); setActive(Math.min(current + 1, shown.length - 1)); }
            if (e.key === "ArrowUp") { e.preventDefault(); setActive(Math.max(current - 1, 0)); }
            if (e.key === "Enter") { e.preventDefault(); go(shown[current]); }
          }}
          className="h-12 w-full bg-transparent text-base outline-none!" />
        <button type="button" onClick={onClose} className="shrink-0 rounded border border-zinc-300 px-1.5 py-0.5 text-[11px] text-zinc-500 dark:border-zinc-700">Esc</button>
      </div>
      <ul id="lt-found" role="listbox" aria-label="Gevonden" className="max-h-[60vh] overflow-y-auto p-2">
        {shown.map((item, i) => (
          <li key={item.key} id={`lt-found-${i}`} role="option" aria-selected={i === current} onMouseMove={() => setActive(i)} onClick={() => go(item)}
            className={`flex cursor-pointer items-center gap-3 rounded-md px-3 py-2.5 text-sm ${i === current ? "bg-blue-50 dark:bg-blue-950/60" : ""}`}>
            <item.icon size={16} aria-hidden className="shrink-0 text-zinc-500" />
            <span className="min-w-0 flex-1 truncate">{item.label}</span>
            <span className="shrink-0 text-xs text-zinc-500">{item.sub}</span>
          </li>
        ))}
        {!shown.length && <li className="px-3 py-6 text-center text-sm text-zinc-500">Niets gevonden. Probeer een ander woord.</li>}
      </ul>
      {found.length > MAX && query.trim() && <p className="border-t border-zinc-200 px-4 py-2 text-xs text-zinc-500 dark:border-zinc-800">Nog {found.length - MAX} meer. Typ verder om te kiezen.</p>}
    </dialog>
  );
}
