# Marktplaats Reposter

Een persoonlijk Windows-programma om je eigen Marktplaats-advertenties te archiveren, met tekst, kenmerken en alle foto's. Verlopen advertenties zet je met één klik opnieuw klaar, zodat je nooit meer foto's hoeft terug te zoeken of teksten opnieuw hoeft te typen.

**Hoe het werkt:** plak de link van je advertentie, en de app bewaart alles lokaal. Verloopt de advertentie, dan zet de app tekst en genummerde foto's klaar, en plaats jij hem met kopiëren en plakken opnieuw op Marktplaats.

## Status

| Fase | Inhoud | Status |
|---|---|---|
| 1 | Onderzoek en haalbaarheid | Gereed: [haalbaarheidsanalyse](docs/fase-1-haalbaarheidsanalyse.md) |
| 2 | Prototype | **Gereed, ter beoordeling**: import via link, fotoarchief, dashboard, opnieuw klaarzetten, dubbele-plaatsingsbeveiliging |
| 3 | Volledige applicatie | Gepland: Windows-meldingen (7/3/1 dag), dagelijkse back-ups, fotoarchief-overzicht, invulhulp |
| 4 | Testen | Deels: 38 automatische tests en een proef met echte advertenties |
| 5 | Oplevering | Gepland: installatieprogramma (`Setup.exe`), definitieve handleidingen |

## Documentatie

- [Installatie](docs/installatie.md)
- [Gebruikershandleiding](docs/gebruikershandleiding.md)
- [Back-up en herstel](docs/back-up-en-herstel.md)
- [Haalbaarheidsanalyse en architectuur](docs/fase-1-haalbaarheidsanalyse.md)

## Uitgangspunten

- Alles werkt lokaal: Python, SQLite en het fotoarchief staan op je eigen computer. Geen abonnement en geen cloud.
- De app houdt zich aan de voorwaarden van Marktplaats:
  - hij haalt alleen je eigen advertenties op, één pagina per klik, zonder in te loggen en onder eigen naam ("MarktplaatsReposter");
  - hij plaatst nooit zelf;
  - hij omzeilt geen beveiliging.
- De app slaat geen Marktplaats-wachtwoord op.

## Voor ontwikkelaars

```bash
python -m venv .venv
.venv/bin/pip install -e .[dev]          # Windows: .venv\Scripts\pip install -e .[dev]
.venv/bin/python -m pytest               # tests (GUI-test draait 'offscreen')
.venv/bin/python -m mpreposter           # app starten
.venv/bin/mpreposter-cli import "<links>" # importeren via de opdrachtregel
```

Opbouw van `src/mpreposter/`:

| Module | Taak |
|---|---|
| `marktplaats/links.py` | Advertentienummers herkennen in geplakte tekst |
| `marktplaats/parser.py` | Een advertentiepagina inlezen |
| `marktplaats/fetcher.py` | Pagina's en foto's ophalen (rustig tempo, eerlijke identificatie) |
| `db.py`, `models.py` | SQLite-opslag met migraties, revisies, plaatsingen en logboek |
| `photos.py` | Fotoarchief: opslag op inhoud (SHA-256), dHash-duplicaten, uploadkopieën zonder EXIF/GPS |
| `importer.py` | Importeren en bijwerken zonder dubbele advertenties |
| `status.py` | Status, verloopdatum en "aandacht nodig" |
| `relist.py` | Klaarzetten, bevestigen, verlengen en de bescherming tegen dubbel plaatsen |
| `backup.py` | Momentopnamen en volledige back-ups |
| `gui/` | PySide6-vensters: dashboard, import, editor, plaatsingsassistent, instellingen |
