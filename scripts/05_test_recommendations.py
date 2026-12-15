"""Pasul 5: verificare rapida a scenariilor (pornit de la get_recommendations_for_user din lab06).

Exemple:
    python scripts/05_test_recommendations.py                 # U13740, scenariul for-you
    python scripts/05_test_recommendations.py demo_nou trending
"""
import sys

from recombee_api_client.api_requests import RecommendItemsToUser
from recombee_api_client.exceptions import APIException

from common import get_client

client = get_client()


def get_recommendations_for_user(user_id, count=10, scenario=None):
    """Apeleaza RecommendItemsToUser si afiseaza rezultatele."""
    print(f"\nSe cer {count} recomandari pentru '{user_id}' (scenariu: {scenario})...")
    try:
        params = {"user_id": user_id, "count": count,
                  "cascade_create": True, "return_properties": True}
        if scenario:
            params["scenario"] = scenario
        recs = client.send(RecommendItemsToUser(**params)).get("recomms", [])
        if not recs:
            print("Nu s-au returnat recomandari.")
            return
        for idx, rec in enumerate(recs, start=1):
            v = rec.get("values", {})
            print(f"  {idx}. {rec['id']} | {v.get('category')}/{v.get('subcategory')} | {v.get('title')}")
    except APIException as e:
        print(f"Eroare API la obtinerea recomandarilor: {e}")


if __name__ == "__main__":
    user = sys.argv[1] if len(sys.argv) > 1 else "U13740"
    scenario = sys.argv[2] if len(sys.argv) > 2 else "for-you"
    get_recommendations_for_user(user, scenario=scenario)
