"""
brands_config.py — Shared brand + model list for RadarOne.ai
=============================================================
Single source of truth for brand/model extraction.
Imported by: embed_tweets.py, embed_videos.py, retag_brands.py

To add a new model: append to the relevant section below.
Keep longest variants BEFORE shorter ones when both exist
(e.g. "Scorpio-N" before "Scorpio") — BRANDS_SORTED handles
this automatically via sort by length descending.

Last updated: 2026-03-02
"""

BRANDS = [

    # ── OEM Brand names ──────────────────────────────────────────────────────
    "Maruti Suzuki", "Maruti", "Suzuki",
    "Mahindra",
    "Tata Motors", "Tata",
    "Hyundai",
    "Kia",
    "Toyota",
    "Honda",
    "MG Motor", "MG",
    "Jeep",
    "Skoda",
    "Volkswagen",
    "Renault",
    "Nissan",
    "Citroen",
    "BYD",
    "BMW",
    "Mercedes-Benz", "Mercedes",
    "Audi",
    "Volvo",
    "Lexus",
    "Ford",
    "Fiat",
    "Land Rover",
    "Jaguar",
    "Rolls-Royce", "Rolls Royce",
    "Isuzu",
    "Force Motors", "Force",
    "JSW MG",

    # ── 2-Wheeler OEM brands ──────────────────────────────────────────────────
    "Bajaj",
    "Hero MotoCorp", "Hero",
    "TVS",
    "Royal Enfield",
    "Yamaha",
    "KTM",
    "Ola Electric", "Ola",
    "Ather",
    "Revolt",
    "Bounce",
    "Chetak",  # Bajaj Chetak (kept here as it's a distinct EV brand identity)

    # ── Maruti Suzuki models ──────────────────────────────────────────────────
    "Alto K10",
    "S-Presso", "SPresso",
    "Celerio",
    "WagonR", "Wagon R",
    "Ignis",
    "Swift",
    "Baleno",
    "Dzire",
    "Fronx",
    "Brezza", "Vitara Brezza",
    "Grand Vitara",
    "Jimny",
    "Ertiga",
    "XL6",
    "Invicto",
    "Eeco",
    "Ciaz",           # Discontinued Mar 2025 — still discussed in comparisons

    # ── Mahindra models ──────────────────────────────────────────────────────
    "XUV 7XO", "XUV7XO",
    "XUV700", "XUV 700",
    "XUV 3XO", "XUV3XO",
    "XUV400", "XUV 400",
    "XUV300", "XUV 300",
    "Scorpio-N", "Scorpio N",
    "Scorpio Classic",
    "Scorpio",
    "Thar Roxx",
    "Thar",
    "Bolero Neo",
    "Bolero",
    "BE 6e", "BE6e",
    "BE 6", "BE6",
    "XEV 9e", "XEV9e",
    "Marazzo",
    "Alturas G4", "Alturas",
    "KUV100",

    # ── Tata Motors models ────────────────────────────────────────────────────
    "Sierra",
    "Curvv EV", "Curvv.ev",
    "Curvv",
    "Nexon EV", "Nexon.ev",
    "Nexon",
    "Punch EV", "Punch.ev",
    "Punch",
    "Harrier EV",
    "Harrier",
    "Safari",
    "Altroz",
    "Tiago EV", "Tiago.ev",
    "Tiago",
    "Tigor EV", "Tigor.ev",
    "Tigor",
    "Hexa",
    "Nano",           # Discontinued — iconic, still referenced

    # ── Hyundai models ────────────────────────────────────────────────────────
    "Creta EV",
    "Creta",
    "Venue",
    "Exter",
    "Alcazar",
    "Tucson",
    "Ioniq 6",
    "Ioniq 5",
    "Ioniq",
    "Verna",
    "Aura",
    "Grand i10 Nios",
    "Grand i10",
    "i20 N Line",
    "i20",
    "Kona EV", "Kona",

    # ── Toyota models ─────────────────────────────────────────────────────────
    "Innova Hycross",
    "Innova Crysta",
    "Innova",
    "Urban Cruiser Hyryder",
    "Urban Cruiser Taisor",
    "Urban Cruiser",
    "Hyryder",
    "Taisor",
    "Fortuner",
    "Glanza",
    "Rumion",
    "Hilux",
    "Camry",
    "Vellfire",
    "Land Cruiser",

    # ── Kia models ────────────────────────────────────────────────────────────
    "Seltos",
    "Syros",
    "Sonet",
    "Carens Clavis",
    "Carens EV",
    "Carens",
    "Carnival",
    "EV6",
    "EV9",

    # ── Skoda models ──────────────────────────────────────────────────────────
    "Kylaq",
    "Kushaq",
    "Slavia",
    "Kodiaq",
    "Octavia",
    "Superb",

    # ── Volkswagen models ─────────────────────────────────────────────────────
    "Virtus",
    "Taigun",
    "Tiguan",
    "Polo",
    "Vento",

    # ── MG models ─────────────────────────────────────────────────────────────
    "Windsor EV",
    "Windsor",
    "Hector Plus",
    "Hector",
    "ZS EV",
    "Astor",
    "Comet EV",
    "Comet",
    "Gloster",
    "M9",
    "Cyberster",

    # ── Honda models ──────────────────────────────────────────────────────────
    "Elevate",
    "City e:HEV", "City eHEV",
    "City",
    "Amaze",
    "Jazz",
    "Civic",
    "CR-V",

    # ── Jeep models ───────────────────────────────────────────────────────────
    "Compass",
    "Meridian",
    "Wrangler",
    "Grand Cherokee",

    # ── Renault models ────────────────────────────────────────────────────────
    "Kwid",
    "Kiger",
    "Duster",
    "Triber",

    # ── Nissan models ─────────────────────────────────────────────────────────
    "Magnite",

    # ── BYD models ────────────────────────────────────────────────────────────
    "BYD Seal",
    "BYD eMax",
    "Atto 3",

    # ── Citroen models ────────────────────────────────────────────────────────
    "Basalt",
    "C3",

    # ── Luxury / Import models ────────────────────────────────────────────────
    "GLC", "GLA", "GLE", "GLS",
    "EQS", "EQE",
    "E-Class", "S-Class", "C-Class",
    "3 Series", "5 Series", "7 Series",
    "X1", "X3", "X5", "X7",
    "iX", "i4",
    "Q3", "Q5", "Q7",
    "XC40", "XC60", "XC90",
    "C40 Recharge",
    "Defender",
    "Range Rover Evoque", "Range Rover",
    "Cullinan",
    "V-Cross",  # Isuzu D-Max V-Cross

    # ── 2-Wheeler models ──────────────────────────────────────────────────────
    "iQube",
    "Ola S1 Pro", "Ola S1",
    "Ather 450X", "Ather 450",
    "Bullet",
    "Meteor",
    "Classic 350",
    "Himalayan",
    "Hunter 350",
    "Guerrilla 450", "Guerrilla",
    "Pulsar",
    "Dominar",
    "Avenger",
    "Duke",
    "Apache",
    "Splendor",
    "FZ",
    "R15",
    "MT15",
    "Ntorq",
]

# Sort longest first — prevents "Scorpio" matching before "Scorpio-N"
BRANDS_SORTED = sorted(set(BRANDS), key=len, reverse=True)


def extract_brands(text: str) -> list:
    """Extract brand/model mentions from text (case-insensitive)."""
    text_lower = text.lower()
    return [b for b in BRANDS_SORTED if b.lower() in text_lower]