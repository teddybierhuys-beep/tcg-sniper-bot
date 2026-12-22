"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Compass, HelpCircle, LogOut, Menu, X } from "lucide-react";
import { ActionErrors } from "@/components/ActionErrors";
import { useAuth } from "@/components/AuthProvider";
import { ThemeToggle } from "@/components/ThemeToggle";
import { ContactButton } from "@/components/ContactButton";
import { Sidebar } from "@/components/Sidebar";
import { LegalLinks, TermsGate } from "@/components/TermsGate";
import { OnboardingTour, tourSeen } from "@/components/OnboardingTour";
import { helpHref, preferredLang } from "@/lib/lang";
import { SecurityNotice } from "@/components/security/SecurityNotice";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { status, error, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [tourTarget, setTourTarget] = useState<string | null>(null); // menu item the tour points at
  const [helpLink, setHelpLink] = useState("/help");
  const simple = Boolean(status?.simple_mode);
  const admin = Boolean(status?.is_platform_admin);

  useEffect(() => {
    if (status && !status.authenticated) router.replace("/login");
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

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center p-6 text-center">
        <div>
          <p className="font-semibold">LootTracker is even niet bereikbaar.</p>
          <p className="mt-1 text-sm text-zinc-500">Het opstarten kan een minuutje duren. Vernieuw de pagina zo nog eens. ({error})</p>
        </div>
      </div>
    );
  }
  if (!status?.authenticated) {
    return <div className="flex min-h-screen items-center justify-center text-sm text-zinc-500">Loading…</div>;
  }

  if (gated) return <TermsGate />;

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-64 shrink-0 border-r border-zinc-200 bg-white lg:block dark:border-zinc-800 dark:bg-zinc-900">
        <div className="sticky top-0 h-screen"><Sidebar simple={simple} admin={admin} reveal={tourTarget} /></div>
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-white dark:bg-zinc-900">
            <button className="absolute right-3 top-3 p-1" onClick={() => setMobileOpen(false)} aria-label="Close menu">
              <X size={18} />
            </button>
            <Sidebar simple={simple} admin={admin} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-zinc-200 bg-white/80 px-4 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/80">
          <button className="p-1 lg:hidden" data-tour="menu-button" onClick={() => setMobileOpen(true)} aria-label="Open menu">
            <Menu size={20} />
          </button>
          <div className="flex-1" />
          <span className="min-w-0 truncate text-sm text-zinc-500">
            {status.workspace_name && <span className="hidden font-medium text-zinc-700 sm:inline dark:text-zinc-300">{status.workspace_name} · </span>}
            {status.username}
          </span>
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
          {status.support_email && <ContactButton email={status.support_email} />}
          <ThemeToggle />
          <button
            onClick={() => void logout()} title="Log out"
            className="flex shrink-0 items-center gap-1.5 rounded-md p-2 text-sm text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100"
          >
            <LogOut size={16} aria-hidden /> <span className="sr-only sm:not-sr-only">Log out</span>
          </button>
        </header>
        <SecurityNotice />
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">{children}</main>
        <footer className="mx-auto w-full max-w-7xl space-y-1 px-4 pb-6 text-xs text-zinc-500 sm:px-6">
          <p>LootTracker geeft informatie, geen advies. Prijzen, voorraad en winst kunnen afwijken: controleer ze zelf voordat je koopt.</p>
          <p><LegalLinks /></p>
        </footer>
      </div>
      <ActionErrors />
      {tourOpen && user && <OnboardingTour user={user} simple={simple} revealed={tourTarget} onTarget={setTourTarget}
        onClose={() => { setTourOpen(false); setTourTarget(null); }} />}
    </div>
  );
}
