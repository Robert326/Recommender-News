"""Pasul 6 (optional): evaluare pe valid.csv, ca in lucrarea MIND.

La fiecare impresie din valid.csv utilizatorul a avut in fata o lista scurta de articole si a dat
click pe unul sau mai multe. Ii dam lui Recombee aceeasi lista (cu un filtru ReQL) si ne uitam pe ce
loc pune articolul pe care s-a dat click.

Comparam cu:
- o ordine aleatoare (cat ar iesi din noroc)
- ordinea dupa popularitate (cate click-uri are articolul in interactions.csv)

Metrici:
- hit@1: cat de des articolul cu click e primul in lista
- MRR: media lui 1/locul articolului cu click (1 = mereu primul)
"""
import random
import zipfile

import pandas as pd
from recombee_api_client.api_requests import RecommendItemsToUser
from recombee_api_client.exceptions import APIException

from common import PATH_INTERACTIONS, PATH_ITEMS, PATH_MIND_ZIP, get_client

client = get_client()
MAX_IMPRESII = 200      # fiecare impresie = o cerere Recombee (din cota lunara)
SEED = 42


def load_impressions():
    """Cauta in tot valid.csv impresiile utilizatorilor pe care Recombee ii cunoaste."""
    known_users = set(pd.read_csv(PATH_INTERACTIONS, dtype=str)["userId"])
    catalog = set(pd.read_csv(PATH_ITEMS, dtype=str)["itemId"])
    parts = []
    with zipfile.ZipFile(PATH_MIND_ZIP) as zf, zf.open("valid.csv") as f:
        for chunk in pd.read_csv(f, usecols=["imp_id", "click", "user_id", "news_id"],
                                 dtype=str, chunksize=500_000):
            chunk = chunk[chunk["user_id"].isin(known_users) & chunk["news_id"].isin(catalog)]
            parts.append(chunk)
    rows = pd.concat(parts)

    impresii = []
    for imp_id, g in rows.groupby("imp_id"):
        clicked = set(g.loc[g["click"] == "1", "news_id"])
        candidates = list(g["news_id"])
        # ne trebuie cel putin un click si cel putin un articol fara click
        if clicked and len(candidates) > len(clicked):
            impresii.append((g["user_id"].iloc[0], candidates, clicked))
    print(f"Impresii utilizabile: {len(impresii)} (de la {len({u for u, _, _ in impresii})} utilizatori)")
    return impresii


def scor(ordine, clicked):
    """Locul primului articol cu click in ordinea data -> (hit@1, 1/loc)."""
    for loc, item in enumerate(ordine, start=1):
        if item in clicked:
            return (1 if loc == 1 else 0), 1 / loc
    return 0, 0


def main():
    impresii = load_impressions()
    random.Random(SEED).shuffle(impresii)
    impresii = impresii[:MAX_IMPRESII]

    popularitate = pd.read_csv(PATH_INTERACTIONS, dtype=str)["itemId"].value_counts()
    rnd = random.Random(SEED)
    rezultate = {"Recombee (for-you)": [], "popularitate": [], "aleator": []}

    for user, candidates, clicked in impresii:
        filtru = "'itemId' in {" + ", ".join(f'"{c}"' for c in candidates) + "}"
        try:
            recs = client.send(RecommendItemsToUser(user, len(candidates), scenario="for-you",
                                                    filter=filtru))["recomms"]
        except APIException as e:
            print("Eroare:", e)
            continue
        ordine_recombee = [r["id"] for r in recs]
        ordine_pop = sorted(candidates, key=lambda c: -popularitate.get(c, 0))
        ordine_rnd = candidates[:]
        rnd.shuffle(ordine_rnd)

        rezultate["Recombee (for-you)"].append(scor(ordine_recombee, clicked))
        rezultate["popularitate"].append(scor(ordine_pop, clicked))
        rezultate["aleator"].append(scor(ordine_rnd, clicked))

    print(f"\nImpresii evaluate: {len(rezultate['aleator'])}")
    print(f"{'metoda':22} {'hit@1':>7} {'MRR':>7}")
    for nume, valori in rezultate.items():
        if valori:
            hit = sum(v[0] for v in valori) / len(valori)
            mrr = sum(v[1] for v in valori) / len(valori)
            print(f"{nume:22} {hit:7.3f} {mrr:7.3f}")


if __name__ == "__main__":
    main()
