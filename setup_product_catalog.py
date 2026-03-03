"""
setup_product_catalog.py — Create & populate product_catalog table in NeonDB
=============================================================================
One-time setup script. Safe to re-run (uses ON CONFLICT DO UPDATE).

Usage:
    python3 setup_product_catalog.py          # create table + insert all products
    python3 setup_product_catalog.py --check  # just show row count
"""

import os
import sys
import json
import argparse
import psycopg2
import psycopg2.extras
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(dotenv_path=Path(__file__).parent / ".env")
DATABASE_URL = os.environ["DATABASE_URL"]

# ─────────────────────────────────────────────────────────────────────────────
# PRODUCT DATA
# Source: Indian auto vehicle database (compiled 2026-03)
# Fields: brand, model, segment, body_type, fuel, status,
#         price_min (₹ Lakh), price_max (₹ Lakh),
#         monthly_sales (est.), ncap_rating, competitors (list), notes
# ─────────────────────────────────────────────────────────────────────────────

PRODUCTS = [

    # ── MARUTI SUZUKI ─────────────────────────────────────────────────────────
    {"brand": "Maruti Suzuki", "model": "Alto K10",        "segment": "A-Entry Hatchback",   "body_type": "Hatchback",   "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 3.99,  "price_max": 5.96,  "monthly_sales": 13000, "ncap_rating": "2 Star (GNCAP)",   "competitors": ["Renault Kwid"],                                              "notes": "Strong rural demand; Flex Fuel version planned"},
    {"brand": "Maruti Suzuki", "model": "S-Presso",        "segment": "Micro Hatchback",     "body_type": "Hatchback",   "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 4.26,  "price_max": 6.12,  "monthly_sales": 3250,  "ncap_rating": "1 Star (GNCAP)",   "competitors": ["Renault Kwid"],                                              "notes": "Positions as Mini SUV; polarized design"},
    {"brand": "Maruti Suzuki", "model": "Celerio",         "segment": "A-High Hatchback",    "body_type": "Hatchback",   "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 5.37,  "price_max": 7.14,  "monthly_sales": 4000,  "ncap_rating": "Unrated",          "competitors": ["Tata Tiago"],                                                "notes": "Highest fuel efficiency; popular with aggregators"},
    {"brand": "Maruti Suzuki", "model": "WagonR",          "segment": "Tallboy Hatchback",   "body_type": "Hatchback",   "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 5.54,  "price_max": 7.42,  "monthly_sales": 17500, "ncap_rating": "1 Star (GNCAP)",   "competitors": ["Tata Tiago"],                                                "notes": "Consistent top-3 seller Pan-India"},
    {"brand": "Maruti Suzuki", "model": "Ignis",           "segment": "B-Compact Hatchback", "body_type": "Hatchback",   "fuel": "Petrol",             "status": "Active",       "price_min": 5.84,  "price_max": 8.25,  "monthly_sales": 2750,  "ncap_rating": "1 Star (GNCAP)",   "competitors": ["Tata Punch"],                                                "notes": "Nexa entry model; struggling against micro-SUVs"},
    {"brand": "Maruti Suzuki", "model": "Swift",           "segment": "B-Hatchback",         "body_type": "Hatchback",   "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.49,  "price_max": 9.64,  "monthly_sales": 19000, "ncap_rating": "4 Star (BNCAP)",   "competitors": ["Hyundai Grand i10 Nios"],                                    "notes": "New Gen 2024; 3-cyl efficiency focus"},
    {"brand": "Maruti Suzuki", "model": "Baleno",          "segment": "B+ Premium Hatchback","body_type": "Hatchback",   "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.66,  "price_max": 9.88,  "monthly_sales": 17000, "ncap_rating": "4 Star (BNCAP)",   "competitors": ["Hyundai i20"],                                               "notes": "Best-selling Nexa car; high tech adoption"},
    {"brand": "Maruti Suzuki", "model": "Dzire",           "segment": "C-Sedan",             "body_type": "Sedan",       "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.79,  "price_max": 10.14, "monthly_sales": 20500, "ncap_rating": "5 Star (BNCAP)",   "competitors": ["Honda Amaze"],                                               "notes": "2025 best seller; first 5-star Maruti sedan"},
    {"brand": "Maruti Suzuki", "model": "Fronx",           "segment": "B-SUV",               "body_type": "SUV",         "fuel": "Petrol/Turbo/CNG",   "status": "Active",       "price_min": 7.51,  "price_max": 13.04, "monthly_sales": 15000, "ncap_rating": "4 Star (BNCAP)",   "competitors": ["Tata Nexon"],                                                "notes": "Fastest to 100k sales; revived Boosterjet engine"},
    {"brand": "Maruti Suzuki", "model": "Brezza",          "segment": "C-SUV",               "body_type": "SUV",         "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 8.34,  "price_max": 14.14, "monthly_sales": 16000, "ncap_rating": "5 Star (Expected)","competitors": ["Tata Nexon"],                                                "notes": "Retains boxy appeal; strong CNG demand"},
    {"brand": "Maruti Suzuki", "model": "Grand Vitara",    "segment": "Mid-Size SUV",        "body_type": "SUV",         "fuel": "Mild/Strong Hybrid", "status": "Active",       "price_min": 10.99, "price_max": 19.99, "monthly_sales": 11000, "ncap_rating": "4 Star (BNCAP)",   "competitors": ["Hyundai Creta", "Kia Seltos"],                               "notes": "Only AWD in segment; Hybrid tech is key USP"},
    {"brand": "Maruti Suzuki", "model": "Jimny",           "segment": "Lifestyle SUV",       "body_type": "SUV",         "fuel": "Petrol",             "status": "Active",       "price_min": 12.74, "price_max": 14.95, "monthly_sales": 2250,  "ncap_rating": "Unrated",          "competitors": ["Mahindra Thar"],                                             "notes": "Niche off-roader; heavy discounts to clear stock"},
    {"brand": "Maruti Suzuki", "model": "Ertiga",          "segment": "MPV",                 "body_type": "MPV",         "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 8.69,  "price_max": 13.03, "monthly_sales": 17000, "ncap_rating": "1 Star (GNCAP)",   "competitors": ["Kia Carens"],                                                "notes": "Dominant MPV; waitlists persist for CNG"},
    {"brand": "Maruti Suzuki", "model": "XL6",             "segment": "Premium MPV",         "body_type": "MPV",         "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 11.61, "price_max": 14.77, "monthly_sales": 4250,  "ncap_rating": "Unrated",          "competitors": ["Kia Carens"],                                                "notes": "Nexa MPV; Captain seats are major selling point"},
    {"brand": "Maruti Suzuki", "model": "Invicto",         "segment": "Premium MPV",         "body_type": "MPV",         "fuel": "Hybrid",             "status": "Active",       "price_min": 25.21, "price_max": 28.92, "monthly_sales": 650,   "ncap_rating": "5 Star (BNCAP)",   "competitors": ["Toyota Innova Hycross"],                                     "notes": "Rebadged Hycross; supply constrained by Toyota"},
    {"brand": "Maruti Suzuki", "model": "Eeco",            "segment": "Van",                 "body_type": "Van",         "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 5.32,  "price_max": 6.58,  "monthly_sales": 12000, "ncap_rating": "Unrated",          "competitors": [],                                                            "notes": "Monopoly in van segment; essential for rural economy"},
    {"brand": "Maruti Suzuki", "model": "Ciaz",            "segment": "C-Sedan",             "body_type": "Sedan",       "fuel": "Petrol",             "status": "Discontinued", "price_min": 9.40,  "price_max": 12.29, "monthly_sales": 0,     "ncap_rating": "4 Star (ASEAN)",   "competitors": ["Honda City"],                                                "notes": "Discontinued Mar 2025; victim of SUV trend"},

    # ── MAHINDRA ─────────────────────────────────────────────────────────────
    {"brand": "Mahindra", "model": "XUV 7XO",       "segment": "D-Segment SUV",   "body_type": "Monocoque SUV","fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 13.66, "price_max": 26.99, "monthly_sales": 8250,  "ncap_rating": "5 Star (GNCAP)", "competitors": ["Tata Safari", "MG Hector"],                                 "notes": "Segment leader in tech; high waitlist for AX7L"},
    {"brand": "Mahindra", "model": "Scorpio-N",      "segment": "D-Segment SUV",   "body_type": "Ladder SUV",  "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 13.20, "price_max": 24.50, "monthly_sales": 10000, "ncap_rating": "5 Star (GNCAP)", "competitors": ["Tata Safari", "Toyota Innova"],                             "notes": "Big Daddy; high demand for Z8 diesel AT"},
    {"brand": "Mahindra", "model": "Scorpio Classic","segment": "D-Segment SUV",   "body_type": "Ladder SUV",  "fuel": "Diesel",             "status": "Active",       "price_min": 12.98, "price_max": 16.81, "monthly_sales": 5500,  "ncap_rating": "Unrated",        "competitors": ["Force Trax"],                                               "notes": "Political/fleet favorite; huge rural equity"},
    {"brand": "Mahindra", "model": "Thar Roxx",      "segment": "Lifestyle SUV",   "body_type": "Off-road SUV","fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 12.25, "price_max": 22.49, "monthly_sales": 6500,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["Hyundai Creta", "Maruti Jimny"],                            "notes": "Family-friendly off-roader; massive bookings"},
    {"brand": "Mahindra", "model": "Thar",           "segment": "Lifestyle SUV",   "body_type": "Off-road SUV","fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 9.99,  "price_max": 17.60, "monthly_sales": 3250,  "ncap_rating": "4 Star (GNCAP)", "competitors": ["Maruti Jimny", "Force Gurkha"],                             "notes": "Lifestyle icon; sales settling after Roxx launch"},
    {"brand": "Mahindra", "model": "XUV 3XO",        "segment": "Compact SUV",     "body_type": "Compact SUV", "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 7.28,  "price_max": 15.49, "monthly_sales": 8700,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["Tata Nexon", "Maruti Brezza"],                              "notes": "Best-in-class performance; panoramic sunroof"},
    {"brand": "Mahindra", "model": "Bolero",         "segment": "C-Segment UV",    "body_type": "UV",          "fuel": "Diesel",             "status": "Active",       "price_min": 7.99,  "price_max": 11.00, "monthly_sales": 4750,  "ncap_rating": "Unrated",        "competitors": ["Force Trax"],                                               "notes": "Lifetime >1.4M units; Rural king"},
    {"brand": "Mahindra", "model": "Bolero Neo",     "segment": "Compact SUV",     "body_type": "Compact SUV", "fuel": "Diesel",             "status": "Active",       "price_min": 8.49,  "price_max": 11.50, "monthly_sales": 3750,  "ncap_rating": "1 Star (GNCAP)", "competitors": ["Kia Sonet", "Nissan Magnite"],                              "notes": "Rebadged TUV300; rugged RWD compact option"},
    {"brand": "Mahindra", "model": "BE 6",           "segment": "Mid-Size EV SUV", "body_type": "EV Coupe SUV","fuel": "Electric",           "status": "Active",       "price_min": 18.90, "price_max": 26.90, "monthly_sales": 1350,  "ncap_rating": "TBD",            "competitors": ["Tata Curvv EV", "MG ZS EV"],                               "notes": "Born Electric platform; sporty coupe design"},
    {"brand": "Mahindra", "model": "XEV 9e",         "segment": "Premium EV SUV",  "body_type": "EV SUV",      "fuel": "Electric",           "status": "Active",       "price_min": 21.90, "price_max": 30.50, "monthly_sales": 400,   "ncap_rating": "TBD",            "competitors": ["Tata Harrier EV", "BYD Atto 3"],                            "notes": "Triple screen dash; luxury flagship EV"},
    {"brand": "Mahindra", "model": "XUV400 EV",      "segment": "Compact EV SUV",  "body_type": "EV SUV",      "fuel": "Electric",           "status": "Active",       "price_min": 15.49, "price_max": 19.39, "monthly_sales": 275,   "ncap_rating": "5 Star (BNCAP)", "competitors": ["Tata Nexon EV"],                                            "notes": "Fleet popular; awaiting BE platform replacement"},
    {"brand": "Mahindra", "model": "Marazzo",        "segment": "MPV",             "body_type": "MPV",         "fuel": "Diesel",             "status": "Discontinued", "price_min": 0,     "price_max": 0,     "monthly_sales": 0,     "ncap_rating": "4 Star (GNCAP)", "competitors": ["Toyota Innova Crysta"],                                     "notes": "Lifetime ~45,000 (2018-2024); engineering marvel, sales flop"},

    # ── TATA MOTORS ───────────────────────────────────────────────────────────
    {"brand": "Tata",     "model": "Sierra",        "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Petrol/Diesel/EV",   "status": "Upcoming",     "price_min": 12.00, "price_max": 25.00, "monthly_sales": 0,     "ncap_rating": "5 Star (Expected)","competitors": ["Hyundai Creta", "Mahindra Scorpio-N"],                      "notes": "Iconic revival; lounge seating; flagship EV"},
    {"brand": "Tata",     "model": "Curvv",         "segment": "SUV-Coupe",       "body_type": "Coupe SUV",   "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 10.00, "price_max": 19.00, "monthly_sales": 1094,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["Citroen Basalt", "Hyundai Creta"],                          "notes": "First mass-market SUV Coupe"},
    {"brand": "Tata",     "model": "Curvv EV",      "segment": "EV SUV-Coupe",    "body_type": "EV Coupe SUV","fuel": "Electric",           "status": "Active",       "price_min": 17.49, "price_max": 21.99, "monthly_sales": 1200,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["MG ZS EV"],                                                 "notes": "Acti.ev architecture debut"},
    {"brand": "Tata",     "model": "Nexon",         "segment": "Compact SUV",     "body_type": "SUV",         "fuel": "Petrol/Diesel/CNG",  "status": "Active",       "price_min": 8.00,  "price_max": 15.80, "monthly_sales": 22434, "ncap_rating": "5 Star (GNCAP)", "competitors": ["Maruti Brezza", "Hyundai Venue"],                           "notes": "India's first 5-star car; national best seller"},
    {"brand": "Tata",     "model": "Nexon EV",      "segment": "Compact EV SUV",  "body_type": "EV SUV",      "fuel": "Electric",           "status": "Active",       "price_min": 12.49, "price_max": 17.19, "monthly_sales": 3000,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["Mahindra XUV400 EV"],                                       "notes": "Volume driver for EV sector"},
    {"brand": "Tata",     "model": "Punch",         "segment": "Micro SUV",       "body_type": "SUV",         "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.13,  "price_max": 10.20, "monthly_sales": 18753, "ncap_rating": "5 Star (GNCAP)", "competitors": ["Hyundai Exter", "Citroen C3"],                              "notes": "High ground clearance hit; strong Tier 2/3"},
    {"brand": "Tata",     "model": "Punch EV",      "segment": "Micro EV SUV",    "body_type": "EV SUV",      "fuel": "Electric",           "status": "Active",       "price_min": 10.99, "price_max": 15.49, "monthly_sales": 1500,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["MG Comet EV"],                                              "notes": "Built on Acti.ev platform; frunk storage"},
    {"brand": "Tata",     "model": "Harrier",       "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Diesel/EV",          "status": "Active",       "price_min": 15.49, "price_max": 26.44, "monthly_sales": 3771,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["Mahindra XUV700", "MG Hector"],                            "notes": "Land Rover D8 derivative; ADAS L2+"},
    {"brand": "Tata",     "model": "Safari",        "segment": "Full-Size SUV",   "body_type": "SUV",         "fuel": "Diesel",             "status": "Active",       "price_min": 16.19, "price_max": 27.34, "monthly_sales": 1895,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["Toyota Innova", "Mahindra XUV700"],                        "notes": "Flagship 3-row SUV"},
    {"brand": "Tata",     "model": "Altroz",        "segment": "Premium Hatchback","body_type": "Hatchback",  "fuel": "Petrol/Diesel/CNG",  "status": "Active",       "price_min": 6.65,  "price_max": 10.80, "monthly_sales": 3013,  "ncap_rating": "5 Star (GNCAP)", "competitors": ["Maruti Baleno", "Hyundai i20"],                             "notes": "Only diesel hatch left in India"},
    {"brand": "Tata",     "model": "Tiago",         "segment": "Entry Hatchback", "body_type": "Hatchback",   "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 5.65,  "price_max": 8.90,  "monthly_sales": 5988,  "ncap_rating": "4 Star (GNCAP)", "competitors": ["Maruti WagonR", "Maruti Swift"],                           "notes": "4-star safety USP for entry segment"},
    {"brand": "Tata",     "model": "Tiago EV",      "segment": "Entry EV",        "body_type": "EV Hatchback","fuel": "Electric",           "status": "Active",       "price_min": 7.99,  "price_max": 11.89, "monthly_sales": 800,   "ncap_rating": "4 Star (GNCAP)", "competitors": ["MG Comet EV"],                                              "notes": "Most affordable 4-door EV"},
    {"brand": "Tata",     "model": "Tigor",         "segment": "Compact Sedan",   "body_type": "Sedan",       "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.30,  "price_max": 9.55,  "monthly_sales": 488,   "ncap_rating": "4 Star (GNCAP)", "competitors": ["Maruti Dzire", "Hyundai Aura"],                            "notes": "Strong in commercial/fleet"},
    {"brand": "Tata",     "model": "Tigor EV",      "segment": "Electric Sedan",  "body_type": "EV Sedan",    "fuel": "Electric",           "status": "Active",       "price_min": 12.49, "price_max": 13.75, "monthly_sales": 500,   "ncap_rating": "4 Star (GNCAP)", "competitors": ["Maruti Dzire CNG"],                                        "notes": "Electric taxi dominance (Xpres-T fleet)"},

    # ── HYUNDAI ───────────────────────────────────────────────────────────────
    {"brand": "Hyundai", "model": "Creta",          "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 11.00, "price_max": 20.30, "monthly_sales": 16500, "ncap_rating": "5 Star (BNCAP)", "competitors": ["Kia Seltos", "Maruti Grand Vitara", "Honda Elevate"],       "notes": "Segment leader; highest volume generator"},
    {"brand": "Hyundai", "model": "Creta EV",       "segment": "Mid-Size EV SUV", "body_type": "EV SUV",      "fuel": "Electric",           "status": "Active",       "price_min": 18.00, "price_max": 26.00, "monthly_sales": 1200,  "ncap_rating": "TBD",            "competitors": ["Tata Curvv EV", "MG ZS EV", "Mahindra BE 6"],             "notes": "Strategic entry into mass EV volume"},
    {"brand": "Hyundai", "model": "Venue",          "segment": "Compact SUV",     "body_type": "SUV",         "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 7.94,  "price_max": 13.48, "monthly_sales": 10500, "ncap_rating": "4 Star (GNCAP)", "competitors": ["Maruti Brezza", "Tata Nexon", "Kia Sonet"],                "notes": "High volume; fierce competition"},
    {"brand": "Hyundai", "model": "Exter",          "segment": "Micro SUV",       "body_type": "SUV",         "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.13,  "price_max": 10.43, "monthly_sales": 6800,  "ncap_rating": "TBD",            "competitors": ["Tata Punch", "Maruti Fronx", "Maruti Ignis"],              "notes": "Strong micro-SUV contender; CNG popular"},
    {"brand": "Hyundai", "model": "Alcazar",        "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 16.77, "price_max": 21.28, "monthly_sales": 2100,  "ncap_rating": "TBD",            "competitors": ["Tata Safari", "Mahindra XUV700", "Kia Carens"],           "notes": "Premium 3-row option; fleet & family mix"},
    {"brand": "Hyundai", "model": "Tucson",         "segment": "Premium SUV",     "body_type": "SUV",         "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 29.02, "price_max": 35.94, "monthly_sales": 150,   "ncap_rating": "5 Star (BNCAP)", "competitors": ["Skoda Kodiaq", "Jeep Meridian", "VW Tiguan"],             "notes": "Flagship ICE; low volume; high tech"},
    {"brand": "Hyundai", "model": "Ioniq 5",        "segment": "Premium EV",      "body_type": "EV Crossover","fuel": "Electric",           "status": "Active",       "price_min": 46.05, "price_max": 46.05, "monthly_sales": 45,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Kia EV6", "Volvo XC40 Recharge"],                         "notes": "Brand halo; CKD assembly success"},
    {"brand": "Hyundai", "model": "Verna",          "segment": "Mid-Sedan",       "body_type": "Sedan",       "fuel": "Petrol",             "status": "Active",       "price_min": 11.00, "price_max": 17.42, "monthly_sales": 1800,  "ncap_rating": "5 Star (GNCAP)", "competitors": ["Honda City", "Skoda Slavia", "VW Virtus"],                "notes": "Performance leader in segment"},
    {"brand": "Hyundai", "model": "Aura",           "segment": "Compact Sedan",   "body_type": "Sedan",       "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.49,  "price_max": 9.05,  "monthly_sales": 4200,  "ncap_rating": "2 Star (GNCAP)", "competitors": ["Maruti Dzire", "Tata Tigor"],                              "notes": "Fleet heavy; CNG drives volumes"},
    {"brand": "Hyundai", "model": "Grand i10 Nios", "segment": "Compact Hatchback","body_type": "Hatchback",  "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 5.92,  "price_max": 8.56,  "monthly_sales": 5100,  "ncap_rating": "2 Star (GNCAP)", "competitors": ["Maruti Swift", "Tata Tiago", "Maruti Ignis"],             "notes": "Entry-level volume driver; family focus"},
    {"brand": "Hyundai", "model": "i20",            "segment": "Premium Hatchback","body_type": "Hatchback",  "fuel": "Petrol",             "status": "Active",       "price_min": 7.04,  "price_max": 12.52, "monthly_sales": 5800,  "ncap_rating": "3 Star (GNCAP)", "competitors": ["Maruti Baleno", "Tata Altroz"],                           "notes": "Premium features; N Line for enthusiasts"},

    # ── TOYOTA ────────────────────────────────────────────────────────────────
    {"brand": "Toyota", "model": "Innova Hycross",        "segment": "Premium MPV",     "body_type": "Monocoque MPV","fuel": "Petrol/Strong Hybrid","status": "Active",      "price_min": 19.77, "price_max": 30.98, "monthly_sales": 9295,  "ncap_rating": "5 Star (BNCAP)", "competitors": ["Mahindra XUV700", "Tata Safari", "MG Hector Plus"],       "notes": "First TNGA MPV in India; FWD flat floor"},
    {"brand": "Toyota", "model": "Innova Crysta",         "segment": "Premium MPV",     "body_type": "Ladder MPV",  "fuel": "Diesel",             "status": "Active",       "price_min": 19.99, "price_max": 26.30, "monthly_sales": 2500,  "ncap_rating": "5 Star (ASEAN)", "competitors": ["Kia Carens"],                                               "notes": "Retained post-Hycross for diesel/fleet demand"},
    {"brand": "Toyota", "model": "Urban Cruiser Hyryder", "segment": "Mid-Size SUV",   "body_type": "SUV",         "fuel": "Petrol/Strong Hybrid","status": "Active",      "price_min": 11.14, "price_max": 20.19, "monthly_sales": 7393,  "ncap_rating": "4 Star (GNCAP)", "competitors": ["Hyundai Creta", "Kia Seltos", "Maruti Grand Vitara"],     "notes": "First mass-market strong hybrid SUV; AWD available"},
    {"brand": "Toyota", "model": "Urban Cruiser Taisor",  "segment": "Compact Crossover","body_type": "Crossover",  "fuel": "Petrol/Turbo",       "status": "Active",       "price_min": 7.74,  "price_max": 13.04, "monthly_sales": 3177,  "ncap_rating": "Unrated",        "competitors": ["Maruti Fronx", "Tata Nexon", "Kia Sonet"],                "notes": "Rebadged Fronx; fastest growing model late 2025"},
    {"brand": "Toyota", "model": "Fortuner",              "segment": "Full-Size SUV",   "body_type": "Ladder SUV",  "fuel": "Diesel/Petrol",      "status": "Active",       "price_min": 33.43, "price_max": 51.44, "monthly_sales": 2676,  "ncap_rating": "5 Star (ASEAN)", "competitors": ["MG Gloster", "Jeep Meridian"],                             "notes": "Segment monopolist ~75% share; 3L cumulative sales 2025"},
    {"brand": "Toyota", "model": "Glanza",                "segment": "Premium Hatchback","body_type": "Hatchback",  "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 6.86,  "price_max": 10.00, "monthly_sales": 5032,  "ncap_rating": "Unrated",        "competitors": ["Maruti Baleno", "Hyundai i20", "Tata Altroz"],            "notes": "Rebadged Baleno; high dealer profitability"},
    {"brand": "Toyota", "model": "Rumion",                "segment": "Compact MPV",     "body_type": "MPV",         "fuel": "Petrol/CNG",         "status": "Active",       "price_min": 10.44, "price_max": 13.73, "monthly_sales": 1818,  "ncap_rating": "3 Star (GNCAP)", "competitors": ["Maruti Ertiga", "Kia Carens"],                             "notes": "Rebadged Ertiga; supply constrained by Maruti allocation"},
    {"brand": "Toyota", "model": "Hilux",                 "segment": "Lifestyle Pickup","body_type": "Pickup Truck","fuel": "Diesel",             "status": "Active",       "price_min": 30.40, "price_max": 37.90, "monthly_sales": 331,   "ncap_rating": "5 Star (ASEAN)", "competitors": ["Isuzu V-Cross"],                                            "notes": "Shared platform with Fortuner; gaining lifestyle traction"},
    {"brand": "Toyota", "model": "Camry",                 "segment": "Executive Sedan", "body_type": "Sedan",       "fuel": "Strong Hybrid",      "status": "Active",       "price_min": 46.17, "price_max": 46.17, "monthly_sales": 222,   "ncap_rating": "5 Star (ASEAN)", "competitors": ["BYD Seal"],                                                "notes": "Only strong hybrid sedan in segment"},
    {"brand": "Toyota", "model": "Vellfire",              "segment": "Luxury MPV",      "body_type": "MPV",         "fuel": "Strong Hybrid",      "status": "Active",       "price_min": 122.00,"price_max": 132.00,"monthly_sales": 86,    "ncap_rating": "5 Star (JNCAP)", "competitors": ["Mercedes V-Class", "Kia Carnival"],                       "notes": "Boardroom on wheels; CBU high import content"},

    # ── KIA ───────────────────────────────────────────────────────────────────
    {"brand": "Kia", "model": "Seltos",        "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 10.99, "price_max": 20.50, "monthly_sales": 6305,  "ncap_rating": "3 Star (GNCAP)", "competitors": ["Hyundai Creta", "Maruti Grand Vitara", "Toyota Hyryder"],  "notes": "Segment benchmark; new gen coming 2026"},
    {"brand": "Kia", "model": "Syros",         "segment": "Compact SUV",     "body_type": "Tall-Boy SUV","fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 8.67,  "price_max": 15.94, "monthly_sales": 544,   "ncap_rating": "5 Star (BNCAP)", "competitors": ["Tata Nexon", "Mahindra XUV 3XO"],                         "notes": "Lounge seating concept; highest boot space in segment"},
    {"brand": "Kia", "model": "Sonet",         "segment": "Compact SUV",     "body_type": "Sub-4m SUV",  "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 7.99,  "price_max": 15.63, "monthly_sales": 12051, "ncap_rating": "3 Star (GNCAP)", "competitors": ["Tata Nexon", "Maruti Brezza", "Hyundai Venue"],           "notes": "Volume driver; strong diesel demand in Tier-2/3"},
    {"brand": "Kia", "model": "Carens",        "segment": "MPV",             "body_type": "MPV",         "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 10.99, "price_max": 19.99, "monthly_sales": 6530,  "ncap_rating": "3 Star (GNCAP)", "competitors": ["Maruti XL6", "Toyota Rumion", "Maruti Ertiga"],          "notes": "Strong family buyer preference; high petrol-auto mix"},
    {"brand": "Kia", "model": "Carens Clavis", "segment": "Lifestyle MPV",   "body_type": "Crossover MPV","fuel": "Petrol/Diesel",     "status": "Active",       "price_min": 11.08, "price_max": 21.49, "monthly_sales": 2000,  "ncap_rating": "TBD",            "competitors": ["Mahindra XUV700", "Tata Safari"],                         "notes": "Rugged derivative of Carens; targets SUV upgraders"},
    {"brand": "Kia", "model": "Carens EV",     "segment": "Electric MPV",    "body_type": "EV MPV",      "fuel": "Electric",           "status": "Active",       "price_min": 17.99, "price_max": 24.49, "monthly_sales": 200,   "ncap_rating": "TBD",            "competitors": ["BYD eMax 7", "Tata Curvv EV"],                           "notes": "First mass-market 7-seater EV"},
    {"brand": "Kia", "model": "Carnival",      "segment": "Luxury MPV",      "body_type": "Large MPV",   "fuel": "Diesel",             "status": "Active",       "price_min": 63.91, "price_max": 63.91, "monthly_sales": 58,    "ncap_rating": "5 Star (ANCAP)", "competitors": ["Toyota Vellfire", "Toyota Innova Hycross"],              "notes": "Limousine positioning; 1-year waiting period"},
    {"brand": "Kia", "model": "EV6",           "segment": "Premium EV",      "body_type": "EV Crossover","fuel": "Electric",           "status": "Active",       "price_min": 65.96, "price_max": 65.96, "monthly_sales": 25,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Hyundai Ioniq 5", "Volvo C40 Recharge"],                "notes": "Brand halo; 800V fast charging"},
    {"brand": "Kia", "model": "EV9",           "segment": "Luxury EV SUV",   "body_type": "Large EV SUV","fuel": "Electric",           "status": "Active",       "price_min": 129.00,"price_max": 129.00,"monthly_sales": 1,     "ncap_rating": "5 Star (Euro NCAP)","competitors": ["BMW iX", "Audi Q8 e-tron"],                             "notes": "Flagship tech demonstrator; massive road presence"},

    # ── SKODA ─────────────────────────────────────────────────────────────────
    {"brand": "Skoda", "model": "Kylaq",   "segment": "B-Compact SUV",  "body_type": "Compact SUV", "fuel": "Petrol",             "status": "Active",       "price_min": 7.59,  "price_max": 12.99, "monthly_sales": 3850,  "ncap_rating": "5 Star (Expected)","competitors": ["Maruti Brezza", "Tata Nexon", "Hyundai Venue"],         "notes": "Game changer; >43k sold in debut year"},
    {"brand": "Skoda", "model": "Kushaq",  "segment": "C-Mid SUV",      "body_type": "SUV",         "fuel": "Petrol",             "status": "Active",       "price_min": 10.89, "price_max": 18.79, "monthly_sales": 1200,  "ncap_rating": "5 Star (GNCAP)", "competitors": ["Hyundai Creta", "Kia Seltos"],                           "notes": "Performance focus; Monte Carlo trim popular"},
    {"brand": "Skoda", "model": "Slavia",  "segment": "C-Sedan",        "body_type": "Sedan",       "fuel": "Petrol",             "status": "Active",       "price_min": 10.69, "price_max": 18.68, "monthly_sales": 1120,  "ncap_rating": "5 Star (GNCAP)", "competitors": ["VW Virtus", "Hyundai Verna", "Honda City"],             "notes": "Replaced Rapid; higher price point"},
    {"brand": "Skoda", "model": "Kodiaq",  "segment": "D-Full SUV",     "body_type": "Full SUV",    "fuel": "Petrol",             "status": "Active",       "price_min": 39.99, "price_max": 45.96, "monthly_sales": 153,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Toyota Fortuner", "MG Gloster"],                       "notes": "Supply constrained CKD; premium flagship"},
    {"brand": "Skoda", "model": "Octavia", "segment": "D-Executive Sedan","body_type": "Sedan",      "fuel": "Petrol/Diesel",      "status": "Discontinued", "price_min": 27.00, "price_max": 30.00, "monthly_sales": 0,     "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Honda Civic"],                                         "notes": "Discontinued 2023; >1L lifetime sales; enthusiast favourite"},
    {"brand": "Skoda", "model": "Superb",  "segment": "Luxury Sedan",   "body_type": "Sedan",       "fuel": "Petrol",             "status": "Active",       "price_min": 54.00, "price_max": 54.00, "monthly_sales": 45,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Toyota Camry"],                                        "notes": "Re-launched as CBU; limo comfort"},

    # ── VOLKSWAGEN ────────────────────────────────────────────────────────────
    {"brand": "Volkswagen", "model": "Virtus",  "segment": "C-Sedan",    "body_type": "Sedan",       "fuel": "Petrol",             "status": "Active",       "price_min": 10.49, "price_max": 19.15, "monthly_sales": 2225,  "ncap_rating": "5 Star (GNCAP)", "competitors": ["Skoda Slavia", "Hyundai Verna", "Honda City"],          "notes": "Segment leader; 60 units/day sales"},
    {"brand": "Volkswagen", "model": "Taigun",  "segment": "C-Mid SUV",  "body_type": "SUV",         "fuel": "Petrol",             "status": "Active",       "price_min": 10.58, "price_max": 19.19, "monthly_sales": 1077,  "ncap_rating": "5 Star (GNCAP)", "competitors": ["Skoda Kushaq", "Hyundai Creta"],                       "notes": "Export hub (T-Cross); GT Line popular"},
    {"brand": "Volkswagen", "model": "Tiguan",  "segment": "D-Premium SUV","body_type": "SUV",        "fuel": "Petrol",             "status": "Active",       "price_min": 35.17, "price_max": 38.60, "monthly_sales": 38,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Skoda Kodiaq", "Hyundai Tucson"],                      "notes": "Niche premium; 5-seater only"},
    {"brand": "Volkswagen", "model": "Polo",    "segment": "B-Hatchback", "body_type": "Hatchback",   "fuel": "Petrol",             "status": "Discontinued", "price_min": 5.80,  "price_max": 10.25, "monthly_sales": 0,     "ncap_rating": "4 Star (GNCAP)", "competitors": ["Maruti Swift"],                                        "notes": "Discontinued 2022; >2.5L sold; legend"},

    # ── MG MOTOR ─────────────────────────────────────────────────────────────
    {"brand": "MG",   "model": "Windsor EV",   "segment": "C-Crossover EV", "body_type": "EV Crossover","fuel": "Electric",          "status": "Active",       "price_min": 9.99,  "price_max": 15.49, "monthly_sales": 4250,  "ncap_rating": "TBD",            "competitors": ["Tata Nexon EV", "Tata Curvv EV"],                        "notes": "Best seller 2025; BaaS (Battery as a Service) model"},
    {"brand": "MG",   "model": "Hector",       "segment": "D-Mid SUV",      "body_type": "SUV",         "fuel": "Petrol/Diesel",     "status": "Active",       "price_min": 11.99, "price_max": 22.20, "monthly_sales": 1350,  "ncap_rating": "TBD",            "competitors": ["Mahindra XUV700", "Tata Harrier"],                       "notes": "Volume stabilizer; fleet friendly"},
    {"brand": "MG",   "model": "Hector Plus",  "segment": "D-Mid SUV 6/7s","body_type": "SUV",         "fuel": "Petrol/Diesel",     "status": "Active",       "price_min": 17.29, "price_max": 22.50, "monthly_sales": 900,   "ncap_rating": "TBD",            "competitors": ["Tata Safari", "Hyundai Alcazar"],                        "notes": "Family choice; captain seats"},
    {"brand": "MG",   "model": "ZS EV",        "segment": "Compact EV SUV", "body_type": "EV SUV",      "fuel": "Electric",          "status": "Active",       "price_min": 18.99, "price_max": 25.10, "monthly_sales": 550,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["BYD Atto 3", "Tata Curvv EV"],                          "notes": "Mature product; high reliability"},
    {"brand": "MG",   "model": "Astor",        "segment": "C-Compact SUV",  "body_type": "SUV",         "fuel": "Petrol",            "status": "Active",       "price_min": 9.65,  "price_max": 15.16, "monthly_sales": 800,   "ncap_rating": "TBD",            "competitors": ["Hyundai Creta", "Kia Seltos"],                           "notes": "Tech first; segment price leader"},
    {"brand": "MG",   "model": "Comet EV",     "segment": "A-Entry EV",     "body_type": "EV Hatchback","fuel": "Electric",          "status": "Active",       "price_min": 6.99,  "price_max": 9.96,  "monthly_sales": 1350,  "ncap_rating": "TBD",            "competitors": ["Tata Tiago EV", "Maruti Alto"],                         "notes": "Urban runabout; 2nd car positioning"},
    {"brand": "MG",   "model": "Gloster",      "segment": "E-Large SUV",    "body_type": "SUV",         "fuel": "Diesel",            "status": "Active",       "price_min": 38.33, "price_max": 43.86, "monthly_sales": 225,   "ncap_rating": "5 Star (ANCAP)", "competitors": ["Toyota Fortuner", "Skoda Kodiaq"],                       "notes": "Off-road flagship; feature rich"},
    {"brand": "MG",   "model": "M9",           "segment": "Luxury MPV",     "body_type": "EV MPV",      "fuel": "Electric",          "status": "Active",       "price_min": 69.90, "price_max": 69.90, "monthly_sales": 50,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Toyota Vellfire", "Kia Carnival"],                      "notes": "Luxury shuttle; MG Select exclusive"},
    {"brand": "MG",   "model": "Cyberster",    "segment": "Performance EV", "body_type": "EV Roadster", "fuel": "Electric",          "status": "Active",       "price_min": 74.99, "price_max": 74.99, "monthly_sales": 18,    "ncap_rating": "TBD",            "competitors": ["BMW Z4"],                                                "notes": "Halo car; brand builder"},

    # ── HONDA ─────────────────────────────────────────────────────────────────
    {"brand": "Honda", "model": "Elevate",    "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Petrol",             "status": "Active",       "price_min": 11.91, "price_max": 16.50, "monthly_sales": 3850,  "ncap_rating": "TBD",            "competitors": ["Hyundai Creta", "Kia Seltos", "Maruti Grand Vitara"],    "notes": "Primary volume driver; strong urban appeal"},
    {"brand": "Honda", "model": "City",       "segment": "Mid-Sedan",       "body_type": "Sedan",       "fuel": "Petrol",             "status": "Active",       "price_min": 11.82, "price_max": 16.35, "monthly_sales": 2000,  "ncap_rating": "5 Star (ASEAN)", "competitors": ["Hyundai Verna", "Skoda Slavia", "VW Virtus"],           "notes": "Segment benchmark for comfort and ADAS"},
    {"brand": "Honda", "model": "City e:HEV", "segment": "Mid-Sedan Hybrid","body_type": "Sedan",       "fuel": "Hybrid",             "status": "Active",       "price_min": 19.00, "price_max": 20.55, "monthly_sales": 375,   "ncap_rating": "5 Star (ASEAN)", "competitors": ["Maruti Grand Vitara Hybrid"],                           "notes": "Technology flagship; high efficiency 27 kmpl"},
    {"brand": "Honda", "model": "Amaze",      "segment": "Compact Sedan",   "body_type": "Sedan",       "fuel": "Petrol",             "status": "Active",       "price_min": 7.99,  "price_max": 10.50, "monthly_sales": 4750,  "ncap_rating": "TBD",            "competitors": ["Maruti Dzire", "Hyundai Aura"],                         "notes": "High demand in Tier 2/3 cities and fleet"},

    # ── JEEP ──────────────────────────────────────────────────────────────────
    {"brand": "Jeep",    "model": "Compass",       "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 20.49, "price_max": 30.39, "monthly_sales": 800,   "ncap_rating": "5 Star (BNCAP)", "competitors": ["Mahindra XUV700", "Hyundai Tucson"],                    "notes": "Built in Ranjangaon plant; strong brand equity"},
    {"brand": "Jeep",    "model": "Meridian",      "segment": "Full-Size SUV",   "body_type": "SUV",         "fuel": "Diesel",             "status": "Active",       "price_min": 29.90, "price_max": 36.95, "monthly_sales": 400,   "ncap_rating": "5 Star (BNCAP)", "competitors": ["Toyota Fortuner", "Skoda Kodiaq"],                     "notes": "First 6/7-seater Jeep in India"},
    {"brand": "Jeep",    "model": "Wrangler",      "segment": "Lifestyle Off-road","body_type": "Off-road SUV","fuel": "Petrol",            "status": "Active",       "price_min": 67.65, "price_max": 67.65, "monthly_sales": 80,    "ncap_rating": "Unrated",        "competitors": ["Land Rover Defender"],                                  "notes": "Icon status; pure off-roader"},

    # ── RENAULT ───────────────────────────────────────────────────────────────
    {"brand": "Renault", "model": "Triber",        "segment": "Sub-4m MPV",      "body_type": "MUV",         "fuel": "Petrol",             "status": "Active",       "price_min": 5.76,  "price_max": 8.60,  "monthly_sales": 2650,  "ncap_rating": "2 Star (GNCAP)", "competitors": ["Maruti Ertiga", "Toyota Rumion"],                       "notes": "Most affordable 7-seater; modular seat genius"},
    {"brand": "Renault", "model": "Kiger",         "segment": "Compact SUV",     "body_type": "SUV",         "fuel": "Petrol/Turbo",       "status": "Active",       "price_min": 5.76,  "price_max": 10.50, "monthly_sales": 1075,  "ncap_rating": "4 Star (GNCAP)", "competitors": ["Nissan Magnite", "Tata Punch", "Hyundai Exter"],       "notes": "High ground clearance; premium cabin storage"},
    {"brand": "Renault", "model": "Kwid",          "segment": "A-Entry Hatchback","body_type": "Hatchback",  "fuel": "Petrol",             "status": "Active",       "price_min": 4.30,  "price_max": 6.10,  "monthly_sales": 525,   "ncap_rating": "1 Star (GNCAP)", "competitors": ["Maruti Alto K10"],                                     "notes": "SUV-inspired design; segment-best tech"},
    {"brand": "Renault", "model": "Duster",        "segment": "Mid-Size SUV",    "body_type": "SUV",         "fuel": "Petrol/Turbo",       "status": "Active",       "price_min": 8.50,  "price_max": 14.50, "monthly_sales": 1500,  "ncap_rating": "3 Star (GNCAP)", "competitors": ["Hyundai Creta", "Kia Seltos"],                         "notes": "Iconic ride quality; new gen comeback"},

    # ── NISSAN ────────────────────────────────────────────────────────────────
    {"brand": "Nissan",  "model": "Magnite",       "segment": "Compact SUV",     "body_type": "SUV",         "fuel": "Petrol/Turbo",       "status": "Active",       "price_min": 5.99,  "price_max": 11.80, "monthly_sales": 2200,  "ncap_rating": "1 Star (GNCAP)", "competitors": ["Renault Kiger", "Tata Punch", "Hyundai Exter"],        "notes": "Strong export numbers; 1-star safety concern"},

    # ── BYD ───────────────────────────────────────────────────────────────────
    {"brand": "BYD",     "model": "Atto 3",        "segment": "Compact EV SUV",  "body_type": "EV SUV",      "fuel": "Electric",           "status": "Active",       "price_min": 24.99, "price_max": 33.99, "monthly_sales": 500,   "ncap_rating": "5 Star (ASEAN)", "competitors": ["Hyundai Creta EV", "Tata Curvv EV"],                   "notes": "Strong build quality; competitive range"},
    {"brand": "BYD",     "model": "BYD Seal",      "segment": "Executive EV Sedan","body_type": "EV Sedan",  "fuel": "Electric",           "status": "Active",       "price_min": 41.00, "price_max": 52.90, "monthly_sales": 120,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Toyota Camry", "Mercedes CLA"],                        "notes": "CTB battery tech; ultra-low centre of gravity"},

    # ── CITROEN ───────────────────────────────────────────────────────────────
    {"brand": "Citroen", "model": "C3",            "segment": "Compact Hatchback","body_type": "Hatchback",  "fuel": "Petrol",             "status": "Active",       "price_min": 6.16,  "price_max": 9.19,  "monthly_sales": 1200,  "ncap_rating": "TBD",            "competitors": ["Tata Punch", "Hyundai Exter"],                         "notes": "Advanced comfort suspension; quirky design"},
    {"brand": "Citroen", "model": "Basalt",        "segment": "B-SUV Coupe",     "body_type": "Coupe SUV",   "fuel": "Petrol",             "status": "Active",       "price_min": 7.99,  "price_max": 13.39, "monthly_sales": 800,   "ncap_rating": "TBD",            "competitors": ["Tata Curvv", "Hyundai Creta"],                         "notes": "First mass-market coupe SUV from Citroen India"},

    # ── LUXURY BRANDS ─────────────────────────────────────────────────────────
    {"brand": "Mercedes-Benz", "model": "E-Class",    "segment": "Executive Sedan", "body_type": "Sedan",    "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 78.50, "price_max": 92.00, "monthly_sales": 500,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["BMW 5 Series", "Audi A6"],                            "notes": "Highest selling luxury sedan in India"},
    {"brand": "Mercedes-Benz", "model": "GLC",         "segment": "Mid-Size SUV",  "body_type": "SUV",      "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 74.00, "price_max": 76.00, "monthly_sales": 375,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["BMW X3", "Audi Q5"],                                  "notes": "Volume driver for the SUV portfolio"},
    {"brand": "Mercedes-Benz", "model": "EQS",         "segment": "Luxury EV",     "body_type": "EV Sedan", "fuel": "Electric",           "status": "Active",       "price_min": 160.00,"price_max": 165.00,"monthly_sales": 50,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["BMW i7", "Porsche Taycan"],                            "notes": "Locally assembled flagship EV"},
    {"brand": "BMW",           "model": "3 Series",    "segment": "Executive Sedan","body_type": "Sedan",    "fuel": "Petrol",             "status": "Active",       "price_min": 60.50, "price_max": 62.00, "monthly_sales": 400,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Mercedes C-Class", "Audi A4"],                        "notes": "Best selling sedan for BMW; LWB only"},
    {"brand": "BMW",           "model": "X1",          "segment": "Compact SUV",   "body_type": "SUV",      "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 49.50, "price_max": 52.50, "monthly_sales": 475,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Mercedes GLA", "Audi Q3"],                            "notes": "Strongest volume contributor in 2025"},
    {"brand": "BMW",           "model": "X7",          "segment": "Full-Size SUV", "body_type": "SUV",      "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 125.00,"price_max": 130.00,"monthly_sales": 135,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Mercedes GLS"],                                       "notes": "Dominant in full-size luxury SUV"},
    {"brand": "BMW",           "model": "iX",          "segment": "Luxury EV SUV", "body_type": "EV SUV",   "fuel": "Electric",           "status": "Active",       "price_min": 120.00,"price_max": 140.00,"monthly_sales": 70,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Audi Q8 e-tron"],                                     "notes": "Market leader in luxury EV segment"},
    {"brand": "Audi",          "model": "Q3",          "segment": "Compact SUV",   "body_type": "SUV",      "fuel": "Petrol",             "status": "Active",       "price_min": 44.00, "price_max": 55.00, "monthly_sales": 200,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["BMW X1", "Mercedes GLA"],                             "notes": "Quattro AWD standard; strong tier-2 demand"},
    {"brand": "Audi",          "model": "Q7",          "segment": "Luxury SUV",    "body_type": "SUV",      "fuel": "Petrol",             "status": "Active",       "price_min": 88.00, "price_max": 97.00, "monthly_sales": 70,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["BMW X7", "Volvo XC90"],                               "notes": "Iconic family luxury SUV in India"},
    {"brand": "Volvo",         "model": "XC60",        "segment": "Mid-Size SUV",  "body_type": "SUV",      "fuel": "Petrol/MHEV",        "status": "Active",       "price_min": 69.00, "price_max": 71.00, "monthly_sales": 95,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Mercedes GLC", "BMW X3"],                             "notes": "Flagship safety tech; very loyal owner base"},
    {"brand": "Volvo",         "model": "C40 Recharge","segment": "Compact EV SUV","body_type": "EV SUV",   "fuel": "Electric",           "status": "Active",       "price_min": 62.00, "price_max": 64.00, "monthly_sales": 50,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Kia EV6", "Hyundai Ioniq 5"],                         "notes": "Volvo's first electric-only silhouette"},
    {"brand": "Land Rover",    "model": "Defender",    "segment": "Off-Road SUV",  "body_type": "SUV",      "fuel": "Petrol/Diesel/PHEV", "status": "Active",       "price_min": 97.00, "price_max": 230.00,"monthly_sales": 275,   "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Jeep Wrangler"],                                     "notes": "Global cult status; JLR's biggest success"},
    {"brand": "Land Rover",    "model": "Range Rover", "segment": "Ultra-Luxury SUV","body_type": "SUV",    "fuel": "Petrol/Diesel",      "status": "Active",       "price_min": 238.00,"price_max": 410.00,"monthly_sales": 60,    "ncap_rating": "5 Star (Euro NCAP)","competitors": ["Bentley Bentayga"],                                  "notes": "Now locally assembled (some trims) in 2024"},
    {"brand": "Rolls-Royce",   "model": "Cullinan",    "segment": "Ultra-Luxury SUV","body_type": "SUV",    "fuel": "Petrol",             "status": "Active",       "price_min": 1050.00,"price_max": 1225.00,"monthly_sales": 3,   "ncap_rating": "TBD",            "competitors": ["Bentley Bentayga"],                                  "notes": "Best selling RR in India; Series II launched"},

    # ── ISUZU ─────────────────────────────────────────────────────────────────
    {"brand": "Isuzu",   "model": "V-Cross",       "segment": "Lifestyle Pickup","body_type": "Pickup Truck","fuel": "Diesel",            "status": "Active",       "price_min": 20.49, "price_max": 25.99, "monthly_sales": 600,   "ncap_rating": "TBD",            "competitors": ["Toyota Hilux"],                                        "notes": "D-Max V-Cross; lifestyle pickup pioneer in India"},
]


# ─────────────────────────────────────────────────────────────────────────────
# DB SETUP
# ─────────────────────────────────────────────────────────────────────────────

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS product_catalog (
    id              SERIAL PRIMARY KEY,
    brand           TEXT NOT NULL,
    model           TEXT NOT NULL,
    segment         TEXT,
    body_type       TEXT,
    fuel            TEXT,
    status          TEXT DEFAULT 'Active',   -- 'Active' | 'Discontinued' | 'Upcoming'
    price_min       NUMERIC,                 -- ₹ Lakh ex-showroom
    price_max       NUMERIC,                 -- ₹ Lakh ex-showroom
    monthly_sales   INT,                     -- estimated monthly retail units
    ncap_rating     TEXT,
    competitors     TEXT[],                  -- array of "Brand Model" strings
    notes           TEXT,
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS product_catalog_brand_model
    ON product_catalog (brand, model);

CREATE INDEX IF NOT EXISTS product_catalog_brand
    ON product_catalog (brand);

CREATE INDEX IF NOT EXISTS product_catalog_status
    ON product_catalog (status);
"""


def setup(conn):
    cur = conn.cursor()
    cur.execute(CREATE_TABLE_SQL)
    conn.commit()
    print(f"  Table product_catalog ready.")

    psycopg2.extras.execute_values(
        cur,
        """
        INSERT INTO product_catalog
            (brand, model, segment, body_type, fuel, status,
             price_min, price_max, monthly_sales, ncap_rating,
             competitors, notes)
        VALUES %s
        ON CONFLICT (brand, model) DO UPDATE SET
            segment       = EXCLUDED.segment,
            body_type     = EXCLUDED.body_type,
            fuel          = EXCLUDED.fuel,
            status        = EXCLUDED.status,
            price_min     = EXCLUDED.price_min,
            price_max     = EXCLUDED.price_max,
            monthly_sales = EXCLUDED.monthly_sales,
            ncap_rating   = EXCLUDED.ncap_rating,
            competitors   = EXCLUDED.competitors,
            notes         = EXCLUDED.notes,
            updated_at    = NOW()
        """,
        [
            (
                p["brand"], p["model"], p.get("segment"), p.get("body_type"),
                p.get("fuel"), p.get("status", "Active"),
                p.get("price_min"), p.get("price_max"), p.get("monthly_sales"),
                p.get("ncap_rating"), p.get("competitors", []), p.get("notes"),
            )
            for p in PRODUCTS
        ],
        template="(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
    )
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM product_catalog")
    total = cur.fetchone()[0]
    print(f"  Inserted/updated {len(PRODUCTS)} products. Total in table: {total}")
    cur.close()


def check(conn):
    cur = conn.cursor()
    cur.execute("SELECT brand, COUNT(*) FROM product_catalog GROUP BY brand ORDER BY COUNT(*) DESC")
    rows = cur.fetchall()
    print(f"\n  {'Brand':<25} {'Models':>6}")
    print(f"  {'-'*25} {'-'*6}")
    for brand, count in rows:
        print(f"  {brand:<25} {count:>6}")
    cur.execute("SELECT COUNT(*) FROM product_catalog")
    print(f"\n  Total: {cur.fetchone()[0]} models")
    cur.close()


def main():
    parser = argparse.ArgumentParser(description="Setup product_catalog table in NeonDB")
    parser.add_argument("--check", action="store_true", help="Just show row counts")
    args = parser.parse_args()

    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False

    print("\n" + "=" * 65)
    print("  setup_product_catalog.py")
    print("=" * 65)

    if args.check:
        check(conn)
    else:
        setup(conn)
        check(conn)

    conn.close()
    print("=" * 65 + "\n")


if __name__ == "__main__":
    main()