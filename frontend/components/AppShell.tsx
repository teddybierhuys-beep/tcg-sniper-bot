"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Compass, Crosshair, HelpCircle, Keyboard, LogOut, Menu, Search, X } from "lucide-react";
import { AlertBell } from "@/components/Alerts";
import { CommandPalette } from "@/components/CommandPalette";
import { Modal } from "@/components/Modal";
import { BackToTop, OfflineNotice, ShortcutList, useShortcuts } from "@/components/ShellExtras";
import { Feedback } from "@/components/Feedback";
import { useAuth } from "@/components/AuthProvider";
import { Button } from "@/components/ui";
import { ThemeToggle } from "@/components/ThemeToggle";
import { NAV_ITEMS, SIMPLE_NAV } from "@/lib/navigation";
import { LegalLinks, TermsGate } from "@/components/TermsGate";
import { OnboardingTour, tourSeen } from "@/components/OnboardingTour";
import { helpHref, preferredLang } from "@/lib/lang";
import { SecurityNotice } from "@/components/security/SecurityNotice";

function Sidebar({ onNavigate, simple, admin }: { onNavigate?: () => void; simple: boolean; admin: boolean }) {
  const pathname = usePathname();
  const items = (simple ? SIMPLE_NAV : NAV_ITEMS).filter((i) => (admin ? !i.customerOnly : !i.adminOnly));
  const built = items.filter((i) => i.built);
  const coming = items.filter((i) => !i.built);
  return (
    <nav className="flex h-full flex-col gap-6 overflow-y-auto p-4" aria-label="Hoofdmenu">
      <div className="flex items-center gap-2 px-2">
        <Crosshair className="text-blue-600 dark:text-blue-400" size={22} aria-hidden />
        <div>
          <div className="text-sm font-bold leading-tight">LootTracker</div>
          <div className="text-[11px] text-zinc-500">{simple ? "Simpele modus" : "TCG-voorraad en winst"}</div>
        </div>
      </div>
      <ul className="space-y-1">
        {built.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || (href !== "/" && pathname.startsWith(`${href}/`));
          return (
            <li key={href}>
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
        })}
      </ul>
      {coming.length > 0 && <div>
        <div className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wide text-zinc-400">Coming next</div>
        <ul className="space-y-0.5">
          {coming.map(({ href, label, icon: Icon, phase }) => (
            <li key={href} className="flex items-center gap-3 px-2 py-1.5 text-sm text-zinc-400 dark:text-zinc-600">
              <Icon size={15} aria-hidden />
              <span className="flex-1">{label}</span>
              <span className="text-[10px]">P{phase}</span>
            </li>
          ))}
        </ul>
      </div>}
    </nav>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { status, error, refresh, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [searching, setSearching] = useState(false);
  const [shortcuts, setShortcuts] = useState(false);
  const [helpLink, setHelpLink] = useState("/help");
  const simple = Boolean(status?.simple_mode);
  const admin = Boolean(status?.is_platform_admin);

  useEffect(() => {
    // Remember the page, so you come back to it after logging in.
    if (status && !status.authenticated) router.replace(pathname === "/" ? "/login" : `/login?next=${encodeURIComponent(pathname + window.location.search)}`);
    // Trial or subscription ended: only the subscription page works until they choose a plan.
    else if (status?.has_access === false && pathname !== "/abonnement" && pathname !== "/feedback") router.replace("/abonnement");
    else if (status?.simple_mode && pathname === "/") router.replace("/simple");
  }, [status, router, pathname]);

  // New here? Start the guided tour once, after login (not while only the subscription page works).
  const user = status?.authenticated ? status.username : null;
  // Must agree to the terms first; the subscription page stays reachable to cancel, export or delete.
  const gated = Boolean(status?.needs_terms) && pathname !== "/abonnement";
  const canTour = Boolean(user) && !status?.needs_terms && status?.has_access !== false;
  useEffect(() => {
    /* eslint-disable react-hooks/set-state-in-effect -- reads browser storage once after login */
    setHelpLink(helpHref(preferredLang()));
    if (canTour && user && !tourSeen(user)) setTourOpen(true);
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [canTour, user]);

  // The server can take a minute to wake up: keep trying, so nobody has to refresh by hand.
  useEffect(() => {
    if (!error) return;
    const t = setInterval(() => void refresh(), 8000);
    return () => clearInterval(t);
  }, [error, refresh]);

  // The phone menu: no scrolling behind it, and Escape closes it.
  useEffect(() => {
    if (!mobileOpen) return;
    const before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setMobileOpen(false); };
    window.addEventListener("keydown", onKey);
    return () => { document.body.style.overflow = before; window.removeEventListener("keydown", onKey); };
  }, [mobileOpen]);

  const openSearch = useCallback(() => setSearching(true), []);
  const openShortcuts = useCallback(() => setShortcuts(true), []);
  useShortcuts({ search: openSearch, help: openShortcuts, enabled: canTour });

  if (error && !status) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-center">
        <div>
          <p className="font-semibold">LootTracker is even niet bereikbaar.</p>
          <p className="mt-1 text-sm text-zinc-500">Het opstarten kan een minuutje duren. We proberen het vanzelf opnieuw.</p>
          <p className="mt-1 text-xs text-zinc-500">{error}</p>
          <Button variant="secondary" className="mt-4" onClick={() => void refresh()}>Nu opnieuw proberen</Button>
        </div>
      </div>
    );
  }
  if (!status?.authenticated) {
    return <div className="flex min-h-screen items-center justify-center text-sm text-zinc-500">Laden…</div>;
  }

  if (gated) return <TermsGate />;

  return (
    <div className="flex min-h-screen">
      <a href="#inhoud" className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-[70] focus:rounded-md focus:bg-blue-600 focus:px-3 focus:py-2 focus:text-sm focus:text-white">Direct naar de inhoud</a>
      <aside className="hidden w-64 shrink-0 border-r border-zinc-200 bg-white lg:block dark:border-zinc-800 dark:bg-zinc-900">
        <div className="sticky top-0 h-screen"><Sidebar simple={simple} admin={admin} /></div>
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-white dark:bg-zinc-900">
            <button className="absolute right-2 top-2 p-2.5" onClick={() => setMobileOpen(false)} aria-label="Menu sluiten">
              <X size={18} />
            </button>
            <div className="min-h-0 flex-1"><Sidebar simple={simple} admin={admin} onNavigate={() => setMobileOpen(false)} /></div>
            <div className="border-t border-zinc-200 p-3 dark:border-zinc-800">
              <p className="truncate px-2 text-xs text-zinc-500">Ingelogd als {status.username}</p>
              <div className="flex items-center justify-between">
                <button onClick={() => void logout()} className="flex items-center gap-2 rounded-md p-2 text-sm text-zinc-600 dark:text-zinc-400"><LogOut size={16} aria-hidden /> Uitloggen</button>
                <ThemeToggle />
              </div>
            </div>
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <OfflineNotice />
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-zinc-200 bg-white/80 px-4 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/80">
          <button className="-ml-2 p-2.5 lg:hidden" data-tour="menu-button" onClick={() => setMobileOpen(true)} aria-label="Menu openen">
            <Menu size={20} />
          </button>
          {canTour && (
            <button type="button" onClick={openSearch} title="Snel zoeken (Ctrl+K)" aria-label="Snel zoeken"
              className="flex items-center gap-2 rounded-md p-2 text-sm text-zinc-500 hover:bg-zinc-100 sm:w-56 sm:border sm:border-zinc-300 sm:px-3 sm:py-1.5 dark:hover:bg-zinc-800 sm:dark:border-zinc-700">
              <Search size={16} aria-hidden /> <span className="hidden flex-1 text-left sm:inline">Zoeken…</span>
              <kbd className="hidden rounded border border-zinc-300 px-1 font-sans text-[10px] sm:inline dark:border-zinc-700">Ctrl K</kbd>
            </button>
          )}
          <div className="flex-1" />
          <span className="min-w-0 truncate text-sm text-zinc-500">
            {status.workspace_name && <span className="hidden font-medium text-zinc-700 sm:inline dark:text-zinc-300">{status.workspace_name} · </span>}
            {/* On a phone there is only room for one name: the business says more than an e-mail address. */}
            <span className={status.workspace_name ? "hidden sm:inline" : ""}>{status.username}</span>
            {status.workspace_name && <span className="sm:hidden">{status.workspace_name}</span>}
          </span>
          {canTour && <AlertBell simple={simple} />}
          <div data-tour="help" className="flex shrink-0 items-center">
            {canTour && (
              <button onClick={() => { setMobileOpen(false); setTourOpen(true); }} title="Rondleiding / Tour"
                className="flex items-center gap-1.5 rounded-md p-2 text-sm text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100">
                <Compass size={16} aria-hidden /> <span className="hidden sm:inline">Rondleiding</span>
              </button>
            )}
            <Link href={helpLink} title="Help"
              className="flex items-center gap-1.5 rounded-md p-2 text-sm text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100">
              <HelpCircle size={16} aria-hidden /> <span className="hidden sm:inline">Help</span>
            </Link>
          </div>
          {/* On a phone these two are at the bottom of the menu, so the bar stays calm. */}
          <span className="hidden sm:block"><ThemeToggle /></span>
          <button
            onClick={() => void logout()} title="Uitloggen"
            className="hidden shrink-0 sm:flex items-center gap-1.5 rounded-md p-2 text-sm text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
          >
            <LogOut size={16} aria-hidden /> <span>Uitloggen</span>
          </button>
        </header>
        <SecurityNotice />
        <main id="inhoud" tabIndex={-1} className="mx-auto outline-none w-full max-w-7xl flex-1 p-4 sm:p-6">{children}</main>
        <footer className="mx-auto w-full max-w-7xl space-y-1 px-4 pb-6 text-xs text-zinc-500 sm:px-6">
          <p>LootTracker geeft informatie, geen advies. Gebruik is op eigen verantwoordelijkheid. Prijzen, voorraad en winst kunnen afwijken: controleer ze zelf voordat je koopt.</p>
          <p><LegalLinks />
            <button type="button" onClick={openShortcuts} className="ml-3 hidden items-center gap-1 hover:underline lg:inline-flex"><Keyboard size={13} aria-hidden /> Sneltoetsen</button></p>
        </footer>
      </div>
      <BackToTop />
      <Feedback />
      {searching && <CommandPalette simple={simple} admin={admin} onClose={() => setSearching(false)} />}
      {shortcuts && <Modal title="Sneltoetsen" onClose={() => setShortcuts(false)}><ShortcutList /></Modal>}
      {tourOpen && user && <OnboardingTour user={user} simple={simple} onClose={() => setTourOpen(false)} />}
    </div>
  );
}
