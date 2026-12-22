"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useId, useState } from "react";
import { ChevronDown, Crosshair } from "lucide-react";
import { NAV_GROUPS, NAV_TOP, SIMPLE_NAV, type NavItem } from "@/lib/navigation";

function NavLink({ item, active, onNavigate }: { item: NavItem; active: boolean; onNavigate?: () => void }) {
  const { href, label, icon: Icon } = item;
  return (
    <li>
      <Link
        href={href}
        data-tour={href}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        className={`flex items-center gap-3 rounded-md px-2 py-2 text-sm ${
          active
            ? "bg-blue-50 font-medium text-blue-700 dark:bg-blue-950/50 dark:text-blue-300"
            : "text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800"
        }`}
      >
        <Icon size={17} aria-hidden /> {label}
      </Link>
    </li>
  );
}

/** The menu. `reveal` is a page whose group must be open (the guided tour points at it). */
export function Sidebar({ onNavigate, simple, admin, reveal }: {
  onNavigate?: () => void; simple: boolean; admin: boolean; reveal?: string | null;
}) {
  const pathname = usePathname();
  const id = useId();
  // The group someone opened or closed by hand. Only counts on the page where they did it:
  // after going to another page, the group of that page is open.
  const [picked, setPicked] = useState<{ on: string; title: string | null } | null>(null);

  const visible = (items: NavItem[]) => items.filter((i) => i.built && (admin ? !i.customerOnly : !i.adminOnly));
  const top = visible(simple ? SIMPLE_NAV : NAV_TOP);
  const groups = simple ? [] : NAV_GROUPS.map((g) => ({ ...g, items: visible(g.items) })).filter((g) => g.items.length > 0);
  const groupOf = (href: string) => groups.find((g) => g.items.some((i) => i.href === href))?.title ?? null;
  const current = groupOf(pathname);
  const open = (reveal ? groupOf(reveal) : null) ?? (picked?.on === pathname ? picked.title : current);

  return (
    <nav className="flex h-full flex-col gap-6 overflow-y-auto p-4" aria-label="Main">
      <div className="flex items-center gap-2 px-2">
        <Crosshair className="text-blue-600 dark:text-blue-400" size={22} aria-hidden />
        <div>
          <div className="text-sm font-bold leading-tight">LootTracker</div>
          <div className="text-[11px] text-zinc-500">{simple ? "Simpele modus" : "TCG-voorraad en winst"}</div>
        </div>
      </div>
      <ul className="space-y-1">
        {top.map((item) => <NavLink key={item.href} item={item} active={pathname === item.href} onNavigate={onNavigate} />)}
        {groups.map(({ title, icon: Icon, items }, n) => {
          const isOpen = open === title;
          return (
            <li key={title}>
              <button
                type="button"
                aria-expanded={isOpen}
                aria-controls={`${id}-${n}`}
                onClick={() => setPicked({ on: pathname, title: isOpen ? null : title })}
                className={`flex w-full items-center gap-3 rounded-md px-2 py-2 text-left text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800 ${
                  current === title ? "font-medium text-zinc-900 dark:text-zinc-100" : "text-zinc-600 dark:text-zinc-400"
                }`}
              >
                <Icon size={17} aria-hidden /> <span className="flex-1">{title}</span>
                <ChevronDown size={15} aria-hidden className={`text-zinc-400 transition-transform ${isOpen ? "rotate-180" : ""}`} />
              </button>
              <ul id={`${id}-${n}`} hidden={!isOpen} className="mb-2 ml-4 mt-1 space-y-0.5 border-l border-zinc-200 pl-2 dark:border-zinc-800">
                {items.map((item) => <NavLink key={item.href} item={item} active={pathname === item.href} onNavigate={onNavigate} />)}
              </ul>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
