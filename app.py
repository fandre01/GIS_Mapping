import sqlite3
from pathlib import Path

import pandas as pd
from flask import Flask, jsonify, render_template


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "haiti_tourism.db"

app = Flask(__name__)


def query_table(table_name: str) -> list[dict]:
    with sqlite3.connect(DB_PATH) as conn:
        df = pd.read_sql_query(f"SELECT * FROM {table_name}", conn)
    return df.to_dict(orient="records")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/map-data")
def map_data():
    data = {
        "cities": query_table("cities"),
        "fun_places": query_table("fun_places"),
        "amenities": query_table("amenities"),
        "safety_alerts": query_table("safety_alerts"),
    }
    return jsonify(data)


if __name__ == "__main__":
    app.run(debug=True)
