# Artomate - Content-to-Commerce Automation System

Automatizovaný systém pro generování designů, tvorbu produktů a publikaci na marketplace platformy.

## Architektura

- **Python Backend** (CLI/FastAPI) - Hlavní logika
- **n8n** - Orchestrace, webhooks, scheduling
- **SQLite/PostgreSQL** - Stavová databáze
- **React Dashboard** - Volitelné UI

## Struktur

```
artomate/
├── artomate/              # Python package
│   ├── cli/              # CLI interface (Click)
│   ├── core/             # Core business logic
│   ├── workers/          # Worker modules
│   ├── integrations/     # External APIs
│   ├── db/               # Database models
│   └── utils/            # Helpers
├── n8n/                  # n8n workflows
├── dashboard/            # React app (optional)
├── data/                 # SQLite DB, assets
└── exports/              # XML/CSV/JSON feeds
```

## Rychlý start

### 1. Setup

```bash
# Python environment
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Initialize database
python -m artomate.cli init-db

# Configure API keys
cp .env.example .env
# Edit .env with your keys
```

### 2. Základní použití (CLI)

```bash
# Vytvořit nový job
artomate create --theme "minimalist cat" --style "japandi" --niche "wall-art"

# Spustit job
artomate run <job-id>

# Zobrazit status
artomate status <job-id>

# Export feedů
artomate export --format xml --output exports/products.xml
artomate export --format csv --output exports/products.csv

# Denní automatický běh
artomate daily-cycle --count 10
```

### 3. FastAPI server (volitelné)

```bash
uvicorn artomate.api.main:app --reload

# Všechny /api/* adresy chtějí hlavičku X-API-Key (API_SECRET_KEY v .env).
# Seznam adres: http://localhost:8000/docs
# Telegram webhook (/telegram/webhook) běží jen s TELEGRAM_WEBHOOK_SECRET
# a přijímá zprávy jen z TELEGRAM_CHAT_ID.
```

### 4. n8n orchestrace

```bash
# Import workflows
n8n import:workflow --input=n8n/workflows/telegram-webhook.json
n8n import:workflow --input=n8n/workflows/daily-cron.json
n8n import:workflow --input=n8n/workflows/notifications.json

# Configure webhooks v n8n UI:
# Telegram → http://localhost:8000/webhooks/telegram
# Cron → http://localhost:8000/jobs/daily-cycle
```

## Printify obchod

Návrh → koncept v Printify → kontrola → publikace. Výchozí je **zkušební režim**:
nic se do Printify neposílá, požadavky se jen zapíšou do `exports/printify_dryrun/`.

```bash
pip install -r requirements.txt
streamlit run ui/shop_app.py          # aplikace Printify obchod

# nebo z příkazové řádky
artomate shop catalog                 # co obchod umí vyrobit
artomate shop plan obrazek.png --product poster_matte --drop-low-dpi
artomate shop create obrazek.png --product poster_matte --drop-low-dpi   # zkušebně
```

Co aplikace dělá:
- Pro každý produkt seskupí varianty podle tiskové plochy a udělá jeden tiskový soubor na skupinu.
  Plakáty a plátna se ořežou (střed ořezu jde posunout), trička a hrnky drží celý návrh.
- Spočítá skutečné DPI. Pod 150 DPI velikost nepustí (nebo ji vynechá), nic se nezvětšuje.
- Cenu počítá z výrobní ceny: marže, minimální zisk, konec na ,99 (nastavení v `data/printify_products.json`).
- Produkt vytvoří jako **nepublikovaný koncept**. Stejný obrázek pro stejný produkt vznikne jen jednou.
- Publikace do napojeného obchodu (Etsy, Shopify…) je samostatný krok s potvrzením.

Jak přejít na živý režim:
1. Do `.env` dej `PRINTIFY_API_TOKEN` (Printify → Account → Connections) a `PRINTIFY_SHOP_ID`
   (`artomate shop shops` ho vypíše).
2. `artomate shop catalog-sync` stáhne skutečné varianty a tiskové plochy (jen čte). Ověří i
   ID blueprintů a tiskáren ze starého kódu; když nesedí, vypíše tiskárny, které produkt opravdu dělají.
   Bez tohoto kroku živý režim odmítne běžet, protože přibalený katalog je jen ukázkový.
3. `PRINTIFY_LIVE=true` (pro pipeline), v aplikaci přepínač Živý režim, v CLI `--live`.
4. Velké tiskové soubory (nad ~4 MB) musí být na veřejné HTTPS adrese (`--public-base-url`),
   menší se nahrají přímo.

Etsy: produkty jdou na Etsy přes propojení Etsy v Printify a publikaci z Printify. Přímé
zakládání nabídek přes Etsy API (`etsy_worker`) nemá OAuth a nabídky by nebyly napojené na výrobu.

## Workflow

### Automatický běh (n8n cron)

```
Každý den 3:00 AM:
n8n → POST /api/jobs/daily-cycle → Python vytvoří 10 jobů
→ Generuje assety → Vytvoří produkty → Publikuje na Etsy
→ n8n pošle notifikaci "10 produktů vytvořeno"
```

### Manuální běh (Telegram)

```
Telegram: "/create cat japandi minimalist"
→ n8n webhook → POST /api/jobs
→ Python vytvoří job
→ n8n pošle "Job created, ID: 123"
→ Python zpracuje
→ n8n pošle "Job 123 done: 3 produkty vytvořeny"
```

## State Machine

```
CREATED → GENERATING → RENDERING → PRINTIFY_UPLOAD
→ PRINTIFY_PRODUCT → ETSY_LISTING → DONE
                                   ↓
                                 FAILED (→ retry)
```

## Funkce

### Fáze 1 (MVP) ✅
- [x] SQLite database
- [x] Image generation (OpenAI DALL-E)
- [x] Pillow crop/resize
- [x] Printify API integration
- [x] CLI interface
- [x] Basic state machine

### Fáze 2 (Orchestrace)
- [ ] n8n webhooks
- [ ] Telegram bot integration
- [ ] Daily cron automation
- [ ] Notifications

### Fáze 3 (Marketplace)
- [ ] Etsy API integration
- [ ] SEO optimization
- [ ] Mockup generation
- [ ] Feed exports (XML/CSV/JSON)

### Fáze 4 (Analytics)
- [ ] Performance tracking
- [ ] React dashboard
- [ ] Manual approval workflow
- [ ] A/B testing

### Fáze 5 (Scale)
- [ ] Multi-provider image gen
- [ ] Social media automation
- [ ] Stock platform submission
- [ ] PostgreSQL migration

## Konfigurace

### .env
```bash
# API Keys
OPENAI_API_KEY=sk-...
STABILITY_API_KEY=sk-...
PRINTIFY_API_KEY=...
ETSY_API_KEY=...
TELEGRAM_BOT_TOKEN=...

# Database
DATABASE_URL=sqlite:///data/artomate.db
# DATABASE_URL=postgresql://user:pass@localhost/artomate

# Storage
ASSETS_DIR=./data/assets
EXPORTS_DIR=./exports

# n8n
N8N_WEBHOOK_URL=http://localhost:5678/webhook/artomate
```

## Příklady

### CLI
```bash
# Jednoduchý run
artomate create --theme "turtle" --style "boho"

# Pokročilé
artomate create \
  --theme "japanese garden" \
  --style "watercolor" \
  --niche "home-decor" \
  --colors "pastel,beige,green" \
  --products "tshirt,poster,mug"

# Export
artomate export --format xml --marketplace etsy
artomate export --format csv --columns "id,title,price,status"

# Statistiky
artomate stats --period 30d
artomate stats --group-by niche
```

### Python API
```python
from artomate.core.job_manager import JobManager
from artomate.core.config import Config

config = Config.from_env()
manager = JobManager(config)

# Create job
job = manager.create_job(
    theme="minimalist cat",
    style="japandi",
    niche="wall-art"
)

# Run
manager.run_job(job.id)

# Check status
status = manager.get_job_status(job.id)
print(status)
```

## Licence

MIT
