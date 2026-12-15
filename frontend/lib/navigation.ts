import {
  LayoutDashboard, Settings, Layers, Package, Store, Activity, CalendarDays, LineChart, History,
  Calculator, Radar, ShoppingCart, Network, Building2, Boxes, Wallet, ScrollText, Bot, type LucideIcon,
} from "lucide-react";

export type NavItem = { label: string; href: string; icon: LucideIcon; built: boolean; phase: number };

// Pages appear as links only once they are built. The rest are listed as "coming".
export const NAV_ITEMS: NavItem[] = [
  { label: "Overview", href: "/", icon: LayoutDashboard, built: true, phase: 1 },
  { label: "Set Manager", href: "/sets", icon: Layers, built: false, phase: 2 },
  { label: "Product Manager", href: "/products", icon: Package, built: false, phase: 2 },
  { label: "Shop Manager", href: "/shops", icon: Store, built: false, phase: 2 },
  { label: "Release Planner", href: "/releases", icon: CalendarDays, built: false, phase: 2 },
  { label: "Live Stock", href: "/stock", icon: Activity, built: false, phase: 3 },
  { label: "Market Intelligence", href: "/market", icon: LineChart, built: false, phase: 4 },
  { label: "Price History", href: "/prices", icon: History, built: false, phase: 4 },
  { label: "Profit Calculator", href: "/profit", icon: Calculator, built: false, phase: 4 },
  { label: "Opportunity Scanner", href: "/opportunities", icon: Radar, built: false, phase: 4 },
  { label: "Purchase Manager", href: "/purchases", icon: ShoppingCart, built: false, phase: 5 },
  { label: "Multi-Shop Acquisition", href: "/acquisition", icon: Network, built: false, phase: 5 },
  { label: "Wholesale Finder", href: "/wholesale", icon: Building2, built: false, phase: 5 },
  { label: "Inventory Manager", href: "/inventory", icon: Boxes, built: false, phase: 6 },
  { label: "Budget Manager", href: "/budget", icon: Wallet, built: false, phase: 6 },
  { label: "Deal History", href: "/deals", icon: ScrollText, built: false, phase: 6 },
  { label: "AI Analyst", href: "/analyst", icon: Bot, built: false, phase: 7 },
  { label: "Settings", href: "/settings", icon: Settings, built: true, phase: 1 },
];
