"""
cx_relevance.py — Real-time tweet relevance filter for RadarOne CX
===================================================================
Classifies every incoming tweet as RELEVANT or NOISE before any DB write
or OpenAI embedding call, saving storage and API cost.

Approach (3 tiers, all free/instant — no API calls):
  Tier 1: Language filter      — drop non-Indian-language tweets
  Tier 2: Source trust         — account timeline + replies always pass
  Tier 3: Context check        — generic keywords need India/auto signal

Noise → saved to cx/noise/noise_YYYY-MM-DD.jsonl for daily review.
Relevant → caller stores in NeonDB and queues for embedding.

Industry basis: Meltwater "Noise Reducer" + Sprinklr entity-aware filtering.
See docs/cx_data_quality_issues.md for full research context.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

# ── noise file ────────────────────────────────────────────────────────────────
NOISE_DIR = Path(__file__).parent / "noise"
NOISE_DIR.mkdir(exist_ok=True)

_noise_file  = None
_noise_date  = None


def _get_noise_file():
    global _noise_file, _noise_date
    today = datetime.now().strftime("%Y-%m-%d")
    if _noise_date != today or _noise_file is None or _noise_file.closed:
        if _noise_file and not _noise_file.closed:
            _noise_file.close()
        _noise_file = open(NOISE_DIR / f"noise_{today}.jsonl", "a", encoding="utf-8")
        _noise_date = today
    return _noise_file


def save_noise(row: dict, reason: str):
    """Append a filtered tweet to today's noise log. Never crashes — fire and forget."""
    entry = {
        "tweet_id":   row.get("tweet_id"),
        "author":     row.get("author"),
        "lang":       row.get("lang"),
        "keyword":    row.get("keyword"),
        "reason":     reason,
        "text":       (row.get("text") or "")[:280],
        "likes":      row.get("likes", 0),
        "retweets":   row.get("retweets", 0),
        "tweet_date": str(row.get("tweet_date", "")),
        "ts":         datetime.now(tz=timezone.utc).isoformat(),
    }
    try:
        f = _get_noise_file()
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        f.flush()
    except Exception:
        pass


# ── language allow-list ───────────────────────────────────────────────────────
# en=English, hi=Hindi, in=Indonesian (Twitter uses 'in' for Bahasa which
# also captures some Indian-language tweets), und=undetermined, qme=media/quote,
# gu=Gujarati, mr=Marathi, ta=Tamil, te=Telugu, kn=Kannada, ml=Malayalam
ALLOWED_LANGS = {
    "en", "hi", "in", "und", "qme",
    "gu", "mr", "ta", "te", "kn", "ml",
}

# ── keywords that need India/auto context to be relevant ─────────────────────
# These are model names / trim names / CX terms that also match unrelated
# global content heavily. Qualified keywords (e.g. "Hyundai India") are safe.
GENERIC_KEYWORDS = {
    # Car names that are common English or international words
    "Sierra", "Venue", "Punch", "Fearless", "Amaze", "Carnival",
    "Swift", "City", "Glanza", "Tigor", "Altroz", "Tiago",
    "Safari", "Harrier", "Creta", "Verna", "i20", "Tucson",
    "Sonet", "Carens", "Alcazar", "Exter", "Bolero",
    "Ertiga", "Fronx", "Jimny", "Brezza", "Dzire", "Wagon R",
    "Innova", "Fortuner", "Hyryder", "Invicto", "Alturas",
    "Astor", "Hector", "Kushaq", "Virtus", "Taigun",
    "Scorpio Classic", "ScorpioN",
    # Trim / tech terms (too generic globally)
    "Monte Carlo", "N Line", "X Line", "GT Line", "HTX+",
    "AMT", "CVT", "DCT", "Sportline", "Adventure edition",
    "Gold edition", "Fearless edition",
    # CX / ownership terms
    "waiting period", "range drop", "extended warranty",
    "dealer markup", "on-road price", "car finance India",
    "job card", "service quality", "software recall",
    "insurance forced", "warranty denied",
}

# ── India / auto context signals ──────────────────────────────────────────────
# If ANY of these appear in the tweet text, it is very likely an Indian
# auto discussion regardless of which generic keyword surfaced it.
INDIA_AUTO_TERMS = frozenset([
    # Geography
    "india", "indian", "delhi", "mumbai", "bangalore", "bengaluru",
    "pune", "chennai", "hyderabad", "kolkata", "noida", "gurugram",
    "gurgaon", "ahmedabad", "jaipur", "lucknow", "bhopal", "indore",
    "surat", "nagpur", "kochi", "patna", "chandigarh",
    # Indian price signals
    "₹", "rs.", "rs ", "lakh", " lac ", "crore", "inr",
    # OEM brand names (short forms that won't over-match)
    "hyundai", "tata ", "mahindra", " kia", "maruti", "suzuki",
    "toyota", " honda", "volkswagen", "skoda", " mg ", " bmw",
    " mercedes", "ather", "ola electric", "ola s1", " tvs",
    " bajaj", "hero motor", "renault", "citroen", "jeep india",
    # Clearly auto-intent words
    "test drive", "booking", "delivery", "showroom", "ex-showroom",
    "on-road", "variant", "top model", "base model", "waiting period",
    "car loan", " emi", "rto", "rc book", "registration",
    "bhp", "torque", "kmpl", "mileage", "fuel efficiency",
    "petrol", "diesel", " cng", " ev ", "electric vehicle", "hybrid",
    "ncap", "airbag", "adas", "sunroof", "panoramic",
    "price hike", "price cut", "launch price", "ex price",
    "ownership review", "long term",
    # Indian auto media handles / names
    "motorbeam", "rushlane", "cardekho", "carwale", "91wheels",
    "autocarindia", "zigwheels", "powerdrift", "motoring world",
    # SUV / segment terms used heavily in Indian auto
    " suv", "msuv", "compact suv", " mpv", "hatchback", "sedan",
    # Model codes that clearly indicate Indian auto
    "xuv", "nexon", "punch ev", "creta ev", "harrier ev",
    "scorpio n", "thar roxx", "grand vitara",
])


# ── main classifier ───────────────────────────────────────────────────────────

def classify(text: str, lang: str | None, keyword: str | None,
             source_type: str) -> tuple[bool, str]:
    """
    Classify a tweet as relevant or noise.

    Args:
        text        : raw tweet text
        lang        : Twitter lang code (e.g. 'en', 'es', 'hi')
        keyword     : the keyword that surfaced this tweet (or None)
        source_type : 'keyword_match' | 'account_timeline' | 'reply'

    Returns:
        (is_relevant: bool, reason: str)
        reason is logged to noise file or scheduler stats.
    """

    # ── Tier 0: Trusted sources — always relevant ──────────────────────────
    # Account timeline: curated 137 accounts — every post is signal
    # Replies: triggered by viral auto tweets — always relevant
    if source_type in ("account_timeline", "reply"):
        return True, "trusted_source"

    # ── Tier 0b: @handle keywords — Indian figures/brands ─────────────────
    # Tweets mentioning @nitin_gadkari, @anandmahindra, @HyundaiIndia etc.
    # are by definition India-relevant.
    if keyword and keyword.startswith("@"):
        # Still apply language filter to remove non-English spam
        lang_code = (lang or "").lower().strip()
        if lang_code and lang_code not in ALLOWED_LANGS:
            return False, f"lang={lang_code}"
        return True, "handle_keyword"

    # ── Tier 1: Language filter ────────────────────────────────────────────
    lang_code = (lang or "").lower().strip()
    if lang_code and lang_code not in ALLOWED_LANGS:
        return False, f"lang={lang_code}"

    # ── Tier 2: Qualified keywords — language check is sufficient ─────────
    # These keywords already contain brand/India qualifiers so they rarely
    # produce global noise. Examples: "Hyundai India", "Mahindra Electric",
    # "Nexon EV", "XUV700", "BE6e", "Creta EV", "Thar Roxx", etc.
    kw_lower = (keyword or "").lower()
    is_qualified = (
        " india" in kw_lower
        or "mahindra" in kw_lower
        or "tata " in kw_lower
        or "hyundai" in kw_lower
        or "maruti" in kw_lower
        or " honda" in kw_lower
        or "toyota" in kw_lower
        or "skoda" in kw_lower
        or "kia " in kw_lower
        or " mg " in kw_lower
        or "ather" in kw_lower
        or "ola " in kw_lower
        or "ev" in kw_lower          # Nexon EV, Punch EV, Creta EV …
        or "xuv" in kw_lower
        or "xev" in kw_lower
        or "thar" in kw_lower
        or "scorpio n" in kw_lower
        or "be6e" in kw_lower
        or "be 6e" in kw_lower
        or "syros" in kw_lower
        or "seltos" in kw_lower
        or "kylaq" in kw_lower
        or "grand vitara" in kw_lower
        or "byd" in kw_lower
        or "ioniq" in kw_lower
        or "kushaq" in kw_lower
        or "kylaq" in kw_lower
    )
    if is_qualified:
        return True, "qualified_keyword"

    # ── Tier 3: Generic keyword — need India/auto context ─────────────────
    if keyword in GENERIC_KEYWORDS:
        text_lower = text.lower()
        matched = next((t for t in INDIA_AUTO_TERMS if t in text_lower), None)
        if matched:
            return True, f"ctx:{matched.strip()}"
        return False, "no_india_auto_ctx"

    # ── Default: pass — keyword is specific enough ─────────────────────────
    return True, "ok"
