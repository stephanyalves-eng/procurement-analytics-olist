"""Report chrome for Olist Supplier Lens: header, navigation row, Home page and the line icons they use.

Imported by build_pages.py (page layout) and build_tmdl.py (registered resources). Copied from
the SDL standard layout (powerbi-standard-layout) with the Olist pages, texts and Home content.

Colors are looked up in dashboard/powerbi/tokens.json; none is typed here. The logo is the
author's own vector (assets/brand/sa-monogram-c2-forest.svg, used as is); on the dark header only
its forest fill is swapped for the ivory token. Icons are simple 24 px line icons. The Home page
opens with the author's illustration of the seller, the hand-off and the carrier (build_cover.py).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
T = json.loads((HERE / "tokens.json").read_text(encoding="utf-8"))["light"]

FOREST, FOREST_HOVER = T["sa-forest-900"], T["sa-forest-700"]
IVORY, PAPER, WHITE = T["sa-ivory"], T["sa-paper"], T["sa-white"]
SAGE_LIGHT, SAGE, SAGE_ALT = T["sa-sage-200"], T["sa-sage-500"], T["sa-sage-100"]
BORDER, INK, MUTED = T["sa-gray-200"], T["sa-near-black"], T["sa-gray-600"]
SERIF, SANS, MONO = "Newsreader", "IBM Plex Sans", "IBM Plex Mono"
SCHEMA_VISUAL = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"

LOGO_SRC = HERE / "assets" / "brand" / "sa-monogram-c2-forest.svg"
HERO_SRC = HERE / "assets" / "brand" / "home-hero.jpg"  # built by build_cover.py
LOGO_FOREST_FILL = "#0B302B"  # the fill inside the official SVG that is swapped on dark backgrounds
TITLE = "Olist Supplier Lens"

NAV = [  # (page id, label)
    ("spend", "Spend"),
    ("delivery", "Dispatch & Delivery"),
    ("scorecard", "Scorecard"),
    ("weights", "Score Weights"),
    ("action", "Action Matrix"),
    ("methodology", "Methodology"),
]

ICONS = {
    "home": "M3 11l9-8 9 8M5 10v10h14V10M10 20v-6h4v6",
    "chart": "M4 20V10M10 20V4M16 20v-8M22 20H2",
    "grid": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    "docsearch": "M6 3h8l4 4v5M6 3v18h6M14 3v4h4M17 20a3 3 0 100-6 3 3 0 000 6M19.2 18.2L22 21",
    "shield": "M12 3l8 3v6c0 4.5-3.3 7.8-8 9-4.7-1.2-8-4.5-8-9V6zM8.5 12l2.5 2.5 4.5-5",
    "info": "M12 21a9 9 0 100-18 9 9 0 000 18M12 11v5M12 8v.1",
    "calendar": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
    "layers": "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
}
ICON_COLORS = {"ivory": IVORY, "forest": FOREST, "sage": SAGE_LIGHT}


def icon_svg(name: str, color: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="{ICONS[name]}"/></svg>\n'
    )


def resources() -> dict[str, str | bytes]:
    """Registered image resources: {file name: svg text}."""
    logo = LOGO_SRC.read_text(encoding="utf-8")
    assert LOGO_FOREST_FILL in logo
    files: dict[str, str | bytes] = {
        "sa-monogram-ivory.svg": logo.replace(LOGO_FOREST_FILL, IVORY),
        "sa-monogram-forest.svg": logo,
    }
    for name in ICONS:
        for cname, color in ICON_COLORS.items():
            files[f"icon-{name}-{cname}.svg"] = icon_svg(name, color)
    files["home-hero.jpg"] = HERO_SRC.read_bytes()
    return files


# ---------------------------------------------------------------------------------- spec helpers
def _lit(v) -> dict:
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def _fill(color: str) -> dict:
    return {"solid": {"color": _lit(color)}}


def _spec(vid: str, kind: str, pos: list[int], **kw) -> dict:
    return {"id": vid, "type": kind, "pos": pos, **kw}


def header(page_id: str) -> list[dict]:
    """Header band, logo, wordmark, Home button and the navigation row for one page."""
    v = [
        _spec(
            "c_logo",
            "image",
            [20, 4, 48, 48],
            res="sa-monogram-ivory.svg",
            alt="Stephany Alves monogram",
        ),
        _spec(
            "c_wordmark",
            "rich",
            [76, 4, 244, 48],
            paras=[
                [("Stephany Alves", {"fontFamily": SERIF, "fontSize": "13pt", "color": IVORY})],
                [
                    (
                        "SIGNAL & STRUCTURE",
                        {"fontFamily": SANS, "fontSize": "7pt", "color": SAGE_LIGHT},
                    )
                ],
            ],
        ),
        _spec(
            "c_home",
            "nav",
            [1136, 12, 124, 32],
            target="home",
            label="Home",
            style="header",
            alt="Go to the Home page",
        ),
    ]
    for i, (target, label) in enumerate(NAV):
        v.append(
            _spec(
                f"c_nav_{target}",
                "nav",
                [20 + i * 156, 58, 150, 30],
                target=target,
                label=label,
                style="tab_on" if target == page_id else "tab",
                alt=f"Go to {label}",
            )
        )
    return v


def meta() -> dict:
    """Coverage of the seller-month fact, read from the exported CSV."""
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    with (DATA / "fact_seller_month.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    months = sorted({r["month"] for r in rows})
    lo, hi = months[0], months[-1]
    with (DATA / "dim_seller.csv").open(encoding="utf-8") as f:
        sellers = sum(1 for _ in csv.DictReader(f))
    span = f"{names[int(lo[5:7]) - 1]} {lo[:4]} to {names[int(hi[5:7]) - 1]} {hi[:4]}"
    return {"span": span, "sellers": f"{sellers:,}"}


def _t(text: str, family: str, size: str, color: str, weight: str | None = None) -> tuple:
    st = {"fontFamily": family, "fontSize": size, "color": color}
    if weight:
        st["fontWeight"] = weight
    return (text, st)


# The cover picture runs left to right through the chain the report measures. Each stage is named on
# the strip at the bottom of the picture.
STAGES = [  # (label, x, width), aligned with the people and the box in the picture
    ("Seller  ·  picks, packs and dispatches", 20, 440),
    ("Hand-off  ·  the deadline the seller controls", 470, 400),
    ("Carrier  ·  last-mile delivery", 960, 300),
]
HOME_KPIS = [  # (card title, measure, alt text)
    ("Item spend (BRL)", "Spend", "Total item spend in reais, Jan 2017 to Aug 2018"),
    (
        "Sellers holding 80% of spend",
        "Sellers for 80% of Spend",
        "Number of sellers, ranked by spend, that hold 80 percent of it",
    ),
    (
        "Dispatched on time",
        "Dispatch On Time %",
        "Share of orders the seller dispatched by its shipping deadline",
    ),
    ("Scored sellers (30+ orders)", "Scored Sellers", "Sellers that receive a scorecard score"),
    (
        "Priority sellers",
        "Priority Sellers",
        "Sellers with high spend and a tier C score: the action shortlist",
    ),
]
CARDS = [  # (target page, icon, title, description)
    ("spend", "chart", "Spend &\nConcentration", "Pareto, categories, single-source risk."),
    ("delivery", "calendar", "Dispatch &\nDelivery", "Seller dispatch versus delivery."),
    ("scorecard", "grid", "Supplier\nScorecard", "Sellers ranked within category."),
    ("weights", "layers", "Score\nWeights", "Move the weights, test the ranking."),
    ("action", "docsearch", "Action\nMatrix", "Spend vs score: who to act on first."),
    ("methodology", "info", "Methodology\n ", "Definitions, premises, limitations."),
]


def home_page() -> dict:
    """The Home page: the chain in one picture, the question, one KPI per stage, then navigation.

    Text boxes are sized with room for Desktop's inner padding (about 14 px).
    """
    m = meta()
    v: list[dict] = []
    # the page title text box is the full-width Deep Forest band; logo and wordmark sit on it
    v.append(
        _spec(
            "title",
            "rich",
            [0, 0, 1280, 56],
            fill=FOREST,
            align="center",
            paras=[[_t(TITLE, SERIF, "18pt", IVORY)]],
        )
    )
    brand = header("home")[:2]  # logo, wordmark: same as every page
    v += [{**b, "id": "h_" + b["id"][2:]} for b in brand]
    v.append(
        _spec(
            "h_cover",
            "image",
            [0, 56, 1280, 300],
            res="home-hero.jpg",
            alt=(
                "A seller scans a packed order at the counter of a small shop and hands the box "
                "to a smiling courier; his green delivery van waits outside"
            ),
        )
    )
    for i, (label, x, w) in enumerate(STAGES):
        v.append(
            _spec(
                f"h_stage_{i}",
                "rich",
                [x, 322, w, 34],
                paras=[[_t(label, SANS, "10pt", IVORY, "bold")]],
            )
        )
    v.append(
        _spec(
            "h_hero_title",
            "rich",
            [20, 362, 660, 54],
            paras=[[_t("Which suppliers should we act on first?", SERIF, "24pt", FOREST)]],
        )
    )
    v.append(
        _spec(
            "h_hero_text",
            "rich",
            [690, 364, 570, 54],
            paras=[
                [
                    _t(
                        "99k Olist orders read as a supply base: sellers as suppliers, item "
                        "price as spend. Each seller is measured at the hand-off it controls.",
                        SANS,
                        "10pt",
                        INK,
                    )
                ]
            ],
        )
    )
    for i, (title, measure, alt) in enumerate(HOME_KPIS):
        v.append(
            _spec(
                f"h_kpi_{i}",
                "card",
                [20 + i * 250, 422, 238, 80],
                title=title,
                measures=[measure],
                alt=alt,
            )
        )
    top = 510
    cw = (1240 - 12 * (len(CARDS) - 1)) // len(CARDS)  # six cards across the 1240 px content width
    for i, (target, ic, title, desc) in enumerate(CARDS):
        x = 20 + i * (cw + 12)
        flat = " ".join(title.split())
        # three visuals per card: one filled, rounded text box (title and description, with a spacer
        # line where the icon sits), the icon, and a transparent button on top that makes the whole
        # card clickable (a filled button on top would hide the text and the icon)
        v.append(
            _spec(
                f"h_card_{i}",
                "rich",
                [x, top, cw, 122],
                fill=FOREST,
                radius=6,
                paras=[[_t(" ", SANS, "16pt", IVORY)]]
                + [[_t(line, SANS, "11pt", IVORY, "bold")] for line in title.split("\n")]
                + [[_t(desc, SANS, "9pt", SAGE_LIGHT)]],
            )
        )
        v.append(
            _spec(
                f"h_card_icon_{i}",
                "image",
                [x + 6, top + 8, 24, 24],
                res=f"icon-{ic}-ivory.svg",
                alt=flat,
            )
        )
        v.append(
            _spec(
                f"h_card_btn_{i}",
                "nav",
                [x, top, cw, 122],
                target=target,
                label="",
                style="ghost",
                alt=f"Open {flat}",
            )
        )
    items = [
        ("Olist Brazilian e-commerce (Kaggle)", f"Public data, {m['span']}"),
        ("Pipeline", "DuckDB SQL in three layers, Python, 38 tests"),
        ("Scorecard", f"{m['sellers']} sellers; 6 metrics, percentiles within category"),
    ]
    for i, (head, text) in enumerate(items):
        x = 20 + i * 420
        v.append(
            _spec(
                f"h_meta_{i}",
                "rich",
                [x, 640, 400, 46],
                paras=[[_t(head, SANS, "9pt", FOREST, "bold")], [_t(text, SANS, "9pt", INK)]],
            )
        )
    v.append(_spec("footer", "textbox", [20, 690, 1240, 28], text="footer"))
    return {
        "id": "home",
        "title": f"Home | {TITLE}",
        "question": "Where do I start, and which page answers my question?",
        "decisions": [],
        "chrome": False,
        "visuals": v,
    }


# ------------------------------------------------------------------------------ visual rendering
def _container(
    alt: str | None, bg: str | None = None, border: str | None = None, radius: int = 0
) -> dict:
    c: dict = {
        "visualHeader": [{"properties": {"show": _lit(False)}}],
        # the theme turns visual titles on for every visual; on a text box that adds an empty
        # title row (about 28 px) above the content, which pushed the header band down
        "title": [{"properties": {"show": _lit(False)}}],
    }
    if bg:
        c["background"] = [
            {"properties": {"show": _lit(True), "color": _fill(bg), "transparency": _lit(0)}}
        ]
    else:
        c["background"] = [{"properties": {"show": _lit(False)}}]
    if border:
        c["border"] = [
            {
                "properties": {
                    "show": _lit(True),
                    "color": _fill(border),
                    "radius": _lit(radius),
                    "width": _lit(1),
                }
            }
        ]
    else:
        c["border"] = [{"properties": {"show": _lit(False)}}]
    if alt:
        c["general"] = [{"properties": {"altText": _lit(alt)}}]
    return c


def _runs(paras, align: str | None = None) -> list[dict]:
    out = []
    for runs in paras:
        p: dict = {"textRuns": []}
        for text, st in runs:
            style = {k: v for k, v in st.items()}
            p["textRuns"].append({"value": text, "textStyle": style})
        if align:
            p["horizontalTextAlignment"] = align
        out.append(p)
    return out


def visual(v: dict, page_ids: dict[str, str]) -> dict:
    """Render a chrome spec visual ('rect', 'image', 'rich' or 'nav') as a PBIR visual body."""
    kind = v["type"]
    if kind == "rect":  # an empty text box: its container background and border draw the rectangle
        return {
            "visualType": "textbox",
            "objects": {
                "general": [{"properties": {"paragraphs": [{"textRuns": [{"value": " "}]}]}}]
            },
            "visualContainerObjects": _container(None, v["fill"], None, v.get("radius", 0)),
        }
    if kind == "rich":
        return {
            "visualType": "textbox",
            "objects": {
                "general": [{"properties": {"paragraphs": _runs(v["paras"], v.get("align"))}}]
            },
            # a text box can carry its own filled, rounded background (no separate rectangle)
            "visualContainerObjects": _container(
                None,
                v.get("fill"),
                v["fill"] if v.get("fill") and v.get("radius") else None,
                v.get("radius", 0),
            ),
        }
    if kind == "image":
        return {
            "visualType": "image",
            "objects": {
                "general": [
                    {
                        "properties": {
                            "imageUrl": {
                                "expr": {
                                    "ResourcePackageItem": {
                                        "PackageName": "RegisteredResources",
                                        "PackageType": 1,
                                        "ItemName": v["res"],
                                    }
                                }
                            }
                        }
                    }
                ],
                # fill the box edge to edge (the default fit left a margin around the picture)
                "imageScaling": [{"properties": {"imageScalingType": _lit("Fill")}}],
            },
            "visualContainerObjects": {
                **_container(v.get("alt")),
                "padding": [
                    {
                        "properties": {
                            "top": _lit(0),
                            "bottom": _lit(0),
                            "left": _lit(0),
                            "right": _lit(0),
                        }
                    }
                ],
            },
        }
    assert kind == "nav", kind
    style = v["style"]
    fill, text_color, outline = {
        "header": (FOREST_HOVER, IVORY, None),
        "tab_on": (FOREST, IVORY, None),
        "tab": (PAPER, INK, BORDER),
        "ghost": (None, IVORY, None),  # transparent: sits over a Home card to make it clickable
    }[style]
    objects: dict = {
        "icon": [{"properties": {"shapeType": _lit("blank")}}],
        "text": [
            {
                "properties": {
                    "show": _lit(bool(v["label"])),
                    "text": _lit(v["label"]),
                    "fontColor": _fill(text_color),
                    "fontSize": _lit(11),
                    "fontFamily": _lit(SANS),
                    "bold": _lit(style == "tab_on"),
                    "horizontalAlignment": _lit("center"),
                }
            }
        ],
        "fill": [
            {
                "properties": {
                    "show": _lit(fill is not None),
                    **({"fillColor": _fill(fill), "transparency": _lit(0)} if fill else {}),
                }
            }
        ],
        "outline": [
            {
                "properties": {
                    "show": _lit(outline is not None),
                    **({"lineColor": _fill(outline), "weight": _lit(1)} if outline else {}),
                }
            }
        ],
        "shape": [{"properties": {"roundEdge": _lit(6)}}],
    }
    # Desktop writes `show` in an entry without a selector and the state's properties (text,
    # colors, font) in a second entry under the default state; icon is only the default state.
    objects["icon"][0]["selector"] = {"id": "default"}
    for name in ("text", "fill", "outline"):
        props = objects[name][0]["properties"]
        show = {"show": props.pop("show")}
        objects[name] = [{"properties": show}]
        if props:
            objects[name].append({"properties": props, "selector": {"id": "default"}})
    container = _container(v.get("alt"))
    container["visualLink"] = [
        {
            "properties": {
                "show": _lit(True),
                "type": _lit("PageNavigation"),
                "navigationSection": _lit(page_ids[v["target"]]),
            }
        }
    ]
    return {"visualType": "actionButton", "objects": objects, "visualContainerObjects": container}
