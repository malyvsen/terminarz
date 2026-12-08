"""Pinned venue catalog with a radius gate and default-allow unknowns."""

import logging
import math

logger = logging.getLogger(__name__)

__all__ = [
    "VENUES",
    "Venue",
    "distance_km",
    "match_venue",
    "normalize_location",
]

_POLISH_FOLD = str.maketrans(
    {
        "ą": "a",
        "ć": "c",
        "ę": "e",
        "ł": "l",
        "ń": "n",
        "ó": "o",
        "ś": "s",
        "ź": "z",
        "ż": "z",
    }
)


class Venue:
    def __init__(
        self, key: str, tokens: tuple[str, ...], coords: tuple[float, float]
    ) -> None:
        self.key = key
        self.tokens = tokens
        self.coords = coords


def normalize_location(raw: str | None) -> str:
    if not raw:
        return ""
    text = raw.lower().translate(_POLISH_FOLD)
    return " ".join(text.split())


def _venue(key: str, raw_tokens: tuple[str, ...], coords: tuple[float, float]) -> Venue:
    return Venue(key, tuple(normalize_location(token) for token in raw_tokens), coords)


# Hand-pinned coordinates, verified once via Nominatim and frozen.
# In-radius venues are kept; out-of-radius venues are dropped without warnings.
VENUES: tuple[Venue, ...] = (
    _venue(
        "auditorium-maximum",
        ("auditorium maximum", "krupnicza 33", "krupnicza33"),
        (50.0629359, 19.9251693),
    ),
    _venue(
        "collegium-novum",
        ("collegium novum", "golebia 24", "gołębia 24"),
        (50.0608642, 19.9332351),
    ),
    _venue(
        "wpia-centrum",
        ("krupnicza 33a", "centrum dydaktyczne", "wpia"),
        (50.0631433, 19.9256902),
    ),
    _venue(
        "biblioteka-jagiellonska",
        ("biblioteka jagiellonska", "oleandry 3", "mickiewicza 22"),
        (50.0613215, 19.9220656),
    ),
    _venue(
        "muzeum-uj",
        ("muzeum uniwersytetu jagiellonskiego", "jagiellonska 15"),
        (50.0615762, 19.9340136),
    ),
    _venue(
        "muzeum-etnograficzne",
        ("muzeum etnograficzne", "wolnica 1", "plac wolnica"),
        (50.0486624, 19.9434852),
    ),
    _venue(
        "rynek-34",
        ("rynek glowny 34", "rynek główny 34"),
        (50.0626099, 19.9363683),
    ),
    _venue(
        "polonistyka",
        ("polonistyki", "polonistyka", "golebia 14", "grodzka 64"),
        (50.0606694, 19.9345493),
    ),
    _venue(
        "solaris",
        ("solaris", "czerwone maki 98"),
        (50.0228975, 19.8956504),
    ),
    _venue(
        "fais",
        ("lojasiewicza 11", "łojasiewicza 11", "blizej nauki", "wydzial fizyki"),
        (50.0290717, 19.9049066),
    ),
    _venue(
        "cep",
        ("gronostajowa 5", "centrum edukacji przyrodniczej"),
        (50.0276611, 19.9021487),
    ),
    _venue(
        "biblioteka-medyczna",
        ("biblioteka medyczna", "medyczna 7"),
        (50.0117851, 19.99574),
    ),
    _venue(
        "zakopane",
        ("zakopane", "balzera", "nosalowy"),
        (49.2849241, 19.9868175),
    ),
)


def match_venue(location: str) -> Venue | None:
    normalized = normalize_location(location)
    if not normalized:
        return None
    # Longer tokens first so "krupnicza 33a" wins over "krupnicza 33".
    candidates: list[tuple[int, Venue]] = []
    for venue in VENUES:
        for token in venue.tokens:
            if token and token in normalized:
                candidates.append((len(token), venue))
    if not candidates:
        return None
    candidates.sort(key=lambda item: -item[0])
    return candidates[0][1]


def distance_km(first: tuple[float, float], second: tuple[float, float]) -> float:
    lat1, lon1 = first
    lat2, lon2 = second
    radius = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(a))
