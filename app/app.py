import os
import sys
import uuid
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from flask import (
    Flask,
    make_response,
    redirect,
    render_template,
    request,
    url_for,
)
from recombee_api_client.api_requests import (
    AddDetailView,
    GetItemValues,
    RecommendItemsToItem,
    RecommendItemsToUser,
    SetUserValues,
)
from recombee_api_client.exceptions import APIException

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from common import PATH_ITEMS, get_client  # noqa: E402

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-change-me")

COOKIE_NAME = "anon_user_id"
COOKIE_MAX_AGE = 60 * 60 * 24 * 30  # 30 zile
EXPLORATION_SLOT_INDEX = 9          # poziția 10 din 10 (index 0..9)

# Inițializare client Recombee (dacă .env nu e configurat, aplicația cade grațios pe fallback local)
try:
    recombee = get_client()
except SystemExit:
    recombee = None

# Cache ușor în memorie per anon_id pentru explicabilitate rapidă în UI
USER_STATE: dict[str, dict] = {}


def get_user_state(anon_id: str) -> dict:
    if anon_id not in USER_STATE:
        USER_STATE[anon_id] = {
            "fav_categories": [],
            "read_categories": [],
            "read_items": set(),
            "synced_meta": False,
        }
    return USER_STATE[anon_id]


def format_published(value) -> str:
    """Recombee intoarce data ca numar de secunde, iar in CSV e text ISO; o afisam ca 14.12.2026 08:17."""
    if value in (None, ""):
        return ""
    try:
        dt = datetime.fromtimestamp(float(value), tz=timezone.utc)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(str(value))
        except ValueError:
            return str(value)
    return dt.strftime("%d.%m.%Y %H:%M")


@lru_cache(maxsize=1)
def load_local_catalog() -> list[dict]:
    """Fallback local din data/processed/items.csv (folosit dacă Recombee nu răspunde sau pentru listarea categoriilor)."""
    if PATH_ITEMS.exists():
        df = pd.read_csv(PATH_ITEMS, dtype=str, keep_default_na=False)
        items = []
        for _, row in df.iterrows():
            items.append(
                {
                    "itemId": row.get("itemId", ""),
                    "title": row.get("title", "Fără titlu"),
                    "abstract": row.get("abstract", ""),
                    "category": row.get("category", "general"),
                    "subcategory": row.get("subcategory", ""),
                    "entities": [e for e in row.get("entities", "").split("|") if e],
                    "published": format_published(row.get("published", "")),
                }
            )
        return items
    return []


def detect_device(user_agent: str) -> str:
    ua = (user_agent or "").lower()
    if any(token in ua for token in ("mobile", "android", "iphone", "ipad")):
        return "mobile"
    return "desktop"


def detect_lang(accept_language: str | None) -> str:
    if not accept_language:
        return "ro"
    primary = accept_language.split(",")[0].strip().lower()
    return primary.split("-")[0] if primary else "ro"


def get_or_create_anon_id() -> tuple[str, bool]:
    existing = request.cookies.get(COOKIE_NAME)
    if existing:
        return existing, False
    return f"anon_{uuid.uuid4().hex[:12]}", True


def attach_cookie(response, anon_id: str, is_new: bool):
    if is_new:
        response.set_cookie(
            COOKIE_NAME,
            anon_id,
            max_age=COOKIE_MAX_AGE,
            httponly=True,
            samesite="Lax",
        )
    return response


def sync_user_context_if_needed(anon_id: str):
    """Trimite lang și device către Recombee o dată per sesiune/utilizator nou."""
    state = get_user_state(anon_id)
    if state["synced_meta"] or recombee is None:
        return
    try:
        recombee.send(
            SetUserValues(
                anon_id,
                {
                    "lang": detect_lang(request.headers.get("Accept-Language")),
                    "device": detect_device(request.headers.get("User-Agent", "")),
                },
                cascade_create=True,
            )
        )
        state["synced_meta"] = True
    except APIException as e:
        app.logger.warning("Eroare SetUserValues (context) pentru %s: %s", anon_id, e)


def normalize_recomm(rec: dict) -> dict:
    vals = rec.get("values", {})
    return {
        "itemId": rec["id"],
        "title": vals.get("title") or rec["id"],
        "abstract": vals.get("abstract") or "",
        "category": vals.get("category") or "general",
        "subcategory": vals.get("subcategory") or "",
        "entities": vals.get("entities") or [],
        "published": format_published(vals.get("published")),
        "is_exploration": False,
        "reason": "",
    }


def build_explanation(item: dict, state: dict, mode: str = "for-you", source_article: dict | None = None) -> str:
    """Construiește o explicație clară în română sub fiecare recomandare."""
    if item.get("is_exploration"):
        return f"Loc de explorare (1 din 10): articol nou din categoria {item['category']}"

    cat = item.get("category", "general")
    subcat = item.get("subcategory", "")

    if mode == "related" and source_article:
        shared_entities = set(item.get("entities", [])) & set(source_article.get("entities", []))
        if shared_entities:
            return f"Similar cu articolul citit (subiecte comune în {cat})"
        if cat == source_article.get("category"):
            return f"Pentru că citești acest articol din {cat}"
        return "Recomandat pe baza contextului articolului curent"

    if mode == "trending":
        return f"Popular acum în {cat}"

    # 1. Istoric recent de lectură
    if cat in state["read_categories"]:
        return f"Pentru că citești {cat}" + (f" ({subcat})" if subcat else "")

    # 2. Preferințe declarate la onboarding
    if cat in state["fav_categories"]:
        return f"Pentru că ai ales categoria {cat} la onboarding"

    # 3. Fallback general
    return f"Recomandat pentru profilul tău · {cat}"


def fetch_exploration_article(anon_id: str, exclude_ids: set[str], state: dict) -> dict | None:
    """Obține 1 articol nou (recent și necitit) pentru slotul de explorare (1 din 10)."""
    seen_all = exclude_ids | state["read_items"]

    # Încercare 1: Recombee cu filtru pe articole publicate recent (ultimele 48h, timestamp în secunde)
    if recombee is not None:
        cutoff_ts = int((datetime.now(timezone.utc) - timedelta(hours=48)).timestamp())
        try:
            res = recombee.send(
                RecommendItemsToUser(
                    anon_id,
                    count=5,
                    scenario="for-you",
                    filter=f"'published' >= {cutoff_ts}",
                    return_properties=True,
                    cascade_create=True,
                )
            )
            for rec in res.get("recomms", []):
                if rec["id"] not in seen_all:
                    item = normalize_recomm(rec)
                    item["is_exploration"] = True
                    return item
        except APIException as e:
            app.logger.info("Fallback explorare fără filtru strict de timp: %s", e)

    # Încercare 2: cel mai nou articol din catalogul local care nu e deja în listă sau citit
    catalog = load_local_catalog()
    if catalog:
        newest = sorted(catalog, key=lambda x: x.get("published", ""), reverse=True)
        for art in newest:
            if art["itemId"] not in seen_all:
                art_copy = dict(art)
                art_copy["is_exploration"] = True
                return art_copy
    return None


def inject_exploration_slot(items: list[dict], anon_id: str, state: dict, total_count: int = 10) -> list[dict]:
    """Asigură regula: 1 din 10 = articol nou (slot de explorare)."""
    feed = items[:total_count]
    existing_ids = {it["itemId"] for it in feed}
    exploration_item = fetch_exploration_article(anon_id, existing_ids, state)

    if exploration_item is None:
        return feed

    if len(feed) >= total_count:
        feed[EXPLORATION_SLOT_INDEX] = exploration_item
    else:
        feed.append(exploration_item)
    return feed


@app.route("/")
def index():
    anon_id, is_new = get_or_create_anon_id()
    sync_user_context_if_needed(anon_id)
    state = get_user_state(anon_id)

    articles: list[dict] = []
    error_msg = None

    if recombee is not None:
        params = {
            "count": 10,
            "scenario": "for-you",
            "return_properties": True,
            "cascade_create": True,
        }
        # Categoriile alese la onboarding primesc scor de 3 ori mai mare (booster ReQL)
        if state["fav_categories"]:
            categorii = ", ".join(f'"{c}"' for c in state["fav_categories"])
            params["booster"] = f"if 'category' in {{{categorii}}} then 3 else 1"
        try:
            res = recombee.send(RecommendItemsToUser(anon_id, **params))
            articles = [normalize_recomm(r) for r in res.get("recomms", [])]
        except APIException as e:
            error_msg = f"Eroare Recombee (for-you): {e}"

    if not articles:
        articles = [dict(a, is_exploration=False, reason="") for a in load_local_catalog()[:10]]

    # Aplică slotul de explorare (1 din 10 = articol nou) și generează explicațiile
    articles = inject_exploration_slot(articles, anon_id, state, total_count=10)
    for art in articles:
        art["reason"] = build_explanation(art, state, mode="for-you")

    ctx = {
        "anon_id": anon_id,
        "articles": articles,
        "fav_categories": state["fav_categories"],
        "error_msg": error_msg,
    }
    return attach_cookie(make_response(render_template("index.html", **ctx)), anon_id, is_new)


@app.route("/onboarding", methods=["GET", "POST"])
def onboarding():
    anon_id, is_new = get_or_create_anon_id()
    state = get_user_state(anon_id)

    catalog = load_local_catalog()
    categories = sorted({a["category"] for a in catalog if a.get("category")}) or [
        "news",
        "sports",
        "finance",
        "entertainment",
        "lifestyle",
        "health",
        "travel",
        "foodanddrink",
    ]

    if request.method == "POST":
        selected = request.form.getlist("categories")
        lang = detect_lang(request.headers.get("Accept-Language"))
        device = detect_device(request.headers.get("User-Agent", ""))

        state["fav_categories"] = selected
        state["synced_meta"] = True

        if recombee is not None:
            try:
                recombee.send(
                    SetUserValues(
                        anon_id,
                        {
                            "lang": lang,
                            "device": device,
                            "fav_categories": selected,
                        },
                        cascade_create=True,
                    )
                )
            except APIException as e:
                app.logger.error("Eroare SetUserValues la onboarding: %s", e)

        resp = make_response(redirect(url_for("index")))
        return attach_cookie(resp, anon_id, is_new)

    ctx = {
        "anon_id": anon_id,
        "categories": categories,
        "selected_categories": state["fav_categories"],
        "detected_lang": detect_lang(request.headers.get("Accept-Language")),
        "detected_device": detect_device(request.headers.get("User-Agent", "")),
    }
    return attach_cookie(make_response(render_template("onboarding.html", **ctx)), anon_id, is_new)


@app.route("/article/<item_id>")
def article_detail(item_id: str):
    anon_id, is_new = get_or_create_anon_id()
    sync_user_context_if_needed(anon_id)
    state = get_user_state(anon_id)

    article = None
    related: list[dict] = []

    if recombee is not None:
        # 1. Înregistrează click-ul / vizualizarea în Recombee (AddDetailView)
        try:
            recombee.send(
                AddDetailView(
                    anon_id,
                    item_id,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    cascade_create=True,
                )
            )
        except APIException as e:
            app.logger.warning("Eroare AddDetailView(%s, %s): %s", anon_id, item_id, e)

        # 2. Preia detaliile articolului din Recombee
        try:
            vals = recombee.send(GetItemValues(item_id))
            article = {
                "itemId": item_id,
                "title": vals.get("title") or item_id,
                "abstract": vals.get("abstract") or "",
                "category": vals.get("category") or "general",
                "subcategory": vals.get("subcategory") or "",
                "entities": vals.get("entities") or [],
                "published": format_published(vals.get("published")),
            }
        except APIException:
            article = None

    if article is None:
        local = next((a for a in load_local_catalog() if a["itemId"] == item_id), None)
        article = local or {
            "itemId": item_id,
            "title": f"Articol {item_id}",
            "abstract": "Detaliile articolului nu au fost găsite în catalog.",
            "category": "general",
            "subcategory": "",
            "entities": [],
            "published": "",
        }

    # Actualizează istoricul local al utilizatorului pentru explicații dinamice
    state["read_items"].add(item_id)
    if article.get("category") and article["category"] not in state["read_categories"]:
        state["read_categories"].insert(0, article["category"])

    # 3. Recomandări item-to-item (RecommendItemsToItem)
    if recombee is not None:
        try:
            res = recombee.send(
                RecommendItemsToItem(
                    item_id,
                    target_user_id=anon_id,
                    count=4,
                    scenario="read-next",
                    return_properties=True,
                    cascade_create=True,
                )
            )
            related = [normalize_recomm(r) for r in res.get("recomms", [])]
        except APIException as e:
            app.logger.warning("Eroare RecommendItemsToItem(%s): %s", item_id, e)

    if not related:
        related = [
            dict(a, is_exploration=False, reason="")
            for a in load_local_catalog()
            if a["itemId"] != item_id and a["category"] == article["category"]
        ][:4]

    for rel in related:
        rel["reason"] = build_explanation(rel, state, mode="related", source_article=article)

    ctx = {
        "anon_id": anon_id,
        "article": article,
        "related": related,
    }
    return attach_cookie(make_response(render_template("article.html", **ctx)), anon_id, is_new)


@app.route("/trending")
def trending():
    anon_id, is_new = get_or_create_anon_id()
    sync_user_context_if_needed(anon_id)
    state = get_user_state(anon_id)

    articles: list[dict] = []
    if recombee is not None:
        try:
            res = recombee.send(
                RecommendItemsToUser(
                    anon_id,
                    count=10,
                    scenario="trending",
                    return_properties=True,
                    cascade_create=True,
                )
            )
            articles = [normalize_recomm(r) for r in res.get("recomms", [])]
        except APIException as e:
            app.logger.warning("Eroare Recombee (trending): %s", e)

    if not articles:
        articles = [dict(a, is_exploration=False, reason="") for a in load_local_catalog()[:10]]

    for art in articles:
        art["reason"] = build_explanation(art, state, mode="trending")

    ctx = {
        "anon_id": anon_id,
        "articles": articles,
    }
    return attach_cookie(make_response(render_template("trending.html", **ctx)), anon_id, is_new)


@app.route("/recent")
def recent():
    anon_id, is_new = get_or_create_anon_id()
    sync_user_context_if_needed(anon_id)

    articles: list[dict] = []
    if recombee is not None:
        try:
            res = recombee.send(
                RecommendItemsToUser(
                    anon_id,
                    count=10,
                    scenario="recent",
                    return_properties=True,
                    cascade_create=True,
                )
            )
            articles = [normalize_recomm(r) for r in res.get("recomms", [])]
        except APIException as e:
            app.logger.warning("Eroare Recombee (recent): %s", e)

    if not articles:
        catalog = sorted(load_local_catalog(), key=lambda a: a.get("published", ""), reverse=True)
        articles = [dict(a, is_exploration=False, reason="") for a in catalog[:10]]

    for art in articles:
        art["reason"] = f"Publicat recent · {art['category']}"

    ctx = {"anon_id": anon_id, "articles": articles}
    return attach_cookie(make_response(render_template("recent.html", **ctx)), anon_id, is_new)


@app.route("/login-as/<user_id>")
def login_as(user_id: str):
    """Pentru demo: schimba utilizatorul curent (ex. /login-as/U13740 sau /login-as/demo_nou)."""
    resp = make_response(redirect(url_for("index")))
    resp.set_cookie(COOKIE_NAME, user_id, max_age=COOKIE_MAX_AGE, httponly=True, samesite="Lax")
    return resp


@app.route("/login-as")
def login_as_form():
    """Formularul din bara de sus trimite ?user=...; un nume gol inseamna utilizator nou."""
    user_id = request.args.get("user", "").strip()
    if not user_id:
        return redirect(url_for("new_user"))
    return redirect(url_for("login_as", user_id=user_id))


@app.route("/new-user")
def new_user():
    """Pentru demo: incepe ca un vizitator nou, fara istoric (cold start)."""
    resp = make_response(redirect(url_for("index")))
    resp.set_cookie(COOKIE_NAME, f"anon_{uuid.uuid4().hex[:12]}",
                    max_age=COOKIE_MAX_AGE, httponly=True, samesite="Lax")
    return resp


if __name__ == "__main__":
    app.run(debug=True, port=5000)