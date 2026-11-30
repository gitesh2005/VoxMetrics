# VoxMetrics 🎙️

**Voice-First AI Copilot & Counter Assistant for Indian Kirana Stores** *(Working Prototype: Hindi, Hinglish & English)*

[![Live App](https://img.shields.io/badge/Live%20App-voxmetrics--z3wt.onrender.com-success?style=for-the-badge&logo=render)](https://voxmetrics-z3wt.onrender.com)
[![Languages](https://img.shields.io/badge/Live%20Languages-Hindi%20%7C%20Hinglish%20%7C%20English-blue?style=for-the-badge)](https://voxmetrics-z3wt.onrender.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165.0-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Groq](https://img.shields.io/badge/Groq-Whisper%20Large%20v3%20%7C%20LLM-F55036?style=for-the-badge&logo=groq&logoColor=white)](https://groq.com/)
[![SQLite3](https://img.shields.io/badge/SQLite3-Authorizer%20Firewall-003B57?style=for-the-badge&logo=sqlite&logoColor=white)](https://www.sqlite.org/)

---

## 🌐 Live Deployment & Testing Credentials

> ### 🚀 Live Application URL
> **[https://voxmetrics-z3wt.onrender.com](https://voxmetrics-z3wt.onrender.com)**
>
> **Demo Store Credentials:**
> - **Phone Number:** `9876543210`
> - **Password:** `1234`
> - *(Or click the pre-filled **"Fill Demo Store"** button directly on the Counter Lock screen)*
> - **Shop Name:** Gupta Kirana Store (`shop_id = 1`)

> [!IMPORTANT]
> ### ⚠️ Critical Testing Notes for Judges & Testers
> 1. **Groq Free API Key Rate Limit (TPM / RPM):**
>    This deployment uses a free-tier Groq API key with strict requests-per-minute (RPM) and tokens-per-minute (TPM) quotas. Please leave a **3–5 second pause between consecutive voice or text commands** so the token bucket does not throttle (`429 Rate Limit`), even with automatic multi-model fallback enabled.
> 2. **Render Free Tier Cold Start:**
>    Render spins down inactive instances after 15 minutes of idle time. If accessing the site fresh, please allow **~50 seconds for the initial server wake-up**. Subsequent interactions respond with sub-second latency.

---

## 🛒 The Problem: India's 12+ Million Kirana Stores

India is home to over **12 million Kirana stores** (local mom-and-pop grocery shops) representing over **85% of India's grocery retail**. Despite rapid digitization in UPI payments and logistics, the storefront counter remains analog and chaotic:

1. **Screen Typing is Impractical:** Kirana owners manage high-traffic counters with dusty, oily, or occupied hands while weighing grains and bagging produce. Typing on smartphones or POS touchscreens creates checkout bottlenecks.
2. **Multilingual Code-Switching:** Kirana owners and customers rarely converse in textbook English or pure Hindi. They rapidly alternate between Hindi, Marathi, Tamil, Bengali, Kannada, Gujarati, and colloquial **Hinglish**.
3. **Wholesale Packaging & Fractional Units:** Supplies arrive in wholesale packaging (*"2 pipa tel"*, *"5 bori chawal"*, *"1 darjan sabun"*), while customers buy in conversational fractions (*"500 gram cheeni"*, *"250 ml doodh"*, *"aadha kilo dal"*, *"teen pao chawal"*). Conventional POS and ERP software cannot understand these regional measures.
4. **Paper Bahi-Khata (Informal Credit):** Kirana commerce relies heavily on informal community credit (*Udhaar*). Traditional paper notebooks lead to forgotten debts, disputed balances, awkward manual accounting, and no automated reminder mechanisms.
5. **Counter Security & Foot Traffic:** Assistants, delivery workers, and customers hover around the counter. When the shopkeeper steps away, the store's inventory and credit ledger must lock instantly to protect sensitive data.

---

## 💡 The Solution: VoxMetrics

**VoxMetrics** is currently a **working prototype supporting Hindi, Hinglish, and English**—a zero-typing, voice-first intelligent assistant that transforms natural spoken speech into validated, parameterized SQLite transactions, dynamic Chart.js visualizations, and localized voice responses. Support for **regional Indian languages (Marathi, Tamil, Telugu, Bengali, Kannada, Gujarati)** will be rolled out in upcoming updates.

```
+══════════════════════════════════════════════════════════════════════════════════+
|                           VOXMETRICS SYSTEM TOPOLOGY                             |
+══════════════════════════════════════════════════════════════════════════════════+

   [ Kirana Counter Voice Input ]
   (Spoken Hindi / Hinglish / Regional: "10 packet mattha add karo aur 2 pipa tel aaya")
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [1] Frontend Audio Capture & Signal Quality            │
   │  - Web Audio API (ScriptProcessorNode @ 44.1 / 48 kHz) │
   │  - AnalyserNode: Real-time RMS mic volume visualizer   │
   │  - Peak Amplitude Gate (< 0.015 silent chunks abort)   │
   │  - 16-bit PCM WAV Encoder -> Blob                      │
   │  - "Hear My Recording" verification audio player       │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼  POST /api/voice-command (Multipart WAV)
   ┌────────────────────────────────────────────────────────┐
   │ [2] Groq Whisper (whisper-large-v3) & Confidence Gate │
   │  - Verbose JSON transcription (temperature = 0.0)      │
   │  - Silence artifact filter ("thank you", "subscribe")  │
   │  - Confidence Guard: average no_speech_prob > 0.65     │
   │  - Repetition loop collapser: clean_transcript()       │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼  (Deduplicated Clean Transcript)
   ┌────────────────────────────────────────────────────────┐
   │ [3] Structured Reasoning & Translation Engine          │
   │  - Groq LLM (llama-3.3-70b-versatile / 8b-instant /    │
   │    openai/gpt-oss-120b rate-limit fallback hierarchy)  │
   │  - Open-Vocabulary Regional Grocery Translation       │
   │  - Strict Pydantic JSON Contract (Decision Schema)     │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [4] Deterministic Validation & Firewall (Python Layer) │
   │  - Wholesale unit scales: 1 pipa -> 10 L, bori -> 50 kg│
   │  - Fractional sub-units: 500g -> 0.5kg, 250ml -> 0.25L │
   │  - Udhaar Guardrail: 10-digit mobile for new customers │
   │  - SQLite Authorizer: blocks DROP/ALTER/DELETE hacks   │
   │  - Incomplete input detector: prompts missing amounts  │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [5] SQLite Database Transaction (Single Mutex Lock)    │
   │  - Multi-tenant shop_id isolation across all tables   │
   │  - Atomic before_qty & after_qty verification          │
   │  - Zero arithmetic hallucination: facts grounded in DB │
   │  - Chronological audit logging in activity_logs        │
   └────────────────────────────────────────────────────────┘
                               │
                               ▼
   ┌────────────────────────────────────────────────────────┐
   │ [6] Multimodal Feedback & Localized Speech Response    │
   │  - Spoken Hindi / English / Regional TTS via gTTS      │
   │  - Global single-audio lock (zero audio overlap)       │
   │  - Dynamic Chart.js profit & analytics visualization   │
   │  - CSS highlight flash on modified table rows          │
   │  - 1-Click WhatsApp reminder (wa.me/91XXXXXXXXXX)      │
   └────────────────────────────────────────────────────────┘
```

---

## ✨ Key Features & Capabilities

### 1. Multi-Page Architecture & Counter Security
- **Multi-Page Layout:**
  - `/` &rarr; **Inventory & Profit Analytics Dashboard:** Real-time stock table, unit pricing, cumulative units sold, and dynamic Chart.js analytics.
  - `/khata` &rarr; **Voice Udhaar Khata & Customer Directory:** Customer credit accounts, pending balances, delivery notes, and **Live Voice Activity Log**.
- **Counter Lockout (`lockCounter`):**
  - Instant **"Lock Counter"** button in the header.
  - Immediately cuts off active TTS audio playback (`currentAudio.pause()`).
  - Releases hardware microphone streams (`micStream.getTracks().forEach(t => t.stop())`).
  - Revokes active sessions on the backend (`POST /api/auth/logout`) and clears `localStorage`.
  - Dispatches cross-tab `storage` events, automatically locking every secondary tab on the shop counter.
- **Multi-Tenant `shop_id` Isolation:**
  - Every table (`shops`, `inventory`, `khata_ledger`, `activity_logs`) enforces strict `shop_id` scoping.
  - Owner login issues a 12-hour cryptographically secure Bearer token (`secrets.token_urlsafe(32)`).
  - Pre-loaded demo store: **Phone `9876543210` / Password `1234`** (Gupta Kirana Store).

### 2. Open-Vocabulary Hindi, Hinglish & English Grocery Translation
Unlike rigid legacy POS systems that depend on hardcoded dictionaries, the current VoxMetrics prototype supports **Hindi, Hinglish, and English** with **open-vocabulary Hindi-to-English grocery item translation**:
- Automatically translates spoken Hindi and Hinglish grocery items into standard English grocery catalog names in Title Case:
  - `गुड़` / `गुड` / `gud` &rarr; **Jaggery** *(guaranteed grocery classification, never mistaken for the English adjective "good")*
  - `चीनी` / `शक्कर` / `cheeni` &rarr; **Sugar**
  - `दही` / `मट्ठा` / `dahi` / `mattha` &rarr; **Curd**
  - `दूध` / `doodh` &rarr; **Milk**
  - `तेल` / `tel` &rarr; **Oil**
  - `चावल` / `chawal` &rarr; **Rice** | `नमक` / `namak` &rarr; **Salt**
  - `हल्दी` / `haldi` &rarr; **Turmeric** | `जीरा` &rarr; **Cumin** | `धनिया` &rarr; **Coriander**
  - `बेसन` &rarr; **Gram Flour** | `सूजी` &rarr; **Semolina** | `पोहा` &rarr; **Flattened Rice**
  - `साबुन` &rarr; **Soap** | `मंजन` &rarr; **Toothpaste** | `चाय पत्ती` &rarr; **Tea**
- Restocks new items automatically on the fly via `CREATE_ITEM` when quantity, unit, and selling price are spoken.
- **Upcoming Language Expansion:** Regional Indian languages (**Marathi, Tamil, Telugu, Bengali, Kannada, Gujarati**) will be rolled out in upcoming updates.

### 3. Deterministic Kirana Wholesale & Fractional Conversions
Regular expressions and mathematical multipliers ensure zero arithmetic hallucinations:

| Spoken Kirana Term | Regional Spellings | Converted Unit | Mathematical Factor |
| :--- | :--- | :---: | :--- |
| **Pipa / Tin / Dabba** | `pipa`, `पीपा`, `tin`, `टिन`, `dabba`, `डब्बा` | **`L`** | **1 Pipa = 10 Liters** (Cooking oil, mustard oil, ghee) |
| **Bori / Katta / Bora** | `bori`, `बोरी`, `katta`, `कट्टा`, `bora`, `बोरा` | **`kg`** | **1 Bori/Katta = 50 Kilograms** (Rice, sugar, flour, lentils) |
| **Darjan / Dozen** | `darjan`, `दर्जन`, `dozen` | **`pieces`** | **1 Darjan = 12 count units** |
| **Pao / Pav** | `pao`, `pav`, `पाव` | Item Base Unit | **0.25 × Base Unit** (*teen pao* = 0.75) |
| **Aadha / Half** | `aadha`, `आधा`, `half` | Item Base Unit | **0.5 × Base Unit** |
| **Sawa** | `sawa`, `सवा` | Item Base Unit | **1.25 × Base Unit** |
| **Dedh** | `dedh`, `डेढ़` | Item Base Unit | **1.5 × Base Unit** |
| **Dhai** | `dhai`, `ढाई` | Item Base Unit | **2.5 × Base Unit** |
| **Grams / gm** | `g`, `gm`, `gram`, `ग्राम` | **`kg`** | **0.001 × kg** (*500 gram* = 0.5 kg) |
| **Milliliters / ml** | `ml`, `milliliter`, `मिलीलीटर` | **`L`** | **0.001 × L** (*250 ml* = 0.25 L) |
| **Salt Rule** | `namak`, `salt`, `uppu` | **`packets`** | Salt defaults strictly to **packets** (not kg) |

### 4. Udhaar Khata Guardrails & Debt Recovery
- **10-Digit Mobile Onboarding Guardrail:**
  - If a customer is brand-new to the store's ledger, the assistant refuses to create the account without a **full 10-digit mobile number** (e.g., *"Naye customer ko add karne ke liye unka poora 10-digit mobile number bataiye"*).
  - Eliminates duplicate accounts, ambiguous names, and ghost credit entries.
- **Fast Name + Last 4 Digits for Regulars:**
  - Once onboarded, repeat transactions take 2 seconds: shopkeeper speaks **Name + Last 4 digits** (*"Ramesh 4521 ka 200 jama karo"*).
- **1-Click WhatsApp Payment Reminders:**
  - For any customer with an outstanding debt (`balance > 0`), a WhatsApp action button formats a direct `https://wa.me/91XXXXXXXXXX?text=...` link.
  - Pre-populates a polite, bilingual reminder:
    > *"नमस्ते Ramesh जी, आपके खाते में ₹450.00 बाकी है। कृपया भुगतान करें। धन्यवाद। Your pending shop balance is ₹450.00. Thank you."*
- **Safe Customer Removal (`✕`):**
  - Includes a deletion button next to each customer with an intelligent confirmation check: warns if the customer still owes money (*"Ramesh - 4521 still has ₹450 pending udhaar. Remove anyway?"*).
- **Live Voice Activity Log:**
  - Every voice transaction, stock change, price update, and credit entry is audited chronologically with timestamps and operation tags.

---

## 🗣️ Tested Sample Voice Commands

### ⚡ Quick Fixed Commands (100% Deterministic — English, Hindi & Hinglish)

| Action | English Command | Hinglish Command | Hindi Command | What It Does |
| :--- | :--- | :--- | :--- | :--- |
| **1. Add / New Item** | `Add 50 kg Jaggery price 60` *(or `Add 10 kg Sugar`)* | `50 kg Jaggery price 60 add karo` *(or `10 kg cheeni add karo`)* | `50 किलो गुड़ रेट 60 जोड़ो` *(या `10 किलो चीनी जोड़ो`)* | Adds stock to existing item, or auto-creates a new item if not in inventory. |
| **2. Update (Sell / Rate)** | `Sell 2 L Milk` *(or `Sugar rate 50`)* | `2 L doodh bik gaya` *(or `Cheeni rate 50 karo`)* | `2 लीटर दूध बिक गया` *(या `चीनी रेट 50 करो`)* | Deducts sold stock or updates selling price immediately. |
| **3. Remove / Delete** | `Remove item Jaggery` *(Khata: `Remove customer Ramesh 4521`)* | `Jaggery hatao` *(Khata: `Ramesh 4521 hatao`)* | `गुड़ हटाओ` *(खाता: `रमेश 4521 हटाओ`)* | Deletes the matching item from inventory or customer from Khata ledger. |
| **4. Khata Udhaar / Jama** | `Vikram 9812345678 udhaar 500` *(Repeat: `Ramesh 4521 jama 200`)* | `Vikram 9812345678 udhaar 500` *(Repeat: `Ramesh 4521 jama 200`)* | `विक्रम 9812345678 उधार 500` *(जमा: `रमेश 4521 जमा 200`)* | Onboards new customer (10 digits) or updates existing customer credit/payment (last 4 digits). |

| Category | Spoken Command | Detected Intent & Pipeline Action | Spoken & Visual Output |
| :--- | :--- | :--- | :--- |
| **Wholesale Restock** | *"10 packet mattha add karo aur 2 pipa tel aaya"* | `INVENTORY_UPDATE` &rarr; Resolves `curd` (+10 packets), converts `2 pipa tel` &rarr; +20 L `oil`. | *"Stock update ho gaya: Curd (+10 packets), Oil (+20 L (2 pipa), total stock 45 L)."* |
| **Fractional Sale** | *"500 gram cheeni bik gaya"* | `INVENTORY_UPDATE` &rarr; Resolves `sugar`, converts `500g` &rarr; 0.5 kg, deducts stock. | *"Sugar bik gaya: 100 kg -> 99.5 kg (0.5 kg kam hua)."* |
| **Open-Vocabulary Add** | *"5 kilo haldi 80 rupaye mein add karo"* | `CREATE_ITEM` &rarr; Zero-shot translates to `Turmeric`, adds 5 kg @ ₹80/kg. | *"Naya product add ho gaya: Turmeric, 5 kg, ₹80/kg."* |
| **Price Update** | *"Cheeni ka naya rate 50 rupaye karo"* | `UPDATE_PRICE` &rarr; Sets `price_per_unit = 50.0` for `sugar`. | *"Sugar ka naya rate update ho gaya: ₹50/kg."* |
| **Profit Analytics** | *"Sabse zyada kamai konsi item se hui?"* | `ANALYTICS_QUERY` &rarr; Computes `(price * units_sold) DESC`. | *"Sabse zyada kamai in items se hui: Sugar (₹2700), Rice (₹2200), Milk (₹1100)."* + Bar chart update |
| **Khata Guardrail Trap** | *"Vikram ke naam 500 udhaar likho"* | `INCOMPLETE_INPUT` &rarr; New customer detected without mobile. | *"Naye customer ko add karne ke liye unka poora 10-digit mobile number bataiye."* |
| **Khata Onboarding** | *"Vikram mobile 9812345678 ke naam 500 udhaar likho"* | `KHATA_UPDATE` &rarr; Registers `vikram:5678`, records ₹500 balance. | *"Credit added for Vikram - 5678: ₹500.00. Pending balance: ₹500.00."* |
| **Khata Regular Payment** | *"Ramesh 4521 ka 200 jama karo"* | `KHATA_UPDATE (JAMA)` &rarr; Deducts ₹200 from Ramesh's balance. | *"Payment recorded for Ramesh - 4521: ₹200.00. Pending balance: ₹250.00."* |
| **Noise Error Trap** | *"asdfghj noise test"* | `NOISE_ERROR` &rarr; Whisper confidence / artifact rejection. | *"Aapki aawaz theek se sunai nahi di. Kripya dobara bolein."* |

---

## 🛠️ Tech Stack Breakdown

| Component | Technology | Version | Purpose |
| :--- | :--- | :---: | :--- |
| **Backend Framework** | [FastAPI](https://fastapi.tiangolo.com/) | `0.165.0` | Asynchronous REST API, multipart audio streaming, auth middleware |
| **ASGI Web Server** | [Uvicorn](https://www.uvicorn.org/) | `0.54.0` | Production ASGI web server |
| **Database** | [SQLite3](https://www.sqlite.org/) | Embedded | Multi-tenant schema with `shop_id` scoping & authorizer firewall |
| **Speech-to-Text** | [Groq Whisper](https://console.groq.com/) | `whisper-large-v3` | High-speed multilingual Indian accent speech recognition |
| **Reasoning Engine** | [Groq Chat Completions](https://console.groq.com/) | `llama-3.3-70b-versatile` / `llama-3.1-8b-instant` / `openai/gpt-oss-120b` | Structured JSON extraction with multi-model rate-limit fallback |
| **Text-to-Speech (TTS)** | [gTTS](https://github.com/pndurette/gTTS) | `2.5.4` | Regional Indian language speech synthesis with ISO routing |
| **Audio Processing** | Web Audio API | Browser Native | 16-bit uncompressed PCM WAV encoding @ 44.1/48 kHz, AnalyserNode RMS meter |
| **Frontend UI** | HTML5 / CSS3 / Vanilla JS | ES6+ | Zero-framework responsive counter UI with multi-tab storage synchronization |
| **Data Visualization** | [Chart.js](https://www.chartjs.org/) | `4.4.0` | Real-time animated bar charts for profit and analytics metrics |

---

## 🗺️ Roadmap & Upcoming Premium (Pro) Tier

- **Next Language Updates:** Regional Indian dialects and voice packs (**Marathi, Tamil, Telugu, Bengali, Gujarati, Kannada**).
- **Upcoming Premium (Pro) Features (₹49–₹99/month):**
  - Automated scheduled WhatsApp payment reminders & bulk khata follow-ups
  - Multi-staff / helper counter logins with role-based permissions
  - Low-stock threshold voice & WhatsApp alerts
  - One-click GST-ready monthly profit & ledger PDF/Excel reports
  - Cloud backup & multi-branch store sync

---

## 🚀 Local Installation & Setup

### Prerequisites
- Python 3.10, 3.11, or 3.12
- A free [Groq API Key](https://console.groq.com/keys)

### Step-by-Step Instructions

```bash
# 1. Clone the repository
git clone https://github.com/your-username/VoxMetrics.git
cd VoxMetrics

# 2. Create and activate a Python virtual environment
python -m venv venv

# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# macOS / Linux:
# source venv/bin/activate

# 3. Install production dependencies
pip install -r requirements.txt

# 4. Configure your environment credentials
# Create a .env file in the root directory:
echo GROQ_API_KEY=gsk_your_groq_api_key_here > .env

# 5. Start the local development server
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```

Open your browser to `http://localhost:8000` (or `http://localhost:8000/khata` for the Khata ledger). Ensure microphone permissions are granted.

---

## 🌐 Production Deployment on Render

VoxMetrics is configured for 1-click continuous deployment on **Render**:

1. **Repository:** Link your GitHub repository in the Render dashboard (**New + &rarr; Web Service**).
2. **Environment:** `Python 3`
3. **Region:** `Singapore` (or region closest to your users)
4. **Build Command:**
   ```bash
   pip install -r requirements.txt
   ```
5. **Start Command:**
   ```bash
   uvicorn backend.main:app --host 0.0.0.0 --port $PORT
   ```
6. **Environment Variables:**
   - Add `GROQ_API_KEY` = `gsk_your_groq_api_key_here`
7. Click **Create Web Service**. Render builds the service and exposes it over HTTPS (e.g., `https://voxmetrics-z3wt.onrender.com`).

---

## 📁 Repository Structure

```
VoxMetrics/
├── .env.example              # Example environment configuration
├── .gitignore                # Git ignore patterns
├── README.md                 # Judge-ready project documentation (this file)
├── PROJECT_SUMMARY.md        # Technical reference & 2-minute demo video script
├── requirements.txt          # Python production dependencies
├── backend/
│   ├── __init__.py           # Package marker
│   ├── main.py               # FastAPI routes, auth middleware, and error handlers
│   ├── database.py           # SQLite schema, multi-tenant helpers, authorizer firewall
│   └── ai_pipeline.py        # Groq Whisper, LLM fallback, Kirana unit engine, gTTS
├── data/
│   └── voxmetrics.db         # Persistent SQLite database (auto-generated)
├── frontend/
│   ├── index.html            # Inventory & Profit Analytics Dashboard (/)
│   ├── khata.html            # Voice Udhaar Khata & Activity Log (/khata)
│   ├── app.js                # Web Audio API recording, auth flow, Chart.js, WhatsApp links
│   └── style.css             # Responsive styling, mic animations, and counter dark theme
└── tests/
    ├── test_khata.py             # Unit tests for Udhaar Khata & customer guardrails
    ├── test_kirana_quantities.py # Unit tests for wholesale/fractional Kirana units
    └── test_regional_pipeline.py  # Unit tests for multilingual pipeline & translations
```

---

## 🔒 Security & Guardrails Summary

1. **SQL Authorizer Firewall:** Analytic queries run through a custom SQLite authorizer callback that restricts access to approved columns and strictly denies `DROP`, `DELETE`, `ALTER`, or `INSERT` operations.
2. **Counter Lockout & Token Expiration:** 12-hour sliding window tokens with cross-tab instant revocation keep data safe when the owner leaves the counter.
3. **Zero Arithmetic Hallucination:** LLM numbers are never trusted blindly; changes are committed through SQLite transactions, and spoken confirmations are derived from the actual database state (`before_qty` &rarr; `after_qty`).
4. **Audio Quality Gates:** Front-end RMS metering, silence gating, and Whisper confidence scoring prevent accidental updates from background ambient bazaar chatter.

---

## 📄 License

This project is licensed under the **MIT License** — open-source for hackathons, developers, and Kirana store owners across India.
