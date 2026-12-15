"use client";

import {
  Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { formatMoney } from "@/lib/api";

const axis = { stroke: "var(--axis-text)", fontSize: 11, tickLine: false, axisLine: false } as const;
const tooltipStyle = {
  contentStyle: { borderRadius: 8, fontSize: 12, border: "1px solid var(--grid)" },
  labelStyle: { color: "#666" },
};
const shortDate = (d: string) => new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

export function StockChart({ data }: { data: { date: string; in_stock: number; observations: number }[] }) {
  const rows = data.map((d) => ({ ...d, pct: d.observations ? Math.round((d.in_stock / d.observations) * 100) : 0 }));
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={rows} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="date" tickFormatter={shortDate} {...axis} minTickGap={24} />
        <YAxis {...axis} unit="%" domain={[0, 100]} />
        <Tooltip {...tooltipStyle} labelFormatter={(l) => shortDate(String(l))}
          formatter={(v, _n, item) => [`${v}% (${item.payload.in_stock} of ${item.payload.observations} checks)`, "In stock"]} />
        <Line type="monotone" dataKey="pct" stroke="var(--series-1)" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function PriceChart({ data }: { data: { date: string; avg_price_cents: number; observations: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="date" tickFormatter={shortDate} {...axis} minTickGap={24} />
        <YAxis {...axis} tickFormatter={(v) => `€${Math.round(v / 100)}`} domain={["auto", "auto"]} />
        <Tooltip {...tooltipStyle} labelFormatter={(l) => shortDate(String(l))}
          formatter={(v, _n, item) => [`${formatMoney(Number(v))} (${item.payload.observations} prices)`, "Avg retail price"]} />
        <Line type="monotone" dataKey="avg_price_cents" stroke="var(--series-1)" strokeWidth={2} dot={false} activeDot={{ r: 4 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function ScanChart({ data }: { data: { date: string; success: number; error: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="date" tickFormatter={shortDate} {...axis} minTickGap={24} />
        <YAxis {...axis} allowDecimals={false} />
        <Tooltip {...tooltipStyle} labelFormatter={(l) => shortDate(String(l))} cursor={{ fill: "var(--grid)", opacity: 0.4 }} />
        <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v) => <span style={{ color: "var(--axis-text)" }}>{v}</span>} />
        <Bar dataKey="success" name="Successful scans" stackId="s" fill="var(--series-1)" isAnimationActive={false} />
        <Bar dataKey="error" name="Failed scans" stackId="s" fill="var(--series-2)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
