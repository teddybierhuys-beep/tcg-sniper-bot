import {
  LayoutDashboard, Settings, Layers, Package, Store, Activity, CalendarDays, LineChart, History,
  Calculator, Radar, ShoppingCart, Network, Building2, Boxes, Wallet, ScrollText, Bot, Zap, Users, Percent, CreditCard,
  ShieldCheck, MessageSquare, type LucideIcon,
} from "lucide-react";

// adminOnly: only for the app owner's own business; customerOnly: only for businesses that pay.
export type NavItem = {
  label: string; href: string; icon: LucideIcon; built: boolean; phase: number; adminOnly?: boolean; customerOnly?: boolean;
};

// Full mode: everyday pages stay on top, the rest sits in groups that open one at a time.
export type NavGroup = { title: string; icon: LucideIcon; items: NavItem[] };

// Pages appear as links only once they are built.
export const NAV_TOP: NavItem[] = [
  { label: "Snel overzicht", href: "/simple", icon: Zap, built: true, phase: 9 },
  { label: "Overview", href: "/", icon: LayoutDashboard, built: true, phase: 1 },
];

export const NAV_GROUPS: NavGroup[] = [
  {
    title: "Producten en winkels", icon: Package,
    items: [
      { label: "Product Manager", href: "/products", icon: Package, built: true, phase: 2 },
      { label: "Set Manager", href: "/sets", icon: Layers, built: true, phase: 2 },
      { label: "Shop Manager", href: "/shops", icon: Store, built: true, phase: 2 },
      { label: "Release Planner", href: "/releases", icon: CalendarDays, built: true, phase: 2 },
    ],
  },
  {
    title: "Inkopen", icon: ShoppingCart,
    items: [
      { label: "Live Stock", href: "/stock", icon: Activity, built: true, phase: 3 },
      { label: "Opportunity Scanner", href: "/opportunities", icon: Radar, built: true, phase: 4 },
      { label: "Purchase Manager", href: "/purchases", icon: ShoppingCart, built: true, phase: 5 },
      { label: "Multi-Shop Acquisition", href: "/acquisition", icon: Network, built: true, phase: 5 },
      { label: "Wholesale Finder", href: "/wholesale", icon: Building2, built: true, phase: 5 },
      { label: "Budget Manager", href: "/budget", icon: Wallet, built: true, phase: 6 },
    ],
  },
  {
    title: "Voorraad en verkoop", icon: Boxes,
    items: [
      { label: "Inventory Manager", href: "/inventory", icon: Boxes, built: true, phase: 6 },
      { label: "Verkoopplatformen", href: "/platformen", icon: Percent, built: true, phase: 10 },
      { label: "Deal History", href: "/deals", icon: ScrollText, built: true, phase: 6 },
    ],
  },
  {
    title: "Prijzen en winst", icon: LineChart,
    items: [
      { label: "Market Intelligence", href: "/market", icon: LineChart, built: true, phase: 4 },
      { label: "Price History", href: "/prices", icon: History, built: true, phase: 4 },
      { label: "Profit Calculator", href: "/profit", icon: Calculator, built: true, phase: 4 },
      { label: "AI Analyst", href: "/analyst", icon: Bot, built: true, phase: 7 },
    ],
  },
  {
    title: "Account", icon: Settings,
    items: [
      { label: "Team & logins", href: "/team", icon: Users, built: true, phase: 9 },
      { label: "Abonnement", href: "/abonnement", icon: CreditCard, built: true, phase: 10, customerOnly: true },
      { label: "Feedback geven", href: "/feedback", icon: MessageSquare, built: true, phase: 10, customerOnly: true },
      { label: "Klanten (beheer)", href: "/beheer", icon: ShieldCheck, built: true, phase: 10, adminOnly: true },
      { label: "Settings", href: "/settings", icon: Settings, built: true, phase: 1 },
    ],
  },
];

// Simple mode: only the everyday pages.
export const SIMPLE_NAV: NavItem[] = [
  { label: "Start", href: "/simple", icon: Zap, built: true, phase: 9 },
  { label: "Voorraad", href: "/inventory", icon: Boxes, built: true, phase: 6 },
  { label: "Waar verkopen?", href: "/platformen", icon: Percent, built: true, phase: 10 },
  { label: "Mijn account", href: "/team", icon: Users, built: true, phase: 9 },
  { label: "Abonnement", href: "/abonnement", icon: CreditCard, built: true, phase: 10, customerOnly: true },
  { label: "Feedback geven", href: "/feedback", icon: MessageSquare, built: true, phase: 10, customerOnly: true },
  { label: "Klanten (beheer)", href: "/beheer", icon: ShieldCheck, built: true, phase: 10, adminOnly: true },
];
