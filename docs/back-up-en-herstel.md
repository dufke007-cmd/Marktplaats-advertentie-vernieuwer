# Back-up en herstel

## Wat de app automatisch doet

| Wanneer | Wat | Waar |
|---|---|---|
| Vóór elke import, elk klaarzetten, bevestigen of bewerken | Momentopname van de database | `backups\momentopnamen\` (de laatste 20) |
| Vóór een database-upgrade bij een nieuwe versie | Momentopname | `backups\momentopnamen\` |

Foto's in het archief worden nooit overschreven of automatisch verwijderd. Een momentopname van de database is daarom genoeg om een vergissing terug te draaien.

## Zelf een volledige back-up maken

Klik in het hoofdscherm op **Back-up maken**. De app maakt een zip-bestand met de database en alle foto's in `backups\volledig\`. Kopieer dat bestand naar een USB-stick of externe schijf.

*(Automatische dagelijkse back-ups en een vaste tweede back-uplocatie komen in fase 3.)*

## Herstellen

### Een momentopname terugzetten (vergissing herstellen)
1. Sluit de app.
2. Open de gegevensmap (`%LOCALAPPDATA%\MarktplaatsReposter`).
3. Hernoem `archief.sqlite3` naar `archief-oud.sqlite3`. Gooi dit bestand nog niet weg.
4. Kopieer de gewenste momentopname uit `backups\momentopnamen\` naar de gegevensmap en hernoem hem naar `archief.sqlite3`.
5. Start de app.

### Een volledige back-up terugzetten (bijvoorbeeld op een nieuwe computer)
1. Installeer de app (zie `installatie.md`) en sluit hem.
2. Pak het back-upbestand (`marktplaats-reposter-backup-….zip`) uit.
3. Zet `archief.sqlite3` en de map `fotos` in de gegevensmap. Overschrijf de bestanden die er al staan.
4. Start de app. Miniaturen en de map "Klaargezet" worden vanzelf opnieuw gemaakt.
