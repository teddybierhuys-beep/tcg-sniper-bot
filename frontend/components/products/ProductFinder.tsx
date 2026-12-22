"use client";

import { useState } from "react";
import { ExternalLink, Search } from "lucide-react";
import { Alert, Badge, Card, DemoBadge, EmptyState, Input } from "@/components/ui";
import { formatMoney, timeAgo } from "@/lib/api";
import type { SearchResult } from "@/lib/types";
import { useApi, useSettled } from "@/lib/useApi";

const EXAMPLES = ["blikje met de vuurdraak", "doos met 36 pakjes", "trainer box van Eevee"];
const STOCK: Record<string, string> = { in_stock: "op voorraad", preorder: "pre-order", out_of_stock: "uitverkocht" };

const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();

function Found({ product: p }: { product: SearchResult["products"][number] }) {
  const why = p.matched.filter((m) => !same(m.word, m.found));
  return (
    <li className="space-y-1.5 py-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {p.is_demo && <DemoBadge />}
        <span className="font-medium">{p.name}</span>
        <Badge tone={p.strong ? "green" : "amber"}>{p.strong ? "past goed" : "kan kloppen"}</Badge>
      </div>
      <div className="text-xs text-zinc-500">
        {[p.set_name, p.category_name, p.variant, p.language].filter(Boolean).join(" · ")}
      </div>
      {why.length > 0 && (
        <div className="text-xs text-zinc-500">Gevonden door: {why.map((m) => `“${m.word}” = ${m.found}`).join(", ")}</div>
      )}
      {p.shops.length > 0 ? (
        <ul className="flex flex-wrap gap-2 pt-1 text-sm">
          {p.shops.map((s) => {
            const text = [s.shop, s.price_cents !== null && formatMoney(s.price_cents), s.status && STOCK[s.status], s.seen_at && timeAgo(s.seen_at)].filter(Boolean).join(" · ");
            return (
              <li key={s.shop}>
                {s.url ? (
                  <a href={s.url} target="_blank" rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-md border border-zinc-300 px-3 py-2 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">
                    {text} <ExternalLink size={13} aria-hidden />
                  </a>
                ) : <Badge>{text}</Badge>}
              </li>
            );
          })}
        </ul>
      ) : <div className="text-xs text-zinc-500">Je volgt dit product nog niet bij een winkel.</div>}
    </li>
  );
}

/** Search box where someone describes a product in their own words. renderPage shows a shop page that isn't followed yet. */
export function ProductFinder({ renderPage }: { renderPage: (page: SearchResult["pages"][number]) => React.ReactNode }) {
  const [q, setQ] = useState("");
  const search = useSettled(q.trim());
  const ask = search.length >= 2 && q.trim().length >= 2;
  const { data, error } = useApi<SearchResult>(ask ? `/api/search?q=${encodeURIComponent(search)}` : null);
  const nothing = data && data.products.length === 0 && data.pages.length === 0;

  return (
    <Card title="Product zoeken" subtitle="Weet je de naam niet precies? Omschrijf het in je eigen woorden. Typfouten zijn niet erg."
      action={<Search size={18} className="text-zinc-400" aria-hidden />}>
      <Input label="" type="search" aria-label="Omschrijf het product" placeholder="Bijv. blikje met de vuurdraak" maxLength={200}
        value={q} onChange={(e) => setQ(e.target.value)} />
      {!ask && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
          Probeer:
          {EXAMPLES.map((x) => (
            <button key={x} type="button" onClick={() => setQ(x)}
              className="rounded-full border border-zinc-300 px-3 py-1.5 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">{x}</button>
          ))}
        </div>
      )}
      {ask && error && <div className="mt-3"><Alert>{error}</Alert></div>}
      {ask && data && (
        <div aria-live="polite">
          {data.missing.length > 0 && (
            <p className="mt-3 text-sm text-zinc-500">Er staat nog niets van {data.missing.join(" en ")} in je productlijst.</p>
          )}
          {data.unknown.length > 0 && !nothing && (
            <p className="mt-3 text-xs text-zinc-500">Hier kon de app niet op zoeken: {data.unknown.map((w) => `“${w}”`).join(", ")}.</p>
          )}
          {nothing && data.missing.length === 0 && (
            <EmptyState>Niets gevonden. Noem bijvoorbeeld de set, de Pokémon op de verpakking of het soort doos.</EmptyState>
          )}
          {data.products.length > 0 && (
            <ul className="mt-1 divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.products.map((p) => <Found key={p.id} product={p} />)}
            </ul>
          )}
          {data.total > data.products.length && (
            <p className="pt-2 text-xs text-zinc-500">
              En nog {data.total - data.products.length} andere. Voeg een woord toe om preciezer te zoeken.
            </p>
          )}
          {data.pages.length > 0 && (
            <div className="mt-4">
              <h3 className="text-xs font-semibold text-zinc-500">Bij winkels gezien, nog niet gevolgd</h3>
              <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">{data.pages.map(renderPage)}</ul>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
