import sqlite3
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = BASE_DIR / "haiti_tourism.db"


def load_csv(file_name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / file_name)


def build_database() -> None:
    cities_df = load_csv("cities.csv")
    fun_places_df = load_csv("fun_places.csv")
    amenities_df = load_csv("amenities.csv")
    safety_alerts_df = load_csv("safety_alerts.csv")

    with sqlite3.connect(DB_PATH) as conn:
        cities_df.to_sql("cities", conn, if_exists="replace", index=False)
        fun_places_df.to_sql("fun_places", conn, if_exists="replace", index=False)
        amenities_df.to_sql("amenities", conn, if_exists="replace", index=False)
        safety_alerts_df.to_sql("safety_alerts", conn, if_exists="replace", index=False)

    print(f"Database created at: {DB_PATH}")


if __name__ == "__main__":
    build_database()
