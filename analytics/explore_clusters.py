"""
explore_clusters.py — Interactive Cluster Explorer (HTML)
==========================================================
Works entirely from clusters_summary.json — no DB, no UMAP needed.
Generates a single rich HTML file with 3 interactive charts.

Charts:
  1. Bubble Timeline  — each cluster = a bubble
                        X = when it peaked (median sample date)
                        Y = Twitter % (how Twitter-dominant vs YouTube)
                        Size = cluster item count
                        Colour = top brand in that cluster
                        Label = provisional name from top brand + sample text
                        Hover = date range, top brands, sample texts

  2. Top 50 Clusters  — horizontal bar chart, sized by item count

  3. Brand × Cluster Heatmap — which brands dominate which top clusters

Usage:
    python3 explore_clusters.py
    open cluster_explorer.html
"""

import json
import re
import sys
import time
import math
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter, defaultdict

OUT_DIR      = Path(__file__).parent
SUMMARY_FILE = OUT_DIR / "clusters_summary.json"
OUTPUT_HTML  = OUT_DIR / "cluster_explorer.html"

try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
except ImportError:
    print("ERROR: pip3 install plotly")
    sys.exit(1)


# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

BRAND_COLOURS = {
    "Mahindra":      "#E63946",
    "Tata":          "#457B9D",
    "Hyundai":       "#2A9D8F",
    "Maruti":        "#E9C46A",
    "Toyota":        "#F4A261",
    "Kia":           "#9B5DE5",
    "MG":            "#8338EC",
    "Honda":         "#FB5607",
    "Skoda":         "#3A86FF",
    "Volkswagen":    "#6A994E",
    "Renault":       "#FFBE0B",
    "BMW":           "#023E8A",
    "Mercedes":      "#48CAE4",
    "Audi":          "#9B2226",
    "Jeep":          "#588157",
    "BYD":           "#06D6A0",
    "Volvo":         "#7B2D8B",
    "Citroen":       "#FF6B6B",
    "Nissan":        "#C77DFF",
    "Land Rover":    "#2D6A4F",
    "Ather":         "#00B4D8",
    "Ola":           "#F72585",
    "TVS":           "#7209B7",
    "Hero":          "#3A0CA3",
    "Royal Enfield": "#560BAD",
    "Force":         "#B5838D",
    "Bajaj":         "#FF6000",
    "KTM":           "#FF4400",
    "Suzuki":        "#1655A2",
}
DEFAULT_COLOUR = "#CCCCCC"

# Maps model names → parent OEM (so clusters labelled "Nexon" colour as Tata, etc.)
MODEL_TO_OEM = {
    # Tata
    "Nexon": "Tata", "Harrier": "Tata", "Safari": "Tata", "Punch": "Tata",
    "Altroz": "Tata", "Tiago": "Tata", "Tigor": "Tata", "Curvv": "Tata",
    "Harrier EV": "Tata", "Nexon EV": "Tata", "Tata Motors": "Tata",
    # Mahindra
    "Thar": "Mahindra", "XUV700": "Mahindra", "XUV400": "Mahindra",
    "XUV 3XO": "Mahindra", "XUV 7XO": "Mahindra", "Scorpio": "Mahindra",
    "Scorpio-N": "Mahindra", "Bolero": "Mahindra", "BE6": "Mahindra",
    "BE6e": "Mahindra", "XEV9e": "Mahindra", "Thar Roxx": "Mahindra",
    # Hyundai
    "Creta": "Hyundai", "Venue": "Hyundai", "i20": "Hyundai", "Verna": "Hyundai",
    "Alcazar": "Hyundai", "Exter": "Hyundai", "Tucson": "Hyundai",
    "Ioniq 5": "Hyundai", "Ioniq 6": "Hyundai", "Aura": "Hyundai",
    "Grand i10": "Hyundai", "Grand i10 Nios": "Hyundai",
    # Maruti
    "Swift": "Maruti", "Baleno": "Maruti", "Brezza": "Maruti", "Ertiga": "Maruti",
    "Fronx": "Maruti", "Jimny": "Maruti", "Grand Vitara": "Maruti",
    "Dzire": "Maruti", "Wagon R": "Maruti", "Celerio": "Maruti",
    "Invicto": "Maruti", "Maruti Suzuki": "Maruti", "Suzuki": "Maruti",
    # Toyota
    "Innova": "Toyota", "Fortuner": "Toyota", "Hyryder": "Toyota",
    "Glanza": "Toyota", "Camry": "Toyota", "Hilux": "Toyota",
    "Rumion": "Toyota", "Hycross": "Toyota", "Land Cruiser": "Toyota",
    # Kia
    "Seltos": "Kia", "Sonet": "Kia", "Carens": "Kia", "Syros": "Kia",
    "Carnival": "Kia", "EV6": "Kia", "Kylaq": "Kia",
    # Honda
    "City": "Honda", "Amaze": "Honda", "Elevate": "Honda", "WR-V": "Honda",
    # Skoda
    "Octavia": "Skoda", "Kushaq": "Skoda", "Slavia": "Skoda",
    "Kodiaq": "Skoda", "Superb": "Skoda",
    # Volkswagen
    "Polo": "Volkswagen", "Taigun": "Volkswagen", "Virtus": "Volkswagen",
    # MG
    "Hector": "MG", "Astor": "MG", "ZS EV": "MG", "Comet": "MG",
    "Windsor": "MG", "Gloster": "MG",
    # Mercedes
    "GLA": "Mercedes", "GLC": "Mercedes", "GLE": "Mercedes", "EQS": "Mercedes",
    "C-Class": "Mercedes", "E-Class": "Mercedes", "A-Class": "Mercedes",
    # BMW
    "3 Series": "BMW", "5 Series": "BMW", "7 Series": "BMW",
    "X1": "BMW", "X3": "BMW", "X5": "BMW", "X7": "BMW", "iX": "BMW",
    # Audi
    "A4": "Audi", "A6": "Audi", "Q3": "Audi", "Q5": "Audi",
    "Q7": "Audi", "Q8": "Audi", "e-tron": "Audi",
    # Others
    "Compass": "Jeep", "Meridian": "Jeep", "Wrangler": "Jeep",
    "C3": "Citroen", "Basalt": "Citroen",
    "Triber": "Renault", "Kiger": "Renault", "Kwid": "Renault",
    "Gurkha": "Force", "Trax Cruiser": "Force",
    "Defender": "Land Rover", "Range Rover": "Land Rover", "Discovery": "Land Rover",
    "Atto 3": "BYD", "Seal": "BYD",
    # Royal Enfield models
    "Himalayan": "Royal Enfield", "Classic 350": "Royal Enfield",
    "Classic 650": "Royal Enfield", "Meteor": "Royal Enfield",
    "Hunter 350": "Royal Enfield", "Bullet": "Royal Enfield",
    "Guerrilla 450": "Royal Enfield", "Bear 650": "Royal Enfield",
    "Shotgun 650": "Royal Enfield", "Continental GT": "Royal Enfield",
    "Interceptor": "Royal Enfield", "Thunderbird": "Royal Enfield",
    # TVS models
    "Apache": "TVS", "Ronin": "TVS", "Raider": "TVS", "Jupiter": "TVS",
    "Ntorq": "TVS", "iQube": "TVS",
    # Hero models
    "Splendor": "Hero", "Passion": "Hero", "HF Deluxe": "Hero",
    "Xpulse": "Hero", "Xtreme": "Hero", "Mavrick": "Hero",
    # Bajaj / KTM / Husqvarna
    "Pulsar": "Bajaj", "Dominar": "Bajaj", "Avenger": "Bajaj",
    "Duke": "KTM", "Adventure": "KTM", "RC": "KTM",
    # Suzuki (two-wheelers)
    "Gixxer": "Suzuki", "Hayabusa": "Suzuki", "V-Strom": "Suzuki",
    # Ola Electric
    "S1 Pro": "Ola", "S1 Air": "Ola", "Ola Electric": "Ola",
    # Ather
    "450X": "Ather", "450 Apex": "Ather", "Rizta": "Ather",
}


def to_oem(brand_name: str) -> str:
    """Resolve model name to parent OEM brand."""
    return MODEL_TO_OEM.get(brand_name, brand_name)


def parse_date(s):
    if not s:
        return None
    try:
        s = s.replace("Z", "+00:00")
        return datetime.fromisoformat(s)
    except Exception:
        return None


def cluster_stats(c):
    """Extract useful stats from a cluster dict."""
    samples = c.get("samples", [])
    dates   = [parse_date(s.get("date")) for s in samples if s.get("date")]
    dates   = [d for d in dates if d]

    median_date  = None
    date_range   = ""
    if dates:
        ts          = sorted(d.timestamp() for d in dates)
        median_ts   = ts[len(ts) // 2]
        median_date = datetime.fromtimestamp(median_ts, tz=timezone.utc)
        earliest    = min(dates)
        latest      = max(dates)
        date_range  = f"{earliest.strftime('%b %Y')} – {latest.strftime('%b %Y')}"

    sd = c.get("source_dist", {})
    tw = sd.get("twitter", 0)
    yt = sum(v for k, v in sd.items() if "youtube" in k.lower())
    total_src = tw + yt or 1
    pct_twitter = round(100 * tw / total_src)

    bd = c.get("brand_dist", {})
    # Aggregate at OEM level so "Nexon(5)+Tata(3)" → "Tata(8)"
    oem_dist = Counter()
    for brand, cnt in bd.items():
        oem_dist[to_oem(brand)] += cnt
    top_brand  = max(oem_dist, key=oem_dist.get) if oem_dist else ""
    brands_str = ", ".join(f"{b}({n})" for b, n in oem_dist.most_common(4))

    return {
        "median_date":   median_date,
        "date_range":    date_range,
        "pct_twitter":   pct_twitter,
        "top_brand":     top_brand,
        "brands_str":    brands_str,
    }


def clean_text(raw):
    """Strip YouTube metadata prefixes and junk from sample text."""
    # Remove "Channel: Word" and "Title:" / "Description:" prefixes (YouTube format)
    raw = re.sub(r'\b(Channel|Title|Description)\s*:\s*\S*', '', raw, flags=re.IGNORECASE)
    raw = raw.replace("\n", " ")
    # Remove URLs, handles, hashtags, single chars
    words = [w for w in raw.split()
             if not w.startswith(("http", "@", "#"))
             and len(w) > 2
             and not w.startswith(("-",))]
    return " ".join(words)


def provisional_label(c):
    """Short name for a cluster that hasn't been labelled yet."""
    # Use AI label if label_clusters.py was already run
    if c.get("label"):
        return c["label"]

    bd = c.get("brand_dist", {})
    top_brand = max(bd, key=bd.get) if bd else ""

    samples = c.get("samples", [])
    snippet = ""
    if samples:
        # Try samples in order until we get a clean snippet
        for s in samples[:3]:
            raw     = (s.get("text") or "").strip()
            cleaned = clean_text(raw)
            words   = cleaned.split()
            if len(words) >= 4:
                snippet = " ".join(words[:6])
                break

    if top_brand and snippet:
        return f"{top_brand} · {snippet}"
    elif top_brand:
        return top_brand
    return snippet or f"Cluster {c['cluster_id']}"


def hover_card(c, stats):
    """HTML hover card content for a cluster."""
    samples = c.get("samples", [])
    sample_lines = ""
    for s in samples[:3]:
        src   = s.get("source", "")
        src_tag = "TW" if src == "twitter" else "YT"
        auth  = s.get("author") or ""
        raw   = (s.get("text") or "").replace("\n", " ")
        text  = clean_text(raw)[:130]
        likes = s.get("likes") or 0
        sample_lines += f"<br><b>[{src_tag}]</b> {auth} ♥{likes:,}<br><i>{text}…</i>"

    label = provisional_label(c)
    return (
        f"<b>Cluster {c['cluster_id']} — {label}</b>"
        f"<br>Size: <b>{c['size']:,} items</b>"
        f"<br>When: {stats['date_range'] or 'unknown'}"
        f"<br>Source: {stats['pct_twitter']}% Twitter · {100-stats['pct_twitter']}% YouTube"
        f"<br>Brands: {stats['brands_str'] or '—'}"
        f"<br>─────────────────"
        f"{sample_lines}"
    )


# ─────────────────────────────────────────────────────────────
# Chart 1 — Bubble Timeline
# ─────────────────────────────────────────────────────────────

def make_bubble_chart(clusters, top_n=100):
    """
    X = median date of cluster activity
    Y = % Twitter content + deterministic jitter (spread overlapping bubbles)
    Size = cluster item count
    Colour = top brand
    No text labels on bubbles — hover only (much cleaner)
    """
    cutoff = datetime(2025, 1, 1, tzinfo=timezone.utc)

    datable = []
    for c in clusters:
        s = cluster_stats(c)
        if s["median_date"] and s["median_date"] >= cutoff:
            datable.append((c, s))

    # Sort by size desc, drop tiny clusters, take top_n
    # Recent clusters have fewer items so use a lower floor for them
    datable.sort(key=lambda x: -x[0]["size"])
    recent_cutoff = datetime(2026, 1, 15, tzinfo=timezone.utc)
    datable = [
        (c, s) for c, s in datable
        if c["size"] >= (20 if s["median_date"] >= recent_cutoff else 60)
    ]
    subset = datable[:top_n]

    # Deterministic Y-jitter — tighter spread (±8%) so clusters stay in their band
    def jitter(cid, pct):
        offset = math.sin(cid * 7.3) * 8
        return max(2, min(98, pct + offset))

    # Group by top_brand for legend
    brand_groups = defaultdict(list)
    for c, s in subset:
        brand_groups[s["top_brand"] or "Other"].append((c, s))

    traces = []
    for brand, items in sorted(brand_groups.items(), key=lambda x: -sum(i[0]["size"] for i in x[1])):
        colour = BRAND_COLOURS.get(brand, DEFAULT_COLOUR)

        x_vals    = [i[1]["median_date"] for i in items]
        y_vals    = [jitter(i[0]["cluster_id"], i[1]["pct_twitter"]) for i in items]
        raw_pct   = [i[1]["pct_twitter"] for i in items]
        labels    = [provisional_label(i[0]) for i in items]
        hover     = [hover_card(i[0], i[1]) for i in items]
        # Bubble size: sqrt scaling so big clusters don't dwarf small ones
        sizes     = [max(14, min(70, math.sqrt(i[0]["size"]) * 3)) for i in items]

        traces.append(go.Scatter(
            x=x_vals,
            y=y_vals,
            mode="markers",          # NO text on bubbles — hover only
            name=brand or "Other",
            customdata=list(zip(
                labels,
                [i[0]["size"] for i in items],
                [i[1]["date_range"] for i in items],
                raw_pct,
                [i[0]["cluster_id"] for i in items],   # index 4 — used by click handler
            )),
            hovertemplate=(
                "<b>%{customdata[0]}</b><br>"
                "Size: <b>%{customdata[1]:,} items</b><br>"
                "Period: %{customdata[2]}<br>"
                "Twitter: %{customdata[3]}%<br>"
                "<i>Click to see sample tweets & videos</i>"
                "<extra></extra>"
            ),
            hovertext=hover,
            hoverinfo="text",
            marker=dict(
                color=colour,
                size=sizes,
                opacity=0.80,
                line=dict(width=1.5, color="white"),
            ),
        ))

    fig = go.Figure(traces)
    fig.update_layout(
        title=dict(
            text="Cluster Bubble Timeline  ·  Size = item count  ·  Hover a bubble to see details + sample texts",
            font=dict(size=14),
        ),
        xaxis=dict(
            title="When cluster peaked (median sample date)",
            showgrid=True, gridcolor="#eee",
            tickformat="%b %Y",
        ),
        yaxis=dict(
            title="← More YouTube          Twitter %          More Twitter →",
            range=[-5, 105],
            showgrid=True, gridcolor="#eee",
            ticksuffix="%",
        ),
        plot_bgcolor="white",
        paper_bgcolor="white",
        hovermode="closest",
        showlegend=False,   # hidden — filter buttons replace the legend
        height=680,
        margin=dict(t=70, b=70, l=80, r=20),
    )
    # Return fig + ordered list of (brand, colour) pairs actually in the chart
    brands_in_chart = [
        (brand, BRAND_COLOURS.get(brand, DEFAULT_COLOUR))
        for brand in sorted(brand_groups.keys())
    ]
    return fig, brands_in_chart


# ─────────────────────────────────────────────────────────────
# Chart 2 — Top 50 Clusters Bar
# ─────────────────────────────────────────────────────────────

def make_bar_chart(clusters, top_n=50):
    top = clusters[:top_n]
    top = list(reversed(top))   # biggest at top

    labels = [provisional_label(c)[:50] for c in top]
    sizes  = [c["size"] for c in top]
    colours = [BRAND_COLOURS.get(cluster_stats(c)["top_brand"], DEFAULT_COLOUR) for c in top]
    hovers = [
        f"<b>{provisional_label(c)}</b><br>"
        f"Cluster {c['cluster_id']} · {c['size']:,} items<br>"
        f"{cluster_stats(c)['brands_str']}<br>"
        f"{cluster_stats(c)['date_range']}"
        for c in top
    ]

    fig = go.Figure(go.Bar(
        y=labels,
        x=sizes,
        orientation="h",
        marker_color=colours,
        hovertext=hovers,
        hoverinfo="text",
        text=sizes,
        textposition="outside",
        textfont=dict(size=9),
    ))
    fig.update_layout(
        title=dict(text=f"Top {top_n} Clusters by Size", font=dict(size=14)),
        xaxis=dict(title="Items in cluster", showgrid=True, gridcolor="#eee"),
        yaxis=dict(tickfont=dict(size=9)),
        plot_bgcolor="white",
        paper_bgcolor="white",
        height=max(500, top_n * 22),
        margin=dict(t=60, b=40, l=280, r=80),
    )
    return fig


# ─────────────────────────────────────────────────────────────
# Chart 3 — Brand × Cluster Heatmap
# ─────────────────────────────────────────────────────────────

def make_heatmap(clusters, top_clusters=25, top_brands=12):
    top_c = clusters[:top_clusters]

    # Count brand mentions across all clusters to find top brands
    all_brands = Counter()
    for c in top_c:
        all_brands.update(c.get("brand_dist", {}).keys())
    brands = [b for b, _ in all_brands.most_common(top_brands)]

    z      = []
    x_labs = [f"C{c['cluster_id']}<br>{provisional_label(c)[:20]}" for c in top_c]

    for brand in brands:
        row = []
        for c in top_c:
            bd    = c.get("brand_dist", {})
            total = sum(bd.values()) or 1
            row.append(round(bd.get(brand, 0) / total * 100, 1))
        z.append(row)

    fig = go.Figure(go.Heatmap(
        z=z,
        x=x_labs,
        y=brands,
        colorscale="YlOrRd",
        zmin=0, zmax=100,
        hovertemplate="Brand: %{y}<br>Cluster: %{x}<br>%{z:.0f}% of samples<extra></extra>",
        text=[[f"{v:.0f}%" if v >= 5 else "" for v in row] for row in z],
        texttemplate="%{text}",
        textfont=dict(size=9),
        colorbar=dict(title="% of samples"),
    ))
    fig.update_layout(
        title=dict(text=f"Brand Dominance — Top {top_brands} Brands × Top {top_clusters} Clusters", font=dict(size=14)),
        xaxis=dict(tickangle=-35, tickfont=dict(size=8)),
        yaxis=dict(tickfont=dict(size=10)),
        plot_bgcolor="white",
        paper_bgcolor="white",
        height=450,
        margin=dict(t=60, b=160, l=120, r=80),
    )
    return fig


# ─────────────────────────────────────────────────────────────
# Assemble HTML
# ─────────────────────────────────────────────────────────────

def build_html(summary, out_path):
    clusters = summary["clusters"]
    total    = summary["total_rows"]
    n_clust  = summary["total_clusters"]
    noise    = summary["noise_count"]
    gen_at   = summary.get("generated_at", "")

    print(f"  Building bubble timeline (up to 150 clusters)...")
    fig_bubble, brands_in_chart = make_bubble_chart(clusters, top_n=150)

    print(f"  Building bar chart (top 50)...")
    fig_bar    = make_bar_chart(clusters, top_n=50)

    print(f"  Building brand heatmap...")
    fig_heat   = make_heatmap(clusters, top_clusters=25, top_brands=12)

    # Render each figure to HTML div (no full page)
    # bubble-chart gets a fixed div_id so JS can reference it
    bubble_div = fig_bubble.to_html(full_html=False, include_plotlyjs=False, div_id="bubble-chart")
    bar_div    = fig_bar.to_html(full_html=False, include_plotlyjs=False)
    heat_div   = fig_heat.to_html(full_html=False, include_plotlyjs=False)

    # Serialize all cluster data as JS object for click-through detail panel
    cluster_map = {}
    for c in clusters:
        cid = c["cluster_id"]
        cluster_map[cid] = {
            "label":       c.get("label") or provisional_label(c),
            "size":        c["size"],
            "brand_dist":  {to_oem(k): v for k, v in c.get("brand_dist", {}).items()},
            "source_dist": c.get("source_dist", {}),
            "samples": [
                {
                    "source": s.get("source", ""),
                    "author": s.get("author", ""),
                    "text":   clean_text(s.get("text", "") or "")[:300],
                    "date":   (s.get("date", "") or "")[:10],
                    "likes":  s.get("likes") or 0,
                }
                for s in c.get("samples", [])
            ],
        }
    cluster_map_json = json.dumps(cluster_map, ensure_ascii=False)

    # Build brand filter buttons HTML
    btn_html = ""
    for brand, colour in sorted(brands_in_chart, key=lambda x: x[0]):
        # Pick readable text colour (white on dark, black on light)
        r, g, b = int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)
        luma    = 0.299 * r + 0.587 * g + 0.114 * b
        txt_col = "#fff" if luma < 140 else "#222"
        btn_html += (
            f'<button class="brand-btn" '
            f'style="background:{colour};color:{txt_col}" '
            f'onclick="toggleBrand(\'{brand}\',this)">{brand}</button>\n'
        )

    # Inline plotly JS (no CDN dependency) — must go in <head> before chart divs
    import plotly
    plotlyjs = plotly.offline.get_plotlyjs()

    has_labels = any(c.get("label") for c in clusters)
    label_note = (
        "✅ Clusters labelled · "
        "💡 For full item lists + tweet/video links: "
        "<code>python3 build_cluster_files.py</code> then "
        "<code>cd analytics && python3 -m http.server 8080</code> → "
        "<a href='http://localhost:8080/cluster_explorer.html'>localhost:8080</a>"
        if has_labels else
        "⚠️ Labels are provisional — run <code>python3 label_clusters.py</code> · "
        "💡 For full item lists + tweet/video links: "
        "<code>python3 build_cluster_files.py</code> then "
        "<code>cd analytics && python3 -m http.server 8080</code>"
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>RadarOne — Cluster Explorer</title>
<script>{plotlyjs}</script>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
          background: #f4f5f7; color: #222; }}
  header {{ background: #1a1a2e; color: white; padding: 20px 32px; }}
  header h1 {{ font-size: 22px; font-weight: 700; }}
  header p  {{ font-size: 13px; opacity: 0.7; margin-top: 4px; }}
  .stats {{ display: flex; gap: 24px; margin-top: 14px; }}
  .stat {{ background: rgba(255,255,255,0.1); border-radius: 8px;
           padding: 10px 18px; text-align: center; }}
  .stat .num {{ font-size: 26px; font-weight: 700; }}
  .stat .lbl {{ font-size: 11px; opacity: 0.7; margin-top: 2px; }}
  .note {{ background: #fff8e1; border-left: 4px solid #f59e0b;
           padding: 10px 20px; font-size: 13px; margin: 16px 32px 0; border-radius: 4px; }}
  .section {{ background: white; margin: 20px 32px; border-radius: 12px;
              box-shadow: 0 2px 8px rgba(0,0,0,0.08); padding: 24px; }}
  .section h2 {{ font-size: 15px; font-weight: 600; color: #555;
                 margin-bottom: 14px; border-bottom: 1px solid #eee; padding-bottom: 8px; }}
  footer {{ text-align: center; font-size: 11px; color: #aaa; padding: 24px; }}
  /* Brand filter panel */
  .filter-panel {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
                   margin-bottom: 16px; padding: 12px 14px; background: #f8f9fa;
                   border-radius: 8px; border: 1px solid #e5e7eb; }}
  .filter-label {{ font-size: 12px; font-weight: 600; color: #666;
                   margin-right: 4px; white-space: nowrap; }}
  .brand-btn {{ border: none; border-radius: 20px; padding: 5px 12px;
                font-size: 12px; font-weight: 600; cursor: pointer;
                opacity: 0.45; transition: opacity 0.15s, transform 0.1s;
                letter-spacing: 0.3px; }}
  .brand-btn:hover  {{ opacity: 0.75; transform: scale(1.05); }}
  .brand-btn.active {{ opacity: 1.0;  transform: scale(1.05);
                       box-shadow: 0 0 0 2.5px white, 0 0 0 4px currentColor; }}
  .filter-actions {{ display: flex; gap: 6px; margin-left: auto; }}
  .filter-actions button {{ border: 1px solid #d1d5db; background: white; border-radius: 6px;
                            padding: 5px 12px; font-size: 12px; cursor: pointer; color: #555; }}
  .filter-actions button:hover {{ background: #f3f4f6; }}
  /* Date range filter */
  .date-filter {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
                  margin-bottom: 12px; padding: 10px 14px;
                  background: #f0f4ff; border-radius: 8px; border: 1px solid #c7d2fe; }}
  .date-filter label {{ font-size: 12px; font-weight: 600; color: #4338ca; }}
  .date-filter input[type="date"] {{ border: 1px solid #c7d2fe; border-radius: 6px;
                                     padding: 4px 8px; font-size: 12px; color: #333; }}
  .date-filter button {{ background: #4338ca; color: white; border: none;
                         border-radius: 6px; padding: 5px 12px; font-size: 12px; cursor: pointer; }}
  .date-filter button.reset {{ background: white; color: #555; border: 1px solid #d1d5db; }}
  .date-filter button:hover {{ opacity: 0.85; }}
  /* Cluster detail side panel */
  #cluster-detail {{
    position: fixed; right: -520px; top: 0; width: 500px; height: 100vh;
    background: white; box-shadow: -6px 0 30px rgba(0,0,0,0.18);
    z-index: 9999; transition: right 0.3s cubic-bezier(.4,0,.2,1);
    display: flex; flex-direction: column; overflow: hidden;
  }}
  #cluster-detail.visible {{ right: 0; }}
  #detail-header {{
    background: #1a1a2e; color: white; padding: 18px 20px;
    display: flex; justify-content: space-between; align-items: flex-start;
  }}
  #detail-header h3 {{ font-size: 16px; font-weight: 700; flex: 1; margin-right: 12px; line-height: 1.4; }}
  #detail-close {{ background: none; border: none; color: white; font-size: 22px;
                   cursor: pointer; padding: 0 4px; opacity: 0.7; flex-shrink: 0; }}
  #detail-close:hover {{ opacity: 1; }}
  #detail-meta {{
    padding: 12px 20px; background: #f8f9fa; border-bottom: 1px solid #eee;
    display: flex; gap: 16px; flex-wrap: wrap;
  }}
  #detail-meta span {{ font-size: 12px; color: #555; }}
  #detail-meta strong {{ color: #222; }}
  #detail-samples {{ flex: 1; overflow-y: auto; padding: 16px 20px; }}
  #detail-samples h4 {{ font-size: 12px; font-weight: 700; color: #888;
                        text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 12px; }}
  .sample-card {{
    border: 1px solid #e5e7eb; border-radius: 10px; padding: 12px 14px;
    margin-bottom: 10px; font-size: 13px; line-height: 1.5;
  }}
  .sample-card.tw {{ border-left: 4px solid #1DA1F2; }}
  .sample-card.yt {{ border-left: 4px solid #FF0000; }}
  .sample-meta {{
    display: flex; gap: 8px; align-items: center; margin-bottom: 6px;
    font-size: 11px; color: #888; flex-wrap: wrap;
  }}
  .sample-meta .badge {{
    font-weight: 700; font-size: 10px; padding: 2px 7px; border-radius: 12px;
    color: white; flex-shrink: 0;
  }}
  .badge.tw {{ background: #1DA1F2; }}
  .badge.yt {{ background: #FF0000; }}
  .sample-meta .author {{ font-weight: 600; color: #333; }}
  .sample-meta .likes  {{ color: #e11d48; }}
  .sample-text {{ color: #222; word-break: break-word; }}
  .open-link {{
    margin-left: auto; font-size: 11px; font-weight: 600;
    color: #4338ca; text-decoration: none; white-space: nowrap;
    padding: 2px 8px; border: 1px solid #c7d2fe; border-radius: 10px;
  }}
  .open-link:hover {{ background: #eef2ff; }}
  #detail-samples h4 {{
    font-size: 12px; font-weight: 700; color: #888;
    text-transform: uppercase; letter-spacing: 0.5px;
    margin-bottom: 12px;
  }}
</style>
</head>
<body>

<header>
  <h1>RadarOne.ai — Topic Cluster Explorer</h1>
  <p>Indian Automobile Intelligence · Generated {gen_at[:10]}</p>
  <div class="stats">
    <div class="stat"><div class="num">{total:,}</div><div class="lbl">Total Items</div></div>
    <div class="stat"><div class="num">{n_clust}</div><div class="lbl">Clusters</div></div>
    <div class="stat"><div class="num">{noise:,}</div><div class="lbl">Noise Points</div></div>
    <div class="stat"><div class="num">{round(100*noise/total)}%</div><div class="lbl">Noise %</div></div>
    <div class="stat"><div class="num">{round((total-noise)/n_clust)}</div><div class="lbl">Avg Cluster Size</div></div>
  </div>
</header>

<div class="note">{label_note}</div>

<!-- Cluster detail side panel -->
<div id="cluster-detail">
  <div id="detail-header">
    <h3 id="detail-title">Cluster Detail</h3>
    <button id="detail-close" onclick="closeDetail()">✕</button>
  </div>
  <div id="detail-meta">
    <span id="detail-size"></span>
    <span id="detail-dates"></span>
    <span id="detail-brands"></span>
    <span id="detail-src"></span>
  </div>
  <div id="detail-samples">
    <h4>Top Sample Tweets &amp; Videos</h4>
    <div id="detail-items"></div>
  </div>
</div>

<div class="section">
  <h2>🫧 Bubble Timeline — When did each topic peak? (Click a bubble to see sample content)</h2>

  <!-- Date range filter -->
  <div class="date-filter">
    <label>📅 Date range:</label>
    <input type="date" id="date-from" value="2025-01-01" min="2025-01-01" max="2026-03-31"
           onchange="applyDateFilter()">
    <span style="color:#4338ca;font-weight:700">→</span>
    <input type="date" id="date-to" value="2026-03-31" min="2025-01-01" max="2026-03-31"
           onchange="applyDateFilter()">
    <button onclick="resetDateFilter()" class="reset">Reset</button>
  </div>

  <!-- Brand filter -->
  <div class="filter-panel">
    <span class="filter-label">Filter brands:</span>
    {btn_html}
    <div class="filter-actions">
      <button onclick="selectAll()">Show All</button>
      <button onclick="clearAll()">Hide All</button>
    </div>
  </div>
  {bubble_div}
</div>

<div class="section">
  <h2>📊 Top 50 Clusters by Size</h2>
  {bar_div}
</div>

<div class="section">
  <h2>🔥 Brand Dominance Heatmap — Which brands own which clusters?</h2>
  {heat_div}
</div>

<footer>RadarOne.ai · UMAP + HDBSCAN · text-embedding-3-small · {total:,} items</footer>

<script>
// ── Brand filter logic ──────────────────────────────────────
const activeFilters = new Set();

function applyFilters() {{
  const div = document.getElementById('bubble-chart');
  if (!div || !div.data) return;
  const visibility = div.data.map(trace => {{
    if (activeFilters.size === 0) return true;          // nothing selected = show all
    return activeFilters.has(trace.name) ? true : 'legendonly';
  }});
  Plotly.restyle('bubble-chart', {{visible: visibility}});
}}

function toggleBrand(brand, btn) {{
  if (activeFilters.has(brand)) {{
    activeFilters.delete(brand);
    btn.classList.remove('active');
  }} else {{
    activeFilters.add(brand);
    btn.classList.add('active');
  }}
  applyFilters();
}}

function selectAll() {{
  activeFilters.clear();
  document.querySelectorAll('.brand-btn').forEach(b => b.classList.remove('active'));
  applyFilters();
}}

function clearAll() {{
  const div = document.getElementById('bubble-chart');
  if (!div || !div.data) return;
  activeFilters.clear();
  document.querySelectorAll('.brand-btn').forEach(b => b.classList.remove('active'));
  Plotly.restyle('bubble-chart', {{visible: div.data.map(() => 'legendonly')}});
}}

// ── Cluster data (all clusters embedded) ─────────────────────
const CLUSTER_MAP = {cluster_map_json};

// ── Date range filter ────────────────────────────────────────
function applyDateFilter() {{
  const from = document.getElementById('date-from').value;
  const to   = document.getElementById('date-to').value;
  if (!from || !to) return;
  Plotly.relayout('bubble-chart', {{
    'xaxis.range': [from + ' 00:00:00', to + ' 23:59:59'],
  }});
}}

function resetDateFilter() {{
  document.getElementById('date-from').value = '2025-01-01';
  document.getElementById('date-to').value   = '2026-03-31';
  Plotly.relayout('bubble-chart', {{'xaxis.autorange': true}});
}}

// ── Cluster detail panel ──────────────────────────────────────
function closeDetail() {{
  document.getElementById('cluster-detail').classList.remove('visible');
}}

function renderItems(items, isFull) {{
  const container = document.getElementById('detail-items');
  container.innerHTML = '';

  if (!items || !items.length) {{
    container.innerHTML = '<p style="color:#aaa;font-size:13px">No items found.</p>';
    return;
  }}

  const heading = document.createElement('h4');
  heading.textContent = isFull
    ? items.length.toLocaleString() + ' items · sorted by likes'
    : 'Top 10 samples (run build_cluster_files.py for all)';
  container.appendChild(heading);

  items.forEach(s => {{
    const isTw  = s.source === 'twitter';
    const cls   = isTw ? 'tw' : 'yt';
    const likes = s.likes ? '♥ ' + Number(s.likes).toLocaleString() : '';
    const views = s.views ? '👁 ' + Number(s.views).toLocaleString() : '';
    const safeText = (s.text || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    const url   = s.url || '';

    const card  = document.createElement('div');
    card.className = 'sample-card ' + cls;

    const linkBtn = url
      ? '<a href="' + url + '" target="_blank" rel="noopener" class="open-link">' +
        (isTw ? '🔗 Open tweet' : '▶ Open video') + '</a>'
      : '';

    card.innerHTML =
      '<div class="sample-meta">' +
        '<span class="badge ' + cls + '">' + (isTw ? 'TW' : 'YT') + '</span>' +
        (s.author ? '<span class="author">@' + s.author + '</span>' : '') +
        (s.date   ? '<span>' + (s.date||'').slice(0,10) + '</span>' : '') +
        (likes    ? '<span class="likes">' + likes + '</span>' : '') +
        (views    ? '<span style="color:#888">' + views + '</span>' : '') +
        linkBtn +
      '</div>' +
      '<div class="sample-text">' + safeText + '</div>';
    container.appendChild(card);
  }});
}}

function fillMeta(c) {{
  const src      = c.source_dist || {{}};
  const tw       = src.twitter || 0;
  const ytKeys   = Object.keys(src).filter(k => k.toLowerCase().includes('youtube'));
  const yt       = ytKeys.reduce((s, k) => s + src[k], 0);
  const totalSrc = (tw + yt) || 1;
  const twPct    = Math.round(100 * tw / totalSrc);
  const ytPct    = 100 - twPct;

  document.getElementById('detail-title').textContent = c.label || ('Cluster ' + c.cluster_id);
  document.getElementById('detail-size').innerHTML    = '<strong>' + (c.size||0).toLocaleString() + '</strong> items';

  // Brand distribution: show % share bars
  const bd        = c.brand_dist || {{}};
  const bdTotal   = Object.values(bd).reduce((s, v) => s + v, 0) || 1;
  const topBrands = Object.entries(bd).sort((a, b) => b[1] - a[1]).slice(0, 5);
  const brandBars = topBrands.map(([b, n]) => {{
    const pct = Math.round(100 * n / bdTotal);
    return '<span style="display:inline-flex;align-items:center;gap:4px;margin-right:10px">'
      + '<span style="font-weight:600;font-size:12px">' + b + '</span>'
      + '<span style="display:inline-block;width:' + Math.max(4, pct * 0.6) + 'px;height:8px;background:#6366f1;border-radius:4px;opacity:0.7"></span>'
      + '<span style="font-size:11px;color:#888">' + pct + '%</span>'
      + '</span>';
  }}).join('');

  document.getElementById('detail-brands').innerHTML =
    '<div style="margin-top:4px">' + (brandBars || '—') + '</div>';
  document.getElementById('detail-src').innerHTML =
    '<span style="color:#1DA1F2;font-weight:600">🐦 ' + twPct + '% Twitter</span> · ' +
    '<span style="color:#FF0000;font-weight:600">📺 ' + ytPct + '% YouTube</span>';
  document.getElementById('detail-dates').innerHTML = '';
}}

function showClusterDetail(cid) {{
  const meta = CLUSTER_MAP[cid];
  if (!meta) return;

  // Show panel immediately with embedded samples (works with file://)
  fillMeta(meta);
  renderItems(meta.samples || [], false);
  document.getElementById('cluster-detail').classList.add('visible');

  // Then try to load full item list from pre-built JSON file
  // (works when served via python3 -m http.server — not file://)
  fetch('./cluster_data/cluster_' + cid + '.json')
    .then(r => {{ if (!r.ok) throw new Error('not found'); return r.json(); }})
    .then(data => {{
      fillMeta({{ ...meta, size: data.size, label: data.label || meta.label }});
      renderItems(data.items || [], true);
    }})
    .catch(() => {{
      // file:// or cluster_data/ not built yet — keep showing the 10 embedded samples
    }});
}}

// ── Plotly click handler ──────────────────────────────────────
(function attachClickHandler() {{
  const chartDiv = document.getElementById('bubble-chart');
  if (!chartDiv) return;
  chartDiv.on('plotly_click', function(data) {{
    if (!data || !data.points || !data.points.length) return;
    const pt  = data.points[0];
    const cid = pt.customdata && pt.customdata[4];
    if (cid !== undefined && cid !== null) showClusterDetail(cid);
  }});
}})();
</script>

</body>
</html>"""

    out_path.write_text(html, encoding="utf-8")
    return out_path


# ─────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────

def main():
    if not SUMMARY_FILE.exists():
        print(f"ERROR: clusters_summary.json not found at {SUMMARY_FILE}")
        print("Run cluster_topics.py first.")
        sys.exit(1)

    print("")
    print("=" * 65)
    print("  explore_clusters.py — Interactive Cluster Explorer")
    print(f"  Input  : {SUMMARY_FILE}")
    print(f"  Output : {OUTPUT_HTML}")
    print("=" * 65)

    with open(SUMMARY_FILE) as f:
        summary = json.load(f)

    clusters = summary["clusters"]
    print(f"  Loaded {len(clusters)} clusters, {summary['total_rows']:,} total rows")
    print("")

    t0  = time.time()
    out = build_html(summary, OUTPUT_HTML)
    print(f"")
    print(f"  Saved → {out}  ({out.stat().st_size/1024:.0f} KB)")
    print(f"  Time  : {time.time()-t0:.1f}s")
    print("")
    print("  Open in browser:")
    print(f"    open {out}")
    print("=" * 65)


if __name__ == "__main__":
    main()