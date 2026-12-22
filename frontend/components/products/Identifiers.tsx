"use client";

import { useState } from "react";
import { Trash2 } from "lucide-react";
import { Alert, Badge, Button, Input, Select } from "@/components/ui";
import { api } from "@/lib/api";
import type { Product, Shop } from "@/lib/types";

const KIND_LABEL: Record<string, string> = { gtin: "EAN / GTIN", product_code: "Product code", shop_sku: "Shop article number" };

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
      setError(err instanceof Error ? err.message : "Could not add");
    }
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-zinc-500">
        Identifiers are how scanners recognise this exact product. EAN and product code are edited on the Details tab.
        Add each shop&apos;s own article number here, so a shop listing is matched with certainty.
      </p>
      <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
        {product.identifiers.map((i) => (
          <li key={i.id} className="flex items-center gap-2 py-2 text-sm">
            <Badge>{KIND_LABEL[i.kind] ?? i.kind}</Badge>
            <code className="font-mono">{i.value}</code>
            {i.shop_id && <span className="text-xs text-zinc-500">at {shopName(i.shop_id)}</span>}
            <div className="flex-1" />
            {i.kind === "shop_sku" && (product.editable || i.own) && (
              <button aria-label="Remove identifier" className="p-1 text-zinc-500 hover:text-red-600"
                onClick={async () => { await api(`/api/products/${product.id}/identifiers/${i.id}`, { method: "DELETE" }); onChange(); }}>
                <Trash2 size={15} />
              </button>
            )}
          </li>
        ))}
        {product.identifiers.length === 0 && <li className="py-2 text-sm text-zinc-500">No identifiers yet. Adding the EAN is strongly recommended.</li>}
      </ul>
      <form onSubmit={add} className="flex flex-wrap items-end gap-2">
        <div className="w-44"><Select aria-label="Shop" value={shopId} onChange={(e) => setShopId(e.target.value)} required>
          <option value="">Shop…</option>
          {shops.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select></div>
        <div className="w-48"><Input label="" aria-label="Article number" placeholder="Shop article number" value={value} onChange={(e) => setValue(e.target.value)} required /></div>
        <Button type="submit" variant="secondary">Add</Button>
      </form>
      {error && <Alert>{error}</Alert>}
    </div>
  );
}
