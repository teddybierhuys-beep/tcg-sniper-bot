import {
  LayoutDashboard, Settings, Layers, Package, Store, Activity, CalendarDays, LineChart, History,
  Calculator, Radar, ShoppingCart, Network, Building2, Boxes, Wallet, ScrollText, Bot, Zap, Users, type LucideIcon,
} from "lucide-react";

export type NavItem = { label: string; href: string; icon: LucideIcon; built: boolean; phase: number };

// Pages appear as links only once they are built. The rest are listed as "coming".
export const NAV_ITEMS: NavItem[] = [
  { label: "Snel overzicht", href: "/simple", icon: Zap, built: true, phase: 9 },
  { label: "Overview", href: "/", icon: LayoutDashboard, built: true, phase: 1 },
  { label: "Set Manager", href: "/sets", icon: Layers, built: true, phase: 2 },
  { label: "Product Manager", href: "/products", icon: Package, built: true, phase: 2 },
  { label: "Shop Manager", href: "/shops", icon: Store, built: true, phase: 2 },
  { label: "Release Planner", href: "/releases", icon: CalendarDays, built: true, phase: 2 },
  { label: "Live Stock", href: "/stock", icon: Activity, built: true, phase: 3 },
  { label: "Market Intelligence", href: "/market", icon: LineChart, built: true, phase: 4 },
  { label: "Price History", href: "/prices", icon: History, built: true, phase: 4 },
  { label: "Profit Calculator", href: "/profit", icon: Calculator, built: true, phase: 4 },
  { label: "Opportunity Scanner", href: "/opportunities", icon: Radar, built: true, phase: 4 },
  { label: "Purchase Manager", href: "/purchases", icon: ShoppingCart, built: true, phase: 5 },
  { label: "Multi-Shop Acquisition", href: "/acquisition", icon: Network, built: true, phase: 5 },
  { label: "Wholesale Finder", href: "/wholesale", icon: Building2, built: true, phase: 5 },
  { label: "Inventory Manager", href: "/inventory", icon: Boxes, built: true, phase: 6 },
  { label: "Budget Manager", href: "/budget", icon: Wallet, built: true, phase: 6 },
  { label: "Deal History", href: "/deals", icon: ScrollText, built: true, phase: 6 },
  { label: "AI Analyst", href: "/analyst", icon: Bot, built: true, phase: 7 },
  { label: "Team & logins", href: "/team", icon: Users, built: true, phase: 9 },
  { label: "Settings", href: "/settings", icon: Settings, built: true, phase: 1 },
];

// Simple mode: only the everyday pages.
export const SIMPLE_NAV: NavItem[] = [
  { label: "Start", href: "/simple", icon: Zap, built: true, phase: 9 },
  { label: "Voorraad", href: "/inventory", icon: Boxes, built: true, phase: 6 },
  { label: "Mijn account", href: "/team", icon: Users, built: true, phase: 9 },
];
