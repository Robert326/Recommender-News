"""Configurare comuna pentru toate scripturile: credentiale Recombee si cai catre date.

Spre deosebire de laboratoare, tokenul NU mai e scris in cod: se citeste din fisierul .env
(vezi .env.example), ca sa nu ajunga in repository.
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from recombee_api_client.api_client import RecombeeClient, Region

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Configurare credentiale Recombee (Settings -> API Logins in Recombee Admin UI)
DB_NAME = os.getenv("RECOMBEE_DB")
PRIVATE_TOKEN = os.getenv("RECOMBEE_TOKEN")
REGION = Region[os.getenv("RECOMBEE_REGION", "EU_WEST")]

# Cai catre date
PATH_MIND_ZIP = ROOT / "data" / "raw" / "MIND_small_x1.zip"
PATH_PROCESSED = ROOT / "data" / "processed"
PATH_ITEMS = PATH_PROCESSED / "items.csv"
PATH_INTERACTIONS = PATH_PROCESSED / "interactions.csv"
PATH_VALID = PATH_PROCESSED / "valid_sample.csv"


def get_client():
    """Initializarea clientului Recombee (la fel ca in laboratoare)."""
    if not DB_NAME or not PRIVATE_TOKEN:
        raise SystemExit("Eroare: completati RECOMBEE_DB si RECOMBEE_TOKEN in fisierul .env")
    return RecombeeClient(DB_NAME, PRIVATE_TOKEN, region=REGION)
