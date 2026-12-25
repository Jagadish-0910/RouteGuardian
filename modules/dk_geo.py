"""Dakshina Kannada geographic network, real-time context, and multi-objective safe route engine."""

from __future__ import annotations

import heapq
import json
import math
import time
import urllib.request
from datetime import datetime
from typing import Any

# Dakshina Kannada geographic bounds (Mangaluru coastal belt to Western Ghats)
DK_BOUNDS = {
    "min_lat": 12.48,
    "max_lat": 13.35,
    "min_lon": 74.68,
    "max_lon": 75.60,
    "center_lat": 12.895,
    "center_lon": 75.02,
}

# Verified coordinates and corridor metadata for all 50 Dakshina Kannada / coastal nodes
DK_LOCATIONS: dict[str, dict[str, Any]] = {
    "Mangaluru": {"lat": 12.8701, "lon": 74.8428, "taluk": "Mangaluru", "highway": "City Core", "zone": "Urban Hub"},
    "Hampankatta": {"lat": 12.8698, "lon": 74.8432, "taluk": "Mangaluru", "highway": "Urban Arterial", "zone": "Commercial Core"},
    "Statebank": {"lat": 12.8635, "lon": 74.8376, "taluk": "Mangaluru", "highway": "Urban Arterial", "zone": "Bus Terminal Hub"},
    "Carstreet": {"lat": 12.8694, "lon": 74.8342, "taluk": "Mangaluru", "highway": "Urban Arterial", "zone": "Old Town Market"},
    "Bolar": {"lat": 12.8529, "lon": 74.8394, "taluk": "Mangaluru", "highway": "Coastal Link", "zone": "Urban Residential"},
    "Jeppu": {"lat": 12.8488, "lon": 74.8539, "taluk": "Mangaluru", "highway": "NH-66 Approach", "zone": "Urban Junction"},
    "Attavar": {"lat": 12.8617, "lon": 74.8495, "taluk": "Mangaluru", "highway": "Urban Arterial", "zone": "Hospital Zone"},
    "Falnir": {"lat": 12.8669, "lon": 74.8511, "taluk": "Mangaluru", "highway": "Urban Arterial", "zone": "Commercial Zone"},
    "Kodialbail": {"lat": 12.8768, "lon": 74.8414, "taluk": "Mangaluru", "highway": "MG Road", "zone": "Urban Commercial"},
    "Lalbagh": {"lat": 12.8856, "lon": 74.8422, "taluk": "Mangaluru", "highway": "MG Road / NH-66", "zone": "Major Junction"},
    "Bejai": {"lat": 12.8851, "lon": 74.8498, "taluk": "Mangaluru", "highway": "Bejai Main Rd", "zone": "Urban Junction"},
    "Kadri": {"lat": 12.8837, "lon": 74.8588, "taluk": "Mangaluru", "highway": "Airport Link", "zone": "Urban Junction"},
    "Nanthoor": {"lat": 12.8767, "lon": 74.8662, "taluk": "Mangaluru", "highway": "NH-66 / NH-75", "zone": "Critical Blackspot"},
    "Pumpwell": {"lat": 12.8594, "lon": 74.8673, "taluk": "Mangaluru", "highway": "NH-66 / NH-75", "zone": "Flyover Chokepoint"},
    "Maroli": {"lat": 12.8726, "lon": 74.8781, "taluk": "Mangaluru", "highway": "NH-169 Link", "zone": "Urban Corridor"},
    "Padil": {"lat": 12.8643, "lon": 74.8911, "taluk": "Mangaluru", "highway": "NH-75", "zone": "Highway Junction"},
    "Urwa": {"lat": 12.8935, "lon": 74.8351, "taluk": "Mangaluru", "highway": "Chilimbi Rd", "zone": "Urban Residential"},
    "Derebail": {"lat": 12.9059, "lon": "74.8453", "taluk": "Mangaluru", "highway": "Airport Rd", "zone": "Urban Corridor"},
    "Yeyyadi": {"lat": 12.8981, "lon": 74.8594, "taluk": "Mangaluru", "highway": "Airport Rd", "zone": "Industrial Estate"},
    "Kavoor": {"lat": 12.9234, "lon": 74.8624, "taluk": "Mangaluru", "highway": "Airport Rd", "zone": "Airport Corridor"},
    "Kuloor": {"lat": 12.9242, "lon": 74.8322, "taluk": "Mangaluru", "highway": "NH-66", "zone": "Bridge Bottleneck"},
    "Surathkal": {"lat": 13.0092, "lon": 74.7972, "taluk": "Mangaluru", "highway": "NH-66", "zone": "Industrial / NITK"},
    "Surinje": {"lat": 13.0195, "lon": 74.8371, "taluk": "Mangaluru", "highway": "MRPL Link", "zone": "Industrial Link"},
    "Mulki": {"lat": 13.0913, "lon": 74.7924, "taluk": "Mulki", "highway": "NH-66", "zone": "Northern Gateway"},
    "Bajpe": {"lat": 12.9642, "lon": 74.8872, "taluk": "Mangaluru", "highway": "Airport Rd", "zone": "Airport Zone"},
    "Permude": {"lat": 12.9845, "lon": 74.8778, "taluk": "Mangaluru", "highway": "SEZ / MRPL Rd", "zone": "Heavy Tanker Zone"},
    "Kinnigoli": {"lat": 13.0637, "lon": 74.8698, "taluk": "Mulki", "highway": "SH-67", "zone": "Semi-Urban Hub"},
    "Kateel": {"lat": 13.0419, "lon": 74.8877, "taluk": "Mangaluru", "highway": "SH-67", "zone": "Temple Corridor"},
    "Thokkottu": {"lat": 12.8242, "lon": 74.8584, "taluk": "Ullal", "highway": "NH-66", "zone": "Flyover Junction"},
    "Ullal": {"lat": 12.8051, "lon": 74.8492, "taluk": "Ullal", "highway": "Coastal Rd", "zone": "Coastal Town"},
    "Kotekar": {"lat": 12.7905, "lon": 74.8669, "taluk": "Ullal", "highway": "NH-66", "zone": "Highway Town"},
    "Talapady": {"lat": 12.7536, "lon": 74.8794, "taluk": "Ullal", "highway": "NH-66", "zone": "Border Checkpost"},
    "Manjeshwar": {"lat": 12.7128, "lon": 74.8924, "taluk": "Border Corridor", "highway": "NH-66", "zone": "Southern Border"},
    "Konaje": {"lat": 12.8178, "lon": 74.9261, "taluk": "Ullal", "highway": "University Rd", "zone": "Campus Corridor"},
    "Mudipu": {"lat": 12.8115, "lon": 74.9565, "taluk": "Bantwal", "highway": "IT Park Rd", "zone": "Campus / Tech Park"},
    "Adyar": {"lat": 12.8672, "lon": 74.9317, "taluk": "Mangaluru", "highway": "NH-75", "zone": "Highway Stretch"},
    "Farangipete": {"lat": 12.8781, "lon": 74.9628, "taluk": "Bantwal", "highway": "NH-75", "zone": "Riverbank Highway"},
    "BC Road": {"lat": 12.8942, "lon": 75.0211, "taluk": "Bantwal", "highway": "NH-75 / NH-73", "zone": "Major Transit Hub"},
    "Bantwal": {"lat": 12.8912, "lon": 75.0345, "taluk": "Bantwal", "highway": "NH-73", "zone": "Taluk Headquarters"},
    "Panemangalore": {"lat": 12.8768, "lon": 75.0398, "taluk": "Bantwal", "highway": "NH-75", "zone": "Netravati Bridge"},
    "Vitla": {"lat": 12.7654, "lon": 75.1021, "taluk": "Bantwal", "highway": "SH-100", "zone": "Town Junction"},
    "Puttur": {"lat": 12.7687, "lon": 75.2071, "taluk": "Puttur", "highway": "NH-275", "zone": "Commercial Hub"},
    "Uppinangady": {"lat": 12.8404, "lon": 75.2528, "taluk": "Puttur", "highway": "NH-75", "zone": "Ghat Gateway"},
    "Kadaba": {"lat": 12.7351, "lon": 75.4743, "taluk": "Kadaba", "highway": "SH-85", "zone": "Rural / Ghat Link"},
    "Sullia": {"lat": 12.5646, "lon": 75.3883, "taluk": "Sullia", "highway": "NH-275", "zone": "Ghat Corridor"},
    "Belthangady": {"lat": 12.9896, "lon": 75.2768, "taluk": "Belthangady", "highway": "NH-73", "zone": "Taluk Hub"},
    "Dharmasthala": {"lat": 12.9522, "lon": 75.3849, "taluk": "Belthangady", "highway": "NH-73", "zone": "Pilgrim Corridor"},
    "Venur": {"lat": 13.0211, "lon": 75.1436, "taluk": "Belthangady", "highway": "SH-37", "zone": "Rural Highway"},
    "Moodbidri": {"lat": 13.0695, "lon": 74.9949, "taluk": "Moodbidri", "highway": "NH-169", "zone": "Education Hub"},
    "Karkala": {"lat": 13.2151, "lon": 74.9989, "taluk": "Karkala (Dakshina Kannada Border)", "highway": "NH-169", "zone": "Northern Ghat Link"},
}

# Fix Derebail lon type to float
DK_LOCATIONS["Derebail"]["lon"] = 74.8453

# Case-insensitive canonical name index
_CANONICAL_NAME = {name.lower(): name for name in DK_LOCATIONS}

# Undirected Dakshina Kannada highway & link road segments: (node_a, node_b, road_type, speed_kmph, highway_label)
DK_ROAD_SEGMENTS: list[tuple[str, str, str, float, str]] = [
    # Mangaluru City Core
    ("Statebank", "Hampankatta", "Urban Arterial", 26, "City Center Rd"),
    ("Statebank", "Carstreet", "Urban Arterial", 24, "Carstreet Rd"),
    ("Statebank", "Bolar", "Urban Arterial", 28, "Bolar Rd"),
    ("Hampankatta", "Mangaluru", "Urban Arterial", 28, "KSRTC / Falnir Link"),
    ("Hampankatta", "Attavar", "Urban Arterial", 26, "Attavar Main Rd"),
    ("Hampankatta", "Kodialbail", "Urban Arterial", 28, "KS Rao Rd"),
    ("Carstreet", "Kodialbail", "Urban Arterial", 26, "Dongerkery Rd"),
    ("Mangaluru", "Falnir", "Urban Arterial", 28, "Falnir Rd"),
    ("Mangaluru", "Kodialbail", "Urban Arterial", 30, "MG Rd"),
    ("Attavar", "Falnir", "Urban Arterial", 28, "Sturrock Rd"),
    ("Attavar", "Jeppu", "Urban Arterial", 32, "Morgan's Gate Rd"),
    ("Bolar", "Jeppu", "Urban Arterial", 32, "Jeppu Ferry Rd"),
    ("Falnir", "Pumpwell", "Urban Arterial", 32, "Kankanady Rd"),
    ("Jeppu", "Pumpwell", "Urban Arterial", 34, "NH-66 Bypass Link"),
    ("Kodialbail", "Lalbagh", "Urban Arterial", 32, "MG Rd"),
    ("Kodialbail", "Bejai", "Urban Arterial", 30, "Bejai Church Rd"),
    ("Lalbagh", "Urwa", "Urban Arterial", 32, "Chilimbi Rd"),
    ("Lalbagh", "Bejai", "Urban Arterial", 30, "KSRTC Rd"),
    ("Lalbagh", "Kuloor", "National Highway", 46, "NH-66"),
    ("Bejai", "Kadri", "Urban Arterial", 30, "Kadri Temple Rd"),
    ("Bejai", "Derebail", "Urban Arterial", 34, "Airport Rd"),
    ("Kadri", "Nanthoor", "National Highway", 36, "NH-66 Approach"),
    ("Kadri", "Yeyyadi", "Urban Arterial", 34, "Airport Rd"),
    ("Falnir", "Nanthoor", "Urban Arterial", 32, "Mallikatte Rd"),
    ("Pumpwell", "Nanthoor", "National Highway", 42, "NH-66"),
    ("Pumpwell", "Padil", "National Highway", 45, "NH-75"),
    ("Nanthoor", "Maroli", "National Highway", 44, "NH-169"),
    ("Maroli", "Padil", "Urban Link", 38, "Kulshekara-Padil Bypass"),
    ("Maroli", "Yeyyadi", "Urban Link", 36, "Shakthinagar Link"),

    # North Mangaluru, Airport & NH-66 North
    ("Urwa", "Derebail", "Urban Arterial", 34, "Ashoknagar Rd"),
    ("Urwa", "Kuloor", "Urban Link", 36, "Kottara Chowki Link"),
    ("Derebail", "Kuloor", "Urban Link", 38, "Kottara-Kuloor Rd"),
    ("Derebail", "Yeyyadi", "Urban Arterial", 36, "Konchady Rd"),
    ("Yeyyadi", "Kavoor", "Urban Arterial", 40, "Airport Rd"),
    ("Kuloor", "Kavoor", "Urban Link", 40, "Panjimogaru Link"),
    ("Kuloor", "Surathkal", "National Highway", 52, "NH-66"),
    ("Kavoor", "Bajpe", "State Highway", 44, "Airport Rd"),
    ("Kavoor", "Surinje", "Industrial Link", 40, "Kana-MRPL Rd"),
    ("Surathkal", "Surinje", "Industrial Link", 42, "MRPL Rd"),
    ("Surathkal", "Mulki", "National Highway", 56, "NH-66"),
    ("Surinje", "Permude", "Industrial Link", 42, "SEZ Corridor"),
    ("Bajpe", "Permude", "State Highway", 44, "Bajpe-Permude Rd"),
    ("Bajpe", "Kateel", "State Highway", 46, "SH-67"),
    ("Permude", "Kateel", "State Highway", 44, "Ekkar Link"),
    ("Kateel", "Kinnigoli", "State Highway", 46, "SH-67"),
    ("Kinnigoli", "Mulki", "State Highway", 48, "Mulki-Kinnigoli Rd"),
    ("Kinnigoli", "Moodbidri", "State Highway", 48, "SH-67"),
    ("Bajpe", "Moodbidri", "State Highway", 46, "Yedapadavu Link"),
    ("Maroli", "Moodbidri", "National Highway", 48, "NH-169"),
    ("Moodbidri", "Karkala", "National Highway", 54, "NH-169"),
    ("Moodbidri", "Venur", "State Highway", 46, "SH-37"),

    # South NH-66 & University Corridor
    ("Pumpwell", "Thokkottu", "National Highway", 48, "NH-66"),
    ("Jeppu", "Thokkottu", "National Highway", 46, "Netravati Bridge NH-66"),
    ("Thokkottu", "Ullal", "Urban Link", 36, "Ullal Main Rd"),
    ("Thokkottu", "Kotekar", "National Highway", 50, "NH-66"),
    ("Thokkottu", "Konaje", "State Highway", 42, "Deralakatte-Konaje Rd"),
    ("Ullal", "Kotekar", "Coastal Link", 36, "Someshwar Coastal Rd"),
    ("Kotekar", "Talapady", "National Highway", 52, "NH-66"),
    ("Kotekar", "Konaje", "Rural Link", 38, "Kotekar-Mudipu Rd"),
    ("Talapady", "Manjeshwar", "National Highway", 54, "NH-66"),
    ("Konaje", "Mudipu", "State Highway", 42, "University-IT Park Rd"),
    ("Mudipu", "Farangipete", "State Highway", 40, "Mudipu-BC Road Link"),
    ("Mudipu", "BC Road", "State Highway", 42, "Boliyar-BC Road Rd"),
    ("Mudipu", "Vitla", "State Highway", 44, "Kurnad-Vitla Rd"),

    # East NH-75, NH-73, Bantwal, Puttur, Sullia, Belthangady & Ghat Links
    ("Padil", "Adyar", "National Highway", 52, "NH-75"),
    ("Adyar", "Farangipete", "National Highway", 54, "NH-75"),
    ("Farangipete", "BC Road", "National Highway", 52, "NH-75"),
    ("BC Road", "Bantwal", "National Highway", 42, "NH-73"),
    ("BC Road", "Panemangalore", "National Highway", 48, "NH-75"),
    ("Bantwal", "Panemangalore", "Urban Link", 36, "Bantwal Bridge Rd"),
    ("Bantwal", "Moodbidri", "State Highway", 44, "Vamadapadav Rd"),
    ("Bantwal", "Venur", "State Highway", 46, "SH-37"),
    ("Bantwal", "Belthangady", "National Highway", 50, "NH-73"),
    ("Panemangalore", "Vitla", "State Highway", 46, "SH-100"),
    ("Panemangalore", "Uppinangady", "National Highway", 54, "NH-75"),
    ("Vitla", "Puttur", "State Highway", 46, "SH-100"),
    ("Puttur", "Uppinangady", "National Highway", 48, "NH-275 / NH-75 Link"),
    ("Puttur", "Sullia", "National Highway", 48, "NH-275"),
    ("Puttur", "Kadaba", "State Highway", 44, "SH-85"),
    ("Uppinangady", "Kadaba", "State Highway", 44, "SH-85"),
    ("Uppinangady", "Belthangady", "State Highway", 46, "Guruvayanakere Rd"),
    ("Uppinangady", "Dharmasthala", "State Highway", 46, "Kokkada Rd"),
    ("Kadaba", "Sullia", "State Highway", 42, "Subrahmanya-Sullia Rd"),
    ("Kadaba", "Dharmasthala", "State Highway", 42, "Nelyadi-Dharmasthala Rd"),
    ("Venur", "Belthangady", "State Highway", 44, "SH-37"),
    ("Belthangady", "Dharmasthala", "National Highway", 46, "NH-73"),
]

_WEATHER_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance multiplied by a 1.24 road-tortuosity factor for Dakshina Kannada terrain."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    crow_km = 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(crow_km * 1.24, 2)


def _build_adjacency() -> dict[str, list[dict[str, Any]]]:
    graph: dict[str, list[dict[str, Any]]] = {name: [] for name in DK_LOCATIONS}
    for a, b, road_type, speed, highway in DK_ROAD_SEGMENTS:
        la, lo = DK_LOCATIONS[a]["lat"], DK_LOCATIONS[a]["lon"]
        lb, lbo = DK_LOCATIONS[b]["lat"], DK_LOCATIONS[b]["lon"]
        dist_km = max(0.9, haversine_km(la, lo, lb, lbo))
        time_min = round((dist_km / speed) * 60.0, 1)
        graph[a].append({
            "to": b, "dist_km": dist_km, "time_min": time_min,
            "road_type": road_type, "speed_kmph": speed, "highway": highway
        })
        graph[b].append({
            "to": a, "dist_km": dist_km, "time_min": time_min,
            "road_type": road_type, "speed_kmph": speed, "highway": highway
        })
    return graph


DK_GRAPH = _build_adjacency()


def normalize_dk_city(city: str) -> str | None:
    """Return canonical Dakshina Kannada location name if recognized, else None."""
    if not city:
        return None
    key = " ".join(str(city).strip().split()).lower()
    return _CANONICAL_NAME.get(key)


def get_all_dk_cities() -> list[str]:
    return sorted(DK_LOCATIONS.keys())


def get_city_coords(city: str) -> tuple[float, float] | None:
    canon = normalize_dk_city(city)
    if not canon:
        return None
    info = DK_LOCATIONS[canon]
    return float(info["lat"]), float(info["lon"])


def _wmo_to_weather(code: int, precip_mm: float, wind_kmh: float) -> str:
    if code in (95, 96, 99) or precip_mm >= 7.5 or wind_kmh >= 38:
        return "Stormy"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82) or precip_mm >= 0.3:
        return "Rainy"
    if code in (45, 48):
        return "Foggy"
    return "Sunny"


def get_realtime_dk_context() -> dict[str, Any]:
    """Return current local Dakshina Kannada time period, calendar flags, and live weather (cached 5 min)."""
    now = datetime.now()
    hour = now.hour
    if 6 <= hour < 12:
        time_period = "Morning"
    elif 12 <= hour < 17:
        time_period = "Afternoon"
    elif 17 <= hour < 21:
        time_period = "Evening"
    else:
        time_period = "Night"

    # Seasonal fallback for Dakshina Kannada (Monsoon Jun-Sep, Post-monsoon/Winter fog Dec-Jan)
    if now.month in (6, 7, 8, 9):
        fallback_weather = "Rainy"
    elif now.month in (12, 1) and hour in (23, 0, 1, 2, 3, 4, 5, 6, 7):
        fallback_weather = "Foggy"
    else:
        fallback_weather = "Sunny"

    ctx = {
        "timestamp": now.strftime("%d %b %Y, %I:%M %p"),
        "hour": hour,
        "month": now.month,
        "is_weekend": 1 if now.weekday() >= 5 else 0,
        "day_name": now.strftime("%A"),
        "time_period": time_period,
        "weather": fallback_weather,
        "temp_c": None,
        "precip_mm": 0.0,
        "wind_kmh": None,
        "weather_source": "Seasonal Estimate",
    }

    cached = _WEATHER_CACHE["data"]
    if cached and (time.time() - _WEATHER_CACHE["ts"]) < 300:
        ctx.update(cached)
        return ctx

    try:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            "?latitude=12.9141&longitude=74.8560"
            "&current=temperature_2m,precipitation,weather_code,wind_speed_10m"
            "&timezone=Asia%2FKolkata"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "RouteGuardian/2.0"})
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        cur = payload.get("current", {})
        if cur:
            code = int(cur.get("weather_code", 0))
            precip = float(cur.get("precipitation", 0.0))
            wind = float(cur.get("wind_speed_10m", 0.0))
            live_patch = {
                "weather": _wmo_to_weather(code, precip, wind),
                "temp_c": round(float(cur.get("temperature_2m", 28.0)), 1),
                "precip_mm": round(precip, 2),
                "wind_kmh": round(wind, 1),
                "weather_source": "Live Open-Meteo (Mangaluru)",
            }
            _WEATHER_CACHE["ts"] = time.time()
            _WEATHER_CACHE["data"] = live_patch
            ctx.update(live_patch)
    except Exception:
        # Offline or timeout: keep clean seasonal estimate without failing
        pass

    return ctx


def _risk_color(score: float) -> str:
    if score >= 13.0:
        return "red"
    if score >= 7.0:
        return "amber"
    return "green"


def _dijkstra(
    origin: str,
    destination: str,
    edge_cost_fn,
) -> tuple[list[str], list[dict[str, Any]], float]:
    pq: list[tuple[float, str]] = [(0.0, origin)]
    dist: dict[str, float] = {origin: 0.0}
    prev: dict[str, tuple[str, dict[str, Any]] | None] = {origin: None}

    while pq:
        cost, u = heapq.heappop(pq)
        if u == destination:
            break
        if cost > dist.get(u, float("inf")):
            continue
        for edge in DK_GRAPH[u]:
            v = edge["to"]
            w = edge_cost_fn(u, edge)
            nc = cost + w
            if nc < dist.get(v, float("inf")):
                dist[v] = nc
                prev[v] = (u, edge)
                heapq.heappush(pq, (nc, v))

    if destination not in prev:
        return [], [], float("inf")

    nodes: list[str] = []
    edges: list[dict[str, Any]] = []
    cur: str | None = destination
    while cur is not None:
        nodes.append(cur)
        step = prev[cur]
        if step is None:
            break
        parent, edge = step
        edges.append({"from": parent, "to": cur, **edge})
        cur = parent

    nodes.reverse()
    edges.reverse()
    return nodes, edges, dist[destination]


def _evaluate_route_metrics(
    nodes: list[str],
    edges: list[dict[str, Any]],
    node_scores: dict[str, float],
    active_alert_map: dict[str, list[dict[str, Any]]],
    vehicle_type: str,
    weather: str,
    time_period: str,
) -> dict[str, Any]:
    total_km = round(sum(e["dist_km"] for e in edges), 1)
    base_min = sum(e["time_min"] for e in edges)

    # Vehicle speed & exposure modifiers
    speed_factor = {
        "Two-Wheeler": 1.05,
        "Car": 1.0,
        "Heavy / Bus": 1.25,
        "Ambulance": 0.78,
    }.get(vehicle_type, 1.0)
    weather_delay = {"Sunny": 1.0, "Evening": 1.05, "Rainy": 1.18, "Foggy": 1.15, "Stormy": 1.28}.get(weather, 1.0)

    # Live alerts slow down segments
    alert_delay_min = 0.0
    route_alerts: list[dict[str, Any]] = []
    seen_alert_ids = set()
    for n in nodes:
        for al in active_alert_map.get(n, []):
            if al["id"] not in seen_alert_ids:
                seen_alert_ids.add(al["id"])
                route_alerts.append(al)
                alert_delay_min += 6.0 if al["severity"] == "Critical" else 3.0

    eta_min = max(3, round(base_min * speed_factor * weather_delay + alert_delay_min))

    segment_details = []
    seg_scores = []
    blackspots = []

    for n in nodes:
        sc = node_scores.get(n, 8.0)
        if sc >= 13.0 and n not in blackspots:
            blackspots.append(n)

    for e in edges:
        s_from = node_scores.get(e["from"], 8.0)
        s_to = node_scores.get(e["to"], 8.0)
        seg_score = round((s_from + s_to) / 2.0, 1)
        if vehicle_type == "Two-Wheeler" and weather in ("Rainy", "Stormy"):
            seg_score = min(20.0, round(seg_score + 1.4, 1))
        if vehicle_type == "Heavy / Bus" and ("Ghat" in DK_LOCATIONS[e["to"]]["zone"] or "Bridge" in DK_LOCATIONS[e["to"]]["zone"]):
            seg_score = min(20.0, round(seg_score + 1.2, 1))
        seg_scores.append(seg_score)
        tier = _risk_color(seg_score)
        segment_details.append({
            "from": e["from"],
            "to": e["to"],
            "from_coords": [DK_LOCATIONS[e["from"]]["lat"], DK_LOCATIONS[e["from"]]["lon"]],
            "to_coords": [DK_LOCATIONS[e["to"]]["lat"], DK_LOCATIONS[e["to"]]["lon"]],
            "dist_km": e["dist_km"],
            "highway": e["highway"],
            "road_type": e["road_type"],
            "risk_score": seg_score,
            "tier": tier,
        })

    avg_risk = round(sum(seg_scores) / len(seg_scores), 1) if seg_scores else round(node_scores.get(nodes[0], 7.0), 1)
    peak_risk = round(max(seg_scores), 1) if seg_scores else avg_risk
    overall_tier = _risk_color(max(avg_risk, peak_risk * 0.88))

    waypoints = [
        {
            "name": n,
            "lat": DK_LOCATIONS[n]["lat"],
            "lon": DK_LOCATIONS[n]["lon"],
            "highway": DK_LOCATIONS[n]["highway"],
            "zone": DK_LOCATIONS[n]["zone"],
            "risk_score": round(node_scores.get(n, 8.0), 1),
            "tier": _risk_color(node_scores.get(n, 8.0)),
            "alerts": active_alert_map.get(n, []),
        }
        for n in nodes
    ]

    return {
        "nodes": nodes,
        "waypoints": waypoints,
        "segments": segment_details,
        "total_km": total_km,
        "eta_min": eta_min,
        "avg_risk": avg_risk,
        "peak_risk": peak_risk,
        "tier": overall_tier,
        "blackspots": blackspots,
        "route_alerts": route_alerts,
        "highways": list(dict.fromkeys(e["highway"] for e in edges)),
    }


def compute_dk_routes(
    origin: str,
    destination: str,
    node_scores: dict[str, float],
    active_alerts: list[dict[str, Any]] | None = None,
    weather: str = "Sunny",
    time_period: str = "Afternoon",
    vehicle_type: str = "Car",
) -> dict[str, Any]:
    """Compute Safest, Optimal Balanced, and Fastest Dakshina Kannada routes with dynamic ML & alert penalties."""
    orig = normalize_dk_city(origin)
    dest = normalize_dk_city(destination)
    if not orig or not dest:
        return {"error": "Please select valid Dakshina Kannada locations for origin and destination."}
    if orig == dest:
        return {"error": "Origin and destination must be different locations."}

    alert_map: dict[str, list[dict[str, Any]]] = {}
    alert_penalty: dict[str, float] = {}
    for al in (active_alerts or []):
        c = normalize_dk_city(al.get("city", ""))
        if not c:
            continue
        alert_map.setdefault(c, []).append(al)
        pen = 8.0 if al.get("severity") == "Critical" else 4.0
        alert_penalty[c] = alert_penalty.get(c, 0.0) + pen

    # Effective node risk includes active real-time alerts
    effective_scores = {
        n: min(20.0, round(node_scores.get(n, 8.0) + alert_penalty.get(n, 0.0), 1))
        for n in DK_LOCATIONS
    }

    # 1. Fastest Route (pure travel time + minor alert delay)
    def fastest_cost(u: str, e: dict[str, Any]) -> float:
        al_delay = 4.0 if e["to"] in alert_penalty else 0.0
        return e["time_min"] + al_delay

    # 2. Safest Route (minimizes cumulative hazard exposure & critical blackspot/alert crossings)
    def safest_cost(u: str, e: dict[str, Any]) -> float:
        risk_u = effective_scores.get(u, 8.0)
        risk_v = effective_scores.get(e["to"], 8.0)
        avg_r = (risk_u + risk_v) / 2.0
        hazard_mult = 0.6 + (avg_r / 7.0) ** 2.6
        if avg_r >= 13.0:
            hazard_mult += 2.2
        if e["to"] in alert_penalty:
            hazard_mult += 4.5
        if vehicle_type == "Two-Wheeler" and weather in ("Rainy", "Stormy") and e["road_type"] == "National Highway":
            hazard_mult += 0.45
        return e["dist_km"] * hazard_mult + e["time_min"] * 0.1

    # 3. Optimal Balanced Route (jointly optimizes time and safety)
    def optimal_cost(u: str, e: dict[str, Any]) -> float:
        risk_v = effective_scores.get(e["to"], 8.0)
        risk_u = effective_scores.get(u, 8.0)
        avg_r = (risk_u + risk_v) / 2.0
        safety_term = e["dist_km"] * (avg_r / 9.0) * 1.45
        alert_term = alert_penalty.get(e["to"], 0.0) * 1.8
        return e["time_min"] + safety_term + alert_term

    f_nodes, f_edges, _ = _dijkstra(orig, dest, fastest_cost)
    s_nodes, s_edges, _ = _dijkstra(orig, dest, safest_cost)
    o_nodes, o_edges, _ = _dijkstra(orig, dest, optimal_cost)

    if not f_nodes:
        return {"error": "No connected road corridor found between these locations."}

    fastest = _evaluate_route_metrics(f_nodes, f_edges, effective_scores, alert_map, vehicle_type, weather, time_period)
    safest = _evaluate_route_metrics(s_nodes, s_edges, effective_scores, alert_map, vehicle_type, weather, time_period)
    optimal = _evaluate_route_metrics(o_nodes, o_edges, effective_scores, alert_map, vehicle_type, weather, time_period)

    # If Safest collapsed to Fastest, explore bypassing the riskiest intermediate junction ONLY if it truly lowers risk
    if s_nodes == f_nodes and len(f_nodes) > 2:
        mid_nodes = f_nodes[1:-1]
        worst_mid = max(mid_nodes, key=lambda n: effective_scores.get(n, 0.0))

        def alt_safe_cost(u: str, e: dict[str, Any]) -> float:
            base = safest_cost(u, e)
            if e["to"] == worst_mid or u == worst_mid:
                base += 45.0
            return base

        alt_s_nodes, alt_s_edges, _ = _dijkstra(orig, dest, alt_safe_cost)
        if alt_s_nodes and alt_s_nodes != f_nodes:
            cand = _evaluate_route_metrics(alt_s_nodes, alt_s_edges, effective_scores, alert_map, vehicle_type, weather, time_period)
            if cand["avg_risk"] < safest["avg_risk"] or cand["peak_risk"] < safest["peak_risk"]:
                safest = cand

    # Ensure Safest is never riskier than Fastest (by avg_risk or peak_risk tiebreak)
    if (
        safest["avg_risk"] > fastest["avg_risk"]
        or (safest["avg_risk"] == fastest["avg_risk"] and safest["peak_risk"] >= fastest["peak_risk"])
    ):
        safest = dict(fastest)

    # Ensure Optimal is never strictly dominated by both Fastest and Safest
    if optimal["avg_risk"] > fastest["avg_risk"] and optimal["eta_min"] >= fastest["eta_min"]:
        optimal = dict(fastest)

    fastest["id"] = "fastest"
    fastest["label"] = "Fastest Direct Route"
    fastest["badge"] = "⚡ Fastest"
    fastest["color"] = "#f59e0b" if fastest["tier"] != "red" else "#ff2e63"

    safest["id"] = "safest"
    safest["label"] = "AI Safest Route"
    safest["badge"] = "🛡️ Safest"
    safest["color"] = "#10b981"

    optimal["id"] = "optimal"
    optimal["label"] = "Optimal Balanced Route"
    optimal["badge"] = "⚖️ Optimal"
    optimal["color"] = "#00f2fe"

    # Build dynamic AI route comparison summary
    advisories: list[str] = []
    risk_diff = round(fastest["avg_risk"] - safest["avg_risk"], 1)
    km_diff = round(safest["total_km"] - fastest["total_km"], 1)
    min_diff = safest["eta_min"] - fastest["eta_min"]

    if safest["nodes"] == fastest["nodes"]:
        advisories.append(
            f"The direct corridor ({' -> '.join(safest['nodes'][:4])}{'...' if len(safest['nodes']) > 4 else ''}) is already both the fastest and safest path under {weather} {time_period} conditions."
        )
    elif risk_diff > 0:
        pct = round((risk_diff / max(fastest["avg_risk"], 1.0)) * 100)
        avoided = [b for b in fastest["blackspots"] if b not in safest["blackspots"]]
        avoid_txt = f" bypassing {', '.join(avoided)}" if avoided else ""
        advisories.append(
            f"AI Safest Route cuts average crash risk by {pct}% (score {safest['avg_risk']} vs {fastest['avg_risk']}){avoid_txt}, adding {max(0.0, km_diff)} km (+{max(0, min_diff)} min)."
        )

    if fastest["route_alerts"]:
        names = ", ".join(f"{a['city']} ({a['alert_type']})" for a in fastest["route_alerts"][:3])
        advisories.append(f"Live Road Alert on direct corridor: {names}. RouteGuardian penalized affected junctions automatically.")

    if weather in ("Rainy", "Stormy"):
        advisories.append(f"Dakshina Kannada {weather} Advisory: Expect reduced braking traction on NH-66 / NH-75 bridges and ghat curves; maintain safe following distance.")
    elif time_period == "Night":
        advisories.append("Night Patrol Advisory: Elevated drunk-driving & overspeeding probability on highway stretches; stay on lit arterial corridors.")

    recommended_id = "safest" if (fastest["peak_risk"] >= 13.0 or weather in ("Rainy", "Stormy", "Foggy") or time_period == "Night" or vehicle_type == "Two-Wheeler") else "optimal"

    return {
        "origin": orig,
        "destination": dest,
        "context": {
            "weather": weather,
            "time_period": time_period,
            "vehicle_type": vehicle_type,
        },
        "recommended_id": recommended_id,
        "routes": [safest, optimal, fastest],
        "advisories": advisories,
    }
