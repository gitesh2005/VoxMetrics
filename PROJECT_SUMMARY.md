# VoxMetrics 🎙️ — Complete Technical Reference & Hackathon Playbook

> **Project Name:** VoxMetrics  
> **Tagline:** Multilingual, Voice-First AI Copilot & Counter Assistant for Indian Kirana Stores  
> **Target Audience:** India's 12+ Million Local Kirana & General Store Shopkeepers  
> **Document Purpose:** Code-grounded technical reference, database schema mapping, REST endpoint specification, security firewall architecture, and camera-ready 2-minute video recording playbook.

---

## 🌐 Live Deployment & Testing Credentials

> ### 🚀 Live Application URL
> **[https://voxmetrics-z3wt.onrender.com](https://voxmetrics-z3wt.onrender.com)**
>
> **Demo Store Credentials:**
> - **Phone Number:** `9876543210`
> - **Password:** `1234`
> - *(Or click the **"Fill Demo Store"** button directly on the Counter Lock screen)*
> - **Shop Name:** Gupta Kirana Store (`shop_id = 1`)

> [!IMPORTANT]
> ### ⚠️ Critical Testing Notes for Judges & Testers
> 1. **Groq Free API Key Rate Limit (TPM / RPM):**
>    This deployment runs on a free-tier Groq API key with strict tokens-per-minute (TPM) and requests-per-minute (RPM) quotas. Please leave a **3–5 second pause between consecutive voice or text commands** so the per-minute token bucket does not throttle (`429 Rate Limit`), even with automatic multi-model fallback enabled (`llama-3.3-70b-versatile` / `llama-3.1-8b-instant` / `openai/gpt-oss-120b`).
> 2. **Render Free Tier Cold Start:**
>    Render spins down inactive instances after 15 minutes of idle time. If accessing the site fresh, please allow **~50 seconds for the initial server wake-up**. Subsequent interactions respond with sub-second latency.

---

## 1. Executive Summary & Problem Solved

### The Realities of the Indian Kirana Counter
India is home to over **12 million Kirana stores** (local mom-and-pop grocery shops) that account for over **85% of India's grocery retail**. Despite rapid consumer digitization through UPI payments and quick-commerce logistics, the physical counter remains largely analog:

1. **Typing on Screens is Impractical:** Kirana owners manage high-traffic counters with dusty, oily, or occupied hands while weighing grains and bagging goods. Typing on smartphones or POS touchscreens creates long queues and friction.
2. **Multilingual Code-Switching & Regional Dialects:** Shopkeepers and customers communicate across diverse languages (Hindi, Marathi, Tamil, Bengali, Telugu, Kannada, Gujarati, Punjabi) and conversational **Hinglish/Tanglish/Kanglish**.
3. **Wholesale Kirana Quantities & Fractional Sub-Units:** Everyday inventory transactions do not happen in neat decimal units. Restocking happens in wholesale bulk packaging (*"2 pipa tel"*, *"5 bori chawal"*, *"1 darjan sabun"*), while customer sales occur in fractional measures (*"500 gram cheeni"*, *"250 ml doodh"*, *"aadha kilo dal"*, *"teen pao chawal"*). Generic ERP software fails to parse these terms.
4. **Paper Bahi-Khata (Informal Credit/Udhaar):** Kiranas thrive on community credit (*Udhaar*). Recording debts in physical paper notebooks causes lost pages, disputed balances, awkward manual accounting, uncollected dues, and zero reminder mechanisms.
5. **Counter Security & Foot Traffic:** Assistants, delivery workers, and customers crowd around the counter. When the shopkeeper steps away, the store's inventory and credit ledger must lock instantly to protect sensitive business data.

### How VoxMetrics Solves It
**VoxMetrics** is a zero-typing, voice-first intelligent inventory and ledger copilot designed natively for Indian grocery counters:
- **Zero-Typing Spoken Operations:** Restock shelves, deduct customer sales, update selling prices, and log credits simply by speaking naturally.
- **Open-Vocabulary Multilingual Translation:** Translates any spoken Hindi/Hinglish/regional item (e.g., `गुड/गुड़` -> `Jaggery`, `चीनी` -> `Sugar`, `मट्ठा` -> `Curd`, `तेल` -> `Oil`, `हल्दी` -> `Turmeric`, `बेसन` -> `Gram Flour`) into canonical English catalog items without hardcoded whitelists.
- **Built-in Kirana Unit Conversions:** Deterministic mathematical conversions for wholesale and fractional terms (1 pipa = 10 L; 1 bori/katta = 50 kg; 1 darjan = 12 items; 1 pao = 0.25; 1 aadha = 0.5; 1 sawa = 1.25; 1 dedh = 1.5; 1 dhai = 2.5; 500g = 0.5kg; 250ml = 0.25L).
- **Voice Udhaar Khata with WhatsApp Reminders:** Manages customer debt through voice commands with guardrails (10-digit mobile number mandatory for onboarding new customers; fast 4-digit lookup for existing regulars). Features a 1-click WhatsApp payment reminder (`wa.me/91XXXXXXXXXX`) pre-filling a polite bilingual reminder message with live balance links.
- **Counter Security Lockout:** Provides phone + OTP + password authentication with multi-tenant `shop_id` database isolation, complete with an instant "Lock Counter" button that halts mic listeners, revokes sessions, and protects ledger data across all open browser tabs.

---

## 2. Tech Stack & Architecture

### Core Technology Stack

| Layer | Component | Version / Specification | Technical Purpose |
| :--- | :--- | :--- | :--- |
| **Backend Framework** | [FastAPI](https://fastapi.tiangolo.com/) | 0.165.0 (Python 3.10+) | Asynchronous REST API, multipart voice uploads, CORS & request auth middleware |
| **ASGI Server** | [Uvicorn](https://www.uvicorn.org/) | 0.54.0 | Low-latency production ASGI server |
| **Database** | [SQLite3](https://www.sqlite.org/) | Embedded relational DB | Multi-tenant schema (`shops`, `inventory`, `khata_ledger`, `activity_logs`) with SQL authorizer firewalls |
| **Speech-to-Text** | [Groq Whisper](https://console.groq.com/) | `whisper-large-v3` | High-speed multilingual speech-to-text with Indian accent parsing, `verbose_json` segment-level probabilities |
| **Reasoning Engine** | [Groq Chat Completions](https://console.groq.com/) | `llama-3.3-70b-versatile` / `llama-3.1-8b-instant` / `openai/gpt-oss-120b` | Structured JSON extraction, strict Pydantic parsing, temperature=0.0 deterministic output, and multi-model rate-limit fallback |
| **Second-Pass Localizer** | Groq Chat API | Dialect translation | Translates grounded SQLite facts into exact speaker dialect/script while preserving verified numbers |
| **Text-to-Speech (TTS)** | [gTTS](https://github.com/pndurette/gTTS) | 2.5.4 (Google TTS) | Native spoken voice confirmation across Hindi, Tamil, Telugu, Kannada, Bengali, Marathi, and English fallback |
| **Audio Processing** | Web Audio API | `AudioContext`, `ScriptProcessorNode`, `AnalyserNode` | In-browser uncompressed 16-bit PCM WAV encoding at native 44.1/48 kHz, real-time RMS volume meter |
| **Frontend Architecture** | HTML5, CSS3, Vanilla JS | ES6+, Zero heavy dependencies | Ultra-fast, responsive counter dashboard with Tab switching, SVG status indicators, and modal auth |
| **Data Visualization** | [Chart.js](https://www.chartjs.org/) | 4.4.0 (UMD CDN) | Dynamic real-time bar charts toggling between item-wise profit and custom analytics query values |

---

### Data-Flow & Processing Pipeline Diagram

```
+══════════════════════════════════════════════════════════════════════════════════+
|                               VOXMETRICS PIPELINE                                |
+══════════════════════════════════════════════════════════════════════════════════+

   [ Kirana Counter Voice Input ]
   (Spoken Hindi / Hinglish / Regional: "10 packet mattha add karo aur 2 pipa tel aaya")
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [1] Frontend Audio Capture & Signal Quality            │
   │  - Web Audio API (ScriptProcessorNode @ 44.1/48 kHz)   │
   │  - AnalyserNode: Real-time RMS volume level meter      │
   │  - Silence Gate: Peak amplitude check (< 0.015 aborts) │
   │  - 16-bit PCM WAV Encoder -> Blob                      │
   │  - "Hear My Recording" player generation               │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼  POST /api/voice-command (Multipart WAV)
   ┌────────────────────────────────────────────────────────┐
   │ [2] Groq Whisper (whisper-large-v3) & Confidence Gate │
   │  - Verbose JSON transcription (temp=0.0)               │
   │  - Transcript loop deduplicator: clean_transcript()    │
   │  - Confidence Guard: no_speech_prob > 0.65 rejection   │
   │  - Silence hallucination filter (e.g., "thank you")    │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼  (Deduplicated Clean Transcript)
   ┌────────────────────────────────────────────────────────┐
   │ [3] Structured LLM Extraction & Multi-Model Fallback   │
   │  - Primary: llama-3.3-70b-versatile                   │
   │  - Fallbacks: llama-3.1-8b-instant / openai/gpt-oss-120b│
   │  - Schema: Decision (Pydantic, strict JSON contract)   │
   │  - Dynamic Context Injection: existing_items catalog   │
   │  - Open-Vocabulary Regional Translation to Title Case  │
   │  - Intent: INVENTORY_UPDATE, KHATA_*, ANALYTICS_QUERY  │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [4] Deterministic Validation & Firewall (Python Layer) │
   │  - Kirana unit normalizer: pipa -> 10L, bori -> 50kg   │
   │  - Sub-unit parsing: 500g -> 0.5kg, 250ml -> 0.25L     │
   │  - Customer onboarding check: 10-digit mobile rule     │
   │  - SQL Authorizer: blocks DROP/DELETE/ALTER/TRUNCATE   │
   │  - Incomplete input trap: missing amount prompts user  │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [5] SQLite Database Transaction (Single Mutex Lock)    │
   │  - Multi-tenant shop_id isolation across all tables   │
   │  - Atomic read before_qty & after_qty                  │
   │  - Zero hallucination: replies derived from DB rows    │
   │  - Activity audit logging (activity_logs table)        │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [6] Regional Speech Synthesis & Multimodal Response    │
   │  - Grounded sentence dialect translation (Groq LLM)    │
   │  - gTTS audio synthesis (base64 MP3 payload)           │
   │  - Global single-audio lock (prevents speech overlap)  │
   │  - Dynamic Chart.js update (Profit / Analytics bar)    │
   │  - Live row highlight animation & table re-render      │
   │  - 1-Click WhatsApp payment reminder generation        │
   └────────────────────────────────────────────────────────┘
```

---

## 3. Complete Feature Breakdown (Code-Grounded)

### 3.1 Authentication, Counter Lock & Store Isolation
*Code inspection: `backend/main.py`, `backend/database.py`, `frontend/app.js`*

- **Multi-Tenant `shop_id` Isolation:** Every single database table (`shops`, `inventory`, `khata_ledger`, `activity_logs`) contains a mandatory `shop_id` column. All database queries, updates, analytics, and lookups strictly filter by `shop_id = request.state.shop_id`.
- **Phone + OTP + Password Registration Flow:**
  - `POST /api/auth/send-otp`: Generates a cryptographically random 4-digit numeric code (`secrets.randbelow(10000)`), valid for 300 seconds. For testing convenience without an SMS gateway, it returns `otp_demo` which the frontend displays in a demo toast.
  - `POST /api/auth/register`: Validates OTP match, hashes password via **PBKDF2-HMAC-SHA256** with unique 16-byte hex salts and **310,000 hash iterations**. Seeds newly registered shops with an 8-item canonical inventory catalog and a welcome log.
- **Owner Login Flow:**
  - `POST /api/auth/login`: Authenticates 10-digit phone and password using constant-time digest comparison (`hmac.compare_digest`).
  - Issues a 32-byte secure bearer token (`secrets.token_urlsafe(32)`) with a 12-hour sliding expiration window stored in memory.
- **Pre-Loaded Demo Store:**
  - One-click "Fill Demo Store" button on the login screen pre-populates the demo shop credentials:
    - **Phone:** `9876543210`
    - **Password:** `1234`
    - **Shop Name:** Gupta Kirana Store (`shop_id = 1`)
- **Counter Lockout Mechanism (`lockCounter`):**
  - Instant **"Lock Counter"** button in top navigation.
  - Calling `lockCounter()` immediately:
    1. Pauses any active TTS audio playback (`currentAudio.pause()`).
    2. Stops active microphone hardware tracks (`micStream.getTracks().forEach(t => t.stop())`).
    3. Revokes the session on the backend via `POST /api/auth/logout`.
    4. Removes `voxmetrics.session` from `localStorage`.
    5. Hides dashboard cards and switches to the auth gate.
    6. Triggers `window.addEventListener("storage", ...)` and `pageshow` listeners, instantly locking every other open browser tab on that machine.

---

### 3.2 Multi-Page Routes & User Interface
*Code inspection: `frontend/index.html`, `frontend/khata.html`, `frontend/app.js`, `frontend/style.css`*

- **Multi-Page Architecture:**
  - `/` (`frontend/index.html`): Main Inventory Management & Voice Business Analytics Dashboard.
  - `/khata` (`frontend/khata.html`): Dedicated Voice Udhaar Khata Ledger, Customer Directory & Live Voice Activity Log.
- **Top Navigation Bar:**
  - Brand identity icon (`VM`) and store title (dynamically fetches registered store name, e.g. "Gupta Kirana Store").
  - Persistent navigation tabs linking between `/` (Inventory) and `/khata` (Udhaar Khata).
  - Real-time connection badge (`Ready` with green pulsing dot, or `Recording…` with amber glow).
  - Counter Lock button.
- **Voice Control Card:**
  - Large interactive microphone button with dual-state ripple animation (`micBtn`).
  - Real-time RMS audio volume indicator (`micVolWrap` and `micVolFill`).
  - Text input fallback (`textInput`) with Enter key submission.
  - Quick Demo Pills to test inventory restocking, regional profit queries, guardrail traps, khata updates, and noise rejection without speaking.
- **Live Response Card (`responseCard`):**
  - Shows color-coded status banners: Green for successful execution, Amber for `INCOMPLETE_INPUT` clarification requests, Red for `NOISE_ERROR` rejection.
  - Displays verbatim what the system "Heard" alongside the grounded "Reply".
  - **"Replay Audio"** button to replay the generated local-language TTS response.
  - **"Hear My Recording" Player (`userAudioPlayer`):** Local HTML5 audio player using a direct Blob URL (`URL.createObjectURL(wavBlob)`) enabling the user to replay the exact audio sent to Groq Whisper to verify audio clarity.
- **Data & Visualization Grid:**
  - **Inventory Table:** Responsive table showing Item name, Stock quantity with units, Selling price per unit (₹), and Units sold. Features CSS highlight animations (`row-highlight`) on modified rows.
  - **Dynamic Chart.js Container:** Canvas rendering responsive bar charts. Automatically toggles its title and dataset between default store profit (`price × units_sold`) and ad-hoc voice analytics queries (e.g., top selling, lowest stock, highest price).
  - **Customer Directory & Khata Table (on `/khata`):** Displays customer identity (`Name - Last 4`), formatted phone number (`📱 +91 XXXXX XXXXX`), delivery/address notes, outstanding balance (`₹`), last updated timestamp, and 1-Click WhatsApp buttons.
  - **Live Voice Activity Log (on `/khata`):** Chronological activity feed categorizing actions (`STOCK`, `PRICE`, `KHATA`, `CUSTOMER`) with human-readable timestamps and operation summaries.

---

### 3.3 Open-Vocabulary Translation & Wholesale Kirana Units
*Code inspection: `backend/ai_pipeline.py`, `backend/database.py`, `tests/test_kirana_quantities.py`, `tests/test_regional_pipeline.py`*

#### 1. Open-Vocabulary Multilingual Grocery Translation
VoxMetrics avoids restrictive static dictionaries:
- The Groq reasoning engine is prompted to translate any spoken Hindi, Hinglish, or regional Indian grocery item into its standard English grocery catalog name in Title Case:
  - `गुड/गुड़/गुड़` / `gud` &rarr; **Jaggery** (explicit prompt rule prevents misclassification as English "good")
  - `चीनी` / `शक्कर` / `sakkarai` &rarr; **Sugar**
  - `दही` / `मट्ठा` / `thayir` / `doi` &rarr; **Curd**
  - `दूध` / `dudh` / `paal` &rarr; **Milk**
  - `तेल` / `tel` / `nune` / `ennai` &rarr; **Oil**
  - `हल्दी` &rarr; **Turmeric** | `जीरा` &rarr; **Cumin** | `धनिया` &rarr; **Coriander**
  - `बेसन` &rarr; **Gram Flour** | `सूजी` &rarr; **Semolina** | `पोहा` &rarr; **Flattened Rice**
  - `साबुन` &rarr; **Soap** | `मंजन` &rarr; **Toothpaste** | `चाय पत्ती` &rarr; **Tea**
- Spoken commands with item name, quantity, unit, and price trigger `CREATE_ITEM`, dynamically populating the catalog.

#### 2. Wholesale Kirana Unit Conversions
The system employs deterministic regular expression extractors and Kirana unit scales (`_MEASURES` and `_FRACTIONS`) that override model scaling to guarantee exact math:

| Spoken Kirana Term | Regional Spellings / Scripts | Converted Base Unit | Conversion Multiplier / Rule |
| :--- | :--- | :--- | :--- |
| **Pipa / Tin / Dabba** | `pipa`, `पीपा`, `tin`, `टिन`, `dabba`, `डब्बा`, `डिब्बा` | `L` (Liters) | **1 Pipa = 10 Liters** (Applies to cooking oil, ghee, milk) |
| **Bori / Katta / Bora** | `bori`, `बोरी`, `katta`, `कट्टा`, `bora`, `बोरा` | `kg` (Kilograms) | **1 Bori/Katta = 50 Kilograms** (Applies to rice, sugar, flour, lentils) |
| **Darjan / Dozen** | `darjan`, `दर्जन`, `dozen` | `pieces` / `count` | **1 Darjan = 12 Units** |
| **Pao / Pav** | `pao`, `pav`, `पाव` | Item Base Unit | **0.25 × Base Unit** (e.g., *teen pao* = 0.75) |
| **Aadha / Half** | `aadha`, `आधा`, `half` | Item Base Unit | **0.5 × Base Unit** |
| **Sawa** | `sawa`, `सवा` | Item Base Unit | **1.25 × Base Unit** |
| **Dedh** | `dedh`, `डेढ़` | Item Base Unit | **1.5 × Base Unit** |
| **Dhai** | `dhai`, `ढाई` | Item Base Unit | **2.5 × Base Unit** |
| **Grams / gm** | `g`, `gm`, `gram`, `ग्राम` | `kg` | **0.001 × kg** (*500 gram* &rarr; 0.5 kg) |
| **Milliliters / ml** | `ml`, `milliliter`, `मिलीलीटर` | `L` | **0.001 × L** (*250 ml* &rarr; 0.25 L) |
| **Salt Exception** | `namak`, `salt`, `uppu` | `packets` | Default unit is strictly **packets** (not kg) |

---

### 3.4 Udhaar Khata & Customer Directory
*Code inspection: `backend/database.py`, `backend/ai_pipeline.py`, `frontend/app.js`*

#### 1. Supported Khata Intents
- `KHATA_UPDATE`: Records credit (*Udhaar*, increases balance) or customer repayment (*Jama*, decreases balance down to 0).
- `KHATA_QUERY`: Read-only balance lookups for an individual customer or total outstanding credit across the entire ledger (*"Khata me kitna baaki hai?"*).
- `CUSTOMER_SAVE`: Onboards a new customer account or updates customer delivery notes/address.
- `CUSTOMER_LOOKUP`: Pulls up customer account details, stored notes, and pending balance.

#### 2. The 10-Digit vs. 4-Digit Guardrail Rule
- **Brand-New Customer Onboarding Guardrail:** If an account name is not already present in `khata_ledger` for that `shop_id`, the system **strictly requires a full 10-digit mobile number** (e.g., *"Naye customer ko add karne ke liye unka poora 10-digit mobile number bataiye"*). The system stores the full 10 digits in `customer_phone` and extracts the final 4 digits as `last4_digits`.
- **Fast Repeat Updates for Regulars:** For existing customers already registered in the shop ledger, the shopkeeper only needs to speak their **Name + 4 digits** (e.g., *"Ramesh 4521 ka 200 jama karo"*). The system automatically retrieves the account and updates the ledger in milliseconds.

#### 3. 1-Click WhatsApp Payment Reminders
For any customer with an outstanding balance (`balance > 0`):
- The table displays an interactive button: **"1-Click WhatsApp Reminder"**.
- Automatically constructs a clean `https://wa.me/91XXXXXXXXXX?text=...` deep-link.
- Pre-fills a culturally polite, bilingual payment reminder containing the exact pending balance:
  > *"नमस्ते Ramesh जी, आपके खाते में ₹450.00 बाकी है। कृपया भुगतान करें। धन्यवाद। Your pending shop balance is ₹450.00. Thank you."*
- Clicking opens WhatsApp Web or the WhatsApp mobile app directly with the customer's chat and pre-typed message ready to send.

#### 4. Safe Customer Deletion (`DELETE /api/khata/{khata_id}`)
- Enables shopkeepers to clean up customers who have moved away or settled permanently.
- Displays a red removal button (`✕`) in the table action cell beside the WhatsApp reminder.
- Enforces an intelligent confirmation dialog: warns with remaining debt if `balance > 0` (*"Ramesh - 4521 still has ₹450 pending udhaar. Remove anyway?"*) or asks for standard confirmation if settled.
- Upon deletion, securely deletes the matching row scoped to `shop_id`, appends a `[KHATA]` audit record in `activity_logs`, updates Live Response, and refreshes the table instantly.

---

## 4. Database Schema & API Endpoints

### 4.1 SQLite Database Schema (`backend/database.py`)

All tables reside in `data/voxmetrics.db` and are initialized with foreign-key isolation and indexing:

#### Table: `shops`
Stores registered merchant accounts.
```sql
CREATE TABLE shops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone TEXT UNIQUE NOT NULL,
    shop_name TEXT,
    password_hash TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
```

#### Table: `inventory`
Stores stock levels, unit types, selling prices, cost prices, and cumulative sales.
```sql
CREATE TABLE inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL DEFAULT 1,
    item_name TEXT,
    quantity REAL,
    unit TEXT,
    price_per_unit REAL,
    price REAL GENERATED ALWAYS AS (price_per_unit) VIRTUAL,
    cost_price REAL,
    units_sold REAL,
    UNIQUE(shop_id, item_name)
);
```

#### Table: `khata_ledger`
Stores customer credit balances, mobile numbers, and delivery notes.
```sql
CREATE TABLE khata_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL DEFAULT 1,
    customer_key TEXT,
    customer_name TEXT,
    last4_digits TEXT,
    customer_phone TEXT DEFAULT '',
    balance REAL DEFAULT 0,
    notes TEXT DEFAULT '',
    updated_at TEXT,
    UNIQUE(shop_id, customer_key)
);
```
*Note: `customer_key` is formatted as `lower(customer_name) + ":" + last4_digits` to guarantee uniqueness per customer account within each shop.*

#### Table: `activity_logs`
Audit log recording every stock change, price update, and khata transaction.
```sql
CREATE TABLE activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL DEFAULT 1,
    action_type TEXT,
    summary TEXT,
    raw_command TEXT,
    created_at TEXT
);
```

---

### 4.2 FastAPI REST Endpoints (`backend/main.py`)

All endpoints under `/api/` (except public auth) enforce Bearer session authentication and set `Cache-Control: no-store`.

| Method | Endpoint | Auth Required | Purpose & Parameters |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/auth/send-otp` | No | Generates a 4-digit demo OTP for `phone` (10 digits). Returns `{"status": "ok", "otp_demo": "XXXX", "is_registered": bool}`. |
| `POST` | `/api/auth/register` | No | Registers a new shop with `phone`, `otp`, `shop_name`, and `password`. Seeds initial inventory and returns session Bearer token. |
| `POST` | `/api/auth/login` | No | Authenticates owner with `phone` and `password`. Returns `{"token": "...", "shop_name": "..."}`. |
| `POST` | `/api/auth/logout` | Yes | Revokes the calling session bearer token from memory. |
| `GET` | `/api/inventory` | Yes | Returns current store inventory, shop name, full khata ledger, and recent activity logs for `request.state.shop_id`. |
| `DELETE` | `/api/khata/{khata_id}` | Yes | Deletes customer from `khata_ledger` scoped to `request.state.shop_id`, logs `[KHATA]` audit entry, and returns updated ledger state. |
| `POST` | `/api/process-command` | Yes | Accepts JSON `{ "transcript": "..." }`. Runs Groq AI pipeline, executes database update, logs activity, and returns state with `audio_base64`. |
| `POST` | `/api/voice-command` | Yes | Accepts multipart `audio` file (WAV/WebM). Transcribes with Groq Whisper, validates confidence, runs pipeline, updates DB, and returns full multimodal payload. |
| `GET` | `/` | No | Serves `frontend/index.html` (Main Inventory & Voice Analytics). |
| `GET` | `/khata` | No | Serves `frontend/khata.html` (Voice Udhaar Khata, Customer Directory & Activity Log). |
| `GET` | `/static/*` | No | Serves static frontend assets (`style.css`, `app.js`, etc.). |

---

## 5. Camera-Ready 2-Minute Demo Video Script (0:00 to 2:00)

This script is mapped directly to the live deployment at **`https://voxmetrics-z3wt.onrender.com`**. Follow each timestamp, spoken command, and screen click for a flawless hackathon demo recording.

---

### [0:00 - 0:18] Scene 1: The Problem & 1-Click Counter Unlock
- **Visual:** Browser showing `https://voxmetrics-z3wt.onrender.com` on the Counter Lockout screen.
- **Presenter Spoken Voiceover:**
  > *"Meet Sharma ji. He runs a bustling Kirana store in India serving 300 customers a day. His hands are covered in flour and oil. Typing on glass POS screens slows him down, and informal customer credit is lost in paper bahi-khatas. Meet VoxMetrics: the zero-typing, multilingual voice copilot purpose-built for India's 12 million Kirana stores."*
- **Exact Screen Action:**
  - Click the **"Fill Demo Store · 9876543210 / 1234"** button.
  - The phone number `9876543210` and password `1234` populate automatically.
  - Click **"Unlock Counter"**.
- **Expected UI Response:**
  - The lock card fades out. The dashboard loads **Gupta Kirana Store** with full real-time inventory and item-wise profit charts.

---

### [0:18 - 0:42] Scene 2: Spoken Wholesale Restock & Open-Vocabulary Grocery Item
- **Presenter Spoken Voiceover:**
  > *"Restocking happens in bulk Indian wholesale units like pipa and bori. Watch Sharma ji restock without touching a keyboard."*
- **Exact Screen Action:**
  - Tap the **Mic Button** (turns glowing red with live volume meter).
  - Speak clearly:
    > *"10 packet mattha add karo aur 2 pipa tel aaya"*
  - *(Leave a 3-second pause for Groq free-tier rate limits)*
- **Expected UI & Audio Feedback:**
  - Live Response flashes green:
    > *"Stock update ho gaya: Curd (+10 packets), Oil (+20 L (2 pipa), total stock 45 L)."*
  - Curd and Oil rows flash green in the table.
  - Hindi spoken confirmation plays out loud through the speakers.
- **Presenter Spoken Voiceover:**
  > *"Notice how 2 pipa of oil automatically became 20 liters. And VoxMetrics isn't limited to a hardcoded list: it translates any regional grocery item on the fly."*
- **Exact Screen Action:**
  - Tap the **Mic Button** and speak:
    > *"5 kilo haldi 80 rupaye mein add karo"*
- **Expected UI Response:**
  - Zero-shot translates `हल्दी` &rarr; `Turmeric` in Title Case and inserts it into inventory at 5 kg @ ₹80/kg.

---

### [0:42 - 1:02] Scene 3: Fractional Retail Sale & Live Profit Analytics
- **Presenter Spoken Voiceover:**
  > *"Customers don't buy in whole decimals—they ask for 500 grams or 250 milliliters. VoxMetrics handles fractional conversions instantly."*
- **Exact Screen Action:**
  - Tap the **Mic Button** and speak:
    > *"500 gram cheeni bik gaya"*
  - *(Leave a 3-second pause)*
- **Expected UI Response:**
  - Sugar decrements accurately from 100 kg to 99.5 kg (-0.5 kg).
- **Presenter Spoken Voiceover:**
  > *"Need instant business intelligence? Just ask naturally in Hindi or Hinglish."*
- **Exact Screen Action:**
  - Tap the **Mic Button** and speak:
    > *"Sabse zyada kamai konsi item se hui?"*
- **Expected UI & Audio Feedback:**
  - The Chart.js bar chart dynamically switches to emerald green, ranking items by profit (`Sugar ₹2700`, `Rice ₹2200`, `Milk ₹1100`).
  - Voice response confirms the top profit drivers in spoken Hindi.

---

### [1:02 - 1:38] Scene 4: Voice Udhaar Khata, Guardrails & 1-Click WhatsApp Debt Recovery
- **Exact Screen Action:**
  - Click the **"Udhaar Khata"** link in the topbar navigation (`/khata`).
- **Presenter Spoken Voiceover:**
  > *"Kiranas thrive on customer trust and Udhaar. But how do you prevent ghost accounts? VoxMetrics enforces strict guardrails."*
- **Exact Screen Action:**
  - Tap the **Mic Button** and speak:
    > *"Vikram ke naam 500 rupaye udhaar likho"*
- **Expected UI Response:**
  - Live Response flashes an **Amber Guardrail Warning**:
    > *"Naye customer ko add karne ke liye unka poora 10-digit mobile number bataiye."*
- **Presenter Spoken Voiceover:**
  > *"Because Vikram is a new customer, VoxMetrics demands a full 10-digit mobile number."*
- **Exact Screen Action:**
  - Tap the **Mic Button** and speak:
    > *"Vikram mobile 9812345678 ke naam 500 rupaye udhaar likho"*
- **Expected UI Response:**
  - Customer `Vikram - 5678` is instantly registered with ₹500 balance and mobile `+91 98123 45678`.
- **Exact Screen Action:**
  - For existing regulars, only Name + Last 4 digits are needed. Tap mic and speak:
    > *"Ramesh 4521 ka 200 jama karo"*
- **Expected UI Response:**
  - Ramesh's balance reduces from ₹450 to ₹250.
- **Presenter Spoken Voiceover:**
  > *"And recovering debt is just one tap away."*
- **Exact Screen Action:**
  - Click the **"1-Click WhatsApp Reminder"** button next to Ramesh.
- **Expected UI Response:**
  - WhatsApp opens with a pre-formatted message:
    > *"नमस्ते Ramesh जी, आपके खाते में ₹250.00 बाकी है। कृपया भुगतान करें। धन्यवाद। Your pending shop balance is ₹250.00. Thank you."*

---

### [1:38 - 1:52] Scene 5: Safe Customer Deletion & Counter Lockout
- **Exact Screen Action:**
  - Click the red **✕** button next to Ramesh in the table.
  - A browser confirmation popup appears: *"Ramesh - 4521 still has ₹250 pending udhaar. Remove anyway?"*
  - Click **Cancel** to show debt protection.
- **Presenter Spoken Voiceover:**
  > *"When Sharma ji steps away from the counter to deliver goods, one tap secures the store."*
- **Exact Screen Action:**
  - Click **"Lock Counter"** in the top navigation bar.
- **Expected UI Response:**
  - The dashboard disappears instantly, active audio stops, backend sessions are revoked, and the counter returns to the secure lock screen.

---

### [1:52 - 2:00] Scene 6: Closing & Social Impact
- **Presenter Spoken Voiceover:**
  > *"VoxMetrics bridges the digital divide for India's 12 million Kirana stores — turning every retail counter into an intelligent, secure, voice-driven command center. Zero typing. Zero lost revenue. Pure voice. Thank you!"*

---

## 6. Verification & Test Suite Summary

The repository includes a comprehensive automated test suite verifying all core modules:

```bash
# Run the test suite locally:
python -m unittest discover tests/
```

- `tests/test_kirana_quantities.py`: Validates deterministic conversions (`pipa`, `bori`, `katta`, `darjan`, `pao`, `aadha`, `sawa`, `dedh`, `dhai`, `500g`, `250ml`).
- `tests/test_khata.py`: Validates 10-digit onboarding guardrails, 4-digit repeat updates, mode separation (`UDHAAR` vs `JAMA`), and customer removal (`DELETE /api/khata/{id}`).
- `tests/test_regional_pipeline.py`: Validates regional language translations, code-switching parsing, ISO voice routing, and silence artifact suppression.

---

*Report grounded against the VoxMetrics codebase.*
