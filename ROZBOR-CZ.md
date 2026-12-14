# Rozbor 5 projektů: co chybí a jak je dokončit (14. 12. 2026)

Prošel jsem kód, dokumentaci, historii commitů a původní zadání (z tvých dřívějších sessions s Claude Code). Nic jsem zatím neměnil ani neinstaloval, rozbor je jen čtení kódu. Podrobné rozbory s odkazy na konkrétní řádky jsou v angličtině vedle tohoto souboru (`printify.md`, `snapprint.md`, `tower-defense.md`, `vaultx.md`, `ai-trader.md`).

**Celkově:** u všech pěti projektů dokumentace tvrdí „hotovo / production ready“, ale ani jeden zatím nefunguje od začátku do konce. Kostra a velká část logiky existuje, chybí propojení, opravy chyb a skutečné napojení na služby.

---
## 1. Printify obchod (repo `artomate`)

**Původní zadání (18. 12. 2025):** dlouhá česká specifikace „content-to-commerce“: obrázek → ořez do všech rozměrů Printify → mockupy → SEO texty → produkt na Printify → publikace (Etsy). Později jsi upřesnil: Python jako mozek, n8n jen orchestrace, ruční schválení před publikací, klikací UI s logy, 12 variant kalendáře, průhledné pozadí na trička, nejdřív test s jedním obrázkem a jedním produktem. V lednu ses zúžil na wall art (plakáty, plátna, rámy).

**Co funguje:** ořez a změna velikosti obrázků (CLI i UI pro testování ořezu), čtecí volání Printify (obchody, katalog).

**Co je rozbité (hlavní):**
1. Nahrání obrázku na Printify posílá špatný formát, takže vytvoření produktu vždy spadne.
2. Publikace posílá špatná data.
3. Ceny se berou z pole, které katalog nevrací, takže každá varianta by stála 5,99 $, tedy pod nákladovou cenou.
4. Katalog produktů je vymyšlený (5 nekonzistentních kopií, všude tiskárna 99, vymyšlené rozměry místo skutečných ID variant).
5. Hlavní pipeline na konci vždy hodí chybu, příkaz `artomate run` Printify úplně přeskočí a označí úlohu jako hotovou.
6. UI ukazuje falešný úspěch (zelené ✅ s vymyšlenými ID produktů), „mockupy“ jsou jen lokálně kreslené tvary.
7. Telegram webhook nemá žádné zabezpečení, API nemá přihlášení.
8. Chybí knihovny v requirements, testy jsou rozbité.

**Tvůj živý obchod:** v Printify máš obchod „My new store“ s 1 produktem. Printify 30. 11. napsal, že ho smaže po 25. 1. 2027, pokud v My Products → To be removed neklikneš na „Retain product“. Nic jsem s ním nedělal.

**Plán:** (1) stabilizace bez klíčů: knihovny, ukládání do DB, stavový automat, migrace, testy s napodobeným Printify; (2) katalog načtený přímo z Printify API, přepsaný klient s „dry-run“ režimem (ukáže, co by se poslalo, nic nepošle); (3) správné ceny, varianty a ochrana proti duplikátům; (4) poctivé UI a ruční publikace; (5) jeden testovací produkt jako koncept v tvém obchodě, jen s tebou a na tvé ano; (6) pak Telegram, zabezpečení a AI generování.


## Co potřebuju od tebe

**Hned, abych mohl začít opravovat:** souhlas s instalací knihoven, které projekty uvádějí (npm/pnpm balíčky pro SnapPrint a VaultX, pip balíčky z requirements pro Printify a AI Trader, .NET SDK pro tower defense). Bez nich nejde nic zkompilovat ani otestovat.

**Později, postupně (nic z toho nezakládám ani nekupuju bez tebe):**
- **Printify:** API token a rozhodnutí, na co je „My new store“ napojený; které produkty a velikosti a jaká marže.
- **SnapPrint:** testovací klíče Stripe, kde poběží server (hosting, doména), účet Expo.
- **Tower defense:** Unity s modulem pro Android u tebe a telefon na testování; styl grafiky.
- **VaultX:** rozhodnutí, jestli zůstane jen demo bez skutečných peněz.
- **AI Trader:** klíč k AI, papírové klíče Alpaca, zdroj zpráv.

## Doporučené pořadí

1. Printify obchod (nejblíž k reálnému použití, máš živý obchod).
2. SnapPrint Pro (používá stejné Printify napojení).
3. AI Trader: hlavně bezpečnostní opravy, než ho kdokoli pustí.
4. Tower defense: webová verze ke hraní + oprava CI.
5. VaultX jako sandbox demo.

Každý projekt dělám v samostatné větvi, do main sloučím až na tvé ano.

Podrobný rozbor (anglicky, s odkazy na řádky kódu): ROZBOR.md
