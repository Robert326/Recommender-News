"""Pasul 2: definirea proprietatilor in Recombee (pornit de la lab02/recombee_properties.py).

Fata de laborator, avem si proprietati pentru utilizatori (folosite de aplicatia Flask).
"""
from recombee_api_client.api_requests import (
    AddItemProperty,
    AddUserProperty,
    ListItemProperties,
    ListUserProperties,
)
from recombee_api_client.exceptions import APIException

from common import DB_NAME, get_client

client = get_client()

# Schema articolelor (coloanele din items.csv)
PROPRIETATI_CATALOG = [
    {"name": "title", "type": "string"},
    {"name": "abstract", "type": "string"},
    {"name": "category", "type": "string"},
    {"name": "subcategory", "type": "string"},
    {"name": "entities", "type": "set"},         # entitati Wikidata, ex. ["Q9682", "Q80976"]
    {"name": "published", "type": "timestamp"},  # data publicarii (generata, vezi 01)
]

# Schema utilizatorilor (completata de aplicatie)
PROPRIETATI_UTILIZATOR = [
    {"name": "lang", "type": "string"},            # din Accept-Language
    {"name": "device", "type": "string"},          # din User-Agent: mobile / desktop
    {"name": "fav_categories", "type": "set"},     # alese la onboarding
]


def add_property(request, name, kind):
    """Trimite o proprietate; daca exista deja de la o rulare anterioara, o sare."""
    try:
        client.send(request)
        print(f"Proprietatea '{name}' ({kind}) a fost adaugata cu succes.")
    except APIException as e:
        if "already exists" in str(e).lower():
            print(f"Proprietatea '{name}' exista deja in Recombee.")
        else:
            print(f"Eroare API la proprietatea '{name}': {e}")


def set_properties():
    print(f"\nIncepe definirea proprietatilor pentru baza de date: '{DB_NAME}'...")
    for prop in PROPRIETATI_CATALOG:
        add_property(AddItemProperty(prop["name"], prop["type"]), prop["name"], prop["type"])
    for prop in PROPRIETATI_UTILIZATOR:
        add_property(AddUserProperty(prop["name"], prop["type"]), prop["name"], prop["type"])


def verify():
    """Listeaza proprietatile active din baza de date, pentru confirmare."""
    print("\nProprietati articole:")
    for p in client.send(ListItemProperties()):
        print(f"- {p['name']} => {p['type']}")
    print("Proprietati utilizatori:")
    for p in client.send(ListUserProperties()):
        print(f"- {p['name']} => {p['type']}")


if __name__ == "__main__":
    set_properties()
    verify()
