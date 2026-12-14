# Artomate (Printify shop automation): full analysis

Repo: `grepic/artomate`, branch `claude/content-to-commerce-system-JU7RG`, local clone `/home/claude/artomate`.
History: 14 commits. 13 were made by Claude Code between 2025-12-18 and 2025-12-21. One large manual commit by the owner, "chore: commit current changes" (48b099b, 2026-01-28), added about 17k lines: the crop tester UI, the SEO generator, "production" utilities, and blueprint ID corrections in `printify_product_catalog.py`.
`/home/claude/artomate_chatgpt` holds only a README (the text "# artomate_chatgpt") in one "Initial commit". Nothing else is there.

Method: this is a static, read-only analysis. Every `.py` file compiles with `py_compile` (no syntax errors). The project dependencies (sqlalchemy, loguru, fastapi, openai and others) are **not installed** in this environment, so neither the test suite nor the app could be run. Ruff was run to find undefined names, and a custom AST script checked imports. No Printify, Etsy or Telegram API was called.

Account fact to keep in mind (not acted on): the owner's real Printify account has one store, "My new store", with one product. Printify's email of 2026-11-30 says that product will be removed after **2027-01-25** unless "Retain product" is clicked in Printify.

---

## 1. Original prompt (verbatim) and later asks

Source: Claude Code session `session_0174JjpEHydoiFfdzfVL47AK` ("Build content-to-commerce integration system"). I paged through all of its user events, 18 pages, until `has_more` was false. The oldest plain-text user message, 2025-12-18 18:29 UTC, is:

```
Níže je přesný, end-to-end popis toho, jak může celý systém fungovat jako jeden integrovaný “content-to-commerce” motor: od nápadu, přes generování assetů, tvorbu produktů, listingy, publikaci na sociální sítě a sekundární monetizaci (stock), až po reporting a škálování. Je to napsané tak, aby to šlo realizovat buď čistě v Pythonu, nebo hybridně s n8n.

1) Cíl systému

Vytvořit automatizovaný stroj, který opakovaně:

vybere téma/design,

vygeneruje sadu obrázků (designů),

připraví varianty artworku pro všechny relevantní Printify produkty/rozměry,

vytvoří produkty v Printify a publikuje je do Etsy (a dalších kanálů),

současně vyrobí video/krátký obsah pro Reels/Shorts/TikTok,

recykluje assety i pro Shutterstock/Adobe Stock (tam, kde je to legálně možné),

měří výkon a zlepšuje další běhy.

2) Vstupy (kde se berou témata)

Systém umí běžet ve 3 režimech, které můžeš kombinovat:

A) Ruční zadání (Telegram / Webhook / UI)

Ty napíšeš: „Turtle, Japandi, minimalist, beige, winter“

Systém si z toho vytvoří “job” se strukturou: topic, style, palette, season, product_scope

B) Poloautomat – seznam (CSV/XML/Google Sheet)

Máš list zvířat, stylů, svátků, trendů

Cron každý den vezme např. 20 kombinací, které ještě nebyly zpracované

C) Automat – trendy a poptávka (data-driven)

zdroj: Google Trends, Etsy “best sellers” signály (nebo tvůj vlastní scraping/analýza), sezonní kalendář

systém generuje témata, ale filtruje je přes pravidla (např. nevyrábět trademarky, chráněné postavy, loga)

Výsledek každého vstupu je jednotný objekt “Campaign/Job”.

3) Řízení a stav (aby to bylo robustní)

Každý Job má stavový cyklus (idempotence):

CREATED

ASSETS_GENERATED

PRINTFILES_RENDERED

PRINTIFY_PRODUCTS_CREATED

LISTED_ON_ETSY

SOCIAL_PUBLISHED (nebo SCHEDULED)

STOCK_SUBMITTED

DONE / FAILED (s retry pravidly)

Stav se ukládá (SQLite/DB). To je klíčové: když něco spadne, nepřegeneruješ vše znovu, ale pokračuješ.

4) Generování obrázků (design engine)
4.1 Prompting / pravidla

Job obsahuje:

motiv (zvíře, objekt, pattern, city skyline…)

styl (Japandi, Boho, Kawaii, watercolor, vintage…)

barvy a mood (beige, pastel, neon…)

kompozice (centered, seamless pattern, typografie ano/ne)

compliance filtr (žádné trademarky, žádné “Disney”, žádné známé postavy)

4.2 Výstupy z generátoru

Systém obvykle vygeneruje “bundle”:

Hero image: 4096×4096 (master)

Seamless pattern: (pokud děláš pattern produkty)

Varianty designu: např. 6–12 verzí (A/B test)

Mockup preview (volitelně): rychlá vizualizace pro Etsy gallery

Každý asset dostane:

asset_id

metadata (prompt, seed, styl, barvy, datum, licence/zdroj)

hash souboru (aby se duplicitně neukládalo)

5) Převod na Printify rozměry (render / crop engine)

Tady je jádro: Printify produkty mají pro každou variantu “print area placeholder” (typicky front/back s pixel rozměry). Proto:

5.1 Katalog Printify

Systém si pravidelně stáhne katalog:

blueprinty

print providery

varianty a jejich placeholders (rozměry)

5.2 Render strategie

Máš 2 hlavní strategie:

A) “Universal files” (rychlejší)

pro daný produkt vybereš “max” placeholder rozměr a uděláš 1 printfile pro front

použiješ ho na všechny varianty

dobré pro MVP, méně přesné

B) “Exact per-variant files” (nejpřesnější)

pro každou unikátní placeholder dimenzi vytvoříš přesný crop/resize

pak mapuješ správný soubor na správné varianty

nejvyšší kvalita, víc souborů, ale stále automatizované

5.3 Crop režimy

contain (bez ořezu, může mít okraje) – bezpečné, ale někdy vypadá hůř

cover (ořez do poměru, vyplní plochu) – nejlepší pro merch

smart-crop (ořez podle obsahu / saliency) – top, ale složitější

Výstup: sada printfiles připravených pro upload.

6) Printify: tvorba produktů, pricing, publish
6.1 Vytvoření produktu

Pro každý Job a každý target (např. “T-shirt + Hoodie + Poster”):

create product (blueprint_id + provider_id + variant_ids)

nastav title/description/tags

nastav “visible”

6.2 Upload artworku a mapování na print areas

upload obrázky jako Printify uploads

update print_areas: přiřadí image_id na front/back

6.3 Pricing

Systém může mít pricing model:

cost + margin (např. 35–60 % podle kategorie)

dynamic margin podle konkurence / sezóny

různé ceny pro US/EU providery

6.4 Publikace do shopu

publish product (title/description/images/variants)

volitelně: vytvořit kolekce/sekce (Etsy sections)

7) Etsy (a další marketplaces)
7.1 Etsy listing automation (nejběžnější)

Po publish v Printify:

buď se listing automaticky vytvoří přes Printify→Etsy integraci,

nebo Python vytvoří/aktualizuje Etsy listing přes Etsy API (pokročilejší kontrola).

7.2 Co systém automaticky generuje pro Etsy

SEO název (maximalizace keyword coverage)

description (benefity, materiál, shipping, sizing, care)

tags (Etsy limit, optimalizované)

attributes (room, occasion, color, recipient…)

mockup galerie (1–10 obrázků)

sizing chart obrázek (pro trička atd.)

7.3 Rozšíření: Amazon / eBay / Shopify

Stejný princip:

“listing generator” je modul: vezme metadata z Jobu a vytlačí je do dané platformy.

8) Video / sociální sítě (Reels, Shorts, TikTok, Pinterest)
8.1 Generování videí

Z jednoho designu systém vyrobí více typů videí:

9:16 slideshow (3–10s): zoom, pan, text overlays

mockup montage: design na tričku + hrnek + plakát

process video: prompt → design → product → “available now”

seasonal templates: “Gift idea for …”, “Holiday drop …”

Technicky:

FFmpeg generuje video z obrázků + motion (Ken Burns)

přidá titulky + CTA + watermark

8.2 Publikace / plánování

Možnosti:

Outbox model: Python vytvoří MP4 + caption + hashtags do složky; ty/Buffer to naplánuje

API model: automatické postování přes platform APIs (omezení závisí na účtech; IG vyžaduje business setup)

8.3 CTA link

Každý post používá trackovaný link:

utm_source=tiktok&utm_campaign=job123

nebo Link-in-bio page (jednotný redirect)

9) Shutterstock / Adobe Stock / další “asset monetization”

Tady musíš být velmi opatrný: mnoho stock platforem má pravidla pro AI obsah a vyžadují správné označení. Systém proto:

9.1 Co se uploaduje

buď “safe” abstraktní patterny, textury, backgrounds,

nebo designy, které nejsou odvozené od cizích značek a neobsahují chráněné prvky.

9.2 Co systém generuje pro stock

title (popisný)

keywords (30–50)

kategorie

AI disclosure / model release (pokud potřeba)

9.3 Upload

opět: buď outbox + ruční submit,

nebo automatizace přes dostupné nástroje (podle platformy).

10) Výstupní “možnosti monetizace” v jednom stroji

Systém ti umožní monetizovat jeden design více cestami:

POD prodej (Printify → Etsy/Shopify/Amazon)

Ad revenue (YouTube Shorts a dlouhé playlisty, pokud budou splňovat podmínky platformy)

Affiliate (linky na vlastní shop, upsells)

Stock (Shutterstock/Adobe Stock) tam, kde je to povoleno

Licensing (B2B nabídka designů: restaurace, hotely, lokální brandy)

Email list (lead magnet: free printable, coupon)

Bundles (digitální produkty: printable wall art set, patterns pack)

Seasonal drops (vyšší konverze v Q4: Halloween/Thanksgiving/Christmas)

11) Reporting a optimalizace (aby to rostlo)
11.1 Co systém měří

které styly konvertují

které produkty mají nejlepší margin

které hashtagy a videa přivádí návštěvy

které keywordy fungují na Etsy

11.2 Automatická optimalizace

A/B test: 2 title varianty, 2 mockupy, 2 ceny

rotace stylů podle sezóny

zastavení toho, co neprodává (pravidla “kill switch”)

12) Bezpečnost a compliance (kriticky důležité)

žádné trademarky, žádné slavné postavy/brand logos

oddělené API klíče (dev/prod)

rate limiting, retry, audit log

jasná pravidla pro AI disclosure u stock platforem

13) Jak to běží v praxi (denní cyklus)

Každý den (cron):

vybere 20 Jobů (trendy + sezonní + backlog)

vygeneruje 12 designů na Job (nebo 3 pro MVP)

vytvoří 1–3 produkty per design (triško + hoodie + poster)

publikuje do Etsy

vyrobí 2 krátká videa per design (mockup + slideshow)

uloží do outbox pro plánování

vytvoří stock balíčky (pattern backgrounds) a uloží do outbox

zapíše výsledky, pošle report do Telegramu

14) “Všechny možnosti” rozšíření (když to pojede)

Multi-provider strategie (US provider + EU provider)

Multi-brand (každý styl jako vlastní shop)

Lokalizace textů (EN/DE/FR) pro Etsy

Automatické sizing charts podle blueprint kategorie

Generování mockupů (AI nebo mockup templates)

Generování landing page na vlastním webu (Next.js) pro každý drop

Re-upload a refresh listings (Etsy recency) podle pravidel

Přechod na queue systém (Redis/Celery) pro masivní škálování
```

### Later user messages that shaped requirements (chronological, UTC)

Short "continue" messages ("Pokracuj", "pokračuj", "dokonči…") and stop-hook noise are left out. One message at 18:31:50, "Analyze the current codebase…", was a subagent prompt (it has a `parent_tool_use_id`), not the user.

| When | Ask (paraphrased; Czech originals in the session) | Effect |
|---|---|---|
| 12-18 18:31 | "ano" | Accepted the plan. |
| 12-18 18:45 | Architecture: **Python backend (FastAPI or CLI + cron) is the brain**: asset generation, Pillow crop/resize, Printify API, XML/CSV/JSON feed export, state DB (SQLite first, Postgres later). **n8n as a thin orchestrator**: Telegram webhook to Python, daily cron, done/failed notifications. Optional React dashboard: jobs, products, performance, **approval / manual publish**, config. | Defines the target architecture, including manual approval before publishing. |
| 12-18 19:54 | Continue with phases 2, 3 and 4. | |
| 12-18 20:06 | "How do I test it now?" | |
| 12-18 20:28 | Wants a **clickable UI with a step-by-step console log, errors and previews**. The flow he wants: he sends Telegram what to create → AI writes texts and image prompts → **12 variants per image, like months (a calendar)** → crop each to **all Printify product sizes** → Instagram post with the 12 images, Reels/Shorts → each image also goes to Shutterstock and similar. | Calendar/12-month concept, Streamlit UI. |
| 12-19 06:33–06:50 | What does it do now; CLI or local UI with logs; what is missing. | Led to TODO_IMPROVEMENTS.md. |
| 12-19 06:54 | "Start with A" (critical items). | Phase 1: logging, retry, config validation, alembic, tests. |
| 12-19 07:09 | Do phase 2, with **Telegram instead of Slack**. | Queue, Telegram notifications, monitoring, Docker. |
| 12-19 07:22 | Is crop working for every size with its own image? Add advanced features, find what is missing, run a deep test for errors. | ANALYSIS_REPORT.md, upload/CSV/templates. |
| 12-19 18:20 | "Once I add the API keys, what will it all do?" | Keys were never added in those sessions. |
| 12-20 05:23 | Posts for YouTube/Instagram/TikTok, viral videos from the photos, **animal facts**. | Viral content modules. |
| 12-20 05:51 | Crops per Printify product: **transparent background for T-shirts, full coverage for blankets/bedding**. | coverage_type, white-background removal. |
| 12-20 06:01 | Optimised for **every variant**; "I want absolutely all variants for every product". | Product families. |
| 12-20 17:14 | **Test with one random image, crop it for every product and variant, check one product at a time, and only enable image generation once all products are correct.** | Crop test scripts. This is the right incremental strategy. |
| 12-21 | "Finish the remaining steps", "continue". | AI generation scripts. |
| 2026-01 (owner's own commit) | `WALL_ART_START_GUIDE.md`: **start with the simplest category, posters/canvas/framed (wall art), 12 calendar images**. Crop tester UI. | The current de facto MVP scope is wall art. |

---

## 2. What it is

A Python 3.10+ monolith of about 29k lines of Python (two Streamlit UIs make up about 5.9k of them) and about 7.8k lines of Markdown spread over 25 docs:

- `artomate/core`: Pydantic `Config`, `JobManager`, `StateMachine`, `WorkflowOrchestrator` (end to end), `conversation_engine` (an OpenAI chat helper).
- `artomate/db`: SQLAlchemy 2 models (Job, Asset, PrintFile, Product, MarketplaceListing, SocialPost) plus `extended_models`; Alembic.
- `artomate/workers`: image generation (DALL-E 3), `render_engine` (Pillow crop), `printify_worker`, `etsy_worker`, SEO text (gpt-4o-mini), video/viral/social/stock/trends/feeds, RQ queue.
- `artomate/integrations`: `printify_client`, `etsy_client`, `telegram_notifier`, `stock_platforms`.
- `artomate/api`: FastAPI routes (jobs, assets, products, upload, viral, telegram webhook, health, metrics, analytics).
- `artomate/cli`: Click CLI (`create`, `run`, `status`, crop commands, `worker`, `validate`).
- `ui/streamlit_app.py` (3.4k lines) and `ui/crop_tester_ui.py` (2.5k lines, the newest).
- Docker Compose with Postgres, Redis, API, worker, Streamlit, Prometheus and Grafana; an n8n example.

---

## 3. What actually works (verified statically)

1. **Pure image crop and resize to arbitrary pixel sizes.** `RenderEngine.calculate_dimensions` / `render_image` (`artomate/workers/render_engine.py:30-196`) implement `contain` and `cover` correctly with LANCZOS, transparent canvases and a DPI tag. CLI `crop-for-product` (`cli/main.py:501-594`) and `crop-images` / `BatchCropProcessor` write PNGs to disk without touching the DB or any API. This is the most solid part of the system.
2. **Crop tester UI** (`ui/crop_tester_ui.py`): standalone Streamlit app with upload, crop per size, previews and approval. Its crops are real; its "publishing" is simulated (see issue 20).
3. **Printify read calls** are mostly correct: base URL `https://api.printify.com/v1`, `Authorization: Bearer <token>`, `GET /shops.json`, `/catalog/blueprints.json`, `/catalog/blueprints/{id}/print_providers.json`, `/catalog/blueprints/{id}/print_providers/{pid}/variants.json`, `GET/PUT/DELETE /shops/{shop}/products/{id}.json`, and the orders endpoints (`integrations/printify_client.py:20-155, 323-455`). `TEST_LEVEL_3.sh` only ever calls `get_shops()`, so the write path has never been exercised.
4. **The `create_product` payload shape is mostly correct**: `blueprint_id`, `print_provider_id`, `variants[{id, price (cents), is_enabled}]`, `print_areas[{variant_ids, placeholders[{position, images[{id, x, y, scale, angle}]}]}]` (`printify_worker.py:264-305`).
5. **SEO text generator** (`workers/seo_text_generator.py`, gpt-4o-mini) produces title, description and tags with template fallbacks. It needs an OpenAI key and was not run.
6. **Config loading** from `.env` through pydantic-settings, and the `validate` CLI command.
7. **Safety by omission:** nothing in the code ever calls `publish_product`. Products would be created as unpublished drafts. Only the never-called `PrintifyWorker.publish_product` references it (`printify_worker.py:575-613`).

Everything else is either broken on the main path, simulated, or a stub. Details follow.

---

## 4. What is missing or broken

Severity: **C** = critical (blocks the Printify flow), **H** = high, **M** = medium, **L** = low.

### A. Printify integration (the core of the shop)

1. **C. Image upload uses the wrong API format.** `printify_client.py:231-243` sends multipart `files=` to `POST /v1/uploads/images.json`. Printify accepts only JSON, either `{"file_name": ..., "url": "<public URL>"}` or `{"file_name": ..., "contents": "<base64>"}`. On top of that, the session-level header `Content-Type: application/json` (`:41-46`) is merged into the request, so the multipart body goes out with a JSON content type. **Every product creation fails at this step.** Printify also recommends URL upload for files over about 5 MB, and full-bleed 300-DPI PNGs (for example 7200×10800 for 24×36) are tens of MB. That means **public file hosting (S3/R2 or similar) is required**, or a JPEG/compression strategy.
2. **C. The publish payload is wrong.** `printify_client.py:385-400` sends `title`/`description`/`tags` as strings, or no body at all. Printify's `POST /shops/{shop}/products/{id}/publish.json` expects booleans saying which fields to sync: `{"title": true, "description": true, "images": true, "variants": true, "tags": true, "keyFeatures": true, "shipping_template": true}`. There is no handling of `publishing_succeeded.json` / `publishing_failed.json`, which custom/API stores need.
3. **C. Prices are computed from a cost the API never returns.** The catalog variants endpoint returns `id`, `title`, `options` and `placeholders`, but **no `cost`**. `variant.get("cost", 0)` is therefore always 0 (`printify_worker.py:258-262, 479-483`). `calculate_price(0)` then yields `minimum_profit + .99`, which is **$5.99 for every variant, a 24×36 canvas included**. That sells below cost, or Printify rejects it. Cost is only known after the product exists (`GET product` → `variants[].cost`), so the flow must be create → read cost → `PUT` prices, or use a configured price table.
4. **C. Per-size print files are thrown away.** The worker renders and uploads one file per size, then uses only the first uploaded image for all variants (`printify_worker.py:455-465`, with a TODO saying "Support different images per variant"). The Printify API does support this: send several `print_areas` entries, each with its own `variant_ids` group and image. As written, every size gets the same file, usually the smallest one (8×10). Big posters get a low-resolution image with the wrong aspect ratio, which defeats the owner's "all variants optimised" requirement.
5. **C. The product catalog is invented and inconsistent across five copies.**
   - `workers/printify_product_catalog.py` (blueprint IDs corrected in January from an XML export the owner had, but still with invented pixel sizes),
   - `workers/printify_product_families.py` (old IDs, e.g. T-shirt blueprint `3` at `:44`; this is the copy the family builder and scripts use),
   - `workers/starter_products.py` (wall art, blueprints 282/184/540),
   - `ui/crop_tester_ui.py:105+` (its own dict),
   - `cli/crop_interactive.py:31+`.

   **Every entry uses `provider_id: 99`**, which cannot be right for blankets, rugs, duvets, phone cases and so on, because each blueprint has its own providers. The "variant_id" values are strings like `"8x10"`, not Printify's numeric variant IDs. Placeholder pixel sizes are guesses, not values read from `.../variants.json`. `scripts/parse_printify_catalog.py` can parse an XML catalog, but its output is not wired into anything, and the XML is not in the repo. `config.py:69` calls provider 99 "Printful", which is a different company that is not on Printify.
6. **H. All catalog variants are enabled.** `printify_worker.py:479-489` enables every variant the blueprint/provider has, so for apparel every colour × size. That ignores the chosen sizes and can exceed Printify's cap on enabled variants per product (about 100; verify the current limit).
7. **H. There is no idempotency.** Re-running a job or a UI step creates duplicate Printify products. Nothing checks for an existing `printify_product_id` per job and family.
8. **H. Retries are unsafe.** `@RetryConfig.for_printify()` retries on **any** `Exception` (`utils/retry.py:14`, applied at `printify_client.py:48-49`). That includes 400/401/422 errors and non-idempotent `POST create_product`, so a timed-out create can be repeated into a duplicate. The upload bypasses `_request`, so it gets no retry and no breaker. The rate limiter in `utils/rate_limiter.py` is never wired into any client (Printify allows about 600 requests/min overall, with tighter limits on catalog and publishing).
9. **M. Profit fields are wrong.** `avg_base_cost` is averaged from the *selling* prices (`printify_worker.py:308-310, 535-537`). It is also a division by zero if there are no variants.
10. **M.** The `__init__` block is duplicated (`printify_worker.py:34-51`). `PrintifyWorker()` always builds a `PrintifyClient`, which raises without a token, so even `--dry-run` scripts crash without keys (`scripts/generate_product_from_ai.py`).
11. **M. Mockups are fake.** `RenderEngine.create_mockup` is a stub returning `None` (`render_engine.py:423-444`). The UI "realistic mockups" are shapes drawn with PIL (`ui/crop_tester_ui.py:443-520`), and `PRODUCT_MOCKUP_FEATURE.md:126` claims "reálné mockupy z Printify", which is false. Real Printify mockups only exist after a product is created (`GET product` → `images[]`). `get_blueprint_mockup_url` only returns the generic blueprint photo.

### B. Pipeline, state and database

12. **C. Every ORM object returned from a session is detached and expired.** `sessionmaker` uses the default `expire_on_commit=True` (`db/database.py:33`). `RenderEngine.create_print_file` returns `print_file` after the commit and close (`render_engine.py:314-320`), and the next access (`print_file.storage_path` in the worker) should raise `DetachedInstanceError`. `JobManager.update_job_state` (`core/job_manager.py:155-158`) has the same pattern, so the second state transition on the same `job` object should fail. This is standard SQLAlchemy behaviour; confirm it with a test. The fix is one line: `expire_on_commit=False`.
13. **C. `WorkflowOrchestrator.run_complete_workflow` can never succeed.**
    - Its `finally:` block (`core/workflow_orchestrator.py:368-377`) always sends a "job failed" Telegram message and `raise RuntimeError(f"Workflow failed: {e}")`. On success `e` is undefined (ruff F821), so a NameError replaces the return value.
    - It indexes `BLUEPRINT_SPECS["tshirt"]`, `["mug"]` and `["hoodie"]` (`:143-150`), but those keys no longer exist in `PRINTIFY_PRODUCTS` (they are now `tshirt_unisex`, `mug_11oz`, `hoodie_unisex`), so it raises `KeyError` at step 2.
    - Default product types `["tshirt", ...]` fail the same way (`printify_worker.py:98`).
14. **C. The state machine disagrees with the pipeline.** `TRANSITIONS` (`core/state_machine.py:23-35`) only allows `RENDERING → PRINTIFY_UPLOAD`. The orchestrator goes `RENDERING → PRINTIFY_PRODUCT` (`workflow_orchestrator.py:136-182`), and `artomate run` goes `RENDERING → DONE` (`cli/main.py:150-172`). Both raise `ValueError`, which marks the job FAILED. Separately, the state names differ from the ones the owner specified (ASSETS_GENERATED, PRINTFILES_RENDERED…), and "resume from the last good step" (idempotence) is not implemented.
15. **H. `artomate run` never touches Printify.** It generates one image, renders two hard-coded sizes and marks the job DONE: "for MVP, skip Printify/Etsy" (`cli/main.py:150-172`).
16. **H. Alembic is broken.** Both migrations have `down_revision = None` (`alembic/versions/4a34a6e6e63a_initial_schema.py:16`, `prod_ready_001_add_production_tables.py:14`), so there are two roots and `alembic upgrade head` fails with multiple heads. The "initial schema" migration body is just `pass`. Tables are really created by `create_all` in `init_db()`. `extended_models` (collections, stock submissions…) is never imported before `create_all`, so those tables are never created.
17. **H. Imports of modules or names that do not exist** (they crash when the feature is used):
    - `artomate.db.base` is missing but imported in `utils/analytics.py:12`, `utils/dead_letter_queue.py:12` and `utils/webhook.py:14`, so the cost tracking, DLQ and webhook "production features" cannot even be imported.
    - `artomate.db.database.SessionLocal` (`utils/init.py:80`; the error is caught, so monitoring silently degrades).
    - `artomate.db.models.JobStatus` (`utils/analytics.py:269`).
    - `artomate.workers.prompt_generator` (`ui/streamlit_app.py:3092`).
    - `get_queue` is undefined in `api/routes/upload.py:349,352`.
    - `config.openai_model` is used in `workers/ai_facts_generator.py:83,205` but is not defined in `Config`.
18. **H. Wrong keyword argument.** `create_job(source=...)` is called, but the parameter is `input_source`. The result is a `TypeError` in user image upload (`api/routes/upload.py:87-91`), template jobs (`:340-346`) and CSV batch import (`workers/batch_processor.py:111-117`). Three "implemented" features therefore fail on first use.
19. **M. Print quality.** DALL-E 3 outputs at most 1024–1792 px (`workers/image_generator.py:130-136`). Rendering that to 7200×10800 is roughly a 7× LANCZOS upscale, about 40 effective DPI at 24×36. No upscaler is used and no minimum-resolution check exists. The original prompt asked for a 4096×4096 master. White-background removal is a pure-Python per-pixel loop (`render_engine.py:198-228`), which takes minutes and GBs of RAM at 4500×5400 and also punches holes in white areas inside the design. `smart_crop` is just `cover` (`:83-87`). DALL-E 3 is a legacy model; check whether it is still available or switch to a current image model.

### C. UI, Telegram, API, Etsy

20. **H. The UIs report fake successes.** In `ui/crop_tester_ui.py`, "Upload to Printify", "Create Etsy Listings", "Post to Social Media" (`:1588-1620`), "Create All Printify Products" (`:1945-1975`, with fake IDs `pfy_1000`…) and "Publish to Social Media" (`:2203-2230`) only `time.sleep()` and then show a green ✅. `ui/streamlit_app.py:3179-3186` simulates image generation. The owner can easily believe products exist when they do not. (`streamlit_app.py:1740-1790` does call the real `PrintifyWorker.create_product`, which then fails because of issues 1 and 12.)
21. **H. The Telegram webhook is unauthenticated and does not match Telegram's format.**
    - The Pydantic model expects `message.chat_id` (`api/routes/telegram.py:13-21`), but real updates carry `update_id` and `message.chat.id`, so they get a 422.
    - There is no `X-Telegram-Bot-Api-Secret-Token` check and no chat allowlist. Anyone who finds the URL can start paid OpenAI generation and Printify product creation.
    - It never replies to the user; the JSON response is ignored by Telegram.
    - The sync workflow runs inside an `async` background task (`:86-102`), which blocks the event loop. The `*_sync` notifier wrappers then call `asyncio.run()` inside a running loop (`integrations/telegram_notifier.py:246-280`), which raises RuntimeError (caught and logged), so notifications from the API path never arrive.
22. **H. The API has no auth and CORS is `*` with credentials** (`api/main.py:61-68`). `api_secret_key` exists in config but nothing uses it.
23. **H. Etsy direct listing is unusable and conflicts with the Printify integration.** `EtsyClient` never gets an OAuth access token (`workers/etsy_worker.py:27`; there is no OAuth 2 PKCE flow anywhere), so every write gets 401. Even if it worked, a listing created directly through the Etsy API is **not linked to Printify fulfilment**, so orders would not route to Printify. The correct route for a Printify shop is Printify's own Etsy connection plus Printify publish. Other problems: `who_made="i_did"`, `taxonomy_id` guessed, no shipping profile, no production-partner disclosure. Etsy is optional in the workflow and off by default (`list_etsy=False`).
24. **M. No compliance filter.** The trademark and known-character filter the owner asked for exists only as prompt text (`workers/image_generator.py:89`). `enable_compliance_check` is never used. Social publishing is a stub that logs "not yet implemented" (`workers/social_media_publisher.py:165-190`). Stock platforms only write outbox files.

### D. Packaging, tests, docs

25. **H. Dependencies.**
    - `pandas` (used by `ui/streamlit_app.py`) is missing from `requirements.txt`.
    - `psycopg2`/`psycopg` is missing even though `docker-compose.yml` sets `DATABASE_URL=postgresql://...` (`:49,79,102`), so all containers fail to connect.
    - `stability-sdk` is listed but unused (the Stability provider raises "Unsupported provider"), and its old gRPC/protobuf pins can break installs.
    - `pyproject.toml` lists only core deps (no redis, rq, python-telegram-bot, prometheus-client, psutil, streamlit, pillow-heif), so `pip install -e .` alone gives an app that crashes on import of `api`/`health`.
    - `rq` workers need `fork`, so they will not work on native Windows.
26. **H. The test suite is broken.**
    - `tests/conftest.py:44` calls `Database(test_config)`, but `Database` expects a URL string, so it should fail with an AttributeError on `.startswith`.
    - `tests/test_job_manager.py` calls `list_jobs` and `delete_job`, which do not exist (`JobManager` has `get_jobs` and no delete).
    - It also transitions CREATED → DONE, which is invalid.
    - `pytest.ini`/pyproject adds `--cov`, so pytest-cov is required.
    - There are no tests at all for the Printify client or worker. The "39 tests ✅" claims in the docs are not trustworthy.
27. **M. The docs overstate the state of the system.** `IMPLEMENTATION_COMPLETE.md` ("Kompletně Implementováno!" with a sample "✅ Printify OK"), `PRODUCTION_FEATURES.md` (DLQ/webhook/cost tracking that cannot import), `PRODUCT_MOCKUP_FEATURE.md` ("production-ready… reálné mockupy z Printify"), and `WALL_ART_START_GUIDE.md`, whose commands `test-crop`, `crop-product-batch` and `upload-to-printify` do not exist (the real ones are `crop-for-product` and `crop-images`; there is no upload command). README endpoints such as `POST /api/jobs/{id}/run` and `/api/export/{format}` do not exist.
28. **L. Hygiene.** No real secrets are committed (only `.env.example` placeholders; a regex scan found no `sk-`/bot tokens in tracked files). Loose test scripts and a JSON prompt dump sit at the repo root. `crop_tester_ui.py:1429` redefines `step_4_approval_and_seo`. Many functions swallow errors with bare `except: pass`.

### Unsafe or risky behaviour to fix before any live use

- An unauthenticated webhook and API can spend OpenAI money and create Printify products (21, 22).
- Blind retries on POST can create duplicate products (8); there is no idempotency (7).
- Pricing would be $5.99 for everything, below cost (3), if anything were ever published.
- The direct Etsy listing path would sell items that Printify never fulfils (23).
- UIs show success for actions that never happened (20).
- Auto-publish is *not* present, which is good: keep publishing a manual, explicit step.

---

## 5. What needs the owner (accounts, keys, decisions)

1. **Printify personal access token** (Printify → My account → Connections), with at least shops, catalog, products and uploads scopes. These tokens expire after a year. Also the **shop_id** of "My new store" (`GET /v1/shops.json` returns it).
2. **What "My new store" is connected to**: Etsy, Shopify, or a manual/"API" store. That decides how publishing works. Recommendation: connect Etsy inside Printify and publish through Printify; drop direct Etsy listing creation.
3. **The existing product**: decide before **2027-01-25** whether to click "Retain product" in Printify. The code cannot do this, and it should be the owner's click.
4. **MVP scope.** Recommended: wall art only (matte poster, canvas, framed poster), matching his own January guide and the 12-month calendar idea. For each blueprint, pick **one print provider** (EU or US, based on where buyers are) and the exact **sizes** to enable.
5. **Pricing rule**: margin per size or category, minimum price, currency.
6. **Image source and quality**: his own images, or an AI key (OpenAI or other) plus an upscaler (paid API or a local model) to reach print resolution. Also the budget per run.
7. **File hosting for uploads over 5 MB**: an S3/R2/Cloudflare bucket with public or presigned URLs, or accepting JPEG output kept under 5 MB.
8. **Telegram**: bot token, his chat ID, and a public HTTPS host for the webhook. Or use polling mode, which needs no public host.
9. **Hosting**: run locally (Streamlit + CLI) or on a VPS with Docker.
10. **Etsy API**: only if he wants Etsy analytics or edits outside Printify. That needs an Etsy developer app (approval), OAuth and a shipping profile.

---

## 6. Step-by-step plan to finish (ordered; S ≈ ≤½ day, M ≈ 1–2 days, L ≈ 3+ days)

**Phase 0: stabilise (no keys needed)**

1. **S. Packaging.** Make `requirements.txt` and `pyproject.toml` consistent (add pandas and psycopg[binary]; drop stability-sdk or make it optional; add optional extras for api, ui, queue and telegram). Confirm `pip install -e .[all]` and `python -c "import artomate.api.main"` work in a clean venv.
2. **S. DB sessions.** Set `sessionmaker(..., expire_on_commit=False)` (`db/database.py:33`). Fix `JobManager.update_job_state` to merge or reload. Point `utils/*` at `artomate.db.models.Base`. Delete or fix `SessionLocal`, `JobStatus`, `prompt_generator`, `get_queue` and `openai_model`. Fix `source=` → `input_source=` in the three callers.
3. **S. State machine and orchestrator.** Align `TRANSITIONS` with the real pipeline (allow RENDERING→PRINTIFY_PRODUCT, and RENDERING→DONE for crop-only runs). Remove the `finally` raise and notify. Replace hard-coded product keys. Add "resume from last completed step" by checking existing PrintFile/Product rows per job.
4. **S. Alembic.** Either generate one real initial migration from the models (with `prod_ready_001.down_revision` pointing at it, or deleted), or remove Alembic for the SQLite MVP and rely on `create_all`. Import `extended_models` before `create_all`.
5. **M. Tests that run without keys.** Fix `conftest.py` (pass a URL to `Database`; patch `get_db`), fix `test_job_manager` to the real API, and add:
   - crop golden tests (exact output sizes and modes for every catalog size),
   - Printify client tests with mocked HTTP (`responses` or `requests-mock`) that assert exact URLs, headers and JSON bodies for upload (`file_name` + `url`/`contents`), create, update prices and publish (boolean body),
   - worker tests: given a recorded `variants.json` fixture, assert print_areas are grouped by placeholder size and each group gets its own image ID.

**Phase 1: correct Printify flow (wall art MVP)**

6. **M. One catalog source of truth.** Write `artomate catalog sync`, which calls the read-only catalog endpoints for the chosen blueprints and providers and saves `data/printify_catalog.json` (variant ID, title, options, placeholders with exact px). Until a token exists, build the same JSON from the owner's XML with `scripts/parse_printify_catalog.py`. Delete the four other hard-coded dicts and have the CLI, crop tester and worker read this file.
7. **M. Rewrite `PrintifyClient` writes.**
   - `upload_image(url=...|path=...)` as JSON. Base64 only if the file is under 5 MB; otherwise upload to the bucket and send the URL.
   - Remove the session-level Content-Type from multipart paths.
   - `publish_product(fields=...)` with a boolean body.
   - Retry only on timeouts, 429 and 5xx, with backoff; never auto-retry `POST /products.json` (check by title or external ID first).
   - Wire the rate limiter in.
   - Add a **`dry_run=True` mode** that validates and records every request body to `exports/printify_dryrun/*.json` instead of sending.
8. **M. Rewrite the product builder** (`create_product_family`).
   - Pick the enabled variant IDs from the catalog for the chosen sizes (100 or fewer).
   - Group them by `(position, width, height)` placeholder and render one exact print file per group (cover mode for wall art).
   - Upload each file and build one `print_areas` entry per group.
   - Create the product unpublished, then `GET` it to read `variants[].cost`, compute prices with the margin rule, and `PUT` the prices.
   - Store `printify_product_id`, image IDs and mockup URLs, and skip if they already exist (idempotency).
9. **S. Print-quality guard.** Compute effective DPI per size and refuse or warn below about 150 DPI. Add an optional upscale step before rendering. Make white-background removal numpy-vectorised and apparel-only (not needed for wall art).
10. **S. Real mockups.** After creation, show Printify's `product.images` in the UI. Label any local PIL preview as "preview, not a Printify mockup".
11. **M. Make the crop tester UI real and honest.** Replace the `time.sleep` simulations with calls to the new builder. Default to **dry-run** with a visible "DRY RUN" banner, and add a "Create as draft in Printify" button that requires an explicit click per product family.
12. **S. Manual publish.** Add a CLI `artomate publish <product_id>` and a UI button with a confirmation dialog that shows title, price range and enabled sizes. Never auto-publish from cron or Telegram. If the store is Etsy-connected through Printify, that is all Etsy needs.
13. **S. First live test (owner present, token set).** `get_shops` → `catalog sync` for one poster blueprint → create **one draft** product from the test image → check it in the Printify UI (sizes, image placement, prices, mockups) → delete it or keep it as a draft. Only then try canvas and framed, one at a time, following his 12-20 instruction to perfect one product before the next.

**Phase 2: automation around it**

14. **M. Telegram.** Use the real Update schema (python-telegram-bot `Update.de_json` or `message.chat.id`), verify the secret token header, allowlist his chat ID, reply with `sendMessage`, and enqueue to RQ instead of running in the event loop. Fix the notifier to `await` inside async code. Alternatively, use polling mode with no public URL.
15. **S. Security.** API-key header dependency on all write routes, restricted CORS, separate dev and prod `.env`, and no keys in logs.
16. **M. Image generation.** Switch to a current image model, generate the 12 monthly variants, run a simple compliance blocklist (brands and characters) on prompts and SEO text, and keep a cost cap per run.
17. **S. Docs.** Replace the "COMPLETE" docs with one honest README (what works, how to run the dry-run, how to go live). Fix the command names in `WALL_ART_START_GUIDE.md`.
18. **L. Later, outside the shop MVP:** Etsy API analytics (OAuth), social video publishing, stock outbox, trends, n8n cron, Postgres and Docker hardening.

### What can be verified here without any keys

- `py_compile` / ruff (already clean of syntax errors; the F821 undefined names listed above must reach zero).
- The unit tests from step 5 with mocked HTTP: request URLs, headers and JSON bodies for upload, create, price update and publish, checked against Printify API v1 docs.
- Crop golden tests over every catalog size and mode, plus the DPI guard.
- A full **dry-run E2E**: test image → crops → payload JSON files per product family, reviewed by a human before the first live call.
- Static catalog validation: every chosen blueprint has a provider and every variant ID has a placeholder (once a catalog snapshot exists).

What needs keys: the catalog sync (read-only, Printify token), the first draft product (token plus shop ID), publishing (an owner decision per product), AI images and SEO (OpenAI or other), and Telegram (bot token plus host).
