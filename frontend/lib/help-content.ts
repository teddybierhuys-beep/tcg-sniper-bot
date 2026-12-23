import type { Lang } from "@/lib/lang";

// Text of the public help page (/help, /help/en, /help/de). Pictures live in public/help/.
export type HelpSection = {
  id: string;
  title: string;
  intro?: string;
  steps?: string[];
  tips?: string[];
  image?: { src: string; alt: string };
};
export type FaqItem = { q: string; a: string };
export type HelpContent = {
  metaTitle: string;
  metaDescription: string;
  heading: string;
  lead: string;
  contents: string;
  toLogin: string;
  faqTitle: string;
  faq: FaqItem[];
  moreHelpTitle: string;
  moreHelp: string;
  sections: HelpSection[];
};

const NL: HelpContent = {
  metaTitle: "Hulp en uitleg | LootTracker",
  metaDescription: "Zo werkt LootTracker: producten volgen, meldingen op je telefoon, je voorraad en je winst bijhouden.",
  heading: "Zo werkt LootTracker",
  lead: "LootTracker houdt voor je bij wanneer producten op voorraad komen, wat je zelf op voorraad hebt en hoeveel je echt verdient. Hieronder lees je in korte stappen hoe je alles gebruikt.",
  contents: "Inhoud",
  toLogin: "Naar inloggen",
  faqTitle: "Vaak gestelde vragen",
  moreHelpTitle: "Kom je er niet uit?",
  moreHelp: "Stuur ons een bericht via Feedback geven in het menu van de app. We lezen alles en antwoorden in de app.",
  sections: [
    {
      id: "beginnen",
      title: "1. Zo begin je",
      intro: "Na het inloggen krijg je een korte rondleiding. Die laat zien waar alles zit. Je kunt hem altijd opnieuw starten met de knop Rondleiding bovenaan.",
      steps: [
        "Heb je een link gekregen? Open de link en kies zelf een wachtwoord. Niemand anders ziet dat wachtwoord.",
        "Log daarna in op loottracker.nl met je gebruikersnaam en wachtwoord.",
        "Volg de rondleiding, of druk op Overslaan als je liever zelf rondkijkt.",
      ],
      tips: [
        "Wil je het zo simpel mogelijk? Zet de simpele modus aan bij Mijn account (of Team & logins). Je ziet dan alleen de startpagina, je voorraad en je account.",
      ],
      image: { src: "/help/rondleiding.png", alt: "De rondleiding wijst stap voor stap de onderdelen in het menu aan" },
    },
    {
      id: "volgen",
      title: "2. Een product volgen",
      intro: "Je wilt weten wanneer iets weer op voorraad is? Laat de app het volgen.",
      steps: [
        "Zoek het product op in de webshop en kopieer de link uit de adresbalk.",
        "Druk bovenaan op de blauwe knop Product volgen (op je telefoon: het plusje) en plak de link.",
        "De app vult de winkel en de naam zelf in. Kijk of het klopt.",
        "Druk op Volgen. Vanaf nu kijkt de app zelf of het op voorraad is.",
      ],
      tips: [
        "Je kunt meer links tegelijk plakken, of de naam typen en kiezen uit wat de app al kent.",
        "Android: zet LootTracker op je beginscherm. Daarna kun je in de webshop op Delen drukken en LootTracker kiezen.",
        "Weet je de naam niet precies? Omschrijf het bij Product zoeken in je eigen woorden, bijvoorbeeld: blikje met de vuurdraak.",
        "Komt het op voorraad, dan staat het bij Nu op voorraad en krijg je een melding. Tik op de groene knop en koop het zelf in de webshop.",
        "De app koopt nooit iets voor je. Houd je aan het maximum per klant van de winkel.",
      ],
      image: { src: "/help/start.png", alt: "De startpagina met Nu op voorraad en Product volgen" },
    },
    {
      id: "telegram",
      title: "3. Meldingen op je telefoon",
      intro: "Met Telegram krijg je meteen een bericht op je telefoon als iets op voorraad komt.",
      steps: [
        "Installeer de gratis app Telegram op je telefoon.",
        "Open in Telegram de bot van LootTracker en druk op Start.",
        "Zoek in Telegram naar @userinfobot en druk op Start. Je krijgt een getal: je Id.",
        "Ga in LootTracker naar Mijn account (of Team & logins), vul dat getal in bij Telegram chat-id en druk op Opslaan.",
        "Druk op Test. Krijg je een bericht in Telegram? Dan werkt het.",
      ],
      image: { src: "/help/telegram.png", alt: "Telegram koppelen bij Mijn account" },
    },
    {
      id: "release",
      title: "4. Release-modus bij een nieuwe set",
      intro: "Op de dag dat een nieuwe set uitkomt is snelheid belangrijk. Zet dan de release-modus aan.",
      steps: [
        "Ga naar Start en druk op Nieuwe set? Release-modus aan.",
        "Drie dagen lang worden je gevolgde producten extra vaak gecheckt (elke paar minuten).",
        "Klaar? Druk op Release-modus uitzetten.",
      ],
    },
    {
      id: "voorraad",
      title: "5. Je voorraad en winst bijhouden",
      intro: "Zet alles wat je koopt en verkoopt in de app. Dan zie je precies wat je hebt liggen en wat je echt verdient, na alle kosten.",
      steps: [
        "Iets gekocht? Ga naar Start en vul het in bij Inkoop invoeren, of ga naar Voorraad en druk op Voorraad toevoegen.",
        "Iets verkocht? Zoek het op bij Voorraad en registreer de verkoop met de prijs en het platform.",
        "De app rekent de kosten van het platform, verzending en verpakking eraf en laat je echte winst zien.",
      ],
      tips: [
        "Op Start zie je bij Minimaal de laagste prijs waarvoor je nog zonder verlies verkoopt.",
        "Typfout gemaakt? Klap de regel open en druk op Regel aanpassen, of op aanpassen achter een verkoop.",
        "Bij Verkopen zie je je winst per maand, platform en product. Met de knop Excel download je de lijst.",
      ],
      image: { src: "/help/voorraad.png", alt: "Je voorraad met inkoopprijs, verkopen en winst" },
    },
    {
      id: "platformen",
      title: "6. Waar verkoop je het best?",
      intro: "Elk platform rekent andere kosten. Bij Waar verkopen? (of Verkoopplatformen) vergelijk je ze in één keer.",
      steps: [
        "Vul de prijs in waarvoor je iets wilt verkopen, en eventueel de verzendkosten.",
        "Je ziet per platform (zoals Whatnot, eBay, Cardmarket en Vinted) wat je overhoudt.",
        "Kloppen de kosten niet meer? Je kunt ze zelf aanpassen bij Kosten per platform.",
      ],
      image: { src: "/help/platformen.png", alt: "Verkoopplatformen vergelijken" },
    },
    {
      id: "whatnot",
      title: "7. Whatnot koppelen",
      intro: "Verkoop je op Whatnot? Koppel je account, dan komen je verkopen en je aanbod vanzelf in de app. De app kan alleen lezen en verandert niets op Whatnot.",
      steps: [
        "Ga naar Start en zoek het blok Whatnot.",
        "Volg de stappen: maak op whatnot.com een sleutel (token) met alleen de rechten read:orders en read:inventory.",
        "Plak de sleutel in de app en druk op Koppelen.",
      ],
      tips: ["Stuur je sleutel nooit via WhatsApp, mail of chat. Plak hem alleen in de app."],
    },
    {
      id: "team",
      title: "8. Iemand anders laten meehelpen",
      intro: "Werk je samen met iemand? Geef die persoon een eigen login. Jullie zien dezelfde producten, voorraad en meldingen.",
      steps: [
        "Ga naar Team & logins en vul bij Login toevoegen een gebruikersnaam in.",
        "Je krijgt een link. Stuur die naar de ander.",
        "Met de link kiest de ander zelf een wachtwoord. De link werkt 72 uur.",
      ],
      tips: ["Is iemand zijn wachtwoord vergeten? Maak bij Team & logins een nieuwe link voor die persoon."],
    },
    {
      id: "alles",
      title: "9. Alle functies (volledige modus)",
      intro: "Staat de simpele modus uit, dan zie je meer onderdelen in het menu. Ze staan in groepen: klik op een groep om hem te openen. De belangrijkste:",
      steps: [
        "Producten en Sets: al je producten en sets, met je doelprijs en maximumprijs.",
        "Releaseplanner: zet producten klaar voor een nieuwe set. Op de releasedag begint het volgen vanzelf.",
        "Live voorraad: per winkel de voorraad en prijs, plus alle meldingen.",
        "Marktprijzen en Prijsverloop: verkochte prijzen en vraagprijzen door de tijd.",
        "Kansenscanner: elk product krijgt een score van 0 tot 100. Je ziet precies waar de score vandaan komt.",
        "Aankopen en Budget: plan aankopen binnen je budget. Kopen doe je altijd zelf.",
      ],
      tips: [
        "Zoek je iets? Druk op Zoeken bovenaan (of op Ctrl + K) en typ een pagina, product, set of winkel.",
      ],
      image: { src: "/help/overzicht.png", alt: "Het overzicht in de volledige modus" },
    },
    {
      id: "abonnement",
      title: "10. Abonnement en je gegevens",
      steps: [
        "Bij Abonnement zie je je huidige abonnement en tot wanneer je proefperiode loopt.",
        "Daar download je je hele administratie als Excel-bestand (alles) en als Word-bestand (overzicht om te lezen of te printen). Dat kan ook nog als je hebt opgezegd.",
        "Wil je helemaal weg? Download eerst je administratie en verwijder daarna je account. Na het verwijderen is alles gewist.",
      ],
    },
  ],
  faq: [
    { q: "Koopt de app automatisch voor mij?", a: "Nee. De app laat zien wanneer iets op voorraad is. Kopen doe je altijd zelf, in de webshop." },
    { q: "Ik krijg geen meldingen. Hoe kan dat?", a: "Check drie dingen: is je Telegram gekoppeld (druk op Test), volg je het product, en staat de winkel aan? Bij Start zie je of er iets klaargezet moet worden." },
    { q: "Ik ben mijn wachtwoord vergeten.", a: "Druk bij het inloggen op Wachtwoord vergeten. Heb je geen e-mailadres in je account, vraag dan de eigenaar van je account om een nieuwe link." },
    { q: "Wie kan mijn gegevens zien?", a: "Alleen de mensen met een login in jouw account. Andere bedrijven zien niets van jouw producten, voorraad of verkopen." },
    { q: "Werkt het op mijn telefoon?", a: "Ja. Open loottracker.nl in de browser van je telefoon. Tip: zet de pagina op je beginscherm, dan open je hem net als een app." },
  ],
};

const EN: HelpContent = {
  metaTitle: "Help and guide | LootTracker",
  metaDescription: "How LootTracker works: follow products, get alerts on your phone, track your stock and your profit.",
  heading: "How LootTracker works",
  lead: "LootTracker keeps track of when products come into stock, what you have in stock yourself and how much you really earn. Below are short steps for everything.",
  contents: "Contents",
  toLogin: "Log in",
  faqTitle: "Frequently asked questions",
  moreHelpTitle: "Still stuck?",
  moreHelp: "Send us a message via Feedback in the app menu. We read everything and reply in the app.",
  sections: [
    {
      id: "start",
      title: "1. Getting started",
      intro: "After logging in you get a short tour that shows where everything is. You can restart it any time with the Tour button at the top.",
      steps: [
        "Did you receive a link? Open it and choose your own password. Nobody else sees that password.",
        "Then log in at loottracker.nl with your username and password.",
        "Follow the tour, or press Skip if you'd rather look around yourself.",
      ],
      tips: [
        "Want it as simple as possible? Switch on simple mode under My account (or Team & logins). You then only see the start page, your stock and your account.",
      ],
      image: { src: "/help/rondleiding.png", alt: "The tour points out the menu items one by one" },
    },
    {
      id: "follow",
      title: "2. Follow a product",
      intro: "Want to know when something is back in stock? Let the app follow it.",
      steps: [
        "Find the product in the web shop and copy the link from the address bar.",
        "Press the blue Follow product button (Product volgen) at the top (on a phone: the plus sign) and paste the link.",
        "The app fills in the shop and the name. Check that they are right.",
        "Press Follow (Volgen). From now on the app checks the stock by itself.",
      ],
      tips: [
        "You can paste several links at once, or type the name and choose from what the app already knows.",
        "Android: add LootTracker to your home screen. Then press Share in the web shop and choose LootTracker.",
        "Not sure of the name? Describe it in your own words under Search product (Product zoeken), for example: tin with the fire dragon.",
        "When it comes into stock, it appears under In stock now and you get an alert. Tap the green button and buy it yourself in the web shop.",
        "The app never buys anything for you. Respect the shop's limit per customer.",
      ],
      image: { src: "/help/start.png", alt: "The start page with In stock now and Follow product" },
    },
    {
      id: "telegram",
      title: "3. Alerts on your phone",
      intro: "With Telegram you get a message on your phone as soon as something comes into stock.",
      steps: [
        "Install the free Telegram app on your phone.",
        "In Telegram, open the LootTracker bot and press Start.",
        "Search Telegram for @userinfobot and press Start. You get a number: your Id.",
        "In LootTracker go to My account (or Team & logins), enter that number as Telegram chat id and press Save.",
        "Press Test. Got a message in Telegram? Then it works.",
      ],
      image: { src: "/help/telegram.png", alt: "Connecting Telegram under My account" },
    },
    {
      id: "release",
      title: "4. Release mode for a new set",
      intro: "On the day a new set comes out, speed matters. Switch on release mode.",
      steps: [
        "Go to Start and press the release mode button.",
        "For three days your followed products are checked extra often (every few minutes).",
        "Done? Press the button again to switch release mode off.",
      ],
    },
    {
      id: "stock",
      title: "5. Track your stock and profit",
      intro: "Put everything you buy and sell in the app. Then you see exactly what you have and what you really earn, after all costs.",
      steps: [
        "Bought something? Enter it on Start under Purchase (Inkoop invoeren), or go to Stock and press Voorraad toevoegen (Add stock).",
        "Sold something? Find it under Stock and record the sale with the price and platform.",
        "The app deducts platform fees, shipping and packaging and shows your real profit.",
      ],
      tips: [
        "On Start, Minimum (Minimaal) shows the lowest price at which you still sell without a loss.",
        "Made a typing mistake? Open the line and press Regel aanpassen (edit line), or aanpassen (edit) behind a sale.",
        "Under Verkopen (Sales) you see your profit per month, platform and product. The Excel button downloads the list.",
      ],
      image: { src: "/help/voorraad.png", alt: "Your stock with purchase price, sales and profit" },
    },
    {
      id: "platforms",
      title: "6. Where should you sell?",
      intro: "Every platform charges different fees. Compare them all at once under Where to sell (Verkoopplatformen).",
      steps: [
        "Enter the price you want to sell for, and the shipping costs if you like.",
        "You see per platform (such as Whatnot, eBay, Cardmarket and Vinted) what you keep.",
        "Fees changed? You can edit them yourself under fees per platform.",
      ],
      image: { src: "/help/platformen.png", alt: "Comparing sales platforms" },
    },
    {
      id: "whatnot",
      title: "7. Connect Whatnot",
      intro: "Selling on Whatnot? Connect your account and your sales and listings come into the app automatically. The app can only read and never changes anything on Whatnot.",
      steps: [
        "Go to Start and find the Whatnot block.",
        "Follow the steps: create a key (token) on whatnot.com with only the read:orders and read:inventory permissions.",
        "Paste the key into the app and press Connect.",
      ],
      tips: ["Never send your key via WhatsApp, email or chat. Only paste it into the app."],
    },
    {
      id: "team",
      title: "8. Let someone help you",
      intro: "Working with someone? Give them their own login. You both see the same products, stock and alerts.",
      steps: [
        "Go to Team & logins and enter a username under Add login.",
        "You get a link. Send it to the other person.",
        "With the link they choose their own password. The link works for 72 hours.",
      ],
      tips: ["Someone forgot their password? Make a new link for them under Team & logins."],
    },
    {
      id: "all",
      title: "9. All features (full mode)",
      intro: "With simple mode off you see more sections in the menu. They are in groups: click a group to open it. The main ones:",
      steps: [
        "Producten and Sets: all your products and sets, with target and maximum price.",
        "Releaseplanner: prepare products for a new set. Tracking starts by itself on release day.",
        "Live voorraad: stock and price per shop, plus all alerts.",
        "Marktprijzen and Prijsverloop: sold prices and asking prices over time.",
        "Kansenscanner: every product gets a score from 0 to 100, and you see exactly where it comes from.",
        "Aankopen and Budget: plan purchases within your budget. You always buy yourself.",
      ],
      tips: [
        "Looking for something? Press Zoeken (search) at the top, or Ctrl + K, and type a page, product, set or shop.",
      ],
      image: { src: "/help/overzicht.png", alt: "The overview in full mode" },
    },
    {
      id: "subscription",
      title: "10. Subscription and your data",
      steps: [
        "Under Subscription (Abonnement) you see your current plan and when your trial ends.",
        "There you can download all your records as an Excel file (everything) and a Word file (a summary to read or print). This still works after you cancel. The files are in Dutch.",
        "Leaving for good? Download your records first, then delete your account. Deleting erases everything.",
      ],
    },
  ],
  faq: [
    { q: "Does the app buy for me automatically?", a: "No. The app shows when something is in stock. You always buy it yourself in the web shop." },
    { q: "I don't get any alerts. Why?", a: "Check three things: is Telegram connected (press Test), are you following the product, and is the shop switched on? The Start page shows if anything still needs setting up." },
    { q: "I forgot my password.", a: "Press Forgot password on the login page. No email address in your account? Ask the owner of your account for a new link." },
    { q: "Who can see my data?", a: "Only the people with a login in your account. Other businesses see nothing of your products, stock or sales." },
    { q: "Does it work on my phone?", a: "Yes. Open loottracker.nl in your phone's browser. Tip: add the page to your home screen and it opens just like an app." },
  ],
};

const DE: HelpContent = {
  metaTitle: "Hilfe und Anleitung | LootTracker",
  metaDescription: "So funktioniert LootTracker: Produkte beobachten, Meldungen aufs Handy, Bestand und Gewinn im Blick.",
  heading: "So funktioniert LootTracker",
  lead: "LootTracker merkt sich für dich, wann Produkte auf Lager kommen, was du selbst auf Lager hast und wie viel du wirklich verdienst. Unten findest du kurze Schritte für alles.",
  contents: "Inhalt",
  toLogin: "Zum Login",
  faqTitle: "Häufige Fragen",
  moreHelpTitle: "Kommst du nicht weiter?",
  moreHelp: "Schick uns eine Nachricht über Feedback im Menü der App. Wir lesen alles und antworten in der App.",
  sections: [
    {
      id: "start",
      title: "1. So fängst du an",
      intro: "Nach dem Login bekommst du eine kurze Tour, die zeigt, wo alles ist. Du kannst sie jederzeit über den Button oben neu starten.",
      steps: [
        "Hast du einen Link bekommen? Öffne ihn und wähle selbst ein Passwort. Niemand sonst sieht dieses Passwort.",
        "Melde dich danach auf loottracker.nl mit Benutzername und Passwort an.",
        "Folge der Tour oder drücke Überspringen, wenn du dich lieber selbst umsiehst.",
      ],
      tips: [
        "Möglichst einfach? Schalte unter Mein Konto (oder Team & logins) den einfachen Modus ein. Dann siehst du nur die Startseite, deinen Bestand und dein Konto.",
      ],
      image: { src: "/help/rondleiding.png", alt: "Die Tour zeigt die Menüpunkte Schritt für Schritt" },
    },
    {
      id: "beobachten",
      title: "2. Ein Produkt beobachten",
      intro: "Du willst wissen, wann etwas wieder auf Lager ist? Lass die App es beobachten.",
      steps: [
        "Such das Produkt im Webshop und kopiere den Link aus der Adresszeile.",
        "Drücke oben auf den blauen Button Produkt beobachten (Product volgen, auf dem Handy: das Pluszeichen) und füge den Link ein.",
        "Die App trägt den Shop und den Namen selbst ein. Prüfe, ob sie stimmen.",
        "Drücke Beobachten (Volgen). Ab jetzt prüft die App den Bestand selbst.",
      ],
      tips: [
        "Du kannst mehrere Links auf einmal einfügen oder den Namen eingeben und aus dem wählen, was die App schon kennt.",
        "Android: Leg LootTracker auf deinen Startbildschirm. Danach kannst du im Webshop auf Teilen tippen und LootTracker wählen.",
        "Name nicht genau bekannt? Beschreibe das Produkt unter Produkt suchen (Product zoeken) mit eigenen Worten, zum Beispiel: Blechdose mit Feuerdrache.",
        "Kommt es auf Lager, steht es unter Jetzt auf Lager und du bekommst eine Meldung. Tippe auf den grünen Button und kaufe es selbst im Webshop.",
        "Die App kauft nie etwas für dich. Halte dich an das Limit pro Kunde des Shops.",
      ],
      image: { src: "/help/start.png", alt: "Die Startseite mit Jetzt auf Lager und Produkt beobachten" },
    },
    {
      id: "telegram",
      title: "3. Meldungen aufs Handy",
      intro: "Mit Telegram bekommst du sofort eine Nachricht aufs Handy, wenn etwas auf Lager kommt.",
      steps: [
        "Installiere die kostenlose App Telegram auf deinem Handy.",
        "Öffne in Telegram den LootTracker-Bot und drücke Start.",
        "Suche in Telegram nach @userinfobot und drücke Start. Du bekommst eine Zahl: deine Id.",
        "Geh in LootTracker zu Mein Konto (oder Team & logins), trag die Zahl als Telegram chat-id ein und drücke Speichern.",
        "Drücke Test. Kommt eine Nachricht in Telegram an? Dann funktioniert es.",
      ],
      image: { src: "/help/telegram.png", alt: "Telegram unter Mein Konto verbinden" },
    },
    {
      id: "release",
      title: "4. Release-Modus für ein neues Set",
      intro: "Am Erscheinungstag eines neuen Sets zählt Geschwindigkeit. Schalte dann den Release-Modus ein.",
      steps: [
        "Geh zu Start und drücke den Button für den Release-Modus.",
        "Drei Tage lang werden deine beobachteten Produkte besonders oft geprüft (alle paar Minuten).",
        "Fertig? Drücke den Button erneut, um den Release-Modus auszuschalten.",
      ],
    },
    {
      id: "bestand",
      title: "5. Bestand und Gewinn im Blick",
      intro: "Trag alles, was du kaufst und verkaufst, in die App ein. Dann siehst du genau, was du hast und was du nach allen Kosten wirklich verdienst.",
      steps: [
        "Etwas gekauft? Trag es auf Start unter Einkauf (Inkoop invoeren) ein oder geh zu Bestand und drücke Voorraad toevoegen (Bestand hinzufügen).",
        "Etwas verkauft? Such es unter Bestand und trag den Verkauf mit Preis und Plattform ein.",
        "Die App zieht Plattformgebühren, Versand und Verpackung ab und zeigt deinen echten Gewinn.",
      ],
      tips: [
        "Auf Start zeigt Minimum (Minimaal) den niedrigsten Preis, zu dem du noch ohne Verlust verkaufst.",
        "Vertippt? Klappe die Zeile auf und drücke auf Regel aanpassen (Zeile ändern) oder auf aanpassen (ändern) hinter einem Verkauf.",
        "Unter Verkopen (Verkäufe) siehst du deinen Gewinn pro Monat, Plattform und Produkt. Mit dem Button Excel lädst du die Liste herunter.",
      ],
      image: { src: "/help/voorraad.png", alt: "Dein Bestand mit Einkaufspreis, Verkäufen und Gewinn" },
    },
    {
      id: "plattformen",
      title: "6. Wo verkaufst du am besten?",
      intro: "Jede Plattform hat andere Gebühren. Unter Wo verkaufen (Verkoopplatformen) vergleichst du alle auf einmal.",
      steps: [
        "Gib den Preis ein, zu dem du verkaufen willst, und wenn du magst die Versandkosten.",
        "Du siehst pro Plattform (zum Beispiel Whatnot, eBay, Cardmarket und Vinted), was dir bleibt.",
        "Gebühren geändert? Du kannst sie unter Gebühren pro Plattform selbst anpassen.",
      ],
      image: { src: "/help/platformen.png", alt: "Verkaufsplattformen vergleichen" },
    },
    {
      id: "whatnot",
      title: "7. Whatnot verbinden",
      intro: "Du verkaufst auf Whatnot? Verbinde dein Konto, dann kommen Verkäufe und Angebote automatisch in die App. Die App kann nur lesen und ändert nichts auf Whatnot.",
      steps: [
        "Geh zu Start und such den Bereich Whatnot.",
        "Folge den Schritten: Erstelle auf whatnot.com einen Schlüssel (Token) nur mit den Rechten read:orders und read:inventory.",
        "Füge den Schlüssel in der App ein und drücke Verbinden.",
      ],
      tips: ["Schick deinen Schlüssel nie per WhatsApp, Mail oder Chat. Füge ihn nur in der App ein."],
    },
    {
      id: "team",
      title: "8. Jemanden mithelfen lassen",
      intro: "Du arbeitest mit jemandem zusammen? Gib der Person einen eigenen Login. Ihr seht dieselben Produkte, denselben Bestand und dieselben Meldungen.",
      steps: [
        "Geh zu Team & logins und gib unter Login hinzufügen einen Benutzernamen ein.",
        "Du bekommst einen Link. Schick ihn der anderen Person.",
        "Mit dem Link wählt sie selbst ein Passwort. Der Link gilt 72 Stunden.",
      ],
      tips: ["Passwort vergessen? Erstelle unter Team & logins einen neuen Link für die Person."],
    },
    {
      id: "alles",
      title: "9. Alle Funktionen (voller Modus)",
      intro: "Ist der einfache Modus aus, siehst du mehr Bereiche im Menü. Sie stehen in Gruppen: Klicke auf eine Gruppe, um sie zu öffnen. Die wichtigsten:",
      steps: [
        "Producten und Sets: alle Produkte und Sets mit Ziel- und Höchstpreis.",
        "Releaseplanner: Produkte für ein neues Set vorbereiten. Am Erscheinungstag startet die Beobachtung von selbst.",
        "Live voorraad: Bestand und Preis pro Shop, plus alle Meldungen.",
        "Marktprijzen und Prijsverloop: Verkaufs- und Angebotspreise im Zeitverlauf.",
        "Kansenscanner: Jedes Produkt bekommt eine Punktzahl von 0 bis 100, und du siehst genau, woher sie kommt.",
        "Aankopen und Budget: Einkäufe im Rahmen deines Budgets planen. Kaufen tust du immer selbst.",
      ],
      tips: [
        "Suchst du etwas? Drücke oben auf Zoeken (Suche) oder auf Strg + K und tippe eine Seite, ein Produkt, ein Set oder einen Shop ein.",
      ],
      image: { src: "/help/overzicht.png", alt: "Die Übersicht im vollen Modus" },
    },
    {
      id: "abo",
      title: "10. Abo und deine Daten",
      steps: [
        "Unter Abo (Abonnement) siehst du dein aktuelles Abo und wann deine Testphase endet.",
        "Dort lädst du deine ganze Verwaltung als Excel-Datei (alles) und als Word-Datei (Übersicht zum Lesen oder Drucken) herunter. Das geht auch noch nach der Kündigung. Die Dateien sind auf Niederländisch.",
        "Willst du ganz weg? Lade zuerst deine Verwaltung herunter und lösche danach dein Konto. Beim Löschen wird alles entfernt.",
      ],
    },
  ],
  faq: [
    { q: "Kauft die App automatisch für mich?", a: "Nein. Die App zeigt, wann etwas auf Lager ist. Kaufen tust du immer selbst im Webshop." },
    { q: "Ich bekomme keine Meldungen. Warum?", a: "Prüfe drei Dinge: Ist Telegram verbunden (drücke Test), beobachtest du das Produkt, und ist der Shop eingeschaltet? Auf der Startseite siehst du, ob noch etwas eingerichtet werden muss." },
    { q: "Ich habe mein Passwort vergessen.", a: "Drücke beim Login auf Passwort vergessen. Keine E-Mail-Adresse im Konto? Bitte den Inhaber deines Kontos um einen neuen Link." },
    { q: "Wer kann meine Daten sehen?", a: "Nur die Personen mit einem Login in deinem Konto. Andere Firmen sehen nichts von deinen Produkten, deinem Bestand oder deinen Verkäufen." },
    { q: "Funktioniert es auf dem Handy?", a: "Ja. Öffne loottracker.nl im Browser deines Handys. Tipp: Leg die Seite auf deinen Startbildschirm, dann öffnet sie sich wie eine App." },
  ],
};

export const HELP: Record<Lang, HelpContent> = { nl: NL, en: EN, de: DE };
