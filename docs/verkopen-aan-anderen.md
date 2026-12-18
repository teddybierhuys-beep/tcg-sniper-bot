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
| `LAUNCH_OFFER_COUNT`, `LAUNCH_OFFER_DAYS` | Lanceringsactie: de eerste N bedrijven krijgen zoveel dagen gratis | 10, 90 |
| `MOLLIE_API_KEY` | Zet abonnementen aan (Mollie). Zonder sleutel is alles gratis | leeg |
| `PRICE_BASIC_CENTS`, `PRICE_PRO_CENTS` | Prijzen per maand in centen | 1500, 3000 |
| `AI_LIMIT_TRIAL`, `AI_LIMIT_BASIC`, `AI_LIMIT_PRO` | AI-vragen per maand (-1 = onbeperkt) | 10, 0, 100 |
| `RESEND_API_KEY`, `MAIL_FROM` | E-mails voor "wachtwoord vergeten" | leeg |
| `SUPPORT_EMAIL` | Contactadres dat klanten zien | leeg |

Mollie stuurt betaalberichten naar `<jouw adres>/api/billing/webhook`; dat gaat vanzelf goed zolang
de app via https bereikbaar is.

## Juridische teksten

Concepten in `backend/app/legal/` (voorwaarden, privacy, verwerkersovereenkomst). Ze staan op
/voorwaarden, /privacy en /verwerkersovereenkomst. Laat ze nakijken en vul de [haken] in voordat je
`SIGNUP_ENABLED` aanzet.

## Betaalde hosting

Zie `deploy/render-betaald.yaml`. Nog niet actief.

## Feedback

Klanten sturen ideeën en problemen via "Feedback geven". Jij ziet ze onderaan /beheer, kunt antwoorden en ze op gepland of opgelost zetten; de klant ziet je antwoord.
