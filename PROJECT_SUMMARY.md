# VoxMetrics 🎙️ — Comprehensive Project Summary & Pitch Kit

> **Project Name:** VoxMetrics  
> **Tagline:** Multilingual, Voice-First AI Copilot & Counter Assistant for Indian Kirana Stores  
> **Target Audience:** India's 12+ Million Local Kirana & General Store Shopkeepers  
> **Document Purpose:** Complete technical reference, hackathon pitch kit, architecture breakdown, and demo video script playbook.

---

## 1. Executive Summary & Problem Solved

### The Realities of the Indian Kirana Counter
India is home to over **12 million Kirana stores** (local mom-and-pop grocery shops) that form the retail backbone of the nation, accounting for over **85% of India's grocery retail**. Despite rapid digital transformation in logistics and payments, the counter experience at a kirana store remains chaotic, fast-paced, and largely analog:

1. **Typing on Screens is Impractical:** Kirana owners have hands covered in flour, pulse dust, or oil, or are continuously weighing and handing bags across high-traffic counters. Typing on smartphones or desktop POS systems causes queue delays and friction.
2. **Multilingual Code-Switching & Regional Dialects:** Shopkeepers and customers rarely speak textbook English or pure Hindi. They seamlessly alternate between regional languages (Hindi, Kannada, Tamil, Marathi, Bengali, Telugu, Gujarati, Punjabi) and conversational Hinglish/Tanglish/Kanglish.
3. **Wholesale Kirana Quantities & Fractional Sub-Units:** Everyday inventory transactions do not happen in neat decimal units. Shopkeepers restock in wholesale packaging (*"2 pipa tel"*, *"5 bori chawal"*, *"3 katta chini"*, *"2 darjan sabun"*) and sell in fractional quantities (*"500 gram cheeni"*, *"250 ml doodh"*, *"aadha kilo dal"*, *"teen pao chawal"*). Generic ERP software cannot parse these terms.
4. **Paper Bahi-Khata (Informal Credit/Udhaar):** Kiranas thrive on customer trust and community credit (*Udhaar*). Recording who owes what in paper notebooks leads to lost pages, disputed balances, uncollected payments, and zero reminder mechanisms.
5. **Counter Security & Multi-Tenant Sharing:** In crowded storefronts with assistants, helpers, and wandering foot traffic, open screens risk customer balance leakage or accidental tampering. When the shopkeeper steps away, the counter must lock instantly.

### How VoxMetrics Solves It
**VoxMetrics** is a zero-typing, voice-first intelligent inventory and ledger copilot designed natively for Indian grocery counters:
- **Zero-Typing Spoken Operations:** Restock shelves, deduct customer sales, update selling prices, and log credits simply by speaking naturally.
- **Deep Dialect & Aliasing Intelligence:** Understands colloquial terms across all 22 Eighth Schedule Indian languages plus Hinglish/dialects (e.g., *mattha* / *thayir* / *doi* &rarr; curd; *cheeni* / *sakkarai* &rarr; sugar; *tel* / *nune* / *ennai* &rarr; oil).
- **Built-in Kirana Unit Conversions:** Automatically converts wholesale measures into inventory base units (1 pipa = 10 L; 1 bori/katta = 50 kg; 1 darjan = 12 items; 1 pao = 0.25; 1 aadha = 0.5; 1 sawa = 1.25; 1 dedh = 1.5; 1 dhai = 2.5).
- **Voice Udhaar Khata with WhatsApp Reminders:** Manages customer debt through voice commands with guardrails (10-digit mobile number required for onboarding new customers; fast 4-digit lookup for existing regulars). Features a 1-click WhatsApp payment reminder pre-filling a personalized, polite Hindi/English message with live balance links.
- **Counter Security Lockout:** Provides a phone + OTP + password authentication gateway with multi-tenant `shop_id` database isolation, complete with an instant "Lock Counter" button that halts mic listeners, revokes sessions, and protects ledger data across all open tabs.

---

## 2. Tech Stack & Architecture

### Core Technology Stack

| Layer | Component | Version / Specification | Technical Purpose |
| :--- | :--- | :--- | :--- |
| **Backend Framework** | [FastAPI](https://fastapi.tiangolo.com/) | 0.165.0 (Python 3.10+) | Asynchronous REST API, multipart voice uploads, CORS & request auth middleware |
| **ASGI Server** | [Uvicorn](https://www.uvicorn.org/) | 0.54.0 | Low-latency production ASGI server |
| **Database** | [SQLite3](https://www.sqlite.org/) | Embedded relational DB | Multi-tenant schema (`shops`, `inventory`, `khata_ledger`, `activity_logs`) with SQL authorizer firewalls |
| **Speech-to-Text** | [Groq Whisper](https://console.groq.com/) | `whisper-large-v3` | High-speed multilingual speech-to-text with Indian accent parsing, `verbose_json` segment-level probabilities |
| **Reasoning Engine** | [Groq Chat Completions](https://console.groq.com/) | `openai/gpt-oss-120b` (fallback: `openai/gpt-oss-20b`) | Structured JSON extraction, strict Pydantic parsing, temperature=0.0 deterministic output |
| **Second-Pass Localizer** | Groq Chat API | `openai/gpt-oss-120b` | Translates grounded SQLite facts into exact speaker dialect/script while preserving verified numbers |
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
   (Spoken Hindi / Hinglish / Regional: "10 packet mattha add karo aur 2 bori chawal aaya")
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
   │ [3] Structured LLM Extraction (Groq Chat)              │
   │  - Model: openai/gpt-oss-120b (fallback: gpt-oss-20b)   │
   │  - Schema: Decision (Pydantic, strict JSON contract)   │
   │  - Dynamic Context Injection: existing_items catalog   │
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
   │  - Multi-tenant shop_id isolation                      │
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
   └────────────────────────────────────────────────────────┘
```

---

## 3. Complete Feature Breakdown (Code-Grounded)

### 3.1 Authentication, Counter Lock & Store Isolation
*Code inspection: `backend/main.py`, `backend/database.py`, `frontend/app.js`*

- **Multi-Tenant `shop_id` Isolation:** Every single database table (`inventory`, `khata_ledger`, `activity_logs`) contains a mandatory `shop_id` column. All database queries, updates, analytics, and lookups strictly filter by `shop_id = request.state.shop_id`.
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
  - `/khata` (`frontend/khata.html`): Dedicated Voice Udhaar Khata Ledger & Customer Directory.
- **Top Navigation Bar:**
  - Brand identity icon (`VM`) and store title (dynamically fetches registered store name, e.g. "Gupta Kirana Store").
  - Persistent navigation tabs linking between `/` (Inventory) and `/khata` (Udhaar Khata).
  - Real-time connection badge (`Ready` with green pulsing dot, or `Recording…` with amber glow).
  - Counter Lock button.
- **Voice Control Card:**
  - Large interactive microphone button with dual-state ripple animation (`micBtn`).
  - Real-time RMS audio volume indicator (`micVolWrap` and `micVolFill`).
  - Text input fallback (`textInput`) with Enter key submission.
  - **Quick Demo Chips / Sample Pills:** Clickable preset commands to test inventory restocking, regional profit queries, guardrail traps, khata updates, and noise rejection without speaking.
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

### 3.3 Voice Inventory & Wholesale Kirana Units
*Code inspection: `backend/ai_pipeline.py`, `backend/database.py`, `tests/test_kirana_quantities.py`*

#### 1. Supported Inventory Intents
- `ADD_INVENTORY` / `INVENTORY_UPDATE (action: ADD)`: Restocks existing goods in SQLite and logs stock increase without modifying `units_sold`.
- `SELL_ITEM` / `INVENTORY_UPDATE (action: SELL)`: Decrements existing shelf stock (bounded at 0 via `MAX(0, quantity - ?)`) and increments `units_sold`.
- `CREATE_ITEM`: Introduces a brand-new item into inventory. Strictly requires explicit item name, stock quantity, canonical unit (`kg`, `L`, `packets`, `pieces`), and selling price per unit. Automatically seeds `cost_price` at a realistic 85% of retail price.
- `UPDATE_PRICE`: Updates the retail selling price of an existing item (`price_per_unit`), recalculating proportional cost prices if necessary.
- `ANALYTICS_QUERY`: Read-only queries executed via SQLite authorizer, mapping colloquial questions to structured SQL aggregations.

#### 2. Regional Language & Dialect Coverage
- Built-in recognition for all **22 Eighth Schedule Indian Languages**: Assamese, Bengali, Bodo, Dogri, Gujarati, Hindi, Kannada, Kashmiri, Konkani, Maithili, Malayalam, Manipuri, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu, and Urdu.
- Native support for Indian English, Bhojpuri, Haryanvi, Rajasthani, and colloquial code-mixed dialects: **Hinglish**, **Tanglish**, and **Kanglish**.
- Two-letter ISO routing (`GTTS_LANG_MAP` and `LANGUAGE_ROUTES`) mapping regional dialects to available TTS synthesis engines.

#### 3. Wholesale Kirana Unit Conversions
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

#### 4. Multilingual Alias Mapping (`ITEM_ALIASES`)
Resolves regional grocery vocabulary directly to canonical inventory items:
- *Dahi / Mattha / Thayir / Doi / Perugu / Mosaru* &rarr; **`curd`**
- *Cheeni / Sakkar / Sakkarai / Khand / Panchasara / Chini* &rarr; **`sugar`**
- *Doodh / Dudh / Paal / Paalu / Haalu* &rarr; **`milk`**
- *Chawal / Arisi / Biyam / Bhat / Akki* &rarr; **`rice`**
- *Chai / Tea Patti / Chai Patti / Theneer / Chaya* &rarr; **`tea`**
- *Dal / Daal / Lentils / Pappu / Paruppu / Bele* &rarr; **`lentils`**
- *Tel / Oil / Nune / Ennai / Enne* &rarr; **`oil`**
- *Namak / Salt / Uppu / Meeth / Noon* &rarr; **`salt`**
- *Atta / Flour* &rarr; **`flour`** | *Haldi* &rarr; **`turmeric`** | *Mirch* &rarr; **`chilli`** | *Sabun* &rarr; **`soap`**

#### 5. Noise Filtering & Hallucination Suppression
- **Peak Amplitude Gate:** Front-end drops silent mic captures if peak amplitude < 0.015.
- **Whisper Confidence Gate:** Checks `segments` in Whisper verbose output. If average `no_speech_prob > 0.65`, immediately returns an audio-clarity prompt without calling the LLM.
- **Silence Hallucination Blacklist:** Rejects standard Whisper silence artifacts (*"Thank you for watching"*, *"Please subscribe"*, *"bye bye"*).
- **Repetition Loop Collapser (`clean_transcript`):** Eliminates trailing microphone echo loops (e.g., *"10 packet dahi add karo add karo add karo"* &rarr; *"10 packet dahi add karo"*).
- **Sentence Deduplicator (`deduplicate_sentences`):** Strips redundant phrases from LLM responses before generating TTS.

---

### 3.4 Udhaar Khata & Customer Directory
*Code inspection: `backend/database.py`, `backend/ai_pipeline.py`, `frontend/app.js`*

#### 1. Supported Khata Intents
- `KHATA_UPDATE`: Records credit (*Udhaar*, increases balance) or customer repayment (*Jama*, decreases balance down to 0).
- `KHATA_QUERY`: Read-only balance lookups for an individual customer or total outstanding credit across the entire ledger (*"Khata me kitna baaki hai?"*).
- `CUSTOMER_SAVE`: Onboards a new customer account or updates customer delivery notes/address.
- `CUSTOMER_LOOKUP`: Pulls up customer account details, stored notes, and pending balance.

#### 2. The 10-Digit vs. 4-Digit Guardrail Rule
To prevent accidental balance collisions while keeping counter transactions blisteringly fast:
- **Brand-New Customer Onboarding Guardrail:** If an account name is not already present in `khata_ledger` for that `shop_id`, the system **strictly requires a full 10-digit mobile number** (e.g., *"Naye customer ko add karne ke liye unka poora 10-digit mobile number bataiye"*). The system stores the full 10 digits in `customer_phone` and extracts the final 4 digits as `last4_digits`.
- **Fast Repeat Updates for Regulars:** For existing customers already registered in the shop ledger, the shopkeeper only needs to speak their **Name + 4 digits** (e.g., *"Ramesh 4521 ka 200 jama karo"*). The system automatically retrieves the account and updates the ledger in milliseconds.

#### 3. 1-Click WhatsApp Payment Reminders
For any customer with an outstanding balance (`balance > 0`):
- The table displays an interactive button: **"1-Click WhatsApp Reminder"**.
- Automatically constructs a clean `https://wa.me/91XXXXXXXXXX?text=...` deep-link.
- Pre-fills a culturally polite, bilingual payment reminder containing the exact pending balance:
  > *"नमस्ते Ramesh जी, आपके खाते में ₹450.00 बाकी है। कृपया भुगतान करें। धन्यवाद। Your pending shop balance is ₹450.00. Thank you."*
- Clicking the link opens WhatsApp Web or the WhatsApp mobile app directly with the customer's chat and pre-typed message ready to send.

#### 4. Safe Customer Deletion (`DELETE /api/khata/{khata_id}`)
- Enables shopkeepers to clean up customers who have moved away or settled permanently.
- Displays a subtle red removal button (`✕`) in the table action cell beside the WhatsApp reminder.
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
| `GET` | `/khata` | No | Serves `frontend/khata.html` (Voice Udhaar Khata & Activity Log). |
| `GET` | `/static/*` | No | Serves static frontend assets (`style.css`, `app.js`, etc.). |

---

## 5. Demo Walkthrough Scenarios (Ready for Pitch Video Script)

Here are 6 camera-ready end-to-end user scenarios designed for a hackathon video demonstration. Each scenario specifies what to click/say, what the system does under the hood, and what appears on screen.

---

### Scenario 1: Wholesale Kirana Restock (Multi-Item & Conversions)
- **Goal:** Demonstrate hands-free restocking of wholesale bulk quantities (*pipa* and *bori*).
- **Spoken Voice Command:**
  > *"10 packet mattha add karo aur 2 pipa tel aaya hai"*
- **Under the Hood Execution:**
  - Whisper transcribes spoken audio.
  - LLM extracts: `mattha` &rarr; `curd` (+10 packets), `tel` &rarr; `oil`.
  - Normalizer calculates: `2 pipa` of oil = `2 × 10 L` = `+20 L`.
  - SQLite batch transaction updates `curd` (60 &rarr; 70 packets) and `oil` (25 &rarr; 45 L).
- **Expected UI & Audio Feedback:**
  - Live Response shows Green Alert: *"Stock update ho gaya: Curd (+10 packets), Oil (+20 L (2 pipa), total stock 45 L)."*
  - Curd and Oil rows flash green in the Inventory table with updated quantities.
  - Spoken Hindi TTS confirmation plays automatically through the speaker.

---

### Scenario 2: High-Speed Retail Sale with Fractional Sub-Units
- **Goal:** Show how fractional metric sub-units are converted to standard decimal units during a sale.
- **Spoken Voice Command:**
  > *"500 gram cheeni bik gaya"*
- **Under the Hood Execution:**
  - Whisper transcribes: `"500 gram cheeni bik gaya"`.
  - LLM resolves `cheeni` &rarr; `sugar`, action &rarr; `SELL`.
  - Normalizer converts `500 gram` &rarr; `0.5 kg`.
  - SQLite decrements sugar stock (100 &rarr; 99.5 kg) and increments `units_sold` (60 &rarr; 60.5).
- **Expected UI & Audio Feedback:**
  - Live Response shows: *"Stock update ho gaya: Sugar (-0.5 kg (500 gram), total stock 99.5 kg)."*
  - Sugar table row updates to 99.5 kg.
  - Item-wise profit bar chart reflects increased sales.
  - Instant audio confirmation plays in Hindi.

---

### Scenario 3: Onboarding a New Khata Customer (10-Digit Guardrail Enforcement)
- **Goal:** Demonstrate counter security and strict customer validation preventing duplicate or ghost accounts.
- **Test Step 3A (Guardrail Trigger):**
  - **Spoken Command:** *"Vikram ke naam 500 rupaye udhaar likho"*
  - **System Reaction:** Since "Vikram" does not exist in `khata_ledger`, the system blocks the write.
  - **Spoken & Visual Output (Amber Alert):** *"Naye customer ko add karne ke liye unka poora 10-digit mobile number bataiye."*
- **Test Step 3B (Successful Onboarding):**
  - **Spoken Command:** *"Vikram mobile 9812345678 ke naam 500 rupaye udhaar likho"*
  - **Under the Hood Execution:**
    - Detects full 10-digit mobile `9812345678`, extracts last 4 digits `5678`.
    - Creates customer row `vikram:5678` with balance ₹500.00 and phone `9812345678`.
    - Logs `UDHAAR` transaction in `activity_logs`.
  - **UI & Audio Feedback:**
    - Live Response: *"Credit added for Vikram - 5678: ₹500.00. Pending balance: ₹500.00."*
    - On `/khata`, Vikram appears instantly in the ledger table with a working **1-Click WhatsApp Reminder** button.

---

### Scenario 4: Fast Repeat Khata Transaction & 1-Click WhatsApp Reminder
- **Goal:** Show how regular customers are serviced in 2 seconds, followed by digital debt recovery.
- **Spoken Voice Command:**
  > *"Ramesh 4521 ka 200 jama karo"*
- **Under the Hood Execution:**
  - Matches existing customer `Ramesh - 4521`.
  - Mode: `JAMA` (payment). Deducts ₹200 from existing balance (₹450 &rarr; ₹250).
  - Updates `updated_at` timestamp and writes audit log.
- **Expected UI & WhatsApp Flow:**
  - Live Response: *"Payment recorded for Ramesh - 4521: ₹200.00. Pending balance: ₹250.00."*
  - Khata table updates Ramesh's balance to ₹250.00.
  - **Action in Video:** Click the **"1-Click WhatsApp Reminder"** button next to Ramesh.
  - **Result:** WhatsApp opens with pre-typed message:
    > *"नमस्ते Ramesh जी, आपके खाते में ₹250.00 बाकी है। कृपया भुगतान करें। धन्यवाद। Your pending shop balance is ₹250.00. Thank you."*

---

### Scenario 5: Real-Time Business Analytics Query & Dynamic Chart Update
- **Goal:** Show how natural spoken questions turn into live business intelligence without touching a mouse.
- **Spoken Voice Command:**
  > *"Sabse zyada kamai konsi item se hui?"*
  *(Or in Tamil: "Innaki highest profit entha item?")*
- **Under the Hood Execution:**
  - LLM detects intent `ANALYTICS_QUERY` with metric `highest_profit`.
  - Executes authorized SQL: `SELECT item_name AS label, (price * units_sold) AS value FROM inventory ORDER BY value DESC LIMIT 3;`
  - SQL engine computes live revenue across products.
- **Expected UI & Audio Feedback:**
  - Live Response card displays:
    *"Sabse zyada kamai in items se hui: Sugar (₹2722.50), Rice (₹2200), Milk (₹1100)."*
  - Chart.js container dynamically switches to an emerald bar chart displaying the top 3 profitable items with exact rupee values.
  - Voice response reads out the exact top performers in spoken Hindi or Tamil.

---

### Scenario 6: Counter Security & Lockout Test
- **Goal:** Show physical counter security for store owners stepping away from their retail counter.
- **Action Sequence:**
  1. Click **"Lock Counter"** in the top navigation bar.
  2. The dashboard immediately vanishes, any active audio cuts off, and the Auth Gate modal locks the screen.
  3. Inspect developer network tools: direct calls to `/api/inventory` return `401 Unauthorized`.
  4. If opened in a secondary browser tab, that tab automatically locks itself instantly via cross-tab storage events.
  5. Click **"Fill Demo Store"** (`9876543210` / `1234`) and click **"Unlock Counter"**.
  6. The dashboard unlocks instantly with full inventory and khata state restored.

---

## 6. Hackathon Pitch Script (2-Minute Video Outline)

- **[0:00 - 0:25] The Hook & Problem:**
  > *"Meet Sharma ji. He runs a bustling kirana store serving 300 customers a day. His hands are weighed down with grocery bags, pulse dust, and change. When a customer asks for credit, Sharma ji writes it in a faded paper notebook. When wholesale supplies arrive, he has no time to type into an app. Over 12 million Indian store owners are locked out of the digital economy simply because modern software demands typing on glass screens."*

- **[0:25 - 0:50] The Solution (Introducing VoxMetrics):**
  > *"Introducing VoxMetrics — the world's first multilingual, voice-first AI copilot purpose-built for the Indian Kirana counter. With VoxMetrics, there is zero typing. Shopkeepers speak naturally in Hindi, Tamil, Kannada, Marathi, or Hinglish, and our AI pipeline turns natural voice into verified SQLite inventory records, visual charts, and spoken confirmations."*

- **[0:50 - 1:25] Live Demo Highlights:**
  > *(Cut to screen recording)*
  > *"Watch this: Sharma ji speaks: '10 packet mattha add karo aur 2 pipa tel aaya hai'. Instantly, Groq Whisper and our Kirana Unit Engine recognize that 2 pipa equals 20 liters of oil. The stock updates and speaks back in Hindi."*
  > *"Now for credit: Sharma ji speaks: 'Ramesh 4521 ka 200 jama karo'. The digital Udhaar Khata settles Ramesh's payment, updates the balance, and generates a 1-click WhatsApp payment reminder with a polite personalized message."*

- **[1:25 - 1:45] Architecture & Guardrails:**
  > *"Under the hood, VoxMetrics combines Groq's blazing-fast Whisper Large v3 and 120B reasoning models with a deterministic SQLite authorizer firewall. We enforce strict guardrails: brand-new customers require a 10-digit mobile number, preventing ghost accounts, while our single-click Counter Lock secures the store whenever the owner steps away."*

- **[1:45 - 2:00] Closing & Impact:**
  > *"VoxMetrics bridges the digital divide for 12 million Kirana stores — transforming any smartphone or browser into a high-speed, secure, voice-driven retail command center. Thank you!"*

---

*Report generated and grounded against the VoxMetrics codebase.*
