# De app verkopen aan andere kaartverkopers

Deze versie kan door meerdere bedrijven tegelijk gebruikt worden. Elk bedrijf heeft een eigen,
afgeschermde omgeving ("werkruimte").

## Wat elk bedrijf voor zichzelf heeft

Inkopen, voorraad, verkopen, deals, budget, leveranciers, volglijsten, meldingen, instellingen,
Whatnot-koppeling, verkoopplatformen en kosten, en eigen logins. Andere bedrijven zien hier niets
van. Dit wordt automatisch afgedwongen in de database-laag (`app/database/tenancy.py`) en getest in
`backend/tests/test_workspaces.py`.

## Wat iedereen deelt

De productcatalogus (sets, producten), winkels en wat de app bij winkels ziet (voorraad, prijzen),
en marktprijzen. Een winkelpagina wordt maar één keer bekeken, hoeveel bedrijven hem ook volgen.
Alleen jouw eigen bedrijf (de eerste werkruimte) mag winkels, sets en producten aanpassen of
verwijderen, en demo-gegevens laden.

Nog te doen: streefprijs, maximale prijs en gewenst aantal staan nu op het gedeelde product. Die
moeten per bedrijf worden voordat veel klanten de Product Manager gebruiken.

## Schakelaars (Render, Environment)

| Variabele | Wat het doet | Standaard |
| --- | --- | --- |
| `SIGNUP_ENABLED` | `true` = nieuwe bedrijven kunnen zich aanmelden op /aanmelden | uit |
| `TRIAL_DAYS` | Lengte van de gratis proefperiode | 14 |
| `LAUNCH_OFFER_COUNT`, `LAUNCH_OFFER_DAYS` | Lanceringsactie: de eerste N bedrijven krijgen zoveel dagen gratis | 100, 90 |
| `MOLLIE_API_KEY` | Zet abonnementen aan (Mollie). Zonder sleutel is alles gratis | leeg |
| `PRICE_BASIC_CENTS`, `PRICE_PRO_CENTS`, `PRICE_MAX_CENTS` | Prijzen per maand in eurocenten van Basis, Plus en Max. Voor pond en dollar: `PRICE_MAX_GBP_CENTS`, `PRICE_MAX_USD_CENTS` enzovoort | 1500, 3000, 5000 |
| `AI_LIMIT_TRIAL`, `AI_LIMIT_BASIC`, `AI_LIMIT_PRO`, `AI_LIMIT_MAX` | AI-vragen per maand (-1 = onbeperkt) | 10, 0, 100, 100 |
| `RESEND_API_KEY`, `MAIL_FROM` | E-mails voor "wachtwoord vergeten" | leeg |
| `SUPPORT_EMAIL` | Contactadres dat klanten zien: achter de knop Contact rechtsboven en in de voorwaarden. Leeg = geen knop | leeg |
| `LEGAL_NAME`, `LEGAL_KVK`, `LEGAL_ADDRESS`, `LEGAL_CITY` | Jouw bedrijfsgegevens in de voorwaarden (naam, KvK-nummer, adres, plaats van de rechtbank) | leeg |

Mollie stuurt betaalberichten naar `<jouw adres>/api/billing/webhook`; dat gaat vanzelf goed zolang
de app via https bereikbaar is.

## Pakketten

Basis volgt 25 winkellinks, Plus 250 en Max onbeperkt. Eén winkellink is één product bij één winkel;
alleen links die aanstaan tellen mee. Plus heet in de code en in de instellingen `pro`. De aantallen
staan in `backend/app/services/plans.py`.

**Snelheid.** De app wacht 10 seconden tussen twee pagina's van dezelfde winkel: hooguit 6 pagina's per
minuut per winkel, voor alle klanten samen. Een pagina die meerdere klanten volgen telt één keer.
Klanten zijn om de beurt: elk krijgt één pagina, de langst niet bekeken eerst. Wie heel veel volgt,
gebruikt dus alleen de tijd die anderen overlaten (1000 pagina's bij één winkel duren bijna 3 uur of
langer). Na 30 pagina's (`SCANNER_PAGES_PER_TURN`) is de volgende winkel aan de beurt. Links van
klanten zonder lopende proef of abonnement worden niet bekeken.

**Overstappen.** Een betalende klant stapt zelf over op /abonnement. Een groter pakket gaat meteen in,
na betaling van het prijsverschil voor de rest van de periode. Een kleiner pakket gaat in bij de
volgende betaling. De betaaldag verandert niet. Zijn er dan te veel links, dan blijven de oudste
aanstaan en gaat de rest uit (niets wordt verwijderd). Extra logins moet de klant eerst zelf
verwijderen. Wisselen tussen maand en jaar of van valuta kan alleen door op te zeggen en opnieuw te kiezen.

## Juridische teksten

Teksten in `backend/app/legal/` (voorwaarden, privacy, verwerkersovereenkomst). Ze staan op
/voorwaarden, /privacy en /verwerkersovereenkomst. Voordat je `SIGNUP_ENABLED` aanzet:

1. Vul de `LEGAL_...` instellingen en `SUPPORT_EMAIL` in. /beheer laat zien wat nog ontbreekt.
2. Laat de teksten nakijken door een jurist, vooral artikel 7 (aansprakelijkheid).

**Akkoord.** Iedereen met een login moet akkoord gaan voordat de app werkt: bedrijven bij het
aanmelden, teamleden na hun eerste login. Alleen jij als eigenaar van de app niet. De server
weigert anders alles, behalve opzeggen, gegevens downloaden en account verwijderen. In de tabel
`terms_acceptances` staat wie wanneer met welke versie akkoord ging, met een vingerafdruk van de
precieze tekst. Verwijdert een klant zijn account, dan verdwijnt dit bewijs ook.

**Tekst wijzigen.** Pas de tekst aan en verhoog `TERMS_VERSION` in `backend/app/services/terms.py`.
Iedereen moet dan opnieuw akkoord gaan. Meld belangrijke wijzigingen 30 dagen van tevoren (artikel 11).

## Privacy (AVG)

Wat de app regelt, wat jij moet doen, het stappenplan voor datalekken en het register: zie [avg.md](avg.md).

## Administratie meenemen bij opzeggen

De eigenaar van een account downloadt op de abonnementspagina de hele administratie als Excel (alles)
en Word (overzicht). Bij opzeggen en bij account verwijderen vraagt de app er zelf om. Het werkt ook
na de proefperiode of het abonnement, tot het account verwijderd is. Code:
`backend/app/services/administration/`. Komt er een tabel met klantgegevens bij, dan hoort die ook in
`collect.py`; een test controleert dat.

## Betaalde hosting

Zie `deploy/render-betaald.yaml`. Nog niet actief.

## Feedback

Klanten sturen ideeën en problemen via "Feedback geven". Jij ziet ze onderaan /beheer, kunt antwoorden en ze op gepland of opgelost zetten; de klant ziet je antwoord.
