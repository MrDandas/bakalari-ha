# Školní dashboard

Týdenní rozvrh, akce dítěte, zprávy, známky, absence a akce celé školy na jedné stránce. Potřebuješ Home Assistant
a vlastní rodičovský účet do Bakalářů. Přihlašovací údaje zůstávají jen ve tvém Home Assistantu.

## 1. Integrace

1. V Marketplace (dříve HACS) dej **⋮ → Vlastní repozitáře** a přidej `https://github.com/MrDandas/bakalari-ha`, kategorie **Integrace**.
   Nainstaluj **Bakaláři** a restartuj Home Assistant.
   Máš už nainstalovanou původní verzi od `schizza`? Nejdřív ji v Marketplace odeber, obě najednou být nemůžou.
2. **Nastavení → Zařízení a služby → Přidat integraci → Bakaláři**.
3. U integrace dej **Konfigurovat → Přidat nové dítě**, vyber školu a přihlas se.
4. **Konfigurovat → Filtr akcí**: zaškrtni družinu, pokud do ní dítě chodí, a vyplň číslo oddělení (jen číslo, třeba `3`).
   Učitelé jsou nepovinní. Třídu si integrace zjistí sama.

## 2. Karty

1. V Marketplace přidej `https://github.com/schizza/bakalari-ha-frontend`, kategorie **Ovládací panel**, a nainstaluj **Bakaláři Cards**
   (zprávy, známky a absence).
2. Stáhni [school-cards.js](school-cards.js) a ulož ho do složky `www` vedle `configuration.yaml`.
   Pokud složka `www` ještě neexistovala, po jejím vytvoření restartuj Home Assistant.
3. **Nastavení → Ovládací panely → ⋮ → Zdroje → Přidat zdroj**: URL `/local/school-cards.js?v=1`, typ **Modul JavaScriptu**.
   Po každé aktualizaci souboru číslo `v` zvyš, jinak prohlížeč použije starou verzi.

## 3. Dashboard

1. **Nastavení → Ovládací panely → Přidat ovládací panel → Nový ovládací panel od nuly**, otevři ho a dej
   **tužka → ⋮ → Editor kódu nastavení**.
2. Vlož obsah [dashboard.yaml](dashboard.yaml) a nahraď šest názvů entit svými. Najdeš je v **Nastavení → Zařízení a služby →
   Bakaláři → Entity**, končí takto (místo `anna` je jméno tvého dítěte):

   | Karta | Entita |
   | --- | --- |
   | Rozvrh | `sensor.…_rozvrh_anna` (senzor, ne kalendář se stejným názvem) |
   | Akce dítěte | `calendar.…_school_events_anna` |
   | Zprávy | `sensor.…_zpravy_anna` |
   | Známky | `sensor.…_vsechny_znamky_anna` |
   | Absence | `sensor.…_absence_anna` |
   | Akce celé školy | `calendar.…_school_wide_events_anna` |

## Dobré vědět

- Kliknutí na hodinu nebo akci ukáže podrobnosti. Nepřečtená zpráva je zvýrazněná, ikona podpisu ji označí jako přečtenou
  i v Bakalářích.
- O prázdninách a víkendech rozvrh ukazuje nejbližší týden, kdy je škola.
- Konec pololetí se počítá jako poslední čtvrtek v lednu a konec roku jako 30. června. Když to letos nesedí, přidej kartě
  `school-progress-card` volby `half_end: "2027-01-28"` a `year_end: "2027-06-30"`.
- Barvy předmětů jsou v `school-cards.js` nahoře (`HUES`).
- Akce družiny bez uvedeného oddělení se ukazují všem, škola je tak někdy zadá.
