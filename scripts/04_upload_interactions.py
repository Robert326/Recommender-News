"""Pasul 4: incarcarea click-urilor istorice ca AddDetailView (pornit de la lab06/recombee_interactions.py).

Diferenta fata de lab06: interactiunile nu mai sunt generate aleator, ci sunt click-uri reale
din MIND (interactions.csv, generat de 01), cu timestamp.

ATENTIE: Recombee gratuit accepta < 100.000 interactiuni pe luna. Testati intai cu:
    python scripts/04_upload_interactions.py --limit 1000
"""
import sys

import pandas as pd
from recombee_api_client.api_requests import AddDetailView, Batch

from common import PATH_INTERACTIONS, get_client

client = get_client()
MARIME_LOT = 100


def load_interactions():
    df = pd.read_csv(PATH_INTERACTIONS, dtype=str)
    if "--limit" in sys.argv:
        df = df.head(int(sys.argv[sys.argv.index("--limit") + 1]))
    print(f"S-au incarcat {len(df)} interactiuni de la {df['userId'].nunique()} utilizatori.")
    return df


def send_detail_views(df):
    """Trimite interactiunile AddDetailView catre Recombee in loturi (Batch)."""
    requests = []
    for _, row in df.iterrows():
        # cascade_create=True creeaza automat utilizatorul daca nu exista deja
        requests.append(AddDetailView(row["userId"], row["itemId"],
                                      timestamp=row["timestamp"], cascade_create=True))

        if len(requests) == MARIME_LOT:
            client.send(Batch(requests))
            requests = []
            print(f"S-a trimis un lot de {MARIME_LOT} interactiuni...")

    if requests:
        client.send(Batch(requests))
        print("S-a trimis ultimul lot de interactiuni.")

    print("Toate interactiunile AddDetailView au fost trimise cu succes!")


if __name__ == "__main__":
    send_detail_views(load_interactions())
