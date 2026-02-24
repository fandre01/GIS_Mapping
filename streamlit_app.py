from __future__ import annotations

import math
import sqlite3
from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from init_db import build_database


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "haiti_tourism.db"
HAITI_BOUNDS = [[17.9, -74.6], [20.2, -71.6]]

HARD_AVOID_ALERT_DISTANCE_KM = 2.5
SOFT_AVOID_ALERT_DISTANCE_KM = 12
SAFETY_PENALTY_FACTOR = 220

AMENITY_COLORS = {
    "hotel": "#f59e0b",
    "hospital": "#7c3aed",
    "church": "#0ea5e9",
}


def ensure_database() -> None:
    if not DB_PATH.exists():
        build_database()


def load_table(table_name: str) -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(f"SELECT * FROM {table_name}", conn)


@st.cache_data
def load_data() -> dict[str, pd.DataFrame]:
    ensure_database()
    data = {
        "cities": load_table("cities"),
        "fun_places": load_table("fun_places"),
        "amenities": load_table("amenities"),
        "safety_alerts": load_table("safety_alerts"),
    }

    for frame in data.values():
        for col in ["latitude", "longitude"]:
            if col in frame.columns:
                frame[col] = pd.to_numeric(frame[col], errors="coerce")

    return data


def to_radians(value: float) -> float:
    return value * (math.pi / 180)


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius_km = 6371
    delta_lat = to_radians(lat2 - lat1)
    delta_lon = to_radians(lon2 - lon1)

    part_a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(to_radians(lat1))
        * math.cos(to_radians(lat2))
        * math.sin(delta_lon / 2) ** 2
    )

    part_c = 2 * math.atan2(math.sqrt(part_a), math.sqrt(1 - part_a))
    return earth_radius_km * part_c


def to_planar_km(lat: float, lon: float, reference_lat: float) -> tuple[float, float]:
    x = lon * 111.32 * math.cos(to_radians(reference_lat))
    y = lat * 110.574
    return x, y


def point_to_segment_distance_km(
    point: dict,
    segment_start: dict,
    segment_end: dict,
) -> float:
    reference_lat = (
        point["latitude"] + segment_start["latitude"] + segment_end["latitude"]
    ) / 3

    px, py = to_planar_km(point["latitude"], point["longitude"], reference_lat)
    ax, ay = to_planar_km(
        segment_start["latitude"], segment_start["longitude"], reference_lat
    )
    bx, by = to_planar_km(segment_end["latitude"], segment_end["longitude"], reference_lat)

    abx = bx - ax
    aby = by - ay
    ab_len_sq = (abx * abx) + (aby * aby)

    if ab_len_sq == 0:
        return math.hypot(px - ax, py - ay)

    apx = px - ax
    apy = py - ay
    projection = (apx * abx + apy * aby) / ab_len_sq
    clamped = max(0, min(1, projection))

    closest_x = ax + (clamped * abx)
    closest_y = ay + (clamped * aby)
    return math.hypot(px - closest_x, py - closest_y)


def alert_severity_weight(alert_level: str) -> int:
    level = str(alert_level).lower()
    if level == "high":
        return 3
    if level == "medium":
        return 2
    return 1


def evaluate_segment_safety(source: dict, target: dict, safety_alerts: list[dict]) -> dict:
    if not safety_alerts:
        return {
            "min_alert_distance_km": math.inf,
            "safety_penalty": 0.0,
            "blocked": False,
        }

    min_alert_distance_km = math.inf
    safety_penalty = 0.0
    blocked = False

    for alert in safety_alerts:
        alert_distance_km = point_to_segment_distance_km(alert, source, target)
        min_alert_distance_km = min(min_alert_distance_km, alert_distance_km)

        if alert_distance_km < HARD_AVOID_ALERT_DISTANCE_KM:
            blocked = True

        if alert_distance_km < SOFT_AVOID_ALERT_DISTANCE_KM:
            proximity = (
                SOFT_AVOID_ALERT_DISTANCE_KM - alert_distance_km
            ) / SOFT_AVOID_ALERT_DISTANCE_KM
            safety_penalty += (
                (proximity * proximity)
                * alert_severity_weight(alert.get("alert_level", ""))
                * SAFETY_PENALTY_FACTOR
            )

    return {
        "min_alert_distance_km": min_alert_distance_km,
        "safety_penalty": safety_penalty,
        "blocked": blocked,
    }


def edge_key(city_a: str, city_b: str) -> tuple[str, str]:
    return tuple(sorted((city_a, city_b)))


def create_city_graph(
    cities: list[dict],
    safety_alerts: list[dict],
    neighbor_count: int = 4,
) -> tuple[dict[str, list[dict]], dict[tuple[str, str], dict]]:
    graph = {city["city"]: [] for city in cities}
    city_lookup = {city["city"]: city for city in cities}
    edge_lookup: dict[tuple[str, str], dict] = {}

    for source in cities:
        nearest = []
        for target in cities:
            if target["city"] == source["city"]:
                continue
            km = distance_km(
                source["latitude"],
                source["longitude"],
                target["latitude"],
                target["longitude"],
            )
            nearest.append({"city": target["city"], "distance": km})

        nearest = sorted(nearest, key=lambda item: item["distance"])[:neighbor_count]

        for edge in nearest:
            target_city = city_lookup[edge["city"]]
            safety = evaluate_segment_safety(source, target_city, safety_alerts)
            e_key = edge_key(source["city"], target_city["city"])
            edge_lookup[e_key] = {
                "source": source["city"],
                "target": target_city["city"],
                "distance": edge["distance"],
                "safety_penalty": safety["safety_penalty"],
                "segment_cost": edge["distance"] + safety["safety_penalty"],
                "min_alert_distance_km": safety["min_alert_distance_km"],
                "blocked": safety["blocked"],
            }

    for edge in edge_lookup.values():
        graph[edge["source"]].append(
            {
                "city": edge["target"],
                "distance": edge["distance"],
                "safety_penalty": edge["safety_penalty"],
                "segment_cost": edge["segment_cost"],
                "blocked": edge["blocked"],
            }
        )
        graph[edge["target"]].append(
            {
                "city": edge["source"],
                "distance": edge["distance"],
                "safety_penalty": edge["safety_penalty"],
                "segment_cost": edge["segment_cost"],
                "blocked": edge["blocked"],
            }
        )

    return graph, edge_lookup


def run_dijkstra(graph: dict[str, list[dict]], start_city: str) -> tuple[dict, dict, dict]:
    travel_distances = {city_name: math.inf for city_name in graph}
    safety_penalties = {city_name: math.inf for city_name in graph}
    previous = {city_name: None for city_name in graph}
    unvisited = set(graph.keys())

    travel_distances[start_city] = 0
    safety_penalties[start_city] = 0

    while unvisited:
        current_city = min(unvisited, key=lambda city_name: travel_distances[city_name])
        if not math.isfinite(travel_distances[current_city]):
            break

        unvisited.remove(current_city)

        for neighbor in graph[current_city]:
            if neighbor["city"] not in unvisited:
                continue

            candidate_distance = travel_distances[current_city] + neighbor["distance"]
            candidate_safety_penalty = safety_penalties[current_city] + neighbor["safety_penalty"]

            has_shorter_distance = candidate_distance < travel_distances[neighbor["city"]]
            same_distance_safer = (
                math.isclose(candidate_distance, travel_distances[neighbor["city"]], rel_tol=1e-9)
                and candidate_safety_penalty < safety_penalties[neighbor["city"]]
            )

            if has_shorter_distance or same_distance_safer:
                travel_distances[neighbor["city"]] = candidate_distance
                safety_penalties[neighbor["city"]] = candidate_safety_penalty
                previous[neighbor["city"]] = current_city

    return travel_distances, safety_penalties, previous


def build_path(previous: dict[str, str | None], start_city: str, destination_city: str) -> list[str]:
    path = []
    current_city = destination_city

    while current_city:
        path.insert(0, current_city)
        if current_city == start_city:
            break
        current_city = previous[current_city]

    if not path or path[0] != start_city:
        return []

    return path


def path_minimum_alert_distance(path: list[str], edge_lookup: dict[tuple[str, str], dict]) -> float:
    if len(path) < 2:
        return math.inf

    minimum = math.inf
    for idx in range(len(path) - 1):
        edge = edge_lookup.get(edge_key(path[idx], path[idx + 1]))
        if edge:
            minimum = min(minimum, edge["min_alert_distance_km"])

    return minimum


def route_risk_label(minimum_alert_km: float) -> str:
    if not math.isfinite(minimum_alert_km):
        return "Low"
    if minimum_alert_km < HARD_AVOID_ALERT_DISTANCE_KM:
        return "High"
    if minimum_alert_km < SOFT_AVOID_ALERT_DISTANCE_KM:
        return "Medium"
    return "Low"


def add_map_layers(
    fmap: folium.Map,
    cities_df: pd.DataFrame,
    fun_places_df: pd.DataFrame,
    amenities_df: pd.DataFrame,
    safety_df: pd.DataFrame,
) -> None:
    for _, city in cities_df.iterrows():
        folium.CircleMarker(
            location=[city["latitude"], city["longitude"]],
            radius=7,
            color="#2563eb",
            fill=True,
            fill_color="#2563eb",
            fill_opacity=0.9,
            popup=f"{city['city']} | Department: {city['department']}",
        ).add_to(fmap)

    for _, place in fun_places_df.iterrows():
        folium.CircleMarker(
            location=[place["latitude"], place["longitude"]],
            radius=6,
            color="#16a34a",
            fill=True,
            fill_color="#16a34a",
            fill_opacity=0.9,
            popup=f"{place['place_name']} | {place['city']} | {place['category']}",
        ).add_to(fmap)

    for _, amenity in amenities_df.iterrows():
        marker_color = AMENITY_COLORS.get(str(amenity["amenity_type"]).lower(), "#475569")
        folium.CircleMarker(
            location=[amenity["latitude"], amenity["longitude"]],
            radius=6,
            color=marker_color,
            fill=True,
            fill_color=marker_color,
            fill_opacity=0.9,
            popup=f"{amenity['place_name']} | {amenity['city']} | {amenity['amenity_type']}",
        ).add_to(fmap)

    for _, alert in safety_df.iterrows():
        folium.Marker(
            location=[alert["latitude"], alert["longitude"]],
            icon=folium.DivIcon(
                html=(
                    '<div style="font-size:16px;line-height:16px;">🔫</div>'
                )
            ),
            popup=(
                f"{alert['area_name']} | {alert['city']} | {alert['alert_level']} | {alert['notes']}"
            ),
        ).add_to(fmap)


def main() -> None:
    st.set_page_config(page_title="Haiti Tourism GIS Mapping", layout="wide")
    st.title("Haiti Tourism GIS Mapping")
    st.caption("Shortest-path routing with safety-alert visibility and risk warnings.")

    data = load_data()

    cities_df = data["cities"].dropna(subset=["latitude", "longitude"]).copy()
    fun_places_df = data["fun_places"].dropna(subset=["latitude", "longitude"]).copy()
    amenities_df = data["amenities"].dropna(subset=["latitude", "longitude"]).copy()
    safety_df = data["safety_alerts"].dropna(subset=["latitude", "longitude"]).copy()

    city_options = ["ALL"] + sorted(cities_df["city"].unique().tolist())

    with st.sidebar:
        st.header("Controls")
        city_filter = st.selectbox("Filter map by city", city_options, index=0)

        start_options = [""] + sorted(cities_df["city"].unique().tolist())
        start_city = st.selectbox("Safety-first route from city", start_options, index=0)

        destination_options = [""] + sorted(cities_df["city"].unique().tolist())
        destination_city = st.selectbox("To city (optional)", destination_options, index=0)

    if city_filter != "ALL":
        cities_view = cities_df[cities_df["city"] == city_filter]
        fun_places_view = fun_places_df[fun_places_df["city"] == city_filter]
        amenities_view = amenities_df[amenities_df["city"] == city_filter]
        safety_view = safety_df[safety_df["city"] == city_filter]
    else:
        cities_view = cities_df
        fun_places_view = fun_places_df
        amenities_view = amenities_df
        safety_view = safety_df

    fmap = folium.Map(location=[19.0, -72.7], zoom_start=8, control_scale=True)
    fmap.fit_bounds(HAITI_BOUNDS)
    add_map_layers(fmap, cities_view, fun_places_view, amenities_view, safety_view)

    route_rows: list[dict] = []
    if start_city:
        city_records = cities_df.to_dict(orient="records")
        safety_records = safety_df.to_dict(orient="records")
        city_lookup = {city["city"]: city for city in city_records}

        graph, edge_lookup = create_city_graph(city_records, safety_records)
        travel_distances, safety_penalties, previous = run_dijkstra(graph, start_city)

        sorted_candidates = sorted(
            [
                {
                    "city": city_name,
                    "safety_penalty": safety_penalties[city_name],
                    "distance_km": travel_distances[city_name],
                }
                for city_name in travel_distances.keys()
                if city_name != start_city
            ],
            key=lambda item: (item["distance_km"], item["safety_penalty"]),
        )

        for item in sorted_candidates:
            path = build_path(previous, start_city, item["city"])
            min_alert_distance = path_minimum_alert_distance(path, edge_lookup)
            route_rows.append(
                {
                    "route": f"{start_city} ➜ {item['city']}",
                    "network_km": (
                        f"{item['distance_km']:.1f}"
                        if math.isfinite(item["distance_km"])
                        else "no route"
                    ),
                    "closest_alert_km": (
                        f"{min_alert_distance:.1f}"
                        if math.isfinite(min_alert_distance)
                        else "very far"
                    ),
                    "risk": route_risk_label(min_alert_distance),
                }
            )

        chosen_destination = destination_city
        if not chosen_destination:
            reachable = [
                row["city"]
                for row in sorted_candidates
                if math.isfinite(row["distance_km"])
            ]
            chosen_destination = reachable[0] if reachable else ""

        if chosen_destination and chosen_destination != start_city:
            route_path = build_path(previous, start_city, chosen_destination)
            if len(route_path) >= 2:
                coords = [
                    [city_lookup[city_name]["latitude"], city_lookup[city_name]["longitude"]]
                    for city_name in route_path
                ]
                folium.PolyLine(coords, color="#dc2626", weight=4, opacity=0.9).add_to(fmap)
                min_alert_distance = path_minimum_alert_distance(route_path, edge_lookup)
                risk = route_risk_label(min_alert_distance)

                st.success(
                    "Shortest route shown: "
                    + " ➜ ".join(route_path)
                    + f" ({travel_distances[chosen_destination]:.1f} km)"
                )

                if risk == "High":
                    st.warning(
                        f"Caution: this route gets very close to a safety alert (closest point: {min_alert_distance:.1f} km)."
                    )
                elif risk == "Medium":
                    st.info(
                        f"Be careful: this route passes near a safety alert (closest point: {min_alert_distance:.1f} km)."
                    )
            else:
                st.warning("No connected route found for the selected destination.")

    left, right = st.columns([2, 1])
    with left:
        st_folium(fmap, width=None, height=620)

    with right:
        st.subheader("Shortest routes with alert risk")
        if route_rows:
            st.dataframe(pd.DataFrame(route_rows), hide_index=True, use_container_width=True)
        else:
            st.info("Select a start city to calculate safe routes.")

        st.markdown("""
        **Legend**
        - Blue: City
        - Green: Fun place
        - Orange/Purple/Cyan: Hotel/Hospital/Church
        - 🔫: Safety alert
        - Red line: Shortest route
        """)


if __name__ == "__main__":
    main()
