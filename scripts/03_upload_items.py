"""Pasul 3: incarcarea articolelor in Recombee (pornit de la lab03/recombee_items.py)."""
import pandas as pd
from recombee_api_client.api_requests import Batch, SetItemValues

from common import PATH_ITEMS, get_client

client = get_client()
MARIME_LOT = 100


def send_items():
    """Citeste items.csv (generat de 01) si trimite articolele in Recombee, in loturi."""
    df = pd.read_csv(PATH_ITEMS, dtype=str, keep_default_na=False)
    print(f"Se trimit {len(df)} articole in Recombee...")

    requests = []
    for _, row in df.iterrows():
        # ID-ul unic al articolului = NewsID din MIND (ex. N55528)
        item_id = row["itemId"]

        properties = {
            "title": row["title"],
            "abstract": row["abstract"],
            "category": row["category"],
            "subcategory": row["subcategory"],
            # in CSV entitatile sunt separate prin "|", in Recombee le trimitem ca lista (set)
            "entities": [e for e in row["entities"].split("|") if e],
            "published": row["published"],
        }

        # SetItemValues creeaza automat articolul daca nu exista (cascade_create)
        requests.append(SetItemValues(item_id, properties, cascade_create=True))

        if len(requests) == MARIME_LOT:
            client.send(Batch(requests))
            requests = []
            print(f"S-a trimis un lot de {MARIME_LOT} articole...")

    if requests:
        client.send(Batch(requests))
        print("S-a trimis ultimul lot de articole.")

    print("Toate articolele au fost trimise cu succes!")


if __name__ == "__main__":
    send_items()
