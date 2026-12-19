/** Words on the public waiting-list page, per language. */
export type Lang = "nl" | "en" | "de";

export const PAGES: Record<Lang, string> = { nl: "/wachtlijst", en: "/waitlist", de: "/warteliste" };
export const LANG_NAMES: Record<Lang, string> = { nl: "Nederlands", en: "English", de: "Deutsch" };

export const COUNTRIES = ["NL", "BE", "DE", "AT", "CH", "GB", "IE", "FR", "ES", "IT", "US", "CA", "AU"];
export const PLATFORMS = ["whatnot", "ebay", "cardmarket", "tcgplayer", "vinted", "marktplaats", "own_shop", "other"] as const;
export const SALES = ["lt500", "500-2000", "2000-10000", "gt10000"] as const;

type Texts = {
  tagline: string; title: string; intro: string; bullets: string[];
  waiting: (n: number) => string; founderLeft: (left: number, total: number, days: number, pct: number) => string;
  email: string; country: string; countryOther: string; platforms: string; platformNames: Record<string, string>;
  sales: string; salesNames: Record<string, string>; consent: string; privacy: string; join: string; busy: string;
  invited: string; error: string; already: (sent: boolean) => string;
  youAre: string; of: (n: number) => string; referrals: (n: number) => string; earned: (days: number) => string;
  shareTitle: string; shareText: (every: number, days: number, max: number) => string; copy: string; copied: string;
  share: string; shareMessage: string; nextBonus: (n: number) => string; disclaimer: string; login: string;
};

export const T: Record<Lang, Texts> = {
  nl: {
    tagline: "Voor verkopers van ruilkaarten",
    title: "Weet per kaart wat je écht verdient",
    intro: "LootTracker houdt je inkoop, voorraad en verkopen bij over Whatnot, eBay, Cardmarket, Vinted en je eigen shop, en waarschuwt je zodra een winkel weer voorraad heeft.",
    bullets: ["Winst per verkoop, na alle platformkosten", "Restockmeldingen via Telegram", "Voorraad en inkoop op één plek", "Werkt samen met je team"],
    waiting: (n) => `${n} ${n === 1 ? "verkoper wacht" : "verkopers wachten"} al`,
    founderLeft: (left, total, days, pct) => `Nog ${left} van ${total} founder-plekken: ${Math.round(days / 30)} maanden gratis en daarna ${pct}% korting zolang je blijft.`,
    email: "E-mailadres", country: "Land", countryOther: "Ander land",
    platforms: "Waar verkoop je?",
    platformNames: { whatnot: "Whatnot", ebay: "eBay", cardmarket: "Cardmarket", tcgplayer: "TCGplayer", vinted: "Vinted", marktplaats: "Marktplaats", own_shop: "Eigen webshop", other: "Anders" },
    sales: "Hoeveel verkoop je per maand?",
    salesNames: { lt500: "Minder dan 500", "500-2000": "500 tot 2.000", "2000-10000": "2.000 tot 10.000", gt10000: "Meer dan 10.000" },
    consent: "Ik wil e-mails over LootTracker en de lancering ontvangen. Afmelden kan altijd.",
    privacy: "Privacyverklaring", join: "Zet me op de wachtlijst", busy: "Even wachten…",
    invited: "Je bent uitgenodigd door een andere verkoper.", error: "Er ging iets mis. Probeer het zo nog eens.",
    already: (sent) => sent ? "Je stond al op de lijst. We hebben je persoonlijke link opnieuw gemaild." : "Je staat al op de lijst. Je persoonlijke link staat in de bevestigingsmail.",
    youAre: "Je staat op plek", of: (n) => `van ${n}`,
    referrals: (n) => `${n} ${n === 1 ? "verkoper" : "verkopers"} via jouw link aangemeld`,
    earned: (days) => days ? `Je hebt al ${Math.round(days / 30)} extra gratis ${days >= 60 ? "maanden" : "maand"} verdiend.` : "",
    shareTitle: "Kom sneller aan de beurt",
    shareText: (every, days, max) => `Elke aanmelding via jouw link zet je hoger in de rij. Per ${every} aanmeldingen krijg je ${Math.round(days / 30)} extra maand gratis (tot ${Math.round(max / 30)} maanden).`,
    copy: "Kopieer link", copied: "Gekopieerd!", share: "Delen",
    shareMessage: "Ik sta op de wachtlijst van LootTracker, de app die winst en voorraad bijhoudt voor kaartverkopers. Meld je ook aan:",
    nextBonus: (n) => `Nog ${n} ${n === 1 ? "aanmelding" : "aanmeldingen"} tot je volgende gratis maand.`,
    disclaimer: "LootTracker is niet verbonden aan The Pokémon Company, Nintendo of andere uitgevers van ruilkaarten.",
    login: "Al een account? Inloggen",
  },
  en: {
    tagline: "For trading card sellers",
    title: "Know what you really earn on every card",
    intro: "LootTracker tracks your buying, stock and sales across Whatnot, eBay, Cardmarket, TCGplayer, Vinted and your own shop, and alerts you the moment a store restocks.",
    bullets: ["Profit per sale, after every platform fee", "Restock alerts", "Stock and purchases in one place", "Works with your whole team"],
    waiting: (n) => `${n} ${n === 1 ? "seller is" : "sellers are"} already waiting`,
    founderLeft: (left, total, days, pct) => `${left} of ${total} founder spots left: ${Math.round(days / 30)} months free, then ${pct}% off for as long as you stay.`,
    email: "Email address", country: "Country", countryOther: "Other country",
    platforms: "Where do you sell?",
    platformNames: { whatnot: "Whatnot", ebay: "eBay", cardmarket: "Cardmarket", tcgplayer: "TCGplayer", vinted: "Vinted", marktplaats: "Marktplaats", own_shop: "Own web shop", other: "Other" },
    sales: "How much do you sell per month?",
    salesNames: { lt500: "Less than 500", "500-2000": "500 to 2,000", "2000-10000": "2,000 to 10,000", gt10000: "More than 10,000" },
    consent: "Send me emails about LootTracker and the launch. Unsubscribe at any time.",
    privacy: "Privacy statement", join: "Join the waitlist", busy: "One moment…",
    invited: "You were invited by another seller.", error: "Something went wrong. Please try again in a moment.",
    already: (sent) => sent ? "You were already on the list. We emailed your personal link again." : "You're already on the list. Your personal link is in your confirmation email.",
    youAre: "You are number", of: (n) => `of ${n}`,
    referrals: (n) => `${n} ${n === 1 ? "seller" : "sellers"} joined through your link`,
    earned: (days) => days ? `You've earned ${Math.round(days / 30)} extra free ${days >= 60 ? "months" : "month"}.` : "",
    shareTitle: "Move up the list",
    shareText: (every, days, max) => `Every seller who joins through your link moves you up. Every ${every} sign-ups earn you ${Math.round(days / 30)} extra free month (up to ${Math.round(max / 30)} months).`,
    copy: "Copy link", copied: "Copied!", share: "Share",
    shareMessage: "I'm on the waitlist for LootTracker, the profit and stock tracker for card sellers. Join here:",
    nextBonus: (n) => `${n} more ${n === 1 ? "sign-up" : "sign-ups"} until your next free month.`,
    disclaimer: "LootTracker is not affiliated with The Pokémon Company, Nintendo or any other trading card publisher.",
    login: "Already have an account? Log in",
  },
  de: {
    tagline: "Für Sammelkarten-Verkäufer",
    title: "Wisse, was du pro Karte wirklich verdienst",
    intro: "LootTracker erfasst Einkauf, Bestand und Verkäufe über Whatnot, eBay, Cardmarket, Vinted und deinen eigenen Shop und meldet dir sofort, wenn ein Händler wieder Ware hat.",
    bullets: ["Gewinn pro Verkauf, nach allen Plattformgebühren", "Restock-Benachrichtigungen", "Bestand und Einkauf an einem Ort", "Funktioniert mit deinem ganzen Team"],
    waiting: (n) => `${n} ${n === 1 ? "Verkäufer wartet" : "Verkäufer warten"} schon`,
    founderLeft: (left, total, days, pct) => `Noch ${left} von ${total} Founder-Plätzen: ${Math.round(days / 30)} Monate gratis, danach ${pct}% Rabatt, solange du dabei bleibst.`,
    email: "E-Mail-Adresse", country: "Land", countryOther: "Anderes Land",
    platforms: "Wo verkaufst du?",
    platformNames: { whatnot: "Whatnot", ebay: "eBay", cardmarket: "Cardmarket", tcgplayer: "TCGplayer", vinted: "Vinted", marktplaats: "Marktplaats", own_shop: "Eigener Webshop", other: "Andere" },
    sales: "Wie viel verkaufst du pro Monat?",
    salesNames: { lt500: "Weniger als 500", "500-2000": "500 bis 2.000", "2000-10000": "2.000 bis 10.000", gt10000: "Mehr als 10.000" },
    consent: "Ich möchte E-Mails zu LootTracker und zum Start erhalten. Abmelden ist jederzeit möglich.",
    privacy: "Datenschutzerklärung", join: "Auf die Warteliste", busy: "Einen Moment…",
    invited: "Du wurdest von einem anderen Verkäufer eingeladen.", error: "Etwas ist schiefgelaufen. Bitte versuche es gleich noch einmal.",
    already: (sent) => sent ? "Du warst schon auf der Liste. Wir haben dir deinen persönlichen Link erneut gemailt." : "Du bist schon auf der Liste. Dein persönlicher Link steht in der Bestätigungs-E-Mail.",
    youAre: "Du bist auf Platz", of: (n) => `von ${n}`,
    referrals: (n) => `${n} Verkäufer über deinen Link angemeldet`,
    earned: (days) => days ? `Du hast schon ${Math.round(days / 30)} zusätzliche${days >= 60 ? "" : "n"} Gratismonat${days >= 60 ? "e" : ""} verdient.` : "",
    shareTitle: "Schneller an die Reihe kommen",
    shareText: (every, days, max) => `Jede Anmeldung über deinen Link bringt dich nach vorne. Pro ${every} Anmeldungen bekommst du ${Math.round(days / 30)} Gratismonat extra (bis zu ${Math.round(max / 30)} Monate).`,
    copy: "Link kopieren", copied: "Kopiert!", share: "Teilen",
    shareMessage: "Ich stehe auf der Warteliste von LootTracker, der App für Gewinn und Bestand von Kartenverkäufern. Melde dich auch an:",
    nextBonus: (n) => `Noch ${n} ${n === 1 ? "Anmeldung" : "Anmeldungen"} bis zu deinem nächsten Gratismonat.`,
    disclaimer: "LootTracker ist nicht mit The Pokémon Company, Nintendo oder anderen Sammelkarten-Verlagen verbunden.",
    login: "Schon ein Konto? Anmelden",
  },
};
