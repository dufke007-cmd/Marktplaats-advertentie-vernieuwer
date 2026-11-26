# Installatie (prototype, Windows)

Dit is de installatie voor het **prototype** (fase 2). In fase 5 komt er een echt installatieprogramma (`Setup.exe`), waarvoor je geen Python meer nodig hebt.

## Eenmalig: Python installeren

1. Ga naar <https://www.python.org/downloads/> en download de nieuwste versie van Python (3.12 of nieuwer).
2. Start het installatiebestand.
3. **Belangrijk:** vink onderaan **"Add python.exe to PATH"** aan.
4. Klik op **Install Now** en wacht tot de installatie klaar is.

## Marktplaats Reposter installeren

1. Pak de map `Marktplaats-advertentie-vernieuwer` uit op een vaste plek, bijvoorbeeld `Documenten`.
2. Dubbelklik op **`Start Marktplaats Reposter.bat`**.
3. De eerste keer verschijnt een zwart venster dat een paar minuten bezig is met installeren. Sluit het niet.
4. Daarna opent de app.

Daarna start je de app altijd met datzelfde bestand. Tip: klik er met de rechtermuisknop op en kies **Snelkoppeling maken**, en zet die snelkoppeling op je bureaublad.

## Waar staan mijn gegevens?

In `%LOCALAPPDATA%\MarktplaatsReposter`. Dat is meestal `C:\Users\<jouw naam>\AppData\Local\MarktplaatsReposter`. De volledige map staat ook onderaan het hoofdscherm van de app.

| Map of bestand | Inhoud |
|---|---|
| `archief.sqlite3` | De database met al je advertenties en de geschiedenis |
| `fotos\` | Het fotoarchief: elke foto één keer, nooit overschreven |
| `Klaargezet\` | Advertenties die klaarstaan om opnieuw te plaatsen (genummerde foto's en tekst) |
| `backups\` | Automatische momentopnamen en volledige back-ups |
| `foutmeldingen.log` | Technische details als er iets misgaat |

## Een nieuwe versie installeren

Vervang de programmamap door de nieuwe versie. Verwijder daarbij de map `.venv` in de programmamap, zodat de onderdelen opnieuw worden geïnstalleerd. Je gegevens staan in een andere map en blijven behouden. Moet de database bijgewerkt worden, dan maakt de app eerst automatisch een back-up.

## Problemen oplossen

- **"Python is niet gevonden"**: installeer Python opnieuw en vink "Add python.exe to PATH" aan.
- **De installatie mislukt**: controleer je internetverbinding. Verwijder de map `.venv` in de programmamap en start `Start Marktplaats Reposter.bat` opnieuw.
- **Er opent niets**: kijk in `foutmeldingen.log` in de gegevensmap.
