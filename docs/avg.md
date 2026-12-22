# AVG (privacy)

Voor de eigenaar van LootTracker: wat de app zelf regelt, wat jij moet doen, en wat een jurist nog
moet nakijken. Bijgewerkt op 2026-12-22. Dit is geen juridisch advies.

De openbare teksten staan in `backend/app/legal/`. Verander je een bewaartermijn in
`backend/app/core/config.py`, pas dan ook de teksten aan.

## Wat de app zelf regelt

| Onderwerp | Hoe |
| --- | --- |
| Inzien en meenemen | Eigenaar van een account: Excel, Word en JSON op /abonnement, ook na opzeggen |
| Verbeteren | Bedrijfsnaam en e-mailadres op /abonnement (met wachtwoord). Het oude adres krijgt een bericht |
| Wissen | Account verwijderen op /abonnement wist alles, ook de aanmelding op de wachtlijst |
| Wachtlijst | Bevestigen en afmelden met een persoonlijke link; afmelden kan ook onderaan de pagina |
| Bewaartermijn wachtlijst | 12 maanden na aanmelding gewist, elke nacht (`WAITLIST_RETENTION_DAYS`) |
| Bewaartermijn klanten | 12 maanden na het einde van proefperiode of abonnement staat in /beheer "Wissen" (`INACTIVE_RETENTION_DAYS`). **Dat wissen doe jij**, het gaat niet vanzelf |
| Cookies | Alleen de inlogcookie en een paar instellingen in de browser. Een cookiebanner is niet nodig zolang er geen statistieken of advertenties bij komen |
| Betaalgegevens | Worden ingevuld bij Mollie, nooit in de app. Alleen het klantnummer staat in de database |
| Logs | Geen gebruikersnamen of e-mailadressen in de logs van de app |

## Wat jij moet doen

**Voordat je de wachtlijst breed deelt of klanten toelaat**
1. Vul je naam en contactadres in (`LEGAL_NAME`, `LEGAL_ADDRESS`, `SUPPORT_EMAIL`). Mensen moeten weten wie hun
   gegevens krijgt. Nu staat er "[bedrijfsnaam volgt]".
2. Stel `RESEND_API_KEY` en `MAIL_FROM` in. Zonder e-mail kan niemand zijn aanmelding bevestigen.
3. Bewaar een kopie van de verwerkersovereenkomsten: Render (render.com/dpa), Resend (Documents in je
   account) en Anthropic (hoort bij de zakelijke voorwaarden). Die gelden automatisch. Mollie heeft er geen nodig:
   dat bedrijf is zelf verantwoordelijk.

**Daarna**
- Stuur e-mails over de lancering alleen naar adressen die in /beheer **bevestigd** zijn. Zet in elke e-mail wie
  je bent en een afmeldlink.
- Kijk elke maand in /beheer of er klanten gewist moeten worden. Mail ze eerst, zodat ze kunnen downloaden.
- Beantwoord privacyvragen binnen een maand. Controleer dat de vraag van het adres van het account komt.
- Zet je een nieuwe dienst aan die persoonsgegevens krijgt? Meld dat klanten 30 dagen van tevoren en pas de teksten aan.
- Zet je een oude back-up terug? Wis dan opnieuw wie intussen verwijderd was.

## Datalek: wat te doen

Een datalek is elk verlies van, of ongewenste toegang tot, persoonsgegevens. Ook een e-mail naar de verkeerde persoon.

1. **Meteen stoppen.** Zet de app stil in Render als dat nodig is. Verander wachtwoorden en sleutels. Verander je
   `SECRET_KEY`, dan moeten Whatnot-koppelingen en tweestapsverificatie opnieuw worden ingesteld.
2. **Opschrijven.** Wanneer ontdekt, wat er gebeurde, welke gegevens, hoeveel mensen, wat je deed. Bewaar de logs snel:
   Render houdt ze op het Hobby-abonnement maar 7 dagen vast.
3. **Binnen 48 uur** de klanten inlichten van wie gegevens zijn gelekt. Dat staat in de verwerkersovereenkomst.
4. **Binnen 72 uur** na ontdekking melden bij de Autoriteit Persoonsgegevens (autoriteitpersoonsgegevens.nl), als het gaat om
   gegevens waar jij zelf verantwoordelijk voor bent (accounts, wachtlijst). Dat hoeft niet als er waarschijnlijk geen
   risico is voor de mensen om wie het gaat. Weet je nog niet alles? Meld toch en vul later aan.
5. **De mensen zelf** inlichten als zij een hoog risico lopen, bijvoorbeeld bij gelekte wachtwoorden.
6. Houd van elk datalek een lijstje bij, ook als je het niet hoefde te melden. Bewaar dat buiten deze openbare repository.

## Register van verwerkingen (artikel 30)

Verantwoordelijke: de eigenaar van LootTracker (naam en contact: zie de privacyverklaring). Beveiliging: zie
[security.md](security.md). Ontvangers buiten de EU: Data Privacy Framework (Render, Resend) en modelcontracten
(Render, Resend, Anthropic).

**Als verantwoordelijke**

| Verwerking | Van wie | Gegevens | Grondslag | Ontvangers | Bewaartermijn |
| --- | --- | --- | --- | --- | --- |
| Accounts en inloggen | Klanten | Bedrijfsnaam, e-mail, gebruikersnaam, wachtwoordhash, tweestapsgegevens, akkoord | Overeenkomst; gerechtvaardigd belang (bewijs) | Render, Resend | Tot verwijderen, max. 12 maanden na einde |
| Abonnementen | Klanten | Bedrijfsnaam, e-mail, Mollie-nummers, betaalstatus | Overeenkomst | Mollie, Render | Zo lang als het account |
| Eigen administratie | Klanten | Betalingen en facturen | Wettelijke plicht | Mollie, boekhouder | 7 jaar |
| Wachtlijst | Geïnteresseerden | E-mail, taal, land, platforms, verkoop per maand, wie uitnodigde | Toestemming | Render, Resend | Tot afmelden, max. 12 maanden |
| Feedback | Klanten | Bericht en pagina | Gerechtvaardigd belang | Render | Zo lang als het account |
| Logs | Bezoekers | IP-adres, tijdstip, pagina | Gerechtvaardigd belang | Render | 7 dagen (Hobby), max. 30 |

**Als verwerker voor klanten**

| Verwerking | Van wie | Gegevens | Subverwerkers |
| --- | --- | --- | --- |
| Administratie van de klant | Teamleden, leveranciers, kopers | Logins, chat-id's, contactgegevens van leveranciers, bestelnummers | Render, Resend, Anthropic (alleen AI-analist) |

## Voor de jurist

1. Kloppen de rollen: teamleden van een klant als verwerker, abonnementen als verantwoordelijke?
2. Is de verwerkersovereenkomst volledig en geldig als klanten er met een vinkje akkoord op gaan?
3. Kan de beperkte aansprakelijkheid uit de voorwaarden ook voor privacyschade gelden?
4. Het bewijs van akkoord verdwijnt als een klant zijn account verwijdert, en het bewijs van toestemming bij afmelden van
   de wachtlijst. De ACM kan tot 5 jaar na een e-mail om bewijs vragen. Wat mag en moet je bewaren?
5. Is Telegram terecht geen subverwerker, en klopt de uitleg over doorgifte?
6. Zijn de bewaartermijnen van 12 maanden redelijk?
7. Voor de start in Duitsland en het Verenigd Koninkrijk: de volledige teksten in die talen, een Duits Impressum, en of er in
   het Verenigd Koninkrijk een vertegenwoordiger nodig is.
