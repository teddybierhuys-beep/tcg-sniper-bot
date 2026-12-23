"use client";

import { useState } from "react";
import { Trash2 } from "lucide-react";
import { Alert, Badge, Button, Input, Select } from "@/components/ui";
import { api } from "@/lib/api";
import type { Product, Shop } from "@/lib/types";
import { confirmAction } from "@/lib/feedback";

const KIND_LABEL: Record<string, string> = { gtin: "EAN / GTIN", product_code: "Productcode", shop_sku: "Artikelnummer winkel" };

export function Identifiers({ product, shops, onChange }: { product: Product; shops: Shop[]; onChange: () => void }) {
  const [shopId, setShopId] = useState("");
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const shopName = (id: number | null) => shops.find((s) => s.id === id)?.name;

  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api(`/api/products/${product.id}/identifiers`, {
        method: "POST", body: JSON.stringify({ kind: "shop_sku", value, shop_id: Number(shopId), verified: true }),
      });
      setValue(""); setShopId(""); setError(null);
      onChange();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Toevoegen is niet gelukt");
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-zinc-500">
        Aan deze nummers herkent de app precies dit product. EAN en productcode pas je aan bij Gegevens.
        Voeg hier het artikelnummer van een winkel toe, dan weet de app zeker dat het hetzelfde product is.
      </p>
      <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
        {product.identifiers.map((i) => (
          <li key={i.id} className="flex items-center gap-2 py-2 text-sm">
            <Badge>{KIND_LABEL[i.kind] ?? i.kind}</Badge>
            <code className="font-mono">{i.value}</code>
            {i.shop_id && <span className="text-xs text-zinc-500">bij {shopName(i.shop_id)}</span>}
            <div className="flex-1" />
            {i.kind === "shop_sku" && (product.editable || i.own) && (
              <button aria-label="Nummer verwijderen" className="p-1 text-zinc-500 hover:text-red-600"
                onClick={async () => { if (!(await confirmAction("Dit nummer bij het product weghalen?", { yes: "Weghalen" }))) return; await api(`/api/products/${product.id}/identifiers/${i.id}`, { method: "DELETE" }); onChange(); }}>
                <Trash2 size={15} />
              </button>
            )}
          </li>
        ))}
        {product.identifiers.length === 0 && <li className="py-2 text-sm text-zinc-500">Nog geen nummers. Voeg in elk geval de EAN toe.</li>}
      </ul>
      <form onSubmit={add} className="flex flex-wrap items-end gap-2">
        <div className="w-44"><Select aria-label="Winkel" value={shopId} onChange={(e) => setShopId(e.target.value)} required>
          <option value="">Winkel…</option>
          {shops.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select></div>
        <div className="w-48"><Input label="" aria-label="Artikelnummer" placeholder="Artikelnummer winkel" value={value} onChange={(e) => setValue(e.target.value)} required /></div>
        <Button type="submit" variant="secondary">Toevoegen</Button>
      </form>
      {error && <Alert>{error}</Alert>}
    </div>
  );
}
