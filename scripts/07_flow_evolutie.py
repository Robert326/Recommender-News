"""Flow 2: evolutia recomandarilor dupa cateva click-uri.

Arata recomandarile unui utilizator, trimite click-uri (AddDetailView) pe articole dintr-o categorie,
apoi arata din nou recomandarile, cu numarul de articole din fiecare categorie inainte si dupa.

Exemplu:
    python scripts/07_flow_evolutie.py demo_sport sports 3
    (utilizator, categorie, numar de click-uri)
"""
import sys
from collections import Counter

import pandas as pd
from recombee_api_client.api_requests import AddDetailView, RecommendItemsToUser

from common import PATH_ITEMS, get_client

client = get_client()


def recomandari(user_id):
    recs = client.send(RecommendItemsToUser(user_id, 10, scenario="for-you",
                                            cascade_create=True, return_properties=True))["recomms"]
    for idx, r in enumerate(recs, start=1):
        v = r["values"]
        print(f"  {idx}. {r['id']} | {v['category']}/{v['subcategory']} | {v['title']}")
    return Counter(r["values"]["category"] for r in recs)


def main():
    user = sys.argv[1] if len(sys.argv) > 1 else "demo_sport"
    categorie = sys.argv[2] if len(sys.argv) > 2 else "sports"
    nr_clickuri = int(sys.argv[3]) if len(sys.argv) > 3 else 3

    print(f"\n=== INAINTE: recomandari pentru '{user}' ===")
    inainte = recomandari(user)

    # alegem articole din categoria ceruta (cele mai recente din catalog)
    items = pd.read_csv(PATH_ITEMS, dtype=str, keep_default_na=False)
    alese = items[items["category"] == categorie].sort_values("published", ascending=False).head(nr_clickuri)
    print(f"\n=== CLICK-URI: '{user}' deschide {nr_clickuri} articole din '{categorie}' ===")
    for _, a in alese.iterrows():
        client.send(AddDetailView(user, a["itemId"], cascade_create=True))
        print(f"  click pe {a['itemId']} | {a['subcategory']} | {a['title']}")

    print(f"\n=== DUPA: recomandari pentru '{user}' ===")
    dupa = recomandari(user)

    print("\n=== COMPARATIE pe categorii (din 10) ===")
    for cat in sorted(set(inainte) | set(dupa), key=lambda c: -dupa.get(c, 0)):
        print(f"  {cat:15} inainte: {inainte.get(cat, 0)}   dupa: {dupa.get(cat, 0)}")


if __name__ == "__main__":
    main()
