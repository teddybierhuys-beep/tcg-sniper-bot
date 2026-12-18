"use client";

import { useState } from "react";
import { Alert, Badge, Button, PageHeader, Select, Table } from "@/components/ui";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";

type Customer = {
  id: number; name: string; owner: string | null; is_platform: boolean; plan: string; status: string; has_access: boolean;
  created_at: string; trial_ends_at: string | null; paid_until: string | null; users: number; purchases: number; sales: number;
  whatnot_connected: boolean; last_login_at: string | null; ai: { limit: number; used: number };
};

function d(iso: string | null) {
  return iso ? new Intl.DateTimeFormat("nl-NL", { dateStyle: "medium" }).format(new Date(iso)) : "—";
}

/** The app owner's overview of all businesses that use the app. Shows counts only, never their data. */
export default function AdminPage() {
  const { data, error, reload } = useApi<{ billing_enabled: boolean; workspaces: Customer[] }>("/api/admin/workspaces");
  const [msg, setMsg] = useState<{ kind: "error" | "success"; text: string } | null>(null);

  async function update(id: number, body: object, text: string) {
    setMsg(null);
    try {
      await api(`/api/admin/workspaces/${id}`, { method: "PUT", body: JSON.stringify(body) });
      await reload();
      setMsg({ kind: "success", text });
    } catch (e) {
      setMsg({ kind: "error", text: e instanceof Error ? e.message : "Er ging iets mis" });
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Klanten" description="Alle bedrijven die de app gebruiken. Je ziet alleen aantallen, niet hun gegevens." />
      {error && <Alert>{error}</Alert>}
      {msg && <Alert kind={msg.kind}>{msg.text}</Alert>}
      {data && !data.billing_enabled && <Alert kind="info">Betalen staat nog uit (geen MOLLIE_API_KEY): iedereen kan alles gebruiken.</Alert>}
      {data && (
        <Table>
          <thead><tr><th>Bedrijf</th><th>Abonnement</th><th>Sinds</th><th>Laatst ingelogd</th><th>Gebruik</th><th>Acties</th></tr></thead>
          <tbody>{data.workspaces.map((w) => (
            <tr key={w.id}>
              <td><div className="font-medium">{w.name} {w.is_platform && <Badge tone="blue">jij</Badge>}</div>
                <div className="text-xs text-zinc-500">{w.owner}</div></td>
              <td><Badge tone={w.has_access ? "green" : "red"}>{w.plan}</Badge>{w.status !== "active" && <> <Badge tone="amber">{w.status}</Badge></>}
                <div className="text-xs text-zinc-500">
                  {w.plan === "trial" && `proef tot ${d(w.trial_ends_at)}`}{w.paid_until && `betaald tot ${d(w.paid_until)}`}
                </div></td>
              <td>{d(w.created_at)}</td>
              <td>{d(w.last_login_at)}</td>
              <td className="text-xs">{w.users} login(s) · {w.purchases} inkopen · {w.sales} verkopen{w.whatnot_connected && " · Whatnot"}
                <div>AI: {w.ai.limit < 0 ? `${w.ai.used} (onbeperkt)` : `${w.ai.used}/${w.ai.limit}`}</div></td>
              <td>{!w.is_platform && (
                <div className="flex flex-wrap items-center gap-2">
                  <Select aria-label="Abonnement" value={w.plan} onChange={(e) => void update(w.id, { plan: e.target.value }, `${w.name}: abonnement aangepast.`)}>
                    <option value="trial">trial</option><option value="basic">basic</option><option value="pro">pro</option><option value="free">gratis</option>
                  </Select>
                  <Button variant="secondary" onClick={() => void update(w.id, { extend_trial_days: 14 }, `${w.name}: 14 dagen extra proef.`)}>+14 dagen</Button>
                </div>)}</td>
            </tr>))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
