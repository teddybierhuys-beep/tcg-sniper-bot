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

export type PricePoint = {
  date: string; avg_sale_cents: number | null; median_sale_cents: number | null;
  lowest_listing_cents: number | null; lowest_retail_cents: number | null;
  sales: number; listings: number; retail_observations: number;
};

const PRICE_SERIES = [
  { key: "median_sale_cents", name: "Median sale price", color: "var(--series-1)" },
  { key: "avg_sale_cents", name: "Average sale price", color: "var(--series-3)" },
  { key: "lowest_listing_cents", name: "Lowest listing (asking)", color: "var(--series-2)" },
  { key: "lowest_retail_cents", name: "Lowest shop price", color: "var(--series-4)" },
] as const;

export function PriceHistoryChart({ data }: { data: PricePoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={320}>
      <LineChart data={data} margin={{ top: 8, right: 8, left: 4, bottom: 0 }}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="date" tickFormatter={shortDate} {...axis} minTickGap={24} />
        <YAxis {...axis} tickFormatter={(v) => `€${Math.round(v / 100)}`} allowDecimals={false}
          domain={[(min: number) => Math.max(0, Math.floor((min * 0.9) / 100) * 100), (max: number) => Math.ceil((max * 1.1) / 100) * 100]} />
        <Tooltip {...tooltipStyle} labelFormatter={(l) => shortDate(String(l))}
          formatter={(v, n) => [formatMoney(Number(v)), n]} />
        <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v) => <span style={{ color: "var(--axis-text)" }}>{v}</span>} />
        {PRICE_SERIES.map((s) => (
          <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color} strokeWidth={2}
            dot={{ r: 2 }} activeDot={{ r: 4 }} connectNulls />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

export type MonthRow = { month: string; spent_cents: number; revenue_cents: number; realized_profit_cents: number };
const monthLabel = (m: string) => new Date(`${m}-01T00:00:00`).toLocaleDateString("en-GB", { month: "short", year: "2-digit" });

export function MonthlyChart({ data }: { data: MonthRow[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 4, bottom: 0 }} barGap={2}>
        <CartesianGrid stroke="var(--grid)" vertical={false} />
        <XAxis dataKey="month" tickFormatter={monthLabel} {...axis} />
        <YAxis {...axis} tickFormatter={(v) => `€${Math.round(v / 100)}`} />
        <Tooltip {...tooltipStyle} labelFormatter={(l) => monthLabel(String(l))} cursor={{ fill: "var(--grid)", opacity: 0.4 }}
          formatter={(v, n) => [formatMoney(Number(v)), n]} />
        <Legend wrapperStyle={{ fontSize: 12 }} formatter={(v) => <span style={{ color: "var(--axis-text)" }}>{v}</span>} />
        <Bar dataKey="spent_cents" name="Spent on purchases" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
        <Bar dataKey="revenue_cents" name="Sales revenue" fill="var(--series-2)" radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
      </BarChart>
    </ResponsiveContainer>
  );
}
