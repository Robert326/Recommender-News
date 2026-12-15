import random
import zipfile
from datetime import datetime, timedelta, timezone

import pandas as pd

from common import PATH_INTERACTIONS, PATH_ITEMS, PATH_PROCESSED, PATH_MIND_ZIP, PATH_VALID

MAX_ITEMS = 10_000
MAX_INTERACTIONS = 50_000
TRAIN_ROWS_TO_SCAN = 3_000_000
VALID_ROWS_TO_SCAN = 300_000
DAYS_SPAN = 7
SEED = 42

# Utilizatorul real folosit ca exemplu in prezentare; il pastram mereu in subset.
KEEP_USERS = {"U13740"}


def read_news(zf: zipfile.ZipFile) -> pd.DataFrame:
    with zf.open("news_corpus.tsv") as f:
        news = pd.read_csv(f, sep="\t", dtype=str, keep_default_na=False)
    news = news.rename(columns={"news_id": "itemId", "cat": "category", "sub_cat": "subcategory"})
    return news


def read_clicks(zf: zipfile.ZipFile) -> pd.DataFrame:
    """Citeste train.csv pe bucati si pastreaza doar click-urile (click = 1)."""
    cols = ["imp_id", "click", "hour", "user_id", "news_id", "news_his"]
    parts, scanned = [], 0
    with zf.open("train.csv") as f:
        for chunk in pd.read_csv(f, usecols=cols, dtype=str, chunksize=500_000):
            scanned += len(chunk)
            parts.append(chunk[chunk["click"] == "1"])
            if scanned >= TRAIN_ROWS_TO_SCAN:
                break
    clicks = pd.concat(parts, ignore_index=True)
    clicks["imp_id"] = clicks["imp_id"].astype(int)
    print(f"  train.csv: {scanned:,} randuri citite, {len(clicks):,} click-uri")
    return clicks


def pick_users(clicks: pd.DataFrame) -> pd.DataFrame:
    """Alege utilizatori intregi (cu tot istoricul lor) pana la ~MAX_INTERACTIONS click-uri.

    Fiecare utilizator aduce: click-urile din impresii + articolele din istoricul lui (news_his).
    """
    random.seed(SEED)
    per_user = clicks.groupby("user_id")
    users = list(per_user.groups.keys())
    random.shuffle(users)
    for u in KEEP_USERS:
        if u in users:
            users.remove(u)
            users.insert(0,u)

    rows, total = [], 0
    for user in users:
        g = per_user.get_group(user) # toate clickurile de la utilizator
        first_imp = g["imp_id"].min() 
        his = g["news_his"].iloc[0]
        history = [n for n in his.split("^") if n] if isinstance(his, str) else []
        # istoricul vine inaintea primei impresii; click-urile din impresii dupa
        user_rows = []
        for news_id in history:
            user_rows.append((user, news_id, first_imp - 0.5))
        # ("U13740", "N55189", 0.5)    din istoric
        for _, row in g.iterrows():
            user_rows.append((user, row["news_id"], row["imp_id"]))
        # ("U13740", "N55689", 1)      # click in impresia 1
        rows.extend(user_rows)
        total += len(user_rows)
        if total >= MAX_INTERACTIONS:
            break
    df = pd.DataFrame(rows, columns=["userId", "itemId", "order"]).drop_duplicates(["userId", "itemId"])
    return df


def main():
    if not PATH_MIND_ZIP.exists():
        raise SystemExit(f"Nu gasesc {PATH_MIND_ZIP}. Pune MIND_small_x1.zip in data/raw/.")
    PATH_PROCESSED.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(PATH_MIND_ZIP) as zf:
        print("se citesc articolele")
        news = read_news(zf)
        print(f"news_corpus.tsv: {len(news):,} articole")
        print("se citesc click-urile")
        clicks = read_clicks(zf)

        inter = pick_users(clicks)

        # Articolele: cele mai citite din subset, maxim MAX_ITEMS
        top_items = inter["itemId"].value_counts().head(MAX_ITEMS).index
        inter = inter[inter["itemId"].isin(top_items)] # clickuri de pe articole pastrate
        items = news[news["itemId"].isin(top_items)].copy() # detaliile la articole 
        inter = inter[inter["itemId"].isin(items["itemId"])]

        # PROBLEMA CUNOSCUTA: varianta de pe Hugging Face are doar ora, nu si data.
        # Generam o data de publicare artificiala: ordinea primei aparitii a articolului
        # (dupa imp_id) e intinsa pe ultimele DAYS_SPAN zile.
        now = datetime.now(timezone.utc).replace(microsecond=0)
        start = now - timedelta(days=DAYS_SPAN)

        # articolele ordonate dupa prima aparitie in date
        articles = inter.groupby("itemId")["order"].min().sort_values().index

        # distanta (in secunde) intre doua articole consecutive
        step = DAYS_SPAN * 86400 * 0.95 / max(len(articles) - 1, 1)

        published = {}
        for i, item in enumerate(articles):
            published[item] = start + timedelta(seconds=int(i * step))

        items["published"] = items["itemId"].map(lambda i: published[i].isoformat())

        # Click-ul vine dupa publicarea articolului (intre 5 min si 6 ore), dar nu in viitor
        rnd = random.Random(SEED)
        def click_time(item):
            t = published[item] + timedelta(minutes=rnd.randint(5, 360))
            return min(t, now).isoformat()
        inter["timestamp"] = inter["itemId"].map(click_time)

        # Entitatile Wikidata: "Q80976^Q43274" -> lista (proprietate de tip set)
        def entities(row):
            ids = set(row["title_entities"].split("^")) | set(row["abstract_entities"].split("^"))
            return "|".join(sorted(e for e in ids if e))
        items["entities"] = items.apply(entities, axis=1)
        items = items[["itemId", "title", "abstract", "category", "subcategory", "entities", "published"]]

        items.to_csv(PATH_ITEMS, index=False)
        inter[["userId", "itemId", "timestamp"]].to_csv(PATH_INTERACTIONS, index=False)

        # Esantion din valid.csv pentru evaluare: doar impresiile cu articole din catalog
        print("Citesc un esantion din valid.csv...")
        with zf.open("valid.csv") as f:
            valid = pd.read_csv(f, usecols=["imp_id", "click", "user_id", "news_id"],
                                dtype=str, nrows=VALID_ROWS_TO_SCAN)
        valid = valid[valid["news_id"].isin(items["itemId"])]
        valid.to_csv(PATH_VALID, index=False)

    print("\nGata:")
    print(f"  {PATH_ITEMS.name}: {len(items):,} articole, {items['category'].nunique()} categorii")
    print(f"  {PATH_INTERACTIONS.name}: {len(inter):,} click-uri de la {inter['userId'].nunique():,} utilizatori")
    print(f"  {PATH_VALID.name}: {len(valid):,} randuri pentru evaluare")
    print("\nCategorii:", items["category"].value_counts().head(8).to_dict())


if __name__ == "__main__":
    main()
