"use client";

import { useState } from "react";
import { Search } from "lucide-react";
import { Alert, Badge, Button, Checkbox, Input, Select, Textarea, FormActions } from "@/components/ui";
import { api, centsToEuros, eurosToCents, categoryLabel, formatMoney } from "@/lib/api";
import { LANGUAGES, type Category, type MatchResult, type PokemonSet, type Product } from "@/lib/types";

type F = Record<
  "name" | "set_id" | "category_id" | "language" | "variant" | "image_url" | "release_date" | "target" | "max" |
  "resale" | "desired_quantity" | "max_quantity" | "priority" | "notes" | "ean" | "product_code", string
> & { is_monitored: boolean; monitor_on_release: boolean };

const LAST_LANGUAGE = "lt-last-language";
function lastLanguage(): string {
  try { return localStorage.getItem(LAST_LANGUAGE) ?? "EN"; } catch { return "EN"; }
}

/** The last digit of a barcode is a check on the others, so a typing mistake can be seen. */
function eanProblem(ean: string): string | null {
  const digits = ean.replace(/\s/g, "");
  if (!digits) return null;
  if (!/^\d+$/.test(digits)) return "Een EAN bestaat alleen uit cijfers.";
  if (![8, 12, 13, 14].includes(digits.length)) return `Een EAN heeft meestal 13 cijfers, dit zijn er ${digits.length}.`;
  const sum = [...digits].reverse().slice(1).reduce((total, d, i) => total + Number(d) * (i % 2 === 0 ? 3 : 1), 0);
  return (10 - (sum % 10)) % 10 === Number(digits[digits.length - 1]) ? null : "Deze EAN klopt niet helemaal. Kijk de cijfers nog eens na.";
}

function toForm(p?: Product): F {
  return {
    name: p?.name ?? "", set_id: p?.set_id?.toString() ?? "", category_id: p?.category_id?.toString() ?? "",
    language: p?.language ?? lastLanguage(), variant: p?.variant ?? "", image_url: p?.image_url ?? "",
    release_date: p?.release_date ?? "", target: centsToEuros(p?.target_price_cents), max: centsToEuros(p?.max_price_cents),
    resale: centsToEuros(p?.expected_resale_cents), desired_quantity: p?.desired_quantity?.toString() ?? "",
    max_quantity: p?.max_quantity?.toString() ?? "", priority: (p?.priority ?? 3).toString(), notes: p?.notes ?? "",
    ean: p?.ean ?? "", product_code: p?.product_code ?? "",
    is_monitored: p?.is_monitored ?? true, monitor_on_release: p?.monitor_on_release ?? false,
  };
}

const intOrNull = (s: string) => (s.trim() === "" ? null : Number(s));

export function ProductForm({ product, sets, categories, onSaved, onCancel }: {
  product?: Product; sets: PokemonSet[]; categories: Category[];
  onSaved: (p: Product) => void; onCancel: () => void;
}) {
  const [f, setF] = useState<F>(toForm(product));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [matches, setMatches] = useState<MatchResult[] | null>(null);
  const set = (k: keyof F) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF({ ...f, [k]: e.target.value });

  async function checkDuplicates() {
    setError(null);
    const chosenSet = sets.find((s) => s.id === Number(f.set_id));
    const r = await api<MatchResult[]>("/api/products/match", {
      method: "POST",
      body: JSON.stringify({ gtin: f.ean || null, product_code: f.product_code || null, name: f.name || null,
        set_code: chosenSet?.code ?? null, language: f.language, variant: f.variant || null }),
    });
    setMatches(r.filter((m) => m.product_id !== product?.id));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const money = { target: eurosToCents(f.target), max: eurosToCents(f.max), resale: eurosToCents(f.resale) };
    if (Object.values(money).some((v) => Number.isNaN(v))) {
      setError("Vul prijzen in zoals 54,99");
      return;
    }
    if (money.target && money.max && money.target > money.max) {
      setError("Je doelprijs is hoger dan je maximumprijs. Draai ze om of pas er een aan.");
      return;
    }
    setBusy(true);
    try {
      const body = {
        name: f.name, set_id: intOrNull(f.set_id), category_id: intOrNull(f.category_id), language: f.language,
        variant: f.variant || null, image_url: f.image_url || null, release_date: f.release_date || null,
        target_price_cents: money.target, max_price_cents: money.max, expected_resale_cents: money.resale,
        desired_quantity: intOrNull(f.desired_quantity), max_quantity: intOrNull(f.max_quantity),
        priority: Number(f.priority), is_monitored: f.is_monitored, monitor_on_release: f.monitor_on_release,
        notes: f.notes || null, ean: f.ean || null, product_code: f.product_code || null,
      };
      const saved = await api<Product>(product ? `/api/products/${product.id}` : "/api/products", {
        method: product ? "PUT" : "POST", body: JSON.stringify(body),
      });
      if (!product) try { localStorage.setItem(LAST_LANGUAGE, f.language); } catch { /* private mode */ }
      onSaved(saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Opslaan is niet gelukt");
    } finally {
      setBusy(false);
    }
  }

  // A product that everyone shares: a customer sets their own targets and notes, the rest is fixed.
  const fixed = product !== undefined && !product.editable;

  return (
    <form onSubmit={submit} className="space-y-4">
      {fixed && <Alert kind="info">Dit product is van alle bedrijven samen, dus naam, set en EAN staan vast. Je doelprijzen, aantallen en notities hieronder ziet alleen jij.</Alert>}
      <fieldset disabled={fixed} className="space-y-3 disabled:opacity-60">
        <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-zinc-500">Product</legend>
        <Input label="Productnaam" value={f.name} onChange={set("name")} required placeholder="Bijv. Prismatic Evolutions Elite Trainer Box" />
        <div className="grid gap-3 sm:grid-cols-3">
          <Select label="Set" value={f.set_id} onChange={(e) => {
            // A set has one language and a release date: fill those in, unless something else was typed.
            const chosen = sets.find((s) => String(s.id) === e.target.value);
            setF({ ...f, set_id: e.target.value, language: chosen && !product ? chosen.language : f.language, release_date: f.release_date || (chosen?.release_date ?? "") });
          }}>
            <option value="">Geen set</option>
            {sets.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code} · {s.language})</option>)}
          </Select>
          <Select label="Producttype" value={f.category_id} onChange={set("category_id")}>
            <option value="">Kies…</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{categoryLabel(c.name)}</option>)}
          </Select>
          <Select label="Taal" value={f.language} onChange={set("language")}>
            {LANGUAGES.map((l) => <option key={l}>{l}</option>)}
          </Select>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Input label="Variant (mag leeg)" value={f.variant} onChange={set("variant")} placeholder="Bijv. Pokémon Center exclusive" />
          <Input label="Releasedatum" type="date" value={f.release_date} onChange={set("release_date")} />
          <Input label="Link naar foto (mag leeg)" type="url" value={f.image_url} onChange={set("image_url")} />
        </div>
      </fieldset>

      <fieldset disabled={fixed} className="space-y-3 disabled:opacity-60">
        <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-zinc-500">Herkenning</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="EAN / GTIN" value={f.ean} onChange={set("ean")} inputMode="numeric" placeholder="Barcode van 13 cijfers" hint={eanProblem(f.ean) ?? undefined} />
          <Input label="Officiële productcode" value={f.product_code} onChange={set("product_code")} />
        </div>
        <div className="flex items-center gap-3">
          <Button type="button" variant="secondary" onClick={() => void checkDuplicates()} className="flex items-center gap-1.5">
            <Search size={14} /> Bestaat het al?
          </Button>
          <span className="text-xs text-zinc-500">Zoekt eerst op EAN, dan op productcode en dan op set en naam.</span>
        </div>
        {matches && (matches.length === 0 ? (
          <Alert kind="success">Dit product staat er nog niet in. Je kunt het toevoegen.</Alert>
        ) : (
          <div className="space-y-1 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-900 dark:bg-amber-950/40">
            <div className="font-medium">Dit lijkt op:</div>
            {matches.map((m) => (
              <div key={m.product_id} className="flex flex-wrap items-center gap-2">
                <Badge tone={m.confidence === "suggestion" ? "amber" : "red"}>{m.confidence === "suggestion" ? "lijkt erop" : "zelfde"}</Badge>
                <span>{m.product_name}</span>
                <span className="text-xs text-zinc-500">{m.reason}</span>
              </div>
            ))}
          </div>
        ))}
      </fieldset>

      <fieldset className="space-y-3">
        <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-zinc-500">Jouw doelen</legend>
        <div className="grid gap-3 sm:grid-cols-3">
          <Input label="Doelprijs (€)" value={f.target} onChange={set("target")} inputMode="decimal" placeholder="49,99" />
          <Input label="Maximumprijs (€)" value={f.max} onChange={set("max")} inputMode="decimal" />
          <Input label="Verwachte verkoopprijs (€)" value={f.resale} onChange={set("resale")} inputMode="decimal" />
        </div>
        {(eurosToCents(f.max) ?? 0) > 0 && (eurosToCents(f.resale) ?? 0) > 0 && (
          <p className="text-xs text-zinc-500" role="status">Bij je maximumprijs blijft er vóór verkoopkosten {formatMoney(eurosToCents(f.resale)! - eurosToCents(f.max)!)} per stuk over.</p>
        )}
        <div className="grid gap-3 sm:grid-cols-3">
          <Input label="Gewenst aantal" type="number" min={0} value={f.desired_quantity} onChange={set("desired_quantity")} />
          <Input label="Maximum aantal" type="number" min={0} value={f.max_quantity} onChange={set("max_quantity")} />
          <Select label="Prioriteit" disabled={fixed} value={f.priority} onChange={set("priority")}>
            <option value="1">1 · Hoogste</option><option value="2">2 · Hoog</option><option value="3">3 · Normaal</option>
            <option value="4">4 · Laag</option><option value="5">5 · Laagste</option>
          </Select>
        </div>
        <p className="text-xs text-zinc-500">De verwachte verkoopprijs is je eigen schatting. Echte verkoopprijzen staan bij Marktprijzen.</p>
      </fieldset>

      {!fixed && <fieldset className="space-y-2">
        <legend className="mb-1 text-xs font-semibold uppercase tracking-wide text-zinc-500">Volgen</legend>
        <Checkbox label="Dit product nu volgen" checked={f.is_monitored} onChange={(e) => setF({ ...f, is_monitored: e.target.checked })} />
        <Checkbox label="Automatisch gaan volgen rond de release van de set"
          hint="Gaat aan op de dag voor de release, of op het moment dat je in de Releaseplanner kiest."
          checked={f.monitor_on_release} onChange={(e) => setF({ ...f, monitor_on_release: e.target.checked })} />
      </fieldset>}

      <Textarea label="Notities" maxLength={5000} value={f.notes} onChange={set("notes")} />
      {error && <Alert>{error}</Alert>}
      <FormActions>
        <Button type="button" variant="secondary" onClick={onCancel}>Annuleren</Button>
        <Button type="submit" disabled={busy}>{busy ? "Opslaan…" : "Product opslaan"}</Button>
      </FormActions>
    </form>
  );
}
