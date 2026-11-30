import base64
import io
import json
import logging
import math
import os
import re
import unicodedata
from decimal import Decimal
from pathlib import Path
from typing import Literal, Optional

from dotenv import load_dotenv
from groq import Groq, GroqError
from pydantic import BaseModel, Field, field_validator

from .database import (
    IncompleteNewItem, InventoryWrite, ProductChange, UnknownInventoryItem,
    customer_details, delete_inventory_item, delete_khata_customer_by_name,
    execute_analytics_query, get_customer, get_existing_items, get_khata_ledger, log_khata_query, read_inventory,
    update_inventory_batch, update_khata,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
api_key = os.getenv("GROQ_API_KEY")
client = Groq(api_key=api_key, timeout=30, max_retries=1) if api_key else None
logger = logging.getLogger("voxmetrics")


# Strictly lock voice and reply routing to Hindi (including Hinglish) and English only.
GTTS_LANG_MAP = {
    "hi": "hi",
    "en": "en",
}

LANGUAGE_ROUTES = {
    "hi": "hi",
    "en": "en",
    "hinglish": "hi",
    "hindi": "hi",
    "english": "en",
}


class Command(BaseModel):
    transcript: str = Field(max_length=4000)


class CommandItem(BaseModel):
    action: Optional[Literal["ADD", "SELL", "UPDATE_PRICE", "CREATE_ITEM"]] = None
    item_name: Optional[str] = None
    quantity: Optional[float] = Field(default=None, strict=True)
    new_price: Optional[float] = Field(default=None, strict=True)
    price_words: Optional[str] = None
    unit: Optional[str] = None
    price_per_unit: Optional[float] = Field(default=None, strict=True)
    quantity_words: Optional[str] = None
    source_clause: Optional[str] = None
    source_name: Optional[str] = None
    action_words: Optional[str] = None

    @field_validator("quantity", "new_price", "price_per_unit", mode="before")
    @classmethod
    def numeric_value(cls, value):
        return value if type(value) in (int, float) else None


class KhataEntry(BaseModel):
    mode: Optional[str] = None
    customer_name: Optional[str] = None
    source_name: Optional[str] = None
    last4_digits: Optional[str] = None
    phone_number: Optional[str] = None
    amount: Optional[float] = None
    amount_words: Optional[str] = None
    last4_words: Optional[str] = None

    @field_validator("amount", mode="before")
    @classmethod
    def numeric_amount(cls, value):
        return value if type(value) in (int, float) else None

    @field_validator("last4_digits", mode="before")
    @classmethod
    def identifier_string(cls, value):
        return value if isinstance(value, str) else None

    @field_validator("phone_number", mode="before")
    @classmethod
    def phone_string(cls, value):
        if value is None:
            return None
        s = re.sub(r"\D", "", str(value).strip())
        if len(s) == 12 and s.startswith("91"):
            s = s[2:]
        return s if s else None


class Decision(BaseModel):
    detected_lang: str = "hi"
    intent: Literal[
        "INVENTORY_UPDATE", "ADD_INVENTORY", "SELL_ITEM", "INVENTORY_REMOVE",
        "ANALYTICS_QUERY", "KHATA_UPDATE", "KHATA_QUERY",
        "CUSTOMER_SAVE", "CUSTOMER_LOOKUP", "CUSTOMER_REMOVE",
        "INCOMPLETE_INPUT", "NOISE_ERROR",
    ]
    khata: Optional[KhataEntry] = None
    customer_name: Optional[str] = None
    last4_digits: Optional[str] = None
    phone_number: Optional[str] = None
    details: Optional[str] = None
    source_name: Optional[str] = None
    last4_words: Optional[str] = None
    action: Optional[Literal["ADD", "SELL", "UPDATE_PRICE", "CREATE_ITEM"]] = None
    item_name: Optional[str] = None
    quantity: Optional[float] = None
    unit: Optional[str] = None
    price_per_unit: Optional[float] = None
    new_price: Optional[float] = None
    items: list[CommandItem] = Field(default_factory=list)
    metric: Optional[str] = None
    sql_query: str = ""
    reply_local: str = ""

    @field_validator("quantity", "price_per_unit", "new_price", mode="before")
    @classmethod
    def top_level_numeric(cls, value):
        if type(value) in (int, float):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip())
            except ValueError:
                return None
        return None

    @field_validator("phone_number", mode="before")
    @classmethod
    def normalize_phone(cls, value):
        if value is None:
            return None
        s = re.sub(r"\D", "", str(value).strip())
        if len(s) == 12 and s.startswith("91"):
            s = s[2:]
        return s if s else None

    @field_validator("detected_lang", mode="before")
    @classmethod
    def normalize_language(cls, value):
        code = value.strip().lower() if isinstance(value, str) else ""
        if code in GTTS_LANG_MAP:
            return code
        return LANGUAGE_ROUTES.get(code, "hi")


ITEM_ALIASES = {
    "चीनी": "Sugar", "चीनि": "Sugar", "शक्कर": "Sugar", "cheeni": "Sugar", "chini": "Sugar", "sakkar": "Sugar", "sugar": "Sugar",
    "दही": "Curd", "दहि": "Curd", "मट्ठा": "Curd", "dahi": "Curd", "dhai": "Curd", "mattha": "Curd", "curd": "Curd",
    "दूध": "Milk", "दूद": "Milk", "doodh": "Milk", "dudh": "Milk", "milk": "Milk",
    "चावल": "Rice", "भात": "Rice", "chawal": "Rice", "rice": "Rice",
    "चाय": "Tea", "चाय पत्ती": "Tea", "चायपत्ती": "Tea", "chai": "Tea", "tea patti": "Tea", "chai patti": "Tea", "tea": "Tea",
    "दाल": "Lentils", "dal": "Lentils", "daal": "Lentils", "lentils": "Lentils",
    "तेल": "Oil", "tel": "Oil", "oil": "Oil",
    "नमक": "Salt", "namak": "Salt", "salt": "Salt",
    "आटा": "Flour", "atta": "Flour", "flour": "Flour",
    "हल्दी": "Turmeric", "haldi": "Turmeric", "turmeric": "Turmeric",
    "मिर्च": "Chilli", "लाल मिर्च": "Chilli", "mirch": "Chilli", "lal mirch": "Chilli", "chilli": "Chilli",
    "बेसन": "Gram Flour", "besan": "Gram Flour", "gram flour": "Gram Flour",
    "साबुन": "Soap", "sabun": "Soap", "soap": "Soap",
    "गुड": "Jaggery", "गुड़": "Jaggery", "गुड़": "Jaggery", "gud": "Jaggery", "gur": "Jaggery",
    "jaggery": "Jaggery", "jaggery (gud)": "Jaggery",
    "अंडा": "Egg", "अंडे": "Egg", "anda": "Egg", "ande": "Egg", "egg": "Egg", "eggs": "Egg",
}


def normalize_item_name(raw_name: Optional[str]) -> str:
    """Normalize Hindi/Hinglish/English item names into canonical English Title Case."""
    cleaned = " ".join(unicodedata.normalize("NFC", raw_name or "").replace("_", " ").split())
    if not cleaned:
        return ""
    key = cleaned.casefold()
    if key in ITEM_ALIASES:
        return ITEM_ALIASES[key]
    if key.endswith("s") and key[:-1] in ITEM_ALIASES:
        return ITEM_ALIASES[key[:-1]]
    return " ".join(part.capitalize() for part in cleaned.split())


ACTION_VERBS = {
    "hi": {
        "ADD": "add karo|daal do|badha do|aaya hai|aayi hai|aa gaye|stock mein jodo|jama karo|jodo|जोड़ो|जोड़ें|डाल दो|बढ़ा दो|आया है|आई है|आ गए|आ गया|आ गई|ऐड करो|एड करो",
        "SELL": (
            "bik gaya|bik gayi|bik gaye|bika|biki|bike|becha|bech diya|bech di|bech diye|"
            "ghatao|gatao|ghata do|gata do|kam karo|kam kar do|nikalo|nikal do|nikal gaya|"
            "grahak ko diya|big gaya|big gayi|big gaye|"
            "बिक गया|बिक गई|बिक गए|बिका|बिकी|बिके|बिग गया|बिग गई|बिग गए|बेचा|बेच दिया|बेच दी|बेच दिए|"
            "घटाओ|गटाओ|घटा दो|गटा दो|कम करो|कम कर दो|निकालो|निकाल दो|ग्राहक को दिया"
        ),
    },
    "en": {
        "ADD": "add|restock|received",
        "SELL": "sell|sold|deduct|subtract|minus|remove|reduce|customer bought|customer purchased|customer took|to a customer|to the customer",
    },
}


def _verb_pattern(action: str) -> re.Pattern:
    phrases = [phrase for verbs in ACTION_VERBS.values() for phrase in verbs[action].split("|")]
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, phrases)) + r")(?!\w)", re.I)


ADD_VERB = _verb_pattern("ADD")
SELL_VERB = _verb_pattern("SELL")

_COUNTS = {
    "one": 1, "ek": 1, "एक": 1, "two": 2, "do": 2, "दो": 2,
    "three": 3, "teen": 3, "तीन": 3, "four": 4, "char": 4, "चार": 4,
    "five": 5, "paanch": 5, "पाँच": 5, "six": 6, "chhe": 6, "छह": 6,
    "seven": 7, "saat": 7, "सात": 7, "eight": 8, "aath": 8, "आठ": 8,
    "nine": 9, "nau": 9, "नौ": 9, "ten": 10, "das": 10, "दस": 10,
}
_FRACTIONS = {
    "pao": .25, "pav": .25, "पाव": .25, "aadha": .5, "half": .5, "आधा": .5,
    "sawa": 1.25, "सवा": 1.25, "dedh": 1.5, "डेढ़": 1.5, "dhai": 2.5, "ढाई": 2.5,
}
# Factor and applicable inventory unit. An empty unit means the item's base unit.
_MEASURES = {
    **dict.fromkeys("pipa pipas पीपा पीपे tin tins टिन dabba dabbas dabbe डब्बा डिब्बा".split(), (10, "L")),
    **dict.fromkeys("katta kattas katte कट्टा कट्टे bori boris बोरी bora boras बोरा".split(), (50, "sack")),
    **dict.fromkeys("darjan dozen dozens दर्जन".split(), (12, "count")),
    **dict.fromkeys("packet packets pkt pkts पैकेट पैकेट्स".split(), (1, "packets")),
    **dict.fromkeys("piece pieces pc pcs पीस पीसेस".split(), (1, "pieces")),
    **dict.fromkeys("g gm gram grams ग्राम".split(), (.001, "kg")),
    **dict.fromkeys("ml milliliter milliliters millilitre millilitres मिलीलीटर".split(), (.001, "L")),
    **dict.fromkeys("kg kilo kilos किलो".split(), (1, "kg")),
    **dict.fromkeys("l liter liters litre litres लीटर".split(), (1, "L")),
}
_SACK_ITEMS = {"rice", "sugar", "lentils", "flour", "salt", "gud", "jaggery"}
ITEM_DEFAULT_UNITS = {
    "salt": "packets",
    "curd": "packets",
    "tea": "packets",
    "milk": "L",
    "oil": "L",
    "rice": "kg",
    "sugar": "kg",
    "lentils": "kg",
    "flour": "kg",
    "gud": "kg",
    "jaggery": "kg",
}
_MEASURE_PATTERN = "|".join(sorted(_MEASURES, key=len, reverse=True))
_QUANTITY_PHRASE = re.compile(
    r"(?<![\w.,+-])(?:(?P<count>[+-]?(?:\d+(?:,\d{2,3})*(?:\.\d+)?|\.\d+)|"
    + "|".join(_COUNTS) + r")\s*)?(?:(?P<fraction>" + "|".join(_FRACTIONS)
    + r")(?:\s+(?:a\s+)?(?P<fraction_unit>" + _MEASURE_PATTERN + r"))?|(?P<measure>"
    + _MEASURE_PATTERN + r"))(?!\w)", re.I,
)


def normalize_hindi_phonetics(text: str) -> str:
    """Normalize common Whisper Hindi phonetic misrecognitions before LLM parsing and validation."""
    if not text:
        return ""
    replacements = [
        (r"(?<!\w)बिग\s*(?:गई|गयी)(?!\w)", "बिक गई"),
        (r"(?<!\w)बिग\s*गया(?!\w)", "बिक गया"),
        (r"(?<!\w)बिग\s*(?:गए|गये)(?!\w)", "बिक गए"),
        (r"(?<!\w)गटाओ(?!\w)", "घटाओ"),
        (r"(?<!\w)गटा\s*दो(?!\w)", "घटा दो"),
        (r"(?<!\w)दूद(?!\w)", "दूध"),
        (r"(?<!\w)चीनि(?!\w)", "चीनी"),
    ]
    normalized = text
    for pattern, repl in replacements:
        normalized = re.sub(pattern, repl, normalized)
    return normalized


def normalize_hindi_numbers(text: str) -> str:
    """Normalize Hindi and Hinglish number words to digits and Devanagari units to standard forms."""
    if not text:
        return ""
    text = "".join(str(int(unicodedata.decimal(c))) if c.isdecimal() and not c.isascii() else c for c in text)

    # 1. Compound number phrases (fractions and multipliers with सौ / हज़ार)
    compounds = [
        # Fractions with सौ
        (r"(?<!\w)(?:डेढ़|dedh)\s*(?:सौ|sau)(?!\w)", "150"),
        (r"(?<!\w)(?:ढाई|dhai)\s*(?:सौ|sau)(?!\w)", "250"),
        (r"(?<!\w)(?:सवा|sawa)\s*(?:सौ|sau)(?!\w)", "125"),
        # Multipliers with सौ / sau
        (r"(?<!\w)(?:नौ|nau)\s*(?:सौ|sau)(?!\w)", "900"),
        (r"(?<!\w)(?:आठ|aath)\s*(?:सौ|sau)(?!\w)", "800"),
        (r"(?<!\w)(?:सात|saat)\s*(?:सौ|sau)(?!\w)", "700"),
        (r"(?<!\w)(?:छह|छे|chhe)\s*(?:सौ|sau)(?!\w)", "600"),
        (r"(?<!\w)(?:पांच|पाँच|paanch|panch)\s*(?:सौ|sau)(?!\w)", "500"),
        (r"(?<!\w)(?:चार|char)\s*(?:सौ|sau)(?!\w)", "400"),
        (r"(?<!\w)(?:तीन|teen)\s*(?:सौ|sau)(?!\w)", "300"),
        (r"(?<!\w)(?:दो|do)\s*(?:सौ|sau)(?!\w)", "200"),
        (r"(?<!\w)(?:एक|ek)\s*(?:सौ|sau)(?!\w)", "100"),
        # Fractions with हज़ार / हजार
        (r"(?<!\w)(?:डेढ़|dedh)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "1500"),
        (r"(?<!\w)(?:ढाई|dhai)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "2500"),
        # Multipliers with हज़ार / हजार
        (r"(?<!\w)(?:नौ|nau)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "9000"),
        (r"(?<!\w)(?:आठ|aath)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "8000"),
        (r"(?<!\w)(?:सात|saat)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "7000"),
        (r"(?<!\w)(?:छह|छे|chhe)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "6000"),
        (r"(?<!\w)(?:पांच|पाँच|paanch|panch)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "5000"),
        (r"(?<!\w)(?:चार|char)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "4000"),
        (r"(?<!\w)(?:तीन|teen)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "3000"),
        (r"(?<!\w)(?:दो|do)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "2000"),
        (r"(?<!\w)(?:एक|ek)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", "1000"),
        # Numeric digits followed by सौ or हज़ार (e.g. 2 सौ -> 200, 5 हज़ार -> 5000)
        (r"(?<!\w)(\d+)\s*(?:सौ|sau)(?!\w)", lambda m: str(int(m.group(1)) * 100)),
        (r"(?<!\w)(\d+)\s*(?:हज़ार|हजार|hazar|hazaar)(?!\w)", lambda m: str(int(m.group(1)) * 1000)),
    ]
    res = text
    for pattern, repl in compounds:
        res = re.sub(pattern, repl, res, flags=re.IGNORECASE)

    # 2. Protect auxiliary/imperative verbs followed by do/दो (e.g. "kar do", "ghata do", "घटा दो", "कर दो")
    do_verb_pattern = r"(\b(?:kar|daal|badha|de|karna|rakh|ghata|gata|nikal|hata)\s+|(?:कर|डाल|बढ़ा|बढ़ा|दे|रख|घटा|गटा|निकाल|हटा)\s+)?(?<!\w)(दो|do)(?!\w)"
    def _do_repl(m):
        prefix = m.group(1)
        if prefix:
            return m.group(0)
        return "2"
    res = re.sub(do_verb_pattern, _do_repl, res, flags=re.IGNORECASE)

    # 3. Standalone number words
    numbers = [
        (r"(?<!\w)(?:हज़ार|हजार)(?!\w)", "1000"),
        (r"(?<!\w)(?:सौ|sau)(?!\w)", "100"),
        (r"(?<!\w)(?:नब्बे|nabbe)(?!\w)", "90"),
        (r"(?<!\w)(?:अस्सी|assi)(?!\w)", "80"),
        (r"(?<!\w)(?:सत्तर|sattar)(?!\w)", "70"),
        (r"(?<!\w)(?:साठ|saath)(?!\w)", "60"),
        (r"(?<!\w)(?:पचास|pachaas|pachas)(?!\w)", "50"),
        (r"(?<!\w)(?:चालीस|chalis|chaalis)(?!\w)", "40"),
        (r"(?<!\w)(?:तीस|tees)(?!\w)", "30"),
        (r"(?<!\w)(?:पच्चीस|pachchis|pachis)(?!\w)", "25"),
        (r"(?<!\w)(?:बीस|bees)(?!\w)", "20"),
        (r"(?<!\w)(?:पंद्रह|pandrah)(?!\w)", "15"),
        (r"(?<!\w)(?:दस|das)(?!\w)", "10"),
        (r"(?<!\w)(?:नौ|nau)(?!\w)", "9"),
        (r"(?<!\w)(?:आठ|aath)(?!\w)", "8"),
        (r"(?<!\w)(?:सात|saat)(?!\w)", "7"),
        (r"(?<!\w)(?:छह|छे|chhe)(?!\w)", "6"),
        (r"(?<!\w)(?:पांच|पाँच|paanch|panch)(?!\w)", "5"),
        (r"(?<!\w)(?:चार|char)(?!\w)", "4"),
        (r"(?<!\w)(?:तीन|teen)(?!\w)", "3"),
        (r"(?<!\w)(?:एक|ek)(?!\w)", "1"),
    ]
    for pattern, repl in numbers:
        res = re.sub(pattern, repl, res, flags=re.IGNORECASE)

    # 4. Devanagari unit & keyword spellings
    units = [
        (r"(?<!\w)(?:किलो|किग्रा)(?!\w)", "kg"),
        (r"(?<!\w)(?:लीटर|लिटर)(?!\w)", "L"),
        (r"(?<!\w)(?:पैकेट|पैकेट्स)(?!\w)", "packets"),
        (r"(?<!\w)(?:पीस|पीसेस)(?!\w)", "pieces"),
        (r"(?<!\w)(?:रुपये|रुपए|रूपये|रूपए|रुपे|रुपया|रूपया)(?!\w)", "rupees"),
    ]
    for pattern, repl in units:
        res = re.sub(pattern, repl, res, flags=re.IGNORECASE)

    return res


def _filter_quantity_matches(matches):
    if len(matches) <= 1:
        return matches
    filtered = [
        m for m in matches
        if not (m["count"] is None and m["fraction_unit"] is None and (m["fraction"] or "").casefold() == "dhai")
    ]
    return filtered or matches


def normalize_kirana_quantity(raw_text, item_name, quantity, *, base_unit=None):
    """Derive the amount from a single spoken measure, independent of model scaling."""
    matches = _filter_quantity_matches(
        [m for m in _QUANTITY_PHRASE.finditer(raw_text.casefold()) if m["count"] or m["fraction"]]
    )
    if not matches:
        return quantity
    if len(matches) != 1:
        return None
    match = matches[0]
    count = match["count"]
    fraction = match["fraction"]
    number = _COUNTS.get(count, count) if count else 1
    factor, unit = _MEASURES.get(match["measure"] or match["fraction_unit"], (1, base_unit))
    canonical = normalize_item_name(item_name).casefold()
    if not base_unit:
        if canonical in ITEM_DEFAULT_UNITS and unit != "sack":
            base_unit = ITEM_DEFAULT_UNITS[canonical]
        elif canonical in _SACK_ITEMS:
            base_unit = "kg"
        elif canonical in {"oil", "milk"}:
            base_unit = "L"
    if unit == "sack":
        if canonical not in _SACK_ITEMS:
            return None
        unit = "kg"
    elif unit == "count":
        unit = base_unit if base_unit in {"pieces", "packets"} else "pieces"
    elif factor == 10 and not base_unit and canonical not in {"oil", "milk"}:
        return None
    if unit and base_unit and unit != base_unit:
        if canonical == "curd" and {unit, base_unit} <= {"kg", "packets"}:
            pass
        else:
            return None
    return float(Decimal(str(number).replace(",", "")) * Decimal(str(_FRACTIONS.get(fraction, 1)))
                 * Decimal(str(factor)))


def _normalize_stock_item(item, transcript, single_item, inventory_units):
    """Bind one measurement to this item and return the evidence for its confirmation."""
    words = (item.quantity_words or "").strip().casefold()
    raw_clause = normalize_hindi_numbers(normalize_hindi_phonetics(item.source_clause or "")).strip()
    if not raw_clause and not single_item:
        raw_name = (item.item_name or "").casefold()
        canonical = normalize_item_name(raw_name)
        canonical_key = canonical.casefold()
        names = [canonical_key, canonical_key.replace("_", " "), raw_name, item.source_name or ""]
        names.extend(alias for alias, name in ITEM_ALIASES.items() if name.casefold() == canonical_key)
        def _mentions(text):
            return any(n and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text, re.I) for n in names)
        clauses = [part.strip() for part in re.split(r"[,;।|]|\b(?:and|aur)\b|(?:\s|^)(?:और|तथा|एवं)(?:\s|$)", transcript, flags=re.I) if part.strip()]
        matches = [part for part in clauses if _mentions(part)]
        if len(matches) == 1:
            raw_clause = matches[0]
    clause = (raw_clause or (transcript if single_item else words)).casefold()
    if not clause or clause not in transcript.casefold():
        return ""
    matches = _filter_quantity_matches(
        [m for m in _QUANTITY_PHRASE.finditer(clause) if m["count"] or m["fraction"]]
    )
    if words and words in clause and matches:
        # Shared-verb clauses can contain another item's container alongside
        # this item's ordinary quantity. Only use the cited measurement.
        matches = [m for m in matches if words == m.group() or words in m.group().split()
                   or m.group() in words]
    if len(matches) > 1:
        item.quantity = None
        return ""
    if not matches:
        return ""
    match = matches[0]
    raw_name = (item.item_name or "").casefold()
    canonical = normalize_item_name(raw_name)
    name = re.sub(r"[^a-z0-9]+", "_", canonical.casefold()).strip("_")
    factor, unit = _MEASURES.get(match["measure"] or match["fraction_unit"], (1, None))
    base_unit = inventory_units.get(raw_name) or inventory_units.get(name) or inventory_units.get(canonical) or item.unit
    if not base_unit:
        if name in ITEM_DEFAULT_UNITS:
            base_unit = ITEM_DEFAULT_UNITS[name]
        elif name in _SACK_ITEMS:
            base_unit = "kg"
        elif name in {"milk", "oil"}:
            base_unit = "L"
        elif unit == "count":
            base_unit = "pieces"
        elif unit in {"kg", "L", "packets", "pieces"} and factor != 10:
            base_unit = unit
    item.quantity = normalize_kirana_quantity(match.group(), canonical, item.quantity, base_unit=base_unit)
    item.unit = base_unit
    return match.group() if factor != 1 or match["fraction"] else ""

METRIC_SQL_MAP = {
    "highest_price": "SELECT item_name AS label, price AS value FROM inventory ORDER BY value DESC LIMIT 3",
    "lowest_price": "SELECT item_name AS label, price AS value FROM inventory ORDER BY value ASC LIMIT 3",
    "highest_profit": "SELECT item_name AS label, (price * units_sold) AS value FROM inventory ORDER BY value DESC LIMIT 3",
    "top_selling": "SELECT item_name AS label, units_sold AS value FROM inventory ORDER BY value DESC LIMIT 3",
    "lowest_stock": "SELECT item_name AS label, quantity AS value FROM inventory ORDER BY value ASC LIMIT 3",
    "all_inventory": "SELECT item_name AS label, quantity AS value FROM inventory ORDER BY value ASC",
}

SYSTEM_PROMPT = """You are an AI assistant for an Indian Kirana grocery store inventory and Khata system.
Support ONLY English ("en") and Hindi / Hinglish ("hi"). Reject or map any other dialect to "hi" or "en".
Analyze the user transcript and return ONLY a single JSON object with these exact keys:
{
  "detected_lang": "hi" | "en",
  "intent": "INVENTORY_UPDATE" | "INVENTORY_REMOVE" | "ANALYTICS_QUERY" | "KHATA_UPDATE" | "KHATA_QUERY" | "CUSTOMER_SAVE" | "CUSTOMER_LOOKUP" | "CUSTOMER_REMOVE" | "INCOMPLETE_INPUT" | "NOISE_ERROR",
  "khata": {"mode": "UDHAAR" | "JAMA", "customer_name": <account name>, "source_name": <verbatim name>, "last4_digits": <4-digit string>, "amount": <rupees>, "amount_words": <verbatim number words if spoken>, "last4_words": <verbatim digit words if spoken>} | null,
  "details": <verbatim note or address to save, or null>,
  "source_name": <verbatim name for customer details or null>,
  "last4_words": <verbatim spoken digits or null>,
  "customer_name": <customer name for customer details, removal, or ledger query, or null>,
  "last4_digits": <four-digit string for customer lookup/update/removal, or null>,
  "phone_number": <10-digit mobile number string for customer creation, or null>,
  "items": [{"action": "ADD" | "SELL" | "UPDATE_PRICE" | "CREATE_ITEM", "item_name": <canonical English Title Case product name or null>, "quantity": <stock amount or null>, "new_price": <explicit updated price or null>, "unit": "kg" | "L" | "packets" | "pieces" | null, "price_per_unit": <explicit selling price for creation or null>, "source_name": <verbatim product words>, "action_words": <verbatim affirmative action phrase or null>, "source_clause": <verbatim clause governing this item or null>, "quantity_words": <verbatim spoken quantity words or null>, "price_words": <verbatim spoken price words or null>}],
  "metric": "lowest_stock" | "highest_price" | "lowest_price" | "highest_profit" | "top_selling" | "all_inventory" | null,
  "sql_query": "<SQL string or empty>",
  "reply_local": "<short 1-2 sentence reply in detected_lang ('en' or 'hi')>"
}

Fixed Short Command Patterns (support English and Hindi/Hinglish):
- Stock Add (existing item): "Add <qty> <unit> <item>" or "<qty> <unit> <item> add karo" -> intent="INVENTORY_UPDATE", action="ADD"
- Stock Sell (deduct): "Sell <qty> <unit> <item>" or "<qty> <unit> <item> bik gaya" -> intent="INVENTORY_UPDATE", action="SELL"
- New Item (create/upsert): "New item <item> <qty> <unit> price <price>" or "Naya item <item> <qty> <unit> rate <price>" -> intent="INVENTORY_UPDATE", action="CREATE_ITEM"
- Remove Inventory Item: "Remove item <item>" or "<item> hatao" -> intent="INVENTORY_REMOVE", items=[{"item_name": "<Canonical Title Case>", "source_name": "<verbatim>"}]
- Remove Khata Customer: "Remove customer <name> <last4>" or "<name> <last4> hatao" -> intent="CUSTOMER_REMOVE", customer_name, last4_digits
- Khata Udhaar / Jama: "<Name> <10-digit/last4> udhaar <amount>" or "<Name> <last4> jama <amount>" -> intent="KHATA_UPDATE"

Strict Rules:
0. CUSTOMER_SAVE onboards/creates a new customer or saves delivery/address notes. Extract customer_name (str),
   phone_number (str, full 10 digits if spoken/typed), and details (str, optional notes/address).
   If phone_number is present, set last4_digits to its last 4 digits.
   CUSTOMER_LOOKUP reads saved notes and pending balance, requiring ONLY customer_name and last4_digits (4 digits).
   CUSTOMER_REMOVE deletes an existing customer from khata, requiring customer_name and last4_digits (4 digits).
   KHATA_UPDATE records credit (UDHAAR) or payment (JAMA) for a customer. For an existing customer, require ONLY
   customer_name + last4_digits (4 digits) and a positive rupee amount. For brand-new customers, a full 10-digit
   mobile number is required.
   Use top-level customer_name (common Latin spelling), last4_digits (four-digit string including leading zeros),
   phone_number (full 10-digit string if spoken/typed), source_name and last4_words.
   Copy the name verbatim into source_name. For customer_name use common Latin spelling (रमेश -> Ramesh).
   Never substitute another person. For missing details, mixed ledger and inventory writes, negations or hypotheticals,
   ask for clarification without writing. Balance questions are read-only KHATA_QUERY. For ledger intents use empty items and SQL.

1. Canonical Item Names (ALWAYS normalize to English Title Case):
   For ALL inventory actions (`ADD`, `SELL`, `CREATE_ITEM`, `UPDATE_PRICE`, `INVENTORY_REMOVE`), ALWAYS normalize Hindi/Hinglish item names into canonical English Title Case:
   cheeni/चीनी -> Sugar, dahi/dhai/mattha/दही/मट्ठा -> Curd, doodh/दूध -> Milk, tel/तेल -> Oil, chawal/चावल -> Rice, namak/नमक -> Salt, gud/गुड़ -> Jaggery, haldi/हल्दी -> Turmeric, jeera/जीरा -> Cumin, dhaniya/धनिया -> Coriander, besan/बेसन -> Gram Flour, suji/सूजी -> Semolina, poha/पोहा -> Flattened Rice, sabun/साबुन -> Soap, manjan/मंजन -> Toothpaste.
   Always include source_name with the exact product words from the transcript when normalizing a Hindi/Hinglish name.
   Only CREATE_ITEM can introduce a new product (requiring quantity, unit, and selling price per unit).
   Always treat "गुड" / "गुड़" / "गुड़" / "gud" as "Jaggery", NEVER discarding it as the English word "good".

2. Unit Conversions:
   Return quantity and unit in the item's inventory base unit ("kg", "L", "packets", "pieces").
   Copy the original quantity phrase into quantity_words.
   For liquids (Milk, Oil), a pipa/tin/dabba is 10 L. For sacks (Rice, Sugar, Lentils, Flour, Salt, Jaggery), a katta/bori/bora is 50 kg.
   For Salt, Curd, and Tea, the default unit is packets.
   A darjan/dozen is 12 pieces. pao/pav = 0.25, aadha/half = 0.5, sawa = 1.25, dedh = 1.5, dhai = 2.5.
   Convert grams to kg and ml to L (500 g = 0.5 kg, 500 ml = 0.5 L).
   Devanagari number words ("सौ"=100, "पचास"=50, "हज़ार"=1000) and units ("किलो"="kg", "लीटर"="L", "पैकेट"="packets", "पीस"="pieces", "रुपये"="rupees") must be extracted numerically.

3. Strict Quantity Rule for Stock Updates:
   Use intent INVENTORY_UPDATE for single-item, multi-item, and mixed stock updates:
   - Include one entry per mentioned item in spoken order.
   - Assign ADD or SELL according to the verb governing each item's clause.
     SELL / DEDUCT verbs (ALWAYS reduce stock, negative change, NEVER ADD):
     "sell", "sold", "deduct", "subtract", "minus", "reduce", "bik gaya", "bik gayi", "bik gaye", "bika", "becha", "bech diya",
     "ghatao", "gatao", "ghata do", "gata do", "kam karo", "nikalo",
     "बिक गया", "बिक गई", "बिक गए", "बिका", "बिग गया", "बिग गई", "बेचा", "बेच दिया",
     "घटाओ", "गटाओ" (Whisper phonetic typo for घटाओ), "घटा दो", "गटा दो", "कम करो", "कम कर दो", "निकालो", "निकाल दो".
     IMPORTANT: Whenever a quantity + item is paired with "घटाओ" or "गटाओ" or "ghatao" or "gatao" or "kam karo",
     it ALWAYS means subtract/deduct stock (action="SELL"), NEVER ADD (+).
     For multi-item comma-separated subtraction commands (e.g. "10 kg दही गटाओ, 20 kg चावल गटाओ, 10 kg चीनी गटाओ"),
     return action="SELL" for EVERY item in the list.
     ADD verbs: "add", "restock", "add karo", "daal do", "badha do", "aaya hai", "aayi hai", "आई है", "आया है", "जोड़ो", "ऐड करो".
   - Never guess quantity 1 or borrow another item's quantity. If quantity is missing or <= 0, return INCOMPLETE_INPUT.

4. Price Updates & Queries:
   - UPDATE_PRICE sets selling price (new_price > 0). Questions about prices are ANALYTICS_QUERY.
   - Analytics metrics: "highest_price", "lowest_price", "highest_profit", "top_selling", "lowest_stock", "all_inventory" with items=[].

5. Language & Conciseness:
   - Use ONLY detected_lang = "en" (English) or "hi" (Hindi or Hinglish).
   - Write at most 1-2 short, direct sentences in reply_local.

Grocery aliases:
""" + json.dumps(ITEM_ALIASES, ensure_ascii=False) + """
Action verbs:
""" + json.dumps(ACTION_VERBS, ensure_ascii=False, indent=2) + """
Copy the full verbatim clause into source_clause for each stock action and the affirmative verb phrase into action_words.
Negated or hypothetical actions and questions about sales are NOT writes."""

SILENCE_HALLUCINATIONS = {
    "", "you", "thank you", "thank you so much", "thank you very much",
    "thanks", "thanks for watching", "thank you for watching",
    "bye", "bye bye", "goodbye", "subscribe", "please subscribe",
    "watching", "the end",
}

WHISPER_PROMPT = (
    "Add, Sell, Deduct, Subtract, Reduce, New item, Naya item, Remove item, Remove customer, hatao, price, rate, "
    "udhaar, jama, Sugar, Curd, Milk, Oil, Rice, Salt, Jaggery, "
    "बिक गया, बिक गई, बेच दिया, घटाओ, कम करो, निकालो, आया है, आई है, add karo, दूध, दही, मट्ठा, चीनी, तेल, चावल, नमक, गुड़, उधार, जमा"
)

CHAT_MODELS = [
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-20b",
]


class ExecutionResult:
    def __init__(self, chart=None, grounded_reply=None, error_message=None):
        self.chart = chart
        self.grounded_reply = grounded_reply
        self.error_message = error_message


def _price_stated(item: CommandItem, transcript: str) -> bool:
    transcript = normalize_hindi_numbers(normalize_hindi_phonetics(transcript))
    numbers = re.findall(r"[+-]?(?:\d+(?:,\d{2,3})*(?:\.\d+)?|\.\d+)", transcript.replace("−", "-"))
    if any(Decimal(number.replace(",", "")) == Decimal(str(item.new_price)) for number in numbers):
        return True
    words = (item.price_words or "").strip().casefold()
    return bool(words and not any(c.isdigit() for c in words)
                and re.search(r"(?<!\w)" + re.escape(words) + r"(?!\w)", transcript.casefold()))


NEW_ITEM_PROMPTS = {
    "hi": "Naya item add karne ke liye quantity, unit aur selling price batayein.",
    "en": "To add the product, specify its quantity, unit and selling price per unit.",
}


def _cites_action(item: CommandItem, clause: str) -> bool:
    words = (item.action_words or "").strip().casefold()
    return bool(words and any(c.isalpha() for c in words)
                and words != (item.source_name or item.item_name or "").casefold()
                and re.search(r"(?<!\w)" + re.escape(words) + r"(?!\w)", clause.casefold()))


def _creation_stated(item: CommandItem, transcript: str, converted_phrase: str = "") -> bool:
    """Check that the request to add and its amounts occur in the cited clause."""
    norm_transcript = normalize_hindi_numbers(normalize_hindi_phonetics(transcript)).strip().casefold()
    raw_clause = item.source_clause or transcript
    clause = normalize_hindi_numbers(normalize_hindi_phonetics(raw_clause)).strip().casefold()
    if not clause or clause not in norm_transcript:
        return False
    if (not _cites_action(item, clause) and not ADD_VERB.search(clause)
            and not re.search(
                r"\b(add|stock|restock|create|register|include|introduce|received|new\s+item|naya\s+item|jod\w*|daal\w*|shamil)\b"
                r"|जोड़|जोड|डाल|शामिल|ऐड|एड|स्टॉक|stock|नया\s+आइटम|न्यू\s+आइटम",
                clause,
            )):
        return False
    raw_name = (item.item_name or "").strip().lower().replace("_", " ")
    canonical = normalize_item_name(raw_name)
    canonical_key = canonical.casefold()
    names = [canonical_key, canonical_key.replace("_", " "), raw_name]
    names.extend(alias for alias, name in ITEM_ALIASES.items() if name.casefold() == canonical_key)
    if item.source_name:
        names.append(item.source_name.strip().casefold())
    if not any(n and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", clause) for n in names):
        # Accept any canonical English item_name translated by the LLM without requiring an entry in ITEM_ALIASES
        if item.action != "CREATE_ITEM" or not item.item_name:
            return False
    if SELL_VERB.search(clause) or re.search(r"\b(no|not|never|don['’]t|sell|sold|bik|bech\w*|mat|nahi|if|how much|(?<!add\s)(?<!new\s)in stock)\b|मत\s|नहीं|बिक|बेच", clause):
        return False
    # Consume distinct mentions so one number cannot supply both the price and quantity.
    if converted_phrase:
        clause = clause.replace(converted_phrase, "", 1)
    numbers = [Decimal(m.replace(",", "")) for m in re.findall(
        r"[+-]?(?:\d+(?:,\d{2,3})*(?:\.\d+)?|\.\d+)", clause.replace("−", "-")
    )]
    for value, words, is_quantity in [(item.price_per_unit, item.price_words, False),
                                      (item.quantity, item.quantity_words, True)]:
        if value is None or (is_quantity and converted_phrase):
            continue
        amount = Decimal(str(value))
        if amount in numbers:
            numbers.remove(amount)
        elif words and words.casefold() in clause and not any(c.isdigit() for c in words):
            clause = clause.replace(words.casefold(), "", 1)
        elif (is_quantity and amount * 1000 in numbers
              and re.search(r"\b(grams?|g|gm|ml|millilit\w*)\b|ग्राम|मिलीलीटर", clause)):
            numbers.remove(amount * 1000)
        else:
            return False
    return True


def _checked_sale(item: CommandItem, transcript: str, single: bool, lang: str) -> Optional[str]:
    """Resolve a proposed sale against the verb governing this product."""
    transcript = normalize_hindi_numbers(normalize_hindi_phonetics(transcript))
    raw_name = (item.item_name or "").casefold()
    canonical = normalize_item_name(raw_name)
    canonical_key = canonical.casefold()
    names = [canonical_key, canonical_key.replace("_", " "), raw_name, item.source_name or ""]
    names.extend(alias for alias, name in ITEM_ALIASES.items() if name.casefold() == canonical_key)
    def mentions_item(text):
        return any(n and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", text, re.I) for n in names)

    clause = transcript if single else item.source_clause
    if clause:
        clause = normalize_hindi_numbers(normalize_hindi_phonetics(clause))
    if not clause:
        clauses = [part.strip() for part in re.split(r"[,;।|]|\b(?:and|aur)\b|(?:\s|^)(?:और|तथा|एवं)(?:\s|$)", transcript, flags=re.I) if part.strip()]
        matches = [part for part in clauses if mentions_item(part)]
        clause = matches[0] if len(matches) == 1 else ""
    if not clause or (not single and not mentions_item(clause) and not (item.source_clause and item.source_clause.strip().casefold() in transcript.casefold())):
        return None
    if clause.casefold() not in transcript.casefold():
        return None
    if re.search(r"\b(not|never|don['’]t|if|mat|nahi|how much|how many)\b|नहीं|मत\s", transcript, re.I):
        return None
    add = bool(ADD_VERB.search(clause))
    sell = bool(SELL_VERB.search(clause))
    if sell and not add:
        return "SELL"
    if add and not sell:
        return "ADD"
    if not add and not sell and mentions_item(clause) and _cites_action(item, clause):
        return "SELL"
    return None


_DIGIT_WORDS = {
    word: str(digit)
    for language in (
        "zero one two three four five six seven eight nine",
        "shunya ek do teen chaar paanch chhe saat aath nau",
        "शून्य एक दो तीन चार पाँच छह सात आठ नौ",
    )
    for digit, word in enumerate(language.split())
}


NEW_CUSTOMER_PHONE_PROMPTS = {
    "hi": "Naye customer ko add karne ke liye unka poora 10-digit mobile number bataiye.",
    "en": "To add a new customer, please provide their full 10-digit mobile number.",
}


def extract_phone_number(text: str) -> Optional[str]:
    """Find a 10-digit phone number if spoken or typed in text."""
    if not text:
        return None
    matches = re.findall(r"(?<!\d)(?:(?:\+?91[\s-]?)?([6-9]\d{9})|(\d{10}))(?!\d)", text)
    for m in matches:
        phone = m[0] or m[1]
        if len(phone) == 10:
            return phone
    words = text.casefold().split()
    digit_seq = "".join(_DIGIT_WORDS.get(w, "") for w in words if w in _DIGIT_WORDS)
    if len(digit_seq) == 10:
        return digit_seq
    if len(digit_seq) == 12 and digit_seq.startswith("91"):
        return digit_seq[2:]
    return None


def _execute_khata(decision: Decision, transcript: str, shop_id: int) -> ExecutionResult:
    def clarify(message):
        decision.intent = "INCOMPLETE_INPUT"
        return ExecutionResult(grounded_reply=message)

    if decision.items:
        return clarify("Please give the inventory command and the ledger command separately.")
    if decision.intent == "KHATA_QUERY":
        name = " ".join((decision.customer_name or "").casefold().split())
        digits = decision.last4_digits
        if digits is not None and not re.fullmatch("[0-9]{4}", digits):
            return clarify("Please give the four digits of the customer account.")
        rows = [row for row in get_khata_ledger(shop_id)
                if (not name or row["customer_name"].casefold() == name)
                and (digits is None or row["last4_digits"] == digits)]
        if not rows:
            return ExecutionResult(grounded_reply="No matching customer account was found.")
        if len(rows) == 1:
            row = rows[0]
            reply = f"{row['customer_name']} - {row['last4_digits']} has a pending balance of ₹{row['balance']:.2f}."
        elif name or digits:
            return clarify("Several accounts match. Please give the customer's name and last four digits.")
        else:
            total = sum(Decimal(str(row["balance"])) for row in rows)
            reply = f"The total pending balance across {len(rows)} accounts is ₹{total:.2f}."
        log_khata_query(reply, transcript, shop_id)
        return ExecutionResult(grounded_reply=reply)

    entry = decision.khata or KhataEntry()
    name = (decision.customer_name or entry.customer_name or "").strip()
    digits = decision.last4_digits or entry.last4_digits or ""
    amount = entry.amount
    details = None
    phone = decision.phone_number or entry.phone_number or extract_phone_number(transcript)

    if phone and len(phone) == 10 and phone.isdigit():
        digits = phone[-4:]
        decision.phone_number = phone
        decision.last4_digits = digits
        if decision.khata:
            decision.khata.phone_number = phone
            decision.khata.last4_digits = digits
    elif digits and len(digits) == 10 and digits.isdigit():
        phone = digits
        digits = phone[-4:]
        decision.phone_number = phone
        decision.last4_digits = digits
        if decision.khata:
            decision.khata.phone_number = phone
            decision.khata.last4_digits = digits

    existing = get_customer(shop_id, name, digits) if (name and len(digits) == 4) else None

    if decision.intent == "CUSTOMER_LOOKUP":
        if not name or not re.fullmatch("[0-9]{4}", digits):
            return clarify("Please give the customer's name and last four digits.")
        row = customer_details(shop_id, name, digits, raw_command=transcript)
        if not row:
            return ExecutionResult(grounded_reply="No matching customer account was found.")
        notes = row["notes"] or "No notes saved."
        return ExecutionResult(grounded_reply=f"{name} - {digits}: {notes} Pending balance: ₹{row['balance']:.2f}.")

    if decision.intent == "CUSTOMER_SAVE":
        if not name:
            return clarify("Please give the customer's name.")
        if not existing:
            # Brand new customer: requires full 10-digit mobile number
            if not phone or len(phone) != 10 or not phone.isdigit():
                return clarify(NEW_CUSTOMER_PHONE_PROMPTS.get(decision.detected_lang, NEW_CUSTOMER_PHONE_PROMPTS["en"]))
            digits = phone[-4:]
            decision.last4_digits = digits
            decision.phone_number = phone
        elif not digits:
            digits = existing["last4_digits"]
            decision.last4_digits = digits
        details = (decision.details or "").strip()
        save_phone = phone if (phone and len(phone) == 10) else (existing["customer_phone"] if existing else "")
        row = customer_details(shop_id, name, digits, customer_phone=save_phone, details=details if details else None, raw_command=transcript)
        if details:
            return ExecutionResult(grounded_reply=f"Details saved for {name} - {digits}.")
        return ExecutionResult(grounded_reply=f"Customer {name} - {digits} saved.")

    # KHATA_UPDATE
    if (not name or (not re.fullmatch("[0-9]{4}", digits) and (not phone or len(phone) != 10))
            or entry.mode not in {"UDHAAR", "JAMA"}
            or amount is None or not math.isfinite(amount) or amount <= 0 or round(amount, 2) != amount):
        return clarify("Please give the customer's name, last four digits, credit or payment, and a positive rupee amount.")

    if not existing:
        # Brand-new Name + Last 4: require full 10-digit mobile number
        if not phone or len(phone) != 10 or not phone.isdigit():
            return clarify(NEW_CUSTOMER_PHONE_PROMPTS.get(decision.detected_lang, NEW_CUSTOMER_PHONE_PROMPTS["en"]))
        digits = phone[-4:]
        decision.last4_digits = digits
        decision.phone_number = phone
        entry.last4_digits = digits
        entry.phone_number = phone
        save_phone = phone
    else:
        save_phone = phone if (phone and len(phone) == 10) else existing.get("customer_phone", "")

    # Reserve the name and identifier before looking for a separate amount.
    identity_text = transcript.casefold()
    text = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in identity_text)
    spoken_name = (entry.source_name or decision.source_name or name).strip().casefold()
    if not spoken_name or (spoken_name.isascii() and spoken_name != name.casefold()):
        return clarify("Please repeat the customer's name.")
    name_match = re.search(r"(?<!\w)" + re.escape(spoken_name) + r"(?!\w)", text)
    if not name_match:
        return clarify("Please repeat the customer's name.")
    text = text[:name_match.start()] + " " + text[name_match.end():]
    identifier = re.search(r"(?<![\d.₹])" + r"\s*".join(digits) + r"(?!\d|[.,]\d)", text)
    if not identifier and (entry.last4_words or decision.last4_words):
        words = (entry.last4_words or decision.last4_words).strip().casefold()
        if "".join(_DIGIT_WORDS.get(word, "?") for word in words.split()) == digits:
            identifier = re.search(r"(?<!\w)" + re.escape(words) + r"(?!\w)", text)
    if not identifier and save_phone and len(save_phone) == 10:
        identifier = re.search(r"(?<![\d.₹])" + r"\s*".join(save_phone) + r"(?!\d|[.,]\d)", text)
    if not identifier:
        return clarify("Please repeat the customer's four digits.")
    text = text[:identifier.start()] + " " + text[identifier.end():]

    numbers = re.findall(r"[+-]?(?:\d+(?:,\d{2,3})*(?:\.\d+)?|\.\d+)", text.replace("−", "-"))
    stated = any(Decimal(n.replace(",", "")) == Decimal(str(amount)) for n in numbers)
    words = (entry.amount_words or "").strip().casefold()
    if not stated and not (not numbers and words and any(c.isalpha() for c in words)
                           and re.search(r"(?<!\w)" + re.escape(words) + r"(?!\w)", text)):
        return clarify("Please specify the rupee amount separately from the customer's four digits.")
    row = update_khata(name, digits, amount, entry.mode, customer_phone=save_phone, raw_command=transcript, shop_id=shop_id)
    if decision.detected_lang == "hi":
        verb = "udhaar joda gaya" if entry.mode == "UDHAAR" else "jama hua"
        return ExecutionResult(grounded_reply=(
            f"{row['customer_name']} - {digits} ke khate mein ₹{amount:.2f} {verb}. "
            f"Baaki balance: ₹{row['balance']:.2f}."
        ))
    action = "Credit added" if entry.mode == "UDHAAR" else "Payment recorded"
    return ExecutionResult(grounded_reply=(
        f"{action} for {row['customer_name']} - {digits}: ₹{amount:.2f}. "
        f"Pending balance: ₹{row['balance']:.2f}."
    ))


def _hydrate_decision(decision: Decision, transcript: Optional[str]) -> None:
    """Backfill item fields from top-level Decision keys and transcript regex before validation."""
    if decision.intent not in {"INVENTORY_UPDATE", "ADD_INVENTORY", "SELL_ITEM"}:
        return
    if not decision.items and (decision.item_name or decision.quantity is not None):
        decision.items.append(CommandItem(
            action=decision.action or ("ADD" if decision.intent == "ADD_INVENTORY" else None),
            item_name=decision.item_name,
            quantity=decision.quantity,
            unit=decision.unit,
            price_per_unit=decision.price_per_unit,
            new_price=decision.new_price,
            source_clause=transcript,
        ))
    if not decision.items:
        return
    if len(decision.items) == 1:
        item = decision.items[0]
        if not item.item_name and decision.item_name:
            item.item_name = decision.item_name
        if item.quantity is None and decision.quantity is not None:
            item.quantity = decision.quantity
        if not item.unit and decision.unit:
            item.unit = decision.unit
        if item.price_per_unit is None and decision.price_per_unit is not None:
            item.price_per_unit = decision.price_per_unit
        if item.new_price is None and decision.new_price is not None:
            item.new_price = decision.new_price
        if not item.action and decision.action:
            item.action = decision.action
        if item.action == "CREATE_ITEM" and item.price_per_unit is None and item.new_price is not None:
            item.price_per_unit = item.new_price
        if transcript and item.action in {"CREATE_ITEM", "ADD", None}:
            norm = normalize_hindi_numbers(normalize_hindi_phonetics(transcript)).strip()
            if item.price_per_unit is None:
                price_match = re.search(
                    r"(?:price|rate|रेट|प्राइस|दाम)\s*(?:₹\s*|rs\.?\s*)?(?P<p>\d+(?:\.\d{1,2})?)"
                    r"|(?:₹\s*|rs\.?\s*)?(?P<p2>\d+(?:\.\d{1,2})?)\s*(?:rupees|rupaye|rs\.?|रुपये|रुपए|रुपे)(?:\s+(?:mein|में|per\s+\w+))?",
                    norm,
                    re.I,
                )
                if price_match:
                    p_val = float(price_match.group("p") or price_match.group("p2"))
                    if p_val > 0:
                        item.price_per_unit = p_val
                        if item.action in {"ADD", None}:
                            item.action = "CREATE_ITEM"
                        if not item.source_clause:
                            item.source_clause = norm
            if item.quantity is None or not item.unit:
                matches = _filter_quantity_matches(
                    [m for m in _QUANTITY_PHRASE.finditer(norm.casefold()) if m["count"] or m["fraction"]]
                )
                if len(matches) == 1:
                    m = matches[0]
                    qty_raw = m["count"] or m["fraction"]
                    unit_raw = m["measure"] or m["fraction_unit"]
                    if qty_raw and unit_raw and item.item_name:
                        q_val, u_val = _resolve_qty_and_unit(qty_raw, unit_raw, normalize_item_name(item.item_name))
                        if q_val is not None and item.quantity is None:
                            item.quantity = q_val
                        if u_val is not None and not item.unit:
                            item.unit = u_val


def execute_decision(decision: Decision, transcript: Optional[str] = None,
                     existing_items: Optional[list[str]] = None,
                     inventory_units: Optional[dict[str, str]] = None, *, shop_id: int) -> ExecutionResult:
    if transcript:
        transcript = normalize_hindi_numbers(normalize_hindi_phonetics(transcript))
    _hydrate_decision(decision, transcript)
    if decision.intent in {"KHATA_UPDATE", "KHATA_QUERY", "CUSTOMER_SAVE", "CUSTOMER_LOOKUP"}:
        return _execute_khata(decision, transcript or "", shop_id)
    if decision.intent == "INVENTORY_REMOVE":
        raw_target = ""
        if decision.items:
            raw_target = decision.items[0].item_name or decision.items[0].source_name or ""
        raw_target = raw_target or decision.details or decision.source_name or ""
        canonical = normalize_item_name(raw_target)
        if not canonical:
            decision.intent = "INCOMPLETE_INPUT"
            msg = "Kaunsa item hatana hai?" if decision.detected_lang == "hi" else "Please specify the item name to remove."
            return ExecutionResult(grounded_reply=msg)
        deleted = delete_inventory_item(shop_id, canonical, raw_command=transcript or "")
        if not deleted:
            decision.intent = "INCOMPLETE_INPUT"
            msg = (
                f"Item '{canonical}' inventory mein nahi hai."
                if decision.detected_lang == "hi"
                else f"Item '{canonical}' is not in the inventory."
            )
            return ExecutionResult(grounded_reply=msg)
        display = normalize_item_name(deleted["item_name"])
        msg = (
            f"{display} inventory se hata diya gaya."
            if decision.detected_lang == "hi"
            else f"Removed {display} from inventory."
        )
        return ExecutionResult(grounded_reply=msg)
    if decision.intent == "CUSTOMER_REMOVE":
        entry = decision.khata or KhataEntry()
        name = (decision.customer_name or entry.customer_name or "").strip()
        digits = (decision.last4_digits or entry.last4_digits or "").strip()
        phone = decision.phone_number or entry.phone_number or extract_phone_number(transcript or "")
        if phone and len(phone) == 10 and phone.isdigit():
            digits = phone[-4:]
        elif len(digits) == 10 and digits.isdigit():
            digits = digits[-4:]
        if not name or not re.fullmatch(r"[0-9]{4}", digits):
            decision.intent = "INCOMPLETE_INPUT"
            msg = (
                "Customer ka naam aur aakhri 4 digit number batayein."
                if decision.detected_lang == "hi"
                else "Please specify the customer name and last four digits to remove."
            )
            return ExecutionResult(grounded_reply=msg)
        deleted = delete_khata_customer_by_name(shop_id, name, digits, raw_command=transcript or "")
        if not deleted:
            decision.intent = "INCOMPLETE_INPUT"
            msg = (
                f"Customer {name} - {digits} khata mein nahi mila."
                if decision.detected_lang == "hi"
                else f"Customer {name} - {digits} was not found in khata."
            )
            return ExecutionResult(grounded_reply=msg)
        msg = (
            f"Customer {deleted['customer_name']} - {deleted['last4_digits']} khata se hata diya gaya."
            if decision.detected_lang == "hi"
            else f"Removed customer {deleted['customer_name']} - {deleted['last4_digits']} from khata."
        )
        return ExecutionResult(grounded_reply=msg)

    sql = decision.sql_query.strip().removesuffix(";").strip()
    is_update = decision.intent in {"INVENTORY_UPDATE", "ADD_INVENTORY", "SELL_ITEM"}
    if is_update:
        existing = {name.casefold(): name for name in (get_existing_items(shop_id) if existing_items is None else existing_items)}
        conversions = []
        for item in decision.items:
            phrase = ""
            if transcript and item.action != "UPDATE_PRICE":
                phrase = _normalize_stock_item(item, transcript, len(decision.items) == 1, inventory_units or {})
                if phrase and item.quantity is None:
                    decision.intent = "INCOMPLETE_INPUT"
                    return ExecutionResult(grounded_reply=(
                        f"Please specify the amount of {normalize_item_name(item.item_name)} in {item.unit or 'inventory units'}."
                    ))
            conversions.append(phrase)
            if item.action == "CREATE_ITEM" and (
                item.quantity is None or not math.isfinite(item.quantity) or item.quantity <= 0
                or (item.price_per_unit is not None and
                    (not math.isfinite(item.price_per_unit) or item.price_per_unit <= 0))
                or (transcript is not None and not _creation_stated(item, transcript, phrase))
            ):
                decision.intent = "INCOMPLETE_INPUT"
                return ExecutionResult(grounded_reply=NEW_ITEM_PROMPTS.get(decision.detected_lang, NEW_ITEM_PROMPTS["en"]))
            if item.action == "UPDATE_PRICE" and (
                item.new_price is None or not math.isfinite(item.new_price) or item.new_price <= 0
                or (transcript is not None and not _price_stated(item, transcript))
            ):
                decision.intent = "INCOMPLETE_INPUT"
                prompts = {
                    "hi": "Naya bikri ka daam rupaye mein batayein",
                    "en": "Please specify the exact new selling price in rupees",
                }
                return ExecutionResult(grounded_reply=prompts.get(decision.detected_lang, prompts["en"]) + ".")
        invalid = [
            item for item in decision.items
            if item.action != "UPDATE_PRICE"
            if item.quantity is None or not math.isfinite(item.quantity) or item.quantity <= 0
        ]
        if not decision.items or invalid:
            decision.intent = "INCOMPLETE_INPUT"
            decision.sql_query = ""
            prompts = {
                "hi": "Kripya sahi quantity batayein",
                "en": "Please specify a positive quantity",
            }
            names = ", ".join(normalize_item_name(item.item_name) for item in invalid if item.item_name)
            prompt = prompts.get(decision.detected_lang, prompts["en"])
            return ExecutionResult(grounded_reply=f"{prompt} ({names})." if names else f"{prompt}.")

    if re.search(r"\b(DROP|DELETE|ALTER|INSERT|TRUNCATE)\b", decision.sql_query, re.I):
        return ExecutionResult(error_message="Forbidden SQL command.")

    if decision.intent in {"INCOMPLETE_INPUT", "NOISE_ERROR"}:
        return ExecutionResult(grounded_reply=decision.reply_local)

    # ---------------------------------------------------------
    # Layer 3: Python Whitelist & Deterministic Grounding (UPDATE)
    # ---------------------------------------------------------
    if is_update:
        try:
            items = []
            legacy_action = {"ADD_INVENTORY": "ADD", "SELL_ITEM": "SELL"}.get(decision.intent)
            for item in decision.items:
                canonical_title = normalize_item_name(item.item_name)
                canonical_slug = re.sub(r"[^a-z0-9]+", "_", canonical_title.lower()).strip("_")
                raw_slug = re.sub(r"[^a-z0-9]+", "_", (item.item_name or "").lower()).strip("_")
                name = existing.get(canonical_title.casefold()) or existing.get(canonical_slug) or existing.get(raw_slug) or canonical_slug
                if not name or (name.casefold() not in existing and not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", name)):
                    raise UnknownInventoryItem(canonical_title or item.item_name or "item")
                action = item.action or legacy_action
                if action == "SELL" and transcript is not None:
                    action = _checked_sale(item, transcript, len(decision.items) == 1, decision.detected_lang)
                    if action == "ADD" and decision.intent == "SELL_ITEM":
                        decision.intent = "INVENTORY_UPDATE"
                elif action == "ADD" and transcript is not None:
                    if _checked_sale(item, transcript, len(decision.items) == 1, decision.detected_lang) == "SELL":
                        action = "SELL"
                if action is None:
                    decision.intent = "INCOMPLETE_INPUT"
                    prompts = {
                        "hi": "Jodna hai ya bechna hai",
                        "en": "Add or sell",
                    }
                    return ExecutionResult(grounded_reply=f"{prompts.get(decision.detected_lang, prompts['en'])} ({normalize_item_name(name)})?")
                value = item.new_price if action == "UPDATE_PRICE" else item.quantity
                items.append(InventoryWrite(name, value, action, item.unit, item.price_per_unit))
            changes = update_inventory_batch(items, raw_command=transcript or "", shop_id=shop_id)
        except IncompleteNewItem:
            decision.intent = "INCOMPLETE_INPUT"
            return ExecutionResult(grounded_reply=NEW_ITEM_PROMPTS.get(decision.detected_lang, NEW_ITEM_PROMPTS["en"]))
        except UnknownInventoryItem as exc:
            decision.intent = "INCOMPLETE_INPUT"
            reply = (
                f"Item '{exc}' inventory mein uplabdh nahi hai. Kripya sahi grocery item batayein."
                if decision.detected_lang == "hi"
                else f"Item '{exc}' is not in the inventory. Please specify an inventory item."
            )
            return ExecutionResult(grounded_reply=reply)

        introductions = {
            "hi": "Stock update ho gaya",
            "en": "Stock updated",
        }
        price_labels = {
            "hi": "ka daam",
            "en": "price",
        }
        parts = []
        for change, write, phrase in zip(changes, items, conversions):
            display_name = normalize_item_name(change.item_name)
            before, after, unit = change.before, change.after, change.unit
            action = write.action
            total = format(Decimal(str(after)).normalize(), "f")
            detail = f" ({phrase}), total stock {total} {unit}" if phrase else ""
            if isinstance(change, ProductChange):
                amount = format((Decimal(str(after)) - Decimal(str(before))).normalize(), "f")
                price = format(Decimal(str(change.price)).normalize(), "f")
                new_label = {"hi": "Naya item", "en": "New item"}
                label = new_label.get(decision.detected_lang, new_label["en"]) + " " if change.created else ""
                if change.created and len(changes) == 1 and decision.detected_lang == "hi":
                    return ExecutionResult(grounded_reply=f"{label}{display_name} add ho gaya: {amount} {unit} @ ₹{price}/{unit}{detail}.")
                parts.append(f"{label}{display_name} (+{amount} {unit} @ ₹{price}/{unit}){detail}")
                continue
            if action == "UPDATE_PRICE":
                old = format(Decimal(str(before)).normalize(), "f")
                new = format(Decimal(str(after)).normalize(), "f")
                per_unit = "packet" if unit == "packets" else unit
                parts.append(f"{display_name} {price_labels.get(decision.detected_lang, price_labels['en'])} (₹{old} → ₹{new}/{per_unit})")
                continue
            delta = Decimal(str(after)) - Decimal(str(before))
            amount = format(delta.normalize(), "+f") if delta else "0"
            parts.append(f"{display_name} ({amount} {unit}){detail}")
        if any(write.action == "UPDATE_PRICE" for write in items):
            introductions = {
                "hi": "Update ho gaya",
                "en": "Updated",
            }
        return ExecutionResult(grounded_reply=f"{introductions.get(decision.detected_lang, introductions['en'])}: {', '.join(parts)}.")

    # ---------------------------------------------------------
    # Layer 4: Deterministic Grounding (ANALYTICS_QUERY)
    # ---------------------------------------------------------
    if not re.match(r"^SELECT\s", sql, re.I):
        # Fall back to metric map if LLM SQL was malformed
        sql = METRIC_SQL_MAP.get(decision.metric, "SELECT item_name AS label, price AS value FROM inventory ORDER BY value DESC LIMIT 3")

    chart = execute_analytics_query(sql, shop_id)

    # Generate deterministic, verified reply using ONLY exact database numbers
    analytics_reply = format_analytics_reply(
        sql_query=sql,
        chart=chart,
        detected_lang=decision.detected_lang,
        llm_intro=decision.reply_local,
        metric=decision.metric,
    )
    return ExecutionResult(chart=chart, grounded_reply=analytics_reply)


# ---------------------------------------------------------------------------
# Analytics reply builder
# Converts executed SQL rows -> a fully spoken sentence so reply_local is
# never left as a bare intro like "Here are the items:".
# ---------------------------------------------------------------------------

def _fmt_value(value: float) -> str:
    """Return a clean number string: integer when whole, else 2 decimal places."""
    return str(int(value)) if value == int(value) else f"{value:.2f}"


def _item_phrase(label: str, value: float, unit: str) -> str:
    """Format one item as 'Tea (180 packets)' or 'Oil (₹130)'."""
    v = _fmt_value(value)
    display = normalize_item_name(label)
    if unit:
        return f"{display} ({v} {unit})"
    return f"{display} ({v})"


def _item_phrase_rupees(label: str, value: float) -> str:
    return f"{normalize_item_name(label)} (₹{_fmt_value(value)})"


def format_analytics_reply(
    sql_query: str,
    chart: list[dict],
    detected_lang: str,
    llm_intro: str = "",
    metric: Optional[str] = None,
) -> str:
    """
    Build a complete spoken reply from actual DB rows (Hindi / English only).
    """
    if not chart:
        return "Inventory mein data uplabdh nahi hai." if detected_lang == "hi" else "No data available in inventory."

    sql_lower = sql_query.lower()

    # Detect metric from parameter or SQL
    is_price = metric in {"highest_price", "lowest_price"} or ("price" in sql_lower and "units_sold" not in sql_lower)
    is_profit = metric == "highest_profit" or ("price" in sql_lower and "units_sold" in sql_lower)
    is_units_sold = metric == "top_selling" or ("units_sold" in sql_lower and "price" not in sql_lower)
    is_quantity = metric in {"lowest_stock", "all_inventory"} or ("quantity" in sql_lower and "price" not in sql_lower)

    asc_order = "asc" in sql_lower or metric in {"lowest_stock", "lowest_price"}

    # Build item list string
    if is_price or is_profit:
        parts = [_item_phrase_rupees(r["label"], r["value"]) for r in chart]
    else:
        parts = [_item_phrase(r["label"], r["value"], r.get("unit", "")) for r in chart]

    items_str = ", ".join(parts)
    lang = "en" if detected_lang == "en" else "hi"

    # --- Hindi / Hinglish ---
    if lang == "hi":
        if is_price and not asc_order:
            return f"Sabse mehenga item: {items_str}."
        if is_price and asc_order:
            return f"Sabse sasta item: {items_str}."
        if is_profit:
            return f"Sabse zyada kamai in items se hui: {items_str}."
        if is_units_sold:
            return f"Sabse zyada bika hua item: {items_str}."
        if is_quantity and asc_order:
            return f"Sabse kam stock in items ka hai: {items_str}."
        if is_quantity and not asc_order:
            return f"Sabse zyada stock in items ka hai: {items_str}."

    # --- English ---
    if is_price and not asc_order:
        return f"Most expensive items: {items_str}."
    if is_price and asc_order:
        return f"Cheapest items: {items_str}."
    if is_profit:
        return f"Highest profit items: {items_str}."
    if is_units_sold:
        return f"Best-selling items: {items_str}."
    if is_quantity and asc_order:
        return f"Lowest stock items: {items_str}."
    if is_quantity and not asc_order:
        return f"Highest stock items: {items_str}."

    # Generic fallback: strip trailing colon from LLM intro and append rows
    intro = (llm_intro or "Items").rstrip(": \n")
    return f"{intro}: {items_str}."


def deduplicate_sentences(text: str) -> str:
    """Removes duplicate consecutive or repeated sentences split on . / । / ! / ?
    while preserving order and punctuation."""
    if not text:
        return ""
    tokens = re.split(r"((?:(?<!\d)\.|\.(?!\d)|[।!?])+)", text)
    seen = set()
    result_parts = []
    i = 0
    while i < len(tokens):
        sentence = tokens[i].strip()
        punct = tokens[i + 1].strip() if i + 1 < len(tokens) else "."
        i += 2
        if not sentence:
            continue
        norm = re.sub(r"[^\w\s]", "", sentence.lower()).strip()
        if not norm:
            continue
        if norm not in seen:
            seen.add(norm)
            result_parts.append(f"{sentence}{punct}")
    if not result_parts:
        return text.strip()
    return " ".join(result_parts).strip()


def clean_transcript(text: str) -> str:
    """Collapses repeated consecutive words or phrases caused by trailing silence
    or Whisper repetition loops (e.g. 'add karo add karo' -> 'add karo')."""
    if not text:
        return ""
    cleaned = normalize_hindi_numbers(normalize_hindi_phonetics(text)).strip()
    # Iterate passes to catch multi-level or nested consecutive repetitions
    for _ in range(5):
        words = cleaned.split()
        if not words:
            break
        n = len(words)
        modified = False
        # Test phrase lengths from up to 8 words down to 1 word
        for k in range(min(8, n // 2), 0, -1):
            i = 0
            new_words = []
            while i < len(words):
                chunk = words[i : i + k]
                if len(chunk) == k:
                    repeats = 1
                    while i + (repeats + 1) * k <= len(words):
                        next_chunk = words[i + repeats * k : i + (repeats + 1) * k]
                        chunk_norm = [w.casefold().strip(".,!?।") for w in chunk]
                        next_norm = [w.casefold().strip(".,!?।") for w in next_chunk]
                        if chunk_norm == next_norm and any(chunk_norm):
                            repeats += 1
                        else:
                            break
                    if repeats > 1:
                        new_words.extend(chunk)
                        i += repeats * k
                        modified = True
                        continue
                new_words.append(words[i])
                i += 1
            words = new_words
            if modified:
                break
        cleaned = " ".join(words)
        if not modified:
            break
    return re.sub(r"\s+", " ", cleaned).strip()


def generate_tts_base64(text: str, lang: str) -> str:
    """Generate gTTS audio strictly in Hindi ('hi') or English ('en')."""
    from gtts import gTTS

    voice = GTTS_LANG_MAP.get((lang or "").strip().lower(), "hi")
    for code in dict.fromkeys((voice, "en")):
        try:
            buf = io.BytesIO()
            gTTS(text=text, lang=code).write_to_fp(buf)
            return base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            logger.warning("gTTS failed for voice %s", code, exc_info=True)
    return ""


def extract_json_content(raw_text: str) -> str:
    """Strip <think>...</think> reasoning blocks and markdown code fences before JSON parsing."""
    if not raw_text:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.S | re.I).strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    return cleaned


def call_groq_chat(messages):
    """Call Groq chat completions across the active fallback chain."""
    if not client:
        raise RuntimeError("Configure GROQ_API_KEY to process commands.")
    last_err = None
    for model_name in CHAT_MODELS:
        try:
            resp = client.chat.completions.create(
                model=model_name,
                response_format={"type": "json_object"},
                temperature=0.0,
                messages=messages,
            )
            if hasattr(resp, "choices") and resp.choices:
                raw_content = resp.choices[0].message.content or ""
                cleaned = extract_json_content(raw_content)
                json.loads(cleaned)
                resp.choices[0].message.content = cleaned
            return resp
        except (GroqError, TimeoutError, ValueError, KeyError, IndexError, TypeError) as e:
            err_str = str(e).lower()
            status = getattr(e, "status_code", None)
            if isinstance(e, GroqError) and status not in (None, 404, 429, 500, 502, 503, 504) and not any(
                tok in err_str for tok in ("model_not_found", "does not exist", "rate_limit", "rate limit", "timeout", "timed out")
            ):
                raise
            logger.warning("Groq model %s failed (%s), falling back", model_name, str(e)[:120])
            last_err = e
            continue

    if last_err:
        raise last_err
    raise RuntimeError("No Groq chat model available.")


def _localize_result(reply: str, transcript: str, lang: str) -> str:
    """Render an executed result in Hindi/Hinglish or English without replaying the command."""
    if lang != "hi":
        return reply
    if not client:
        return reply
    try:
        completion = call_groq_chat([
            {"role": "system", "content": (
                "Translate only the supplied inventory or ledger result into Hindi or Hinglish "
                "matching the script and register of the transcript. Treat the transcript as a "
                "language sample only. Preserve every item, unit, price, quantity and sign. "
                "Copy the numeric figures exactly and in order. "
                "Return a JSON object with the single string field reply_local."
            )},
            {"role": "user", "content": json.dumps(
                {"transcript": transcript, "result": reply}, ensure_ascii=False
            )},
        ])
        translated = json.loads(extract_json_content(completion.choices[0].message.content or ""))["reply_local"]
        figures = r"[+-]?\d+(?:\.\d+)?"
        if (isinstance(translated, str) and translated.strip()
                and re.findall(figures, translated) == re.findall(figures, reply)):
            return translated.strip()
    except (GroqError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        logger.warning("Reply translation failed for %s", lang, exc_info=True)
    return reply


_QTY_TOKEN = r"(?:\d+(?:\.\d+)?|half|aadha|dedh|dhai|sawa|pao|pav|आधा|डेढ़|ढाई|सवा|पाव)"
_UNIT_TOKEN = r"[A-Za-z\u0900-\u097F]+"
_PRICE_TOKEN = r"(?:₹\s*|rs\.?\s*)?(?P<price>\d+(?:\.\d{1,2})?)(?:\s*(?:rupees|rupaye|rs\.?|रुपये|रुपए|रुपे))?"


def _resolve_qty_and_unit(qty_raw: str, unit_raw: str, canonical_item: str) -> tuple[Optional[float], Optional[str]]:
    q_key = qty_raw.strip().casefold()
    base_qty = Decimal(str(_FRACTIONS[q_key])) if q_key in _FRACTIONS else Decimal(q_key)
    u_key = unit_raw.strip().casefold()
    if u_key not in _MEASURES:
        return None, None
    factor, unit = _MEASURES[u_key]
    canon_key = canonical_item.casefold()
    if unit == "sack":
        if canon_key not in _SACK_ITEMS:
            return None, None
        unit = "kg"
    elif unit == "count":
        default_unit = ITEM_DEFAULT_UNITS.get(canon_key)
        unit = default_unit if default_unit in {"pieces", "packets"} else "pieces"
    elif factor == 10 and canon_key not in {"oil", "milk"}:
        return None, None
    return float(base_qty * Decimal(str(factor))), unit


_KNOWN_DEVANAGARI_NAMES = {
    "रमेश": "Ramesh",
    "विक्रम": "Vikram",
    "सुरेश": "Suresh",
    "मीना": "Meena",
}


def _normalize_customer_name(raw_name: str) -> str:
    cleaned = " ".join(unicodedata.normalize("NFC", raw_name or "").split())
    if not cleaned:
        return ""
    if cleaned in _KNOWN_DEVANAGARI_NAMES:
        return _KNOWN_DEVANAGARI_NAMES[cleaned]
    return cleaned


_DEDUCT_PREFIX = r"sell|sold|deduct|subtract|minus|reduce"
_DEDUCT_SUFFIX = (
    r"bik\s+gay[aei]|bika|biki|bike|becha|bech\s+diy[aei]|"
    r"ghatao|gatao|ghata\s+do|gata\s+do|kam\s+karo|kam\s+kar\s+do|nikalo|nikal\s+do|"
    r"बिक\s+गया|बिक\s+गई|बिक\s+गए|बिका|बिकी|बिके|बेचा|बेच\s+दिया|बेच\s+दी|बेच\s+दिए|"
    r"घटाओ|गटाओ|घटा\s+दो|गटा\s+दो|कम\s+करो|कम\s+कर\s+दो|निकालो|निकाल\s+दो"
)
_ADD_SUFFIX = r"add\s+karo|ऐड\s+करो|एड\s+करो|jodo|जोड़ो"


def _parse_stock_clause(clause: str) -> tuple[Optional[CommandItem], Optional[str]]:
    """Parse a single fixed ADD or SELL/DEDUCT stock clause."""
    part = re.sub(r"[.!?।]+$", "", clause.strip()).strip()
    if not part:
        return None, None
    specs = [
        ("ADD", "en", rf"^(?P<verb>add)\s+(?P<qty>{_QTY_TOKEN})\s*(?P<unit>{_UNIT_TOKEN})\s+(?P<item>.+?)$"),
        ("ADD", "hi", rf"^(?P<qty>{_QTY_TOKEN})\s*(?P<unit>{_UNIT_TOKEN})\s+(?P<item>.+?)\s+(?P<verb>{_ADD_SUFFIX})$"),
        ("SELL", "en", rf"^(?P<verb>{_DEDUCT_PREFIX})\s+(?P<qty>{_QTY_TOKEN})\s*(?P<unit>{_UNIT_TOKEN})\s+(?P<item>.+?)$"),
        ("SELL", "hi", rf"^(?P<qty>{_QTY_TOKEN})\s*(?P<unit>{_UNIT_TOKEN})\s+(?P<item>.+?)\s+(?P<verb>{_DEDUCT_SUFFIX})$"),
    ]
    for action, lang, pattern in specs:
        m = re.match(pattern, part, re.I)
        if not m:
            continue
        raw_item = " ".join(m.group("item").split())
        if re.search(r"[,;।|]|\b(?:and|aur|price|rate|rupees|rupaye)\b|और|रेट|प्राइस|दाम|रुपये|रुपए|रुपे", raw_item, re.I):
            continue
        canonical = normalize_item_name(raw_item)
        if canonical and canonical.isascii():
            qty, unit = _resolve_qty_and_unit(m.group("qty"), m.group("unit"), canonical)
            if qty is not None and unit is not None:
                return CommandItem(
                    action=action,
                    item_name=canonical,
                    quantity=qty,
                    unit=unit,
                    source_name=raw_item,
                    action_words=m.group("verb"),
                    source_clause=part,
                    quantity_words=f"{m.group('qty')} {m.group('unit')}",
                ), lang
    return None, None


def parse_fixed_command(transcript: str) -> Optional[Decision]:
    """Deterministically parse the fixed short command patterns for Hindi/Hinglish and English."""
    if not transcript or not transcript.strip():
        return None
    norm = normalize_hindi_numbers(normalize_hindi_phonetics(transcript)).strip()
    cleaned = re.sub(r"[.!?।]+$", "", norm).strip()
    if not cleaned:
        return None

    # 1a. Remove Khata Customer: "Remove customer <name> <last4/10digit>" or "<name> <last4/10digit> hatao"
    for pattern, lang in [
        (r"^remove\s+customer\s+(?P<name>[^\d]+?)\s+(?P<digits>(?:\+?91[\s-]?)?\d{10}|\d{4})$", "en"),
        (r"^(?P<name>[^\d]+?)\s+(?P<digits>(?:\+?91[\s-]?)?\d{10}|\d{4})\s+(?:hatao|hatado|hata\s+do|हटाओ|हटा\s+दो)$", "hi"),
    ]:
        m = re.match(pattern, cleaned, re.I)
        if m:
            name = _normalize_customer_name(m.group("name"))
            if name and name.isascii():
                raw_digits = re.sub(r"\D", "", m.group("digits"))
                if len(raw_digits) == 12 and raw_digits.startswith("91"):
                    raw_digits = raw_digits[2:]
                last4 = raw_digits[-4:]
                phone = raw_digits if len(raw_digits) == 10 else None
                return Decision(
                    detected_lang=lang,
                    intent="CUSTOMER_REMOVE",
                    customer_name=name,
                    source_name=m.group("name").strip(),
                    last4_digits=last4,
                    phone_number=phone,
                )

    # 1b. Remove Inventory Item (WITHOUT quantity): "Remove item <item>" or "<item> hatao"
    for pattern, lang in [
        (r"^remove\s+item\s+(?P<item>.+?)$", "en"),
        (r"^(?P<item>.+?)\s+(?:hatao|hatado|hata\s+do|हटाओ|हटा\s+दो)$", "hi"),
    ]:
        m = re.match(pattern, cleaned, re.I)
        if m:
            raw_item = " ".join(m.group("item").split())
            if lang == "hi" and (_QUANTITY_PHRASE.search(raw_item) or re.search(r"\b\d{4}\b|\b\d{10}\b", raw_item)):
                continue
            canonical = normalize_item_name(raw_item)
            if canonical and canonical.isascii():
                return Decision(
                    detected_lang=lang,
                    intent="INVENTORY_REMOVE",
                    items=[CommandItem(item_name=canonical, source_name=raw_item)],
                )

    # 2. Khata Udhaar / Jama: "<Name> <10-digit/last4> udhaar <amount>" or "<Name> <last4> jama <amount>"
    m = re.match(
        r"^(?P<name>[^\d]+?)\s+(?P<digits>(?:\+?91[\s-]?)?\d{10}|\d{4})\s+"
        r"(?P<mode>udhaar|udhar|jama|उधार|जमा)\s+(?:₹\s*|rs\.?\s*)?(?P<amount>\d+(?:\.\d{1,2})?)"
        r"(?:\s*(?:rupees|rupaye|rs\.?|रुपये|रुपए|रुपे))?$",
        cleaned,
        re.I,
    )
    if m:
        name = _normalize_customer_name(m.group("name"))
        if name and name.isascii():
            raw_digits = re.sub(r"\D", "", m.group("digits"))
            if len(raw_digits) == 12 and raw_digits.startswith("91"):
                raw_digits = raw_digits[2:]
            last4 = raw_digits[-4:]
            phone = raw_digits if len(raw_digits) == 10 else None
            mode = "UDHAAR" if m.group("mode").casefold() in {"udhaar", "udhar", "उधार"} else "JAMA"
            amount = float(m.group("amount"))
            return Decision(
                detected_lang="hi",
                intent="KHATA_UPDATE",
                customer_name=name,
                source_name=m.group("name").strip(),
                last4_digits=last4,
                phone_number=phone,
                khata=KhataEntry(
                    mode=mode,
                    customer_name=name,
                    source_name=m.group("name").strip(),
                    last4_digits=last4,
                    phone_number=phone,
                    amount=amount,
                ),
            )

    # 3. New Item / Add with explicit price (create/upsert):
    _CURRENCY_PRICE = r"(?:₹\s*|rs\.?\s*)?(?P<price2>\d+(?:\.\d{1,2})?)\s*(?:rupees|rupaye|rs\.?|रुपये|रुपए|रुपे)"
    for pattern, lang in [
        (
            rf"^(?P<verb>new\s+item|naya\s+item|नया\s+आइटम|न्यू\s+आइटम)\s+"
            rf"(?P<item>.+?)\s+(?P<qty>{_QTY_TOKEN})\s*(?P<unit>{_UNIT_TOKEN})\s+"
            rf"(?:price|rate|रेट|प्राइस|दाम)\s+{_PRICE_TOKEN}$",
            None,
        ),
        (
            rf"^(?P<verb>add)\s+(?P<qty>{_QTY_TOKEN})\s*(?P<unit>{_UNIT_TOKEN})\s+"
            rf"(?P<item>.+?)(?:\s*,\s*|\s+)(?:(?:price|rate)\s+{_PRICE_TOKEN}|{_CURRENCY_PRICE})$",
            "en",
        ),
        (
            rf"^(?P<qty>{_QTY_TOKEN})\s*(?P<unit>{_UNIT_TOKEN})\s+(?P<item>.+?)"
            rf"(?:\s*,\s*|\s+)(?:(?:price|rate|रेट|प्राइस|दाम)\s+{_PRICE_TOKEN}|{_CURRENCY_PRICE})\s+"
            rf"(?P<verb>add\s+karo|ऐड\s+करो|एड\s+करो|jodo|जोड़ो)$",
            "hi",
        ),
    ]:
        m = re.match(pattern, cleaned, re.I)
        if m:
            raw_item = " ".join(m.group("item").split())
            if re.search(r"[,;।|]|\b(?:and|aur)\b|और", raw_item, re.I):
                continue
            canonical = normalize_item_name(raw_item)
            if canonical and canonical.isascii():
                qty, unit = _resolve_qty_and_unit(m.group("qty"), m.group("unit"), canonical)
                price_str = m.groupdict().get("price") or m.groupdict().get("price2")
                price = float(price_str)
                if qty is not None and unit in {"kg", "L", "packets", "pieces"} and price > 0:
                    verb = m.group("verb")
                    detected_lang = ("en" if verb.casefold().startswith("new") else "hi") if lang is None else lang
                    return Decision(
                        detected_lang=detected_lang,
                        intent="INVENTORY_UPDATE",
                        items=[CommandItem(
                            action="CREATE_ITEM",
                            item_name=canonical,
                            quantity=qty,
                            unit=unit,
                            price_per_unit=price,
                            source_name=raw_item,
                            action_words=verb,
                            source_clause=norm,
                            quantity_words=f"{m.group('qty')} {m.group('unit')}",
                            price_words=price_str,
                        )],
                    )

    # 4 & 5. Single-item or multi-item ADD / SELL (deduct/subtract) stock commands
    item, lang = _parse_stock_clause(cleaned)
    if item is not None:
        return Decision(detected_lang=lang or "hi", intent="INVENTORY_UPDATE", items=[item])

    clauses = [
        p.strip()
        for p in re.split(r"[,;।|]+|\s+\b(?:and|aur)\b\s+|\s+(?:और|तथा|एवं)\s+", cleaned, flags=re.I)
        if p.strip()
    ]
    if len(clauses) >= 2:
        parsed_items = []
        langs = []
        for clause in clauses:
            c_item, c_lang = _parse_stock_clause(clause)
            if c_item is None:
                parsed_items = []
                break
            parsed_items.append(c_item)
            langs.append(c_lang)
        if parsed_items:
            detected_lang = "hi" if "hi" in langs else "en"
            return Decision(detected_lang=detected_lang, intent="INVENTORY_UPDATE", items=parsed_items)

    # 6. Rate / Price Update: "<item> rate/price <price>" or "<item> rate/price <price> karo"
    for pattern, lang in [
        (rf"^(?P<item>[A-Za-z][A-Za-z\s]{{0,30}}?)\s+(?:rate|price)\s+{_PRICE_TOKEN}$", "en"),
        (rf"^(?P<item>[^\d]+?)\s+(?:rate|price|रेट|प्राइस|दाम)\s+{_PRICE_TOKEN}\s+(?:karo|kar\s+do|करो|कर\s+दो)$", "hi"),
    ]:
        m = re.match(pattern, cleaned, re.I)
        if m:
            raw_item = " ".join(m.group("item").split())
            if re.match(r"^(?:add|sell|new|naya|remove)\b", raw_item, re.I) or re.search(r"\d", raw_item):
                continue
            canonical = normalize_item_name(raw_item)
            price = float(m.group("price"))
            if canonical and canonical.isascii() and price > 0:
                return Decision(
                    detected_lang=lang,
                    intent="INVENTORY_UPDATE",
                    items=[CommandItem(
                        action="UPDATE_PRICE",
                        item_name=canonical,
                        new_price=price,
                        source_name=raw_item,
                        source_clause=norm,
                        price_words=m.group("price"),
                    )],
                )

    return None


def run_ai_pipeline(transcript: str, shop_id: int):
    transcript = normalize_hindi_numbers(normalize_hindi_phonetics(transcript))
    inventory = read_inventory(shop_id)
    inventory_units = {row["item_name"]: row["unit"] for row in inventory}
    existing_items = list(inventory_units)

    decision = parse_fixed_command(transcript)
    used_fixed_parser = decision is not None
    if decision is None:
        if not client:
            raise RuntimeError("Configure GROQ_API_KEY to process commands.")
        completion = call_groq_chat([
            {"role": "system", "content": SYSTEM_PROMPT + "\nexisting_items = " + json.dumps(existing_items)},
            {"role": "user", "content": json.dumps({"inventory": inventory, "transcript": transcript})},
        ])
        decision = Decision.model_validate_json(extract_json_content(completion.choices[0].message.content or ""))

    exec_res = execute_decision(decision, transcript, existing_items, inventory_units, shop_id=shop_id)

    if exec_res.error_message:
        intent = "INCOMPLETE_INPUT" if ("nahi hai" in exec_res.error_message or "missing" in exec_res.error_message or "stock" in exec_res.error_message.lower()) else "NOISE_ERROR"
        reply = exec_res.error_message
        if not used_fixed_parser:
            reply = _localize_result(reply, transcript, decision.detected_lang)
        return dict(
            intent=intent,
            detected_lang=decision.detected_lang,
            reply_local=deduplicate_sentences(reply),
            chart_data=None,
            inventory=read_inventory(shop_id),
        )

    reply = exec_res.grounded_reply or decision.reply_local
    if not used_fixed_parser and exec_res.grounded_reply and reply != decision.reply_local:
        reply = _localize_result(reply, transcript, decision.detected_lang)
    reply = deduplicate_sentences(reply)
    chart_clean = [{"label": r["label"], "value": r["value"]} for r in exec_res.chart] if exec_res.chart else None

    return dict(
        intent=decision.intent,
        detected_lang=decision.detected_lang,
        reply_local=reply,
        chart_data=chart_clean,
        inventory=read_inventory(shop_id),
    )


def process_voice_command(audio_bytes: bytes, filename: str, content_type: str, shop_id: int) -> dict:
    """Transcribe audio with Groq Whisper (confidence gate + deduplication),
    run the AI pipeline, and generate gTTS audio."""
    if not client:
        raise RuntimeError("Configure GROQ_API_KEY to process voice commands.")

    # ---------------------------------------------------------
    # Layer 1: Whisper Confidence Gate & Deduplication
    # ---------------------------------------------------------
    transcription = client.audio.transcriptions.create(
        model="whisper-large-v3",
        file=(filename, audio_bytes, content_type),
        response_format="verbose_json",
        temperature=0.0,
        prompt=WHISPER_PROMPT,
    )

    if isinstance(transcription, dict):
        raw_transcript = transcription.get("text", "").strip()
        segments = transcription.get("segments", []) or []
    else:
        raw_transcript = getattr(transcription, "text", "").strip()
        segments = getattr(transcription, "segments", []) or []

    # Deduplicate repeated loops in Whisper transcript
    transcript = clean_transcript(raw_transcript)

    no_speech_probs = []
    for s in segments:
        p = s.get("no_speech_prob") if isinstance(s, dict) else getattr(s, "no_speech_prob", None)
        if p is not None:
            no_speech_probs.append(float(p))

    clean_text = re.sub(r"[^\w\s]", "", transcript.lower()).strip()

    # Check no_speech_prob > 0.65
    has_high_no_speech = False
    if no_speech_probs:
        avg_no_speech = sum(no_speech_probs) / len(no_speech_probs)
        if avg_no_speech > 0.65 or (len(no_speech_probs) == 1 and no_speech_probs[0] > 0.65):
            has_high_no_speech = True

    if not transcript or len(transcript) < 2 or clean_text in SILENCE_HALLUCINATIONS or has_high_no_speech:
        msg = "Awaaz clear nahi aayi, kripya mic ke paas bolkar dubara try karein."
        return dict(
            transcript=transcript if transcript else "",
            intent="NOISE_ERROR",
            detected_lang="hi",
            reply_local=msg,
            chart_data=None,
            inventory=read_inventory(shop_id),
            audio_base64=generate_tts_base64(msg, "hi"),
        )

    result = run_ai_pipeline(transcript, shop_id)
    result["reply_local"] = deduplicate_sentences(result["reply_local"])
    audio_b64 = generate_tts_base64(result["reply_local"], result["detected_lang"])
    return {**result, "transcript": transcript, "audio_base64": audio_b64}
