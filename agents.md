# AGENTS.md — Jack n Jill Medisoft (Lightweight Edition)

> **System Overview:** Jack n Jill Medisoft is a high-speed, low-memory, AI-powered pharmacy inventory management, point-of-sale (POS), and Indian pharmaceutical compliance system.
> **Hardware Constraint (CRITICAL):** Engineered to run smoothly on low-spec hardware (**4 GiB RAM**). Heavy frontend frameworks (React, Next.js, Angular, Vue), Electron, and Docker are strictly forbidden.
> **Target Audience for this File:** Autonomous coding agents, AI pair-programmers, and human engineers.

---

## 1. Lightweight Architecture & Tech Stack
* **Frontend (Zero-Build / Ultra-Light):** Semantic **HTML5**, modern **CSS3** (CSS Variables, Grid, Flexbox—no heavy CSS-in-JS), and **Vanilla JavaScript (ES2023+)** using native `<dialog>`, `<template>`, and Fetch API.
* **Application / API Layer (Node.js):** Lightweight **Node.js** with **Fastify** (or native `http` / minimal Express) serving static HTML/CSS/JS assets, handling real-time POS billing, WebUSB/ESC-POS thermal printing, and hardware barcode scanner events.
* **AI & Data Microservice (Python):** **Python 3.11+** with **FastAPI** (lightweight ASGI) for heavy lifting: OCR invoice/prescription parsing, SQLite/Postgres analytics, and LLM API orchestration.
* **Database (Low-RAM Footprint):** **SQLite** (in WAL mode via `better-sqlite3` in Node and `sqlite3` in Python) for zero-overhead local/single-store speed, OR lightweight **PostgreSQL** if multi-terminal LAN sync is active.
* **AI Strategy (Cloud-First / Zero Local Model RAM):** **NEVER** run local LLMs (Ollama/PyTorch) on the host machine—4 GiB RAM cannot hold local weights. Offload all AI inference to lightweight REST calls (Gemini Flash / OpenAI `gpt-4o-mini` / Groq API) or lightweight `scikit-learn` / `statsmodels` scripts that exit after execution.

---

## 2. Low-Memory & Performance Rules (4 GiB RAM Guardrails)
Agents **MUST** enforce these resource constraints across all code:

1. **Zero Frontend Bundlers:** No Webpack, Vite, Babel, or `node_modules` bloat on the client. Serve raw `.html`, `.css`, and modular `.js` (`type="module"`) directly from Node.js.
2. **Memory Caps:**
   * Keep Node.js heap restricted (`NODE_OPTIONS="--max-old-space-size=512"`).
   * Keep Python FastAPI worker count to `1` (`uvicorn main:app --workers 1`).
3. **DOM Virtualization & Pagination:**
   * Pharmacies carry 10,000+ SKUs. Never render all inventory rows into the DOM at once.
   * Use server-side search (`LIMIT 50`) with debounced Vanilla JS (`150ms`) or lightweight windowing so browser tab memory stays under `80 MB`.
4. **Database Efficiency:**
   * Enable SQLite `PRAGMA journal_mode = WAL;`, `PRAGMA synchronous = NORMAL;`, and `PRAGMA cache_size = -16000;` (16 MB cache cap).
   * Index `drug_name`, `salt_composition`, `barcode`, and `expiry_date`.

---

## 3. Indian Pharmacy Domain Logic & Compliance (CRITICAL)
1. **Batch-Level & FEFO Tracking:**
   * Every stock unit belongs to a specific `Batch` (`batch_no`, `mfg_date`, `expiry_date`, `mrp`, `ptr` [Price to Retailer], `pts` [Price to Stockist], `gst_slab`, `hsn_code`).
   * **FEFO (First-Expired, First-Out):** POS checkout automatically selects the earliest non-expired batch first. Manual batch switching requires a pharmacist reason logged in the audit table.
2. **Expiry & Quarantine Blocking:**
   * Hard-block the sale of expired batches inside the database transaction.
   * Auto-flag batches expiring in `30`, `60`, and `90` days (`NEAR_EXPIRY`) and isolate expired batches into `QUARANTINED` status.
3. **CDSCO Schedule H, H1 & X Compliance:**
   * Medicines marked `Schedule H1` or `Schedule X` MUST enforce mandatory fields before bill generation: `patient_name`, `patient_mobile`, `doctor_name`, `doctor_reg_no`, and `prescription_ref`.
   * Provide one-click CSV/PDF export for the statutory **Schedule H1 Register**.
4. **Strip & Loose Tablet Math:**
   * Store stock in **base units** (`total_tablets` / `total_ml`) alongside `pack_size` (e.g., `10 tabs/strip`).
   * Selling `3` loose tablets from a `10`-tab strip decrements `total_tablets` by `3` and calculates pro-rata MRP and GST accurately.
5. **Financial & GST Precision:**
   * Store all money in integer **paise** (e.g., `₹125.50` = `12550`)—never floating-point numbers.
   * Calculate CGST + SGST (or IGST) dynamically per line item (`0%`, `5%`, `12%`, `18%`).

---

## 4. AI Integration Specifications (Python FastAPI Service)
All AI features run asynchronously via Python REST endpoints (`/ai/*`) so the Node.js POS UI never freezes.

* **Supplier Purchase Bill OCR (`/ai/parse-invoice`):**
  * Accepts photo/PDF of distributor invoices; sends compressed image (`max 1024px` width to save RAM/bandwidth) to a Vision LLM to extract `Supplier`, `Invoice No`, `Item Name`, `Batch`, `Expiry`, `Qty`, `Free Qty (Scheme)`, `PTR`, `MRP`, and `GST%`.
  * Returns structured JSON for quick pharmacist review before stock inward.
* **Salt / Generic Substitute Finder (`/ai/substitutes`):**
  * Matches exact active salt composition + strength (e.g., *Amoxicillin 500mg + Clavulanic Acid 125mg*) using SQLite FTS5 + LLM verification when a prescribed brand is out of stock.
* **Smart Reorder & Dead-Stock Predictor (`/ai/forecast`):**
  * Lightweight Python Pandas/NumPy batch script (runs on demand or off-hours) analyzing 90-day velocity, seasonal spikes, and upcoming expiries to draft distributor Purchase Orders.
* **Drug-Drug Interaction (DDI) & Duplicate Salt Alert (`/ai/check-cart`):**
  * Fast rule-based lookup in Node.js for duplicate salts in the same bill, backed by an optional Python AI clinical check for severe interactions.
* **"Ask Medisoft" Natural Language Query (`/ai/ask`):**
  * Translates plain English/Hinglish queries (e.g., *"Which Cipla batches expire next month?"*) into safe, read-only `SELECT` SQL queries.

---

## 5. UI/UX & Modern Theme ("Clinical Speed" Aesthetic)
Built with pure CSS Variables (`variables.css`)—zero external CSS frameworks needed.

* **Dual Theme Support (`[data-theme="light"]` & `[data-theme="dark"]`):**
  * **Daylight Clinical (Light):** Background `#F8FAFC`, Surface `#FFFFFF`, Border `#CBD5E1`, Text `#0F172A`.
  * **Night Shift Mode (Dark):** Background `#0B1120`, Surface `#1E293B`, Border `#334155`, Text `#F1F5F9` (reduces eye strain during late hours).
* **Semantic Status Tokens:**
  * `In Stock`: `#10B981` (Emerald)
  * `Low Stock`: `#F59E0B` (Amber)
  * `Near Expiry (30-90d)`: `#F97316` (Orange)
  * `Expired / Schedule X Alert`: `#E11D48` (Crimson)
  * `AI Assisted`: `#6366F1` (Indigo)
* **Typography & Tabular Alignment:**
  * Use system UI font stack (`system-ui, -apple-system, sans-serif`) for instant zero-download rendering, paired with `font-variant-numeric: tabular-nums` on all prices, batch quantities, and GST columns.
* **Keyboard-First POS Counter:**
  * `F2`: New Bill | `F4`: Focus Medicine/Salt Search | `F8`: Hold Customer Bill | `F9`: Apply Discount | `F12`: Print & Save Bill | `Esc`: Close `<dialog>`.

---

## 6. Project Directory Structure
```text
jack-n-jill-medisoft/
├── node-app/                 # Main POS, Static Server & Hardware Bridge (Node.js)
│   ├── public/               # Zero-build frontend
│   │   ├── index.html
│   │   ├── pos.html
│   │   ├── inventory.html
│   │   ├── css/
│   │   │   ├── variables.css # Light/Dark theme tokens
│   │   │   └── main.css
│   │   └── js/
│   │       ├── api.js        # Fetch wrapper
│   │       ├── pos.js        # Keyboard shortcuts, FEFO cart, thermal print
│   │       └── inventory.js  # Debounced search, batch modal
│   ├── routes/               # Fastify/Express REST endpoints
│   ├── db/                   # SQLite connection & atomic transaction helpers
│   └── server.js
├── python-ai/                # AI & Heavy Analytics Service (FastAPI)
│   ├── main.py               # Lightweight FastAPI app
│   ├── ocr_invoice.py        # Image compression + Vision API parser
│   ├── forecasting.py        # Reorder & expiry analytics
│   ├── nlq_assistant.py      # Read-only Text-to-SQL engine
│   └── requirements.txt      # Keep minimal: fastapi, uvicorn, httpx, pydantic
├── shared/
│   └── schema.sql            # Single source of truth for SQLite/Postgres tables
└── AGENTS.md
