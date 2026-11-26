# Fase 1 – Haalbaarheidsanalyse Marktplaats Reposter

**Datum:** 23 november 2026
**Status:** ter beoordeling. Er is nog geen code geschreven; dit document is de basis voor fase 2.

---

## 0. Samenvatting

1. **Er bestaat een officiële Marktplaats-API (versie 2), maar die is niet vrij toegankelijk.** Je kunt je niet zelf aanmelden: je moet contact opnemen met Marktplaats, waarna je eventueel een `client_id` en `client_secret` krijgt. In de praktijk is de API bedoeld voor zakelijke "API-partners". Als particulier is de kans op toegang klein. Daarom ontwerp ik de app zo dat hij **volledig werkt zonder API**. Een API-koppeling kan later als losse module worden toegevoegd.

2. **Volledig automatisch publiceren is voor jou niet toegestaan.** De gebruiksvoorwaarden zeggen letterlijk:
   > "Het is niet toegestaan om Advertenties op het Platform te plaatsen via een geautomatiseerd systeem, of op enige andere wijze anders dan via de 'Plaats Advertentie' knop, tenzij Marktplaats daarvoor toestemming heeft gegeven (bijvoorbeeld in het geval van API partners)."

   De laatste handeling, het plaatsen zelf, doe je dus altijd zelf op marktplaats.nl.

3. **Je belangrijkste doel is wél volledig haalbaar, binnen de regels.** Dat doel is: nooit meer foto's terugzoeken en nooit meer teksten opnieuw typen. De app bewaart per advertentie alle tekst en foto's lokaal. Met één klik op **"Opnieuw klaarzetten"** maakt hij een map met de foto's in de juiste volgorde. Daarnaast toont hij alle velden met kopieerknoppen. Een advertentie opnieuw plaatsen kost dan naar schatting **1 à 2 minuten** in plaats van een kwartier zoeken en typen.

4. **Verlengen is beter dan opnieuw plaatsen.** Zolang een advertentie nog actief is, verleng je hem in Mijn Marktplaats. Dat is de officiële en snelste route: advertentie, foto's, advertentienummer en reacties blijven behouden. De app moet je daarom vooral **op tijd laten verlengen** (herinneringen 7, 3 en 1 dag vooraf). Opnieuw plaatsen is voor advertenties die tóch verlopen zijn.

5. **Je bestaande advertenties automatisch importeren kan zonder API niet volledig.** Er zijn drie toegestane alternatieven:
   - **(a) eenmalig snel invoeren:** tekst plakken en foto's erin slepen;
   - **(b) je eigen advertentiepagina opslaan** in je browser (Ctrl+S) en die door de app laten inlezen;
   - **(c) een AVG-inzageverzoek** bij Marktplaats, voor een kopie van je eigen gegevens.

6. **Foto's van Marktplaats zijn verkleind.** De API levert foto's van maximaal ongeveer 726 pixels; de originele resolutie staat alleen in je eigen fotobibliotheek. De app kan je originelen daar automatisch terugvinden via beeldvergelijking en koppelt ze daarna blijvend aan de advertentie. Dat zoeken gebeurt één keer en daarna nooit meer.

---

## 1. Wat ik heb onderzocht

| Onderwerp | Bron |
|---|---|
| Officiële API: toegang, inloggen, functies | Marktplaats API 2.0- en 1.0-documentatie (api.marktplaats.nl/docs), officiële API-gebruikershandleiding (ecg-marktplaats.github.io) |
| Looptijd, verlengen, verlopen, verwijderen | Marktplaats Help & Info (help.marktplaats.nl) |
| Regels over automatisering en dubbele advertenties | Marktplaats Gebruiksvoorwaarden, Marktplaats Pro-voorwaarden |
| Eigen gegevens opvragen | Marktplaats Privacyverklaring, helpartikel "Ik wil mijn gegevens opvragen" |

**Over de betrouwbaarheid.** Vanuit deze ontwikkelomgeving kon ik marktplaats.nl niet rechtstreeks openen. De bevindingen komen uit zoekresultaten die de officiële pagina's citeren. Sommige helppagina's en voorwaardenversies zijn ouder. Waar iets niet zeker is, staat dat erbij, en die punten staan ook in hoofdstuk 6 (open punten).

---

## 2. Bevindingen

### 2.1 De officiële Marktplaats-API

| Vraag | Antwoord | Zekerheid |
|---|---|---|
| Bestaat er een officiële API? | Ja, een REST-API met JSON (versie 2.0, en de oudere 1.0). | Zeker |
| Kan ik me zelf aanmelden? | Nee. Volgens de documentatie is er geen automatische registratie: *"In order to register your application, please contact Marktplaats."* Na contact krijg je een `client_id` en `client_secret`. | Zeker |
| Voor wie is de API? | De documentatie spreekt steeds over "API partners" (bijvoorbeeld autodealers, makelaars en Pro-verkopers via gecertificeerde partners). Of een particulier toegang krijgt, staat nergens; derde partijen melden dat alleen zakelijke accounts toegang krijgen. | Waarschijnlijk alleen zakelijk |
| Inlogmethode | OAuth 2.0 (*authorization code*). Toegangstokens zijn 24 uur geldig en verversingstokens verlopen niet. | Zeker |
| Eigen advertenties opvragen | Ja: `GET /v2/users/{userId}/advertisements`, met maximaal 100 per keer. In die lijst ontbreken de kenmerken; die haal je per advertentie apart op. | Zeker |
| Status en verloopdatum | Elke advertentie heeft een status (`online` of `deactivated`), een `startDate`, een `closeDate` en een veld `renewPossible`. | Zeker |
| Verlengen via de API | Ja: `POST /v2/advertisements/{id}/renew`. Volgens de v1-documentatie kan dat alleen kort voor het verlopen, meestal binnen ongeveer 7 dagen. | Waarschijnlijk |
| Advertentie plaatsen via de API | Ja: `POST /v2/advertisements`, met verplichte velden per categorie (via de endpoints voor categorieën en kenmerken). | Zeker |
| Foto's uploaden via de API | **Alleen via internetadressen (URL's).** De API haalt de foto zelf op van een openbare URL; uploaden vanaf je eigen computer kan niet. Toegestaan zijn JPG, PNG en BMP tot 8 MB. | Zeker |
| Foto's downloaden via de API | Ja, maar alleen verkleind: small (64 px), medium (358 px), large (498 px) en xlarge (726 px). Het origineel is niet beschikbaar. | Zeker |

**Conclusie.** De API kan bijna alles wat jij wilt, maar alleen als Marktplaats je toegang geeft. Ook dan is er een beperking die botst met je eis "geen externe opslag van mijn foto's": foto's moeten tijdelijk via een openbare URL bereikbaar zijn om ze te kunnen uploaden.

### 2.2 Gebruiksvoorwaarden

| Regel | Gevolg voor de app |
|---|---|
| Plaatsen mag alleen via de knop "Plaats Advertentie", tenzij Marktplaats toestemming geeft, bijvoorbeeld aan API-partners. | Zonder API publiceert de app **niet** zelf. Hij bereidt alles voor; jij plaatst. |
| Plaatsen namens anderen is niet toegestaan, en je mag je inloggegevens niet aan anderen geven. | De app logt nooit namens jou in en slaat je Marktplaats-wachtwoord niet op. |
| Pro-voorwaarden: geen gebruik "via scripts, bots of soortgelijke software", behalve via een goedgekeurde feed. | Er komt geen browserautomatisering (bots) in de app. |
| Identieke advertenties mogen niet tegelijk online staan, en hetzelfde object mag niet in meerdere actieve advertenties. | De app voorkomt dat je een advertentie opnieuw klaarzet terwijl de vorige nog actief is. |
| Een oudere versie van de voorwaarden staat het opnieuw plaatsen van een identieke advertentie na verwijdering toe als er een geldige reden is (bijvoorbeeld per ongeluk verwijderd of een koop die niet doorging). | Verwijderen en opnieuw plaatsen om hoger in de lijst te komen is dus niet de bedoeling. De app ondersteunt dat niet. |
| Marktplaats verbiedt het systematisch opvragen en hergebruiken van zijn gegevens (Databankenwet) en blokkeert scrapers. | De app scrapet niet en gebruikt geen onofficiële endpoints. |

### 2.3 Looptijd, verlengen en verlopen

- **Looptijd:** gratis en betaalde advertenties blijven standaard **vier weken** actief. De voorwaarden zeggen "tenminste 28 dagen".
- **Verlengen:** dat kan alleen via Mijn Marktplaats (i-icoon bij de advertentie → "Advertentie verlengen"). Promoten verlengt een advertentie niet.
- **Herinnering van Marktplaats:** voor een gratis advertentie stuurt Marktplaats **7 dagen van tevoren** een e-mail; voor een betaalde advertentie 60 uur van tevoren.
- **Verlopen:** als je niet op tijd verlengt, verloopt de advertentie.
- **Verwijderd = weg:** *"Een verwijderde advertentie kun je niet opnieuw online plaatsen."* **Verwijder daarom nooit een advertentie voordat hij in je archief staat.**
- **Aantal advertenties:** er is geen algemeen maximum, maar in sommige categorieën geldt een limiet op het aantal gratis advertenties dat tegelijk actief mag zijn.
- **Verlengen kan maximaal 3 keer.** Dat is de ervaring van de opdrachtgever en het komt overeen met een externe bron, maar het is niet officieel bevestigd. Daarna verloopt de advertentie definitief en moet hij opnieuw geplaatst worden. Uitgaande van 4 weken per periode is de maximale levensduur ongeveer 16 weken. Dit staat als instelbare standaardwaarde in de app.

### 2.4 Je eigen gegevens exporteren (AVG)

- Via het privacyformulier van Marktplaats kun je een inzageverzoek doen. Marktplaats controleert eerst je identiteit.
- Volgens een oudere privacyverklaring lever je dan een kopie *"in een gestructureerde, gangbare en machineleesbare vorm"* aan.
- **Onbekend:** of die export ook je advertentieteksten, kenmerken en foto's bevat, en in welk formaat. Het antwoord kan tot een maand duren.
- **Geschikt voor:** een eenmalige import van je geschiedenis. Niet geschikt voor dagelijks gebruik.

### 2.5 Foto's: wat is er beschikbaar?

| Bron | Resolutie | Opmerking |
|---|---|---|
| Je eigen fotobibliotheek (telefoon, pc, map) | **Origineel** | De beste bron. Moet één keer gekoppeld worden. |
| Marktplaats (API of opgeslagen pagina) | Verkleind (API max. ca. 726 px) | Goed genoeg om opnieuw te plaatsen, maar niet het origineel. |

Marktplaats verkleint geüploade foto's zelf en adviseert geen foto's groter dan 1024×1024 aan te leveren. Voor het opnieuw plaatsen is een verkleinde kopie dus bruikbaar. Het archief bewaart toch altijd het beste exemplaar dat beschikbaar is.

**Oplossing voor "originele resolutie":** perceptuele hashing. Elke foto krijgt een "vingerafdruk" die gelijk blijft bij verkleinen of hercomprimeren. Wijs je je fotobibliotheek één keer aan, dan zoekt de app bij elke Marktplaats-foto automatisch het origineel. Daarna is de koppeling blijvend.

### 2.6 Wat valt af

| Methode | Waarom niet |
|---|---|
| Scrapen van marktplaats.nl | In strijd met de voorwaarden en de Databankenwet, en risico op blokkade van je account. |
| Onofficiële of interne endpoints van de website of app | Niet toegestaan zonder jouw expliciete toestemming. Ik raad het ook af: ze veranderen zonder aankondiging en je account loopt risico. |
| Bots die inloggen, formulieren invullen en op "Plaats" klikken | Expliciet verboden ("geautomatiseerd systeem", "scripts, bots"). |
| Omzeilen van CAPTCHA's, limieten of controles | Gaat er niet in, conform je opdracht. |

---

## 3. Eerlijk overzicht: wat kan automatisch en wat niet?

Legenda: **Automatisch** = de app doet het zelf, zonder Marktplaats. **Met API** = alleen mogelijk als Marktplaats je API-toegang geeft. **Jij** = jouw handeling of bevestiging is nodig.

| Functie | Zonder API | Met API |
|---|---|---|
| Advertentiegegevens bewaren, versies en geschiedenis | Automatisch | Automatisch |
| Fotoarchief: kopiëren, volgorde, miniaturen, duplicaten herkennen | Automatisch | Automatisch |
| Originele foto's terugvinden in je fotobibliotheek | Automatisch, na één keer de map aanwijzen | Automatisch |
| Bestaande advertenties importeren | **Jij**: één keer per advertentie (plakken of pagina opslaan), of via een AVG-export | Automatisch |
| Verloopdatum bijhouden | Automatisch berekend (plaatsdatum + 4 weken, per advertentie aan te passen) | Automatisch, de echte datum van Marktplaats |
| Herinneringen 7, 3 en 1 dag vooraf (instelbaar) | Automatisch | Automatisch |
| Verplichte velden en regels controleren | Automatisch (lokale regelset) | Automatisch, plus de actuele eisen per categorie van Marktplaats |
| Voorbeeldweergave en wijzigingen | Automatisch | Automatisch |
| Opnieuw klaarzetten: fotomap, tekst, plaatsingskaart | Automatisch | Automatisch |
| Meerdere advertenties tegelijk klaarzetten | Automatisch | Automatisch |
| Verlengen van een actieve advertentie | **Jij**: één klik in Mijn Marktplaats; de app herinnert je en opent de juiste pagina | Automatisch, met jouw bevestiging in de app |
| Daadwerkelijk publiceren | **Jij**: velden plakken, foto's slepen en zelf op "Plaats Advertentie" klikken | Automatisch, met jouw bevestiging in de app. Foto's moeten dan tijdelijk via een URL bereikbaar zijn. |
| Nieuw advertentienummer vastleggen | **Jij**: de nieuwe link plakken (één handeling) | Automatisch |
| Dubbele publicatie voorkomen | Automatisch (lokale blokkade) | Automatisch, plus controle bij Marktplaats |
| Back-ups | Automatisch | Automatisch |

**Grijs gebied: een invulhulp in de browser.** Technisch kan een kleine browserextensie de velden op de plaatspagina voor je invullen, waarna jij zelf op "Plaats Advertentie" klikt. Dat lijkt op het automatisch invullen dat je browser al doet voor adressen. Maar de voorwaarden verbieden plaatsen "via een geautomatiseerd systeem", en hoe streng Marktplaats dat uitlegt weet ik niet. **Dit zit daarom niet in de standaardversie.** Ik bouw het alleen als jij daar na deze uitleg uitdrukkelijk voor kiest.

---

## 4. Hoe de app voor jou gaat werken

### 4.1 Eenmalig: advertenties in het archief krijgen

Per advertentie kies je één van deze routes:

0. **Link plakken (goedgekeurd door de opdrachtgever en gebouwd in fase 2).** Je plakt de link van je eigen advertentie in de app. De app haalt die ene pagina op en leest tekst, kenmerken en foto's in.
   - **Voorwaarden:**
     - De advertentie moet nog online staan. Een verlopen advertentie is meestal niet meer op te halen. Archiveer advertenties daarom uiterlijk bij de laatste verlenging.
     - De app haalt de pagina op zonder in te loggen. Je account is bij het ophalen dus niet betrokken.
     - Foto's komen in het formaat dat Marktplaats toont, dus niet het origineel. Dat is genoeg om opnieuw te plaatsen.
   - **Risico:** dit is geautomatiseerd ophalen van een Marktplaats-pagina, ook al gaat het om één pagina per klik en om je eigen advertentie. Dat valt in het grijze gebied rond het scrapingverbod. Marktplaats kan zulke verzoeken ook blokkeren.
   - **Terugvaloptie:** de app valt dan terug op route 1 (pagina opslaan), die dezelfde inleesfunctie gebruikt.
   - **Status:** goedgekeurd en gebouwd. Getest met drie echte advertenties: alle tekst, kenmerken en foto's kwamen binnen in de resolutie die Marktplaats bewaart (bijvoorbeeld 900×1600), terwijl de app zich eerlijk als "MarktplaatsReposter" identificeert.
1. **Pagina opslaan (aanbevolen).** Open je eigen advertentie in je browser, druk op Ctrl+S en kies "Webpagina, volledig". Sleep het opgeslagen bestand in de app. De app leest titel, omschrijving, prijs, categorie, kenmerken, advertentienummer, URL en foto's uit dat lokale bestand. Er wordt niets automatisch van Marktplaats opgehaald; jij hebt de pagina zelf geopend en opgeslagen.
   *Let op:* deze inleesfunctie moet ik bouwen en testen met een paar echte opgeslagen pagina's van jou. Als Marktplaats zijn pagina-opbouw verandert, moet de inleesfunctie worden bijgewerkt.
2. **Snel invoeren.** Plak de teksten in het formulier van de app en sleep de foto's erin. Dit werkt altijd, ook voor advertenties die al verlopen of verwijderd zijn.
3. **AVG-export.** Een eenmalige import van alles wat Marktplaats je toestuurt, als dat bruikbaar blijkt.

Daarna wijs je één keer je fotobibliotheek aan. De app zoekt dan bij elke foto automatisch het origineel.

### 4.2 Het dashboard

Je opent de app en ziet direct:

```
 ┌──────────────────────────────────────────────────────────────────────────┐
 │  Bijna verlopen (3)   Verlopen (2)   Actief (14)   Aandacht nodig (1)    │
 ├───┬──────────────────────┬─────────────┬─────────────┬───────────────────┤
 │ ☐ │ Advertentie          │ Status      │ Verloopt    │ Actie             │
 ├───┼──────────────────────┼─────────────┼─────────────┼───────────────────┤
 │ ☐ │ Vintage jas          │ Actief      │ over 3 dgn  │ [Verlengen]       │
 │ ☐ │ Design lamp          │ Verlopen    │ verlopen    │ [Opnieuw klaarz.] │
 │ ☐ │ Retro stoel          │ Actief      │ over 14 dgn │ [Bekijken]        │
 │ ☐ │ Eiken tafel          │ Aandacht    │ foto ontbr. │ [Oplossen]        │
 └───┴──────────────────────┴─────────────┴─────────────┴───────────────────┘
  [Importeren]  [Geselecteerde klaarzetten]  [Fotoarchief]   Zoeken: [____]
```

Er zijn filters op titel, categorie, status en verloopdatum, en je kunt meerdere advertenties tegelijk selecteren.

### 4.3 "Opnieuw klaarzetten" (de kernfunctie)

Na één klik gebeurt automatisch het volgende:

1. De gegevens worden uit de lokale database gehaald.
2. De app controleert verplichte velden, de lengte van titel en omschrijving, het aantal foto's, de bestandsformaten en of er foto's ontbreken.
3. De app maakt een uploadmap, bijvoorbeeld `Klaargezet\Design lamp\`, met daarin:
   - de foto's als `01.jpg`, `02.jpg`, … in de juiste volgorde;
   - kopieën die automatisch rechtop gedraaid zijn, onder de 8 MB blijven en **zonder GPS-locatie** zijn (privacy). Je originelen blijven onaangeroerd.
4. Er verschijnt een **voorbeeldweergave**, waarin je nog kunt wijzigen.
5. Daarna opent de **plaatsingsassistent**.

### 4.4 De plaatsingsassistent

```
 ┌─ Opnieuw plaatsen: Design lamp ─────────────────────── stap 2 van 4 ─┐
 │  1. [Open Marktplaats-plaatspagina]   (opent in je eigen browser)    │
 │  2. Categorie:   Huis en Inrichting > Lampen > Hanglampen  [Kopieer] │
 │     Titel:       Design hanglamp messing, jaren 70         [Kopieer] │
 │     Omschrijving: (1.240 tekens)                           [Kopieer] │
 │     Prijs:       € 85,00 (vraagprijs)                      [Kopieer] │
 │     Conditie: Gebruikt   Merk: —   Verzenden: Ophalen of verzenden   │
 │  3. Foto's: [Open fotomap]  → selecteer alles (Ctrl+A), sleep naar   │
 │     Marktplaats. Volgorde 01 t/m 07 blijft behouden.                 │
 │  4. Klik op Marktplaats zelf op "Plaats advertentie".                │
 │     Plak hier de nieuwe link: [______________________] [Bevestigen]  │
 └──────────────────────────────────────────────────────────────────────┘
```

Bij meerdere advertenties loopt de assistent ze één voor één af ("volgende advertentie").

### 4.5 Bescherming tegen dubbel publiceren

- Klaarzetten kan **niet** zolang er een actieve plaatsing van die advertentie in het archief staat, tenzij je eerst bevestigt dat de oude advertentie verlopen is.
- Een klaargezette advertentie staat op "in behandeling" tot je hem bevestigt met de nieuwe link of de actie annuleert. Wil je hem nog een keer klaarzetten, dan geeft de app een duidelijke waarschuwing.
- Elk advertentienummer kan maar één keer in het archief voorkomen.
- Een bulkopdracht verwerkt elke advertentie precies één keer, ook als je halverwege stopt en later verdergaat.
- Lijkt een advertentie sterk op een andere advertentie die al actief is, dan krijg je een waarschuwing.

---

## 5. Architectuurvoorstel

### 5.1 Technologiekeuze

| Onderdeel | Keuze | Waarom |
|---|---|---|
| Taal | **Python 3.12** | Jouw voorkeur; goed onderhoudbaar en veel bibliotheken voor beeldverwerking. |
| Database | **SQLite** (ingebouwd in Python) | Eén lokaal bestand, geen server, betrouwbaar en eenvoudig te back-uppen. |
| Gebruikersinterface | **PySide6 (Qt 6)** | Een echte Windows-app met moderne uitstraling, slepen en neerzetten, fotogalerijen, systeemvak en meldingen. Gratis (LGPL). |
| Beeldverwerking | **Pillow** + **imagehash** | Draaien, verkleinen, EXIF-gegevens verwijderen en perceptuele hashes berekenen. |
| Meldingen | Windows-meldingen + Windows Taakplanner | Herinneringen komen ook als de app dicht is, zonder dat er de hele dag een programma draait. |
| Wachtwoorden en tokens | **Windows Referentiebeheer** (via `keyring`) | Alleen nodig bij een eventuele API-koppeling. Nooit in platte tekst. |
| Installatie | **PyInstaller** + **Inno Setup** → één `Setup.exe` | Dubbelklikken en klaar; je hoeft geen Python te installeren. |
| Tests | **pytest** (+ pytest-qt voor de interface) | Alle testscenario's uit fase 4 worden automatisch getest. |

**Overwogen alternatieven:**
- **Lokale webapp** (Python-server met een browserscherm): mooi vormgegeven, maar het blijft een browsertabblad, en slepen vanuit Verkenner en meldingen werken minder goed.
- **C# met WPF of WinUI:** het meest "Windows-eigen", maar wijkt af van je voorkeur voor Python en levert voor deze toepassing geen duidelijk voordeel op.
- **Electron of Tauri:** zwaarder en een extra programmeertaal, zonder duidelijke winst.

Mijn advies is daarom Python + PySide6.

### 5.2 Modules

```mermaid
flowchart TB
    UI["Gebruikersinterface (PySide6)<br/>dashboard · advertentie-editor · fotoarchief · plaatsingsassistent"]
    subgraph core["Kern (los van de interface, volledig getest)"]
        SVC["Diensten<br/>klaarzetten · bulkverwerking · validatie · herinneringen"]
        REPO["Opslaglaag<br/>SQLite + migraties"]
        PHOTO["Fotoarchief<br/>hashes · miniaturen · duplicaten · originelen zoeken"]
        BACKUP["Back-up & herstel"]
        HIST["Geschiedenis & logboek"]
    end
    subgraph plugins["Uitbreidbare koppelingen"]
        IMP["Importeurs<br/>• snel invoeren<br/>• opgeslagen pagina<br/>• AVG-export<br/>• (later) Marktplaats-API"]
        PUB["Publicatieroutes<br/>• plaatsingsassistent (handmatig)<br/>• (later) Marktplaats-API"]
    end
    RULES["Regelset (JSON)<br/>verplichte velden, limieten<br/>— aanpasbaar zonder nieuwe versie"]
    UI --> SVC
    SVC --> REPO & PHOTO & BACKUP & HIST
    SVC --> IMP & PUB
    SVC --> RULES
    TASK["Windows Taakplanner<br/>dagelijkse controle"] --> SVC
```

Importeurs en publicatieroutes zijn uitwisselbare onderdelen ("plug-ins"). Komt er later API-toegang, dan voeg ik één importeur en één publicatieroute toe. De rest van de app blijft ongewijzigd.

### 5.3 Datamodel (vereenvoudigd)

| Tabel | Inhoud |
|---|---|
| `ads` | De "stamkaart" van een advertentie: titel, omschrijving, prijs en prijstype (vraagprijs, bieden, gratis, n.o.t.k.), categorie, subcategorie, conditie, merk, overige kenmerken, verzendopties, notities. |
| `ad_revisions` | Een momentopname bij elke wijziging. Je kunt altijd zien wat er veranderd is en een oudere versie terugzetten. |
| `photos` | Elk uniek fotobestand: vingerafdruk (SHA-256), perceptuele hash, afmetingen, bron (origineel of Marktplaats-kopie) en pad in het archief. |
| `ad_photos` | De koppeling tussen advertentie en foto, met volgorde. Dezelfde foto kan in meerdere advertenties zitten zonder dubbel opgeslagen te worden. |
| `listings` | Elke plaatsing op Marktplaats: advertentienummer, URL, plaatsdatum, verloopdatum, aantal keer verlengd, status, einddatum. |
| `events` | Het logboek: geïmporteerd, gewijzigd, klaargezet, geplaatst, verlengd, verlopen, fout, back-up gemaakt. |
| `settings` | Herinneringsdagen, mappen en back-uplocatie. |

De oorspronkelijk geïmporteerde gegevens blijven altijd bewaard als eerste revisie.

### 5.4 Statusmodel

```mermaid
stateDiagram-v2
    [*] --> Concept : geïmporteerd / ingevoerd
    Concept --> Klaargezet : Opnieuw klaarzetten
    Klaargezet --> Actief : nieuwe link bevestigd
    Klaargezet --> Concept : geannuleerd
    Actief --> BijnaVerlopen : ≤ 7 dagen (instelbaar)
    BijnaVerlopen --> Actief : verlengd
    BijnaVerlopen --> Verlopen : verloopdatum voorbij
    Verlopen --> Klaargezet : Opnieuw klaarzetten
    Actief --> Verkocht : gemarkeerd als verkocht
    Verlopen --> Gearchiveerd
    Verkocht --> Gearchiveerd
```

"Aandacht nodig" is geen aparte status maar een markering. Die kan bij elke status voorkomen, bijvoorbeeld bij een ontbrekende foto, een ontbrekend verplicht veld of een onbekende verloopdatum.

### 5.5 Fotoarchief

- **Opslag op inhoud:** elke foto wordt opgeslagen onder zijn eigen vingerafdruk. Hetzelfde bestand wordt nooit twee keer opgeslagen, en een bestand wordt nooit overschreven.
- **Duplicaten herkennen:**
  - exact dezelfde foto via de SHA-256-vingerafdruk;
  - "dezelfde foto, ander formaat" via de perceptuele hash.
- **Bekijken:** een galerij met miniaturen; volgorde wijzigen door te slepen; foto's toevoegen en verwijderen.
- **Verwijderen is omkeerbaar:** een foto uit een advertentie halen verbreekt alleen de koppeling. Het bestand zelf verdwijnt pas als je de prullenbak van het archief leegt.
- **Ontbrekende foto's:** de app controleert bij het opstarten en bij het klaarzetten of alle bestanden er nog zijn, en markeert de advertentie anders als "Aandacht nodig".

### 5.6 Herinneringen

- Een taak in de Windows Taakplanner controleert dagelijks en bij het inloggen de verloopdata.
- Je krijgt een Windows-melding: "3 advertenties verlopen binnen 3 dagen". Klik je erop, dan opent de app op het tabblad "Bijna verlopen".
- De herinneringsmomenten zijn instelbaar (standaard 7, 3 en 1 dag).
- Zonder API is de verloopdatum een berekening (plaatsdatum + 4 weken) die je per advertentie kunt corrigeren. Na elke verlenging klik je op "Verlengd"; de app rekent dan opnieuw.

### 5.7 Back-ups en herstel

| Wanneer | Wat | Bewaartermijn |
|---|---|---|
| Vóór elke wijziging of bulkactie | Momentopname van de database (snel en klein) | Laatste 20 |
| Dagelijks, bij het openen van de app | Volledige back-up: database + nieuwe foto's | 7 dagelijkse, 4 wekelijkse, 12 maandelijkse |
| Bij een update van de app | Volledige back-up vóór de database-upgrade | Altijd |

- Je kunt optioneel een tweede back-uplocatie instellen, bijvoorbeeld een USB-schijf of NAS. Standaard gaat er niets naar de cloud.
- Herstellen gaat via de knop "Back-up terugzetten" in de app. Een stap-voor-stap handleiding voor herstellen met de hand komt in de documentatie (fase 5).

### 5.8 Veiligheid en privacy

- **Zonder API slaat de app géén Marktplaats-inloggegevens op.** Je logt gewoon in je eigen browser in.
- Met API-koppeling worden tokens alleen in Windows Referentiebeheer bewaard, nooit in de database of in een tekstbestand.
- Uploadkopieën worden ontdaan van GPS-locatie en andere EXIF-gegevens. Je originelen blijven onaangeroerd.
- Er wordt geen telemetrie of gebruiksdata verstuurd. De enige optionele netwerkverbinding is de controle op updates, en die kun je uitzetten.
- Alle gegevens staan op je eigen computer, standaard in `%LOCALAPPDATA%\MarktplaatsReposter\`. Je kunt een andere map kiezen, bijvoorbeeld op schijf D:.

### 5.9 Installatie en updates

- Installeren: download `MarktplaatsReposter-Setup.exe` en dubbelklik. Er verschijnt een snelkoppeling in het Startmenu.
- Updaten: installeer de nieuwe versie over de oude heen. Je gegevens staan apart van het programma en blijven behouden. De app maakt eerst automatisch een back-up en werkt daarna de database bij.
- Je hebt geen Python, geen abonnement en geen account nodig.

---

## 6. Risico's en open punten

| Risico of open punt | Gevolg | Aanpak |
|---|---|---|
| Marktplaats verandert de opbouw van zijn webpagina's | De inleesfunctie voor opgeslagen pagina's werkt dan niet meer | Snel invoeren blijft altijd werken. De inleesfunctie wordt zo gebouwd dat hij bij fouten meldt wat hij niet kon lezen, in plaats van stil verkeerde gegevens over te nemen. |
| Marktplaats-eisen veranderen (verplichte velden, limieten) | De controle in de app loopt achter | De regels staan in een los, aanpasbaar bestand. Uiteindelijk controleert Marktplaats zelf bij het plaatsen. |
| Exacte titel- en tekstlimieten en het maximumaantal foto's voor particulieren | Niet officieel bevestigd voor de website (de API noemt 24 tot 99 foto's, afhankelijk van type account en categorie) | In fase 2 vaststellen en in de regelset zetten. |
| Hoe vaak verlengen mag | Volgens de opdrachtgever 3 keer; niet officieel bevestigd | Instelbaar (standaard 3). De app telt per advertentie de verlengingen en waarschuwt bij de laatste: "archiveer nu, hierna verloopt hij definitief". |
| Link-import (route 0) wordt geblokkeerd of de pagina-opbouw verandert | Ophalen via link werkt (tijdelijk) niet | Automatisch terugvallen op "pagina opslaan" (Ctrl+S) met dezelfde inleesfunctie. |
| Verloopdatum zonder API is een schatting | Een herinnering kan net te vroeg of te laat komen | Standaard 4 weken, per advertentie aan te passen. Marktplaats stuurt daarnaast zelf een e-mail 7 dagen vooraf. |
| Interpretatie "opnieuw plaatsen" in de voorwaarden | Herhaald opnieuw plaatsen van dezelfde advertentie kan door Marktplaats als ongewenst worden gezien | De app stuurt eerst op verlengen, staat opnieuw plaatsen alleen toe na verlopen, en blokkeert dubbele actieve advertenties. |
| Inhoud van de AVG-export is onbekend | Misschien zonder foto's of in een onhandig formaat | Een gratis proef; gebruiken als het bruikbaar blijkt. |
| De API is (onverwacht) wel beschikbaar | Dan is meer automatisering mogelijk, maar foto's moeten via een openbare URL | Architectuur is hierop voorbereid. Een oplossing voor de foto-URL's bespreken we dan apart. |

---

## 7. Voorstel voor fase 2 (prototype)

1. Projectopzet: projectstructuur, database met migraties en automatische tests.
2. Fotoarchief: opslag op inhoud, miniaturen, duplicaatherkenning en volgorde.
3. Import via **snel invoeren** en via **opgeslagen pagina**. Voor dat laatste heb ik 2 à 3 voorbeeldpagina's van je eigen advertenties nodig.
4. Originele foto's terugvinden in een aangewezen fotomap.
5. Eenvoudig dashboard met lijst, filters en status.
6. **Dupliceren / opnieuw klaarzetten:** fotomap, plaatsingskaart en bescherming tegen dubbel publiceren.
7. Tests voor de scenario's uit fase 4: één foto, meerdere foto's, lange omschrijving, bijzondere kenmerken, verlopen advertentie, ontbrekende foto's en al eerder opnieuw geplaatst.

Fase 3 bouwt daarop verder met het volledige dashboard, bulkverwerking, herinneringen via de Taakplanner, back-ups, het installatieprogramma en de handleidingen.

---

## 8. Beslissingen die ik van jou nodig heb

1. **Ga je akkoord met de lijn "de app bereidt alles voor, jij klikt zelf op Plaatsen"?** Zonder API-toegang is dat de enige route binnen de voorwaarden.
2. **Wil je Marktplaats om API-toegang vragen?** De kans op succes is klein, maar het kost niets. Ik kan de e-mail voor je opstellen. De app wacht hier niet op.
3. **Welke importroute(s) wil je?** Mijn advies: *opgeslagen pagina* + *snel invoeren*, en tegelijk alvast een AVG-inzageverzoek indienen.
4. **Waar staan je originele foto's?** Een map op je pc, OneDrive, Google Foto's, iCloud of alleen op je telefoon? Dat bepaalt hoe de app je originelen automatisch kan terugvinden.
5. **Om hoeveel advertenties gaat het ongeveer, en in welke categorieën?**
6. **Waarom verlopen je advertenties nu?** Vergeet je te verlengen, of kan verlengen op een gegeven moment niet meer? Dat bepaalt of de nadruk op "verlengen" of op "opnieuw plaatsen" moet liggen.
7. **Wil je later de optionele browser-invulhulp** (zie hoofdstuk 3, grijs gebied), of houden we het bij kopiëren en plakken?

---

## Bronnen

**Marktplaats API (officieel)**
- [API 2.0 – Overview](https://api.marktplaats.nl/docs/v2/overview.html)
- [API 2.0 – Authentication](https://api.marktplaats.nl/docs/v2/authentication.html)
- [API 2.0 – Advertisement](https://api.marktplaats.nl/docs/v2/advertisement.html)
- [API 2.0 – Advertisements](https://api.marktplaats.nl/docs/v2/advertisements.html)
- [API 2.0 – User advertisements](https://api.marktplaats.nl/docs/v2/user-advertisements.html)
- [API 2.0 – Advertisement images](https://api.marktplaats.nl/docs/v2/advertisement-images.html)
- [API 2.0 – Image blob](https://api.marktplaats.nl/docs/v2/image-blob.html)
- [API 2.0 – Advertisement renewal](https://api.marktplaats.nl/docs/v2/advertisement-renew.html)
- [API 1.0 – Advertisement renewal](https://api.marktplaats.nl/docs/v1/advertisement-renew.html)
- [API 2.0 – Endpoints](https://api.marktplaats.nl/docs/v2/endpoints.html)
- [Marktplaats & 2dehands API Userguide – Authentication](https://ecg-marktplaats.github.io/marktplaats-api/authentication.html)

**Voorwaarden en privacy**
- [Gebruiksvoorwaarden](https://www.marktplaats.nl/i/help/over-marktplaats/voorwaarden-en-privacybeleid/algemene-gebruiksvoorwaarden.dot.html)
- [Gebruiksvoorwaarden (helpcentrum)](https://help.marktplaats.nl/s/article/gebruiksvoorwaarden)
- [Marktplaats Pro voorwaarden](https://www.marktplaats.nl/i/help/over-marktplaats/voorwaarden-en-privacybeleid/admarkt-voorwaarden.dot.html)
- [Privacyverklaring](https://www.marktplaats.nl/i/help/over-marktplaats/voorwaarden-en-privacybeleid/privacyverklaring/privacyverklaring.html)
- [Ik wil mijn gegevens opvragen](https://help.marktplaats.nl/s/article/ik-wil-mijn-gegevens-opvragen)

**Helpcentrum**
- [Advertenties plaatsen & beheren](https://help.marktplaats.nl/s/topic/0TO2j000000Kzd2GAC/advertenties-plaatsen-beheren)
- [Gebruik van Mijn Advertenties](https://help.marktplaats.nl/s/article/gebruik-van-mijn-advertenties)
- [Hoe verwijder ik mijn advertentie?](https://help.marktplaats.nl/s/article/hoe-verwijder-ik-mijn-advertentie)
- [Advertentie verwijderd door Marktplaats](https://help.marktplaats.nl/s/article/advertentie-verwijderd-door-marktplaats)
- [Hoeveel advertenties kan ik maximaal plaatsen?](https://help.marktplaats.nl/s/article/hoeveel-advertenties-kan-ik-maximaal-plaatsen)
- [Hoe voeg ik een foto toe aan een advertentie?](https://help.marktplaats.nl/s/article/hoe-voeg-ik-een-foto-toe-aan-een-advertentie-laptop-of-pc)
- [Beheren advertenties Pro API/feed](https://help.marktplaats.nl/s/article/beheren-advertenties-marktplaats-pro-api-feed)
