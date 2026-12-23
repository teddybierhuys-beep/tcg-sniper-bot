"use client";

import Link from "next/link";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { LANGS, type Lang, helpHref, preferredLang, saveLang } from "@/lib/lang";

type Text = { title: string; body: string };
// target: the data-tour="…" element to point at. Without one (or when it is not on screen,
// e.g. the menu on a phone) the step is shown in the middle of the screen.
type Step = { target?: string; text: Record<Lang, Text> };

const WELCOME: Step = {
  text: {
    nl: { title: "Welkom bij LootTracker", body: "In een minuut laten we zien waar alles zit. Je kunt altijd stoppen en de rondleiding later opnieuw starten met de knop Rondleiding bovenaan." },
    en: { title: "Welcome to LootTracker", body: "In one minute we'll show you where everything is. You can stop at any time and restart the tour later with the Tour button at the top." },
    de: { title: "Willkommen bei LootTracker", body: "In einer Minute zeigen wir dir, wo alles ist. Du kannst jederzeit aufhören und die Tour später über den Button Tour oben neu starten." },
  },
};

const MENU_PHONE: Step = {
  target: "menu-button",
  text: {
    nl: { title: "Het menu", body: "Tik op deze knop om alle onderdelen te zien. In de volgende stappen lees je wat de belangrijkste doen." },
    en: { title: "The menu", body: "Tap this button to see every section. The next steps explain the main ones." },
    de: { title: "Das Menü", body: "Tippe auf diesen Button, um alle Bereiche zu sehen. In den nächsten Schritten liest du, was die wichtigsten tun." },
  },
};

const STEPS: Record<string, Step> = {
  "/simple": {
    target: "/simple",
    text: {
      nl: { title: "Start: je snelle overzicht", body: "Plak hier de link van een product in een webshop. De app kijkt dan zelf of het op voorraad komt en stuurt je een melding. Komt er een nieuwe set uit? Zet dan de release-modus aan, dan wordt er extra vaak gekeken." },
      en: { title: "Start: your quick overview", body: "Paste the link of a product in a web shop here. The app then checks by itself when it comes back in stock and alerts you. New set coming out? Switch on release mode and it checks extra often." },
      de: { title: "Start: dein schneller Überblick", body: "Füge hier den Link eines Produkts aus einem Webshop ein. Die App prüft dann selbst, wann es wieder auf Lager ist, und schickt dir eine Nachricht. Neues Set? Schalte den Release-Modus ein, dann wird besonders oft geprüft." },
    },
  },
  "/products": {
    target: "/products",
    text: {
      nl: { title: "Producten", body: "Al je producten op één plek, met je doelprijs en maximumprijs. Alleen de producten die jij kiest worden gevolgd." },
      en: { title: "Products", body: "All your products in one place, with your target and maximum price. Only the products you choose are tracked." },
      de: { title: "Produkte", body: "Alle deine Produkte an einem Ort, mit Ziel- und Höchstpreis. Nur die Produkte, die du auswählst, werden beobachtet." },
    },
  },
  "/stock": {
    target: "/stock",
    text: {
      nl: { title: "Voorraad bij winkels", body: "Hier zie je per winkel of iets op voorraad is en wat het kost. Nieuwe voorraad en prijsdalingen worden meldingen." },
      en: { title: "Stock at shops", body: "See per shop whether something is in stock and what it costs. Restocks and price drops become alerts." },
      de: { title: "Bestand in Shops", body: "Hier siehst du pro Shop, ob etwas auf Lager ist und was es kostet. Neuer Bestand und Preissenkungen werden zu Meldungen." },
    },
  },
  "/opportunities": {
    target: "/opportunities",
    text: {
      nl: { title: "Kansen", body: "De app geeft elk product een score van 0 tot 100: hoe groot is de kans dat je er winst op maakt? Je ziet precies waar de score vandaan komt." },
      en: { title: "Opportunities", body: "The app gives every product a score from 0 to 100: how likely are you to make a profit? You can see exactly where the score comes from." },
      de: { title: "Chancen", body: "Die App gibt jedem Produkt eine Punktzahl von 0 bis 100: Wie wahrscheinlich machst du Gewinn? Du siehst genau, woher die Punktzahl kommt." },
    },
  },
  "/inventory": {
    target: "/inventory",
    text: {
      nl: { title: "Je eigen voorraad", body: "Alles wat je hebt gekocht staat hier. Verkoop je iets, zet het er dan in. Dan zie je meteen je echte winst, na alle kosten." },
      en: { title: "Your own stock", body: "Everything you bought is listed here. Sold something? Record it here and you see your real profit straight away, after all costs." },
      de: { title: "Dein eigener Bestand", body: "Alles, was du gekauft hast, steht hier. Etwas verkauft? Trag es hier ein und du siehst sofort deinen echten Gewinn nach allen Kosten." },
    },
  },
  "/platformen": {
    target: "/platformen",
    text: {
      nl: { title: "Waar verkoop je het best?", body: "Vul een prijs in en zie wat je overhoudt op Whatnot, eBay, Cardmarket en andere platformen, na hun kosten." },
      en: { title: "Where to sell?", body: "Enter a price and see what you keep on Whatnot, eBay, Cardmarket and other platforms, after their fees." },
      de: { title: "Wo verkaufen?", body: "Gib einen Preis ein und sieh, was dir auf Whatnot, eBay, Cardmarket und anderen Plattformen nach Gebühren bleibt." },
    },
  },
  "/team": {
    target: "/team",
    text: {
      nl: { title: "Je account en team", body: "Koppel hier Telegram, dan krijg je meldingen op je telefoon. Je kunt ook een login maken voor iemand anders, en de simpele modus aan of uit zetten." },
      en: { title: "Your account and team", body: "Connect Telegram here to get alerts on your phone. You can also make a login for someone else, and switch simple mode on or off." },
      de: { title: "Dein Konto und Team", body: "Verbinde hier Telegram, dann bekommst du Meldungen aufs Handy. Du kannst auch einen Login für jemand anderen anlegen und den einfachen Modus ein- oder ausschalten." },
    },
  },
  "/feedback": {
    target: "/feedback",
    text: {
      nl: { title: "Iets missen of zien wat niet klopt?", body: "Laat het ons weten via Feedback geven. We lezen alles en antwoorden in de app." },
      en: { title: "Missing something or found a mistake?", body: "Let us know via Feedback. We read everything and reply in the app." },
      de: { title: "Fehlt etwas oder stimmt etwas nicht?", body: "Sag es uns über Feedback. Wir lesen alles und antworten in der App." },
    },
  },
  help: {
    target: "help",
    text: {
      nl: { title: "Hulp nodig?", body: "Hier start je de rondleiding opnieuw of open je de hulppagina met uitleg en plaatjes. Veel succes!" },
      en: { title: "Need help?", body: "Restart the tour here or open the help page with explanations and pictures. Good luck!" },
      de: { title: "Hilfe nötig?", body: "Hier startest du die Tour neu oder öffnest die Hilfeseite mit Erklärungen und Bildern. Viel Erfolg!" },
    },
  },
};

const FULL_ORDER = ["/simple", "/products", "/stock", "/opportunities", "/inventory", "/platformen", "/team", "/feedback", "help"];
const SIMPLE_ORDER = ["/simple", "/inventory", "/platformen", "/team", "/feedback", "help"];

const UI: Record<Lang, { next: string; back: string; done: string; skip: string; help: string; of: string }> = {
  nl: { next: "Volgende", back: "Terug", done: "Klaar", skip: "Overslaan", help: "Hulppagina", of: "van" },
  en: { next: "Next", back: "Back", done: "Done", skip: "Skip", help: "Help page", of: "of" },
  de: { next: "Weiter", back: "Zurück", done: "Fertig", skip: "Überspringen", help: "Hilfeseite", of: "von" },
};

const doneKey = (user: string) => `lt-tour-done:${user}`;

export function tourSeen(user: string): boolean {
  try { return localStorage.getItem(doneKey(user)) === "1"; } catch { return true; }
}

function visibleElement(target: string | undefined): Element | null {
  if (!target) return null;
  for (const el of document.querySelectorAll(`[data-tour="${CSS.escape(target)}"]`)) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.height > 0) return el;
  }
  return null;
}

function visibleRect(target: string | undefined): DOMRect | null {
  return visibleElement(target)?.getBoundingClientRect() ?? null;
}

/** Step-by-step tour over the menu. Shown once per login on this device; can be restarted any time. */
export function OnboardingTour({ user, simple, revealed, onTarget, onClose }: {
  user: string; simple: boolean; onClose: () => void;
  // The menu opens the group that holds the target; `revealed` is the target it has opened by now.
  revealed: string | null; onTarget: (target: string | null) => void;
}) {
  const [lang, setLang] = useState<Lang>("nl");
  const [index, setIndex] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const [steps, setSteps] = useState<Step[]>([WELCOME]);
  const card = useRef<HTMLDivElement>(null);

  // Build the list once on the client: skip pages this login doesn't have in its menu.
  useEffect(() => {
    const order = simple ? SIMPLE_ORDER : FULL_ORDER;
    const present = (key: string) => key === "help" || document.querySelector(`[data-tour="${CSS.escape(key)}"]`) !== null;
    const list = [WELCOME, ...order.filter(present).map((k) => STEPS[k])];
    // On a phone the menu is hidden; point at the menu button first.
    if (visibleRect("menu-button")) list.splice(1, 0, MENU_PHONE);
    /* eslint-disable react-hooks/set-state-in-effect -- reads the page and browser once on mount */
    setSteps(list);
    setLang(preferredLang());
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [simple]);

  const step = steps[Math.min(index, steps.length - 1)];
  const last = index >= steps.length - 1;

  const measure = useCallback(() => setRect(visibleRect(step.target)), [step]);
  useEffect(() => { onTarget(step.target ?? null); }, [onTarget, step]);
  useLayoutEffect(() => {
    visibleElement(step.target)?.scrollIntoView({ block: "nearest" }); // e.g. a menu item further down
    measure(); // eslint-disable-line react-hooks/set-state-in-effect -- position follows the page layout
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => { window.removeEventListener("resize", measure); window.removeEventListener("scroll", measure, true); };
  }, [measure, step, revealed]);

  useEffect(() => { card.current?.focus(); }, [index]);

  const finish = useCallback(() => {
    try { localStorage.setItem(doneKey(user), "1"); } catch { /* storage blocked */ }
    onClose();
  }, [user, onClose]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") finish();
      else if (e.key === "ArrowRight") setIndex((i) => Math.min(i + 1, steps.length - 1));
      else if (e.key === "ArrowLeft") setIndex((i) => Math.max(i - 1, 0));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [finish, steps.length]);

  const t = step.text[lang];
  const ui = UI[lang];
  const pad = 6;
  const cardWidth = 340;

  // Put the card to the right of the highlighted item, or below it when there is no room.
  let cardStyle: React.CSSProperties = { left: "50%", top: "50%", transform: "translate(-50%, -50%)" };
  if (rect && typeof window !== "undefined") {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    if (rect.right + 16 + cardWidth < vw) {
      cardStyle = { left: rect.right + 16, top: Math.max(12, Math.min(rect.top - 20, vh - 300)) };
    } else {
      cardStyle = { left: Math.max(12, Math.min(rect.right - cardWidth, vw - cardWidth - 12)), top: Math.min(rect.bottom + 14, vh - 300) };
    }
  }

  return (
    <div className="fixed inset-0 z-[60]" aria-live="polite">
      {rect ? (
        <div className="pointer-events-none fixed rounded-lg ring-2 ring-blue-500 transition-all duration-200"
          style={{ left: rect.left - pad, top: rect.top - pad, width: rect.width + pad * 2, height: rect.height + pad * 2, boxShadow: "0 0 0 9999px rgba(0,0,0,0.55)" }} />
      ) : (
        <div className="fixed inset-0 bg-black/55" />
      )}
      <div ref={card} role="dialog" aria-modal="true" aria-labelledby="tour-title" tabIndex={-1}
        className="fixed max-w-[calc(100vw-24px)] rounded-xl border border-zinc-200 bg-white p-5 shadow-2xl outline-none dark:border-zinc-700 dark:bg-zinc-900"
        style={{ width: cardWidth, ...cardStyle }}>
        <div className="mb-3 flex items-center justify-between gap-2">
          <div className="flex gap-1" role="group" aria-label="Language">
            {LANGS.map((l) => (
              <button key={l} onClick={() => { setLang(l); saveLang(l); }} aria-pressed={l === lang}
                className={`rounded px-1.5 py-0.5 text-[11px] font-semibold uppercase ${l === lang ? "bg-blue-600 text-white" : "text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"}`}>
                {l}
              </button>
            ))}
          </div>
          <button onClick={finish} className="rounded p-1 text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800" aria-label={ui.skip}>
            <X size={16} />
          </button>
        </div>
        <h2 id="tour-title" className="text-base font-semibold">{t.title}</h2>
        <p className="mt-1.5 text-sm leading-relaxed text-zinc-600 dark:text-zinc-300">{t.body}</p>
        <div className="mt-4 flex items-center justify-between gap-2">
          <span className="text-xs text-zinc-500">{index + 1} {ui.of} {steps.length}</span>
          <div className="flex gap-2">
            {index === 0 ? (
              <button onClick={finish} className="rounded-md px-3 py-1.5 text-sm text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800">{ui.skip}</button>
            ) : (
              <button onClick={() => setIndex(index - 1)} className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">{ui.back}</button>
            )}
            {last && (
              <Link href={helpHref(lang)} onClick={finish} className="rounded-md border border-zinc-300 px-3 py-1.5 text-sm hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800">{ui.help}</Link>
            )}
            <button onClick={() => (last ? finish() : setIndex(index + 1))}
              className="rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-500">
              {last ? ui.done : ui.next}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
