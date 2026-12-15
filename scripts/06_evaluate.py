"""Pasul 6 (optional): evaluare hit-rate@10 pe valid.csv.

Pentru fiecare utilizator din valid_sample.csv care exista in Recombee, cerem 10 recomandari
(scenariul for-you) si verificam daca vreun articol pe care chiar a dat click apare in ele.
Comparam cu un baseline: aceleasi 10 articole cele mai populare pentru toata lumea.
"""
import pandas as pd
from recombee_api_client.api_requests import RecommendItemsToUser
from recombee_api_client.exceptions import APIException

from common import PATH_INTERACTIONS, PATH_VALID, get_client

MAX_USERS = 200   # fiecare cerere consuma din cota lunara Recombee
K = 10


def main():
    client = get_client()
    valid = pd.read_csv(PATH_VALID, dtype=str)
    known = set(pd.read_csv(PATH_INTERACTIONS, dtype=str)["userId"])
    popular = pd.read_csv(PATH_INTERACTIONS, dtype=str)["itemId"].value_counts().head(K).index

    clicked = valid[valid["click"] == "1"].groupby("user_id")["news_id"].apply(set)
    users = [u for u in clicked.index if u in known][:MAX_USERS]
    hits = pop_hits = 0
    for u in users:
        try:
            recs = client.send(RecommendItemsToUser(u, K, scenario="for-you"))
        except APIException as e:
            print("  eroare:", e)
            continue
        ids = {r["id"] for r in recs["recomms"]}
        hits += bool(ids & clicked[u])
        pop_hits += bool(set(popular) & clicked[u])

    n = max(len(users), 1)
    print(f"Utilizatori evaluati: {len(users)}")
    print(f"hit-rate@{K} Recombee (for-you): {hits / n:.3f}")
    print(f"hit-rate@{K} baseline popular:   {pop_hits / n:.3f}")


if __name__ == "__main__":
    main()
