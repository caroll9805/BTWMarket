"""Coordinates for the Deal globe. Cities first, then the country's main trade hub. Display only."""
from __future__ import annotations

CITIES: dict[str, tuple[float, float]] = {
    "tashkent": (41.31, 69.28), "toshkent": (41.31, 69.28), "ташкент": (41.31, 69.28),
    "samarkand": (39.65, 66.96), "samarqand": (39.65, 66.96), "самарканд": (39.65, 66.96),
    "bukhara": (39.77, 64.42), "buxoro": (39.77, 64.42), "andijan": (40.78, 72.34), "andijon": (40.78, 72.34),
    "fergana": (40.39, 71.78), "fargʻona": (40.39, 71.78), "namangan": (41.0, 71.67), "kokand": (40.53, 70.94), "qoʻqon": (40.53, 70.94),
    "nukus": (42.46, 59.6), "navoiy": (40.1, 65.38), "karshi": (38.86, 65.79), "qarshi": (38.86, 65.79), "termez": (37.22, 67.28), "urgench": (41.55, 60.63),
    "almaty": (43.22, 76.85), "astana": (51.17, 71.43), "kostanay": (53.21, 63.62), "shymkent": (42.32, 69.59),
    "moscow": (55.76, 37.62), "moskva": (55.76, 37.62), "novosibirsk": (55.03, 82.92), "kazan": (55.79, 49.12),
    "istanbul": (41.01, 28.98), "mersin": (36.8, 34.63), "ankara": (39.93, 32.86), "bursa": (40.19, 29.06),
    "yiwu": (29.31, 120.08), "guangzhou": (23.13, 113.26), "shanghai": (31.23, 121.47), "ningbo": (29.87, 121.54), "shenzhen": (22.54, 114.06),
    "hamburg": (53.55, 9.99), "milan": (45.46, 9.19), "dubai": (25.2, 55.27), "bishkek": (42.87, 74.59), "minsk": (53.9, 27.56), "baku": (40.41, 49.87),
}
COUNTRIES: dict[str, tuple[float, float]] = {
    "UZ": (41.31, 69.28), "KZ": (43.22, 76.85), "RU": (55.76, 37.62), "TR": (41.01, 28.98), "CN": (31.23, 121.47), "DE": (53.55, 9.99),
    "IT": (45.46, 9.19), "AE": (25.2, 55.27), "KG": (42.87, 74.59), "BY": (53.9, 27.56), "AZ": (40.41, 49.87), "IN": (19.08, 72.88),
    "PL": (52.23, 21.01), "KR": (37.57, 126.98), "IR": (35.69, 51.39), "TM": (37.96, 58.33), "TJ": (38.56, 68.79),
}


def locate(city: str | None, country: str | None) -> tuple[float, float]:
    if city:
        key = city.strip().lower().replace("'", "ʻ")
        for k in (key, key.replace("ʻ", "'"), key.split(",")[0].strip()):
            if k in CITIES:
                return CITIES[k]
    return COUNTRIES.get((country or "UZ").upper(), COUNTRIES["UZ"])
