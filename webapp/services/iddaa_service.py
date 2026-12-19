from __future__ import annotations

import time
from typing import Any

import aiohttp

from .espn_service import _normalize_name, _team_match

IDDAA_URL = "https://sportsbookv2.iddaa.com/sportsbook/events?st=1&type=0&version=0"
IDDAA_TTL = 180
_IDDAA_CACHE: tuple[float, list[dict[str, Any]]] | None = None

YOUTH_WOMEN_TOKENS = ("u19", "u20", "u21", "u23", "(w)", "women", "kadin", "kadın", "bayan", "reserves", "ii ")


def _is_youth_or_women(name: str) -> bool:
    low = f" {str(name or '').lower()} "
    return any(tok in low for tok in YOUTH_WOMEN_TOKENS)


def _pick_odd(outcome: dict[str, Any]) -> float | None:
    for field in ("odd", "wodd"):
        val = outcome.get(field)
        try:
            f = float(val)
            if f > 1.01:
                return round(f, 2)
        except (TypeError, ValueError):
            continue
    return None


def _parse_iddaa_markets(raw_markets: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for m in raw_markets or []:
        t = m.get("t")
        st = m.get("st")
        sov = m.get("sov")
        outcomes = {o.get("no"): _pick_odd(o) for o in (m.get("o") or []) if isinstance(o, dict)}

        if t == 1 and st == 1:
            if outcomes.get(1):
                out["MS 1"] = outcomes[1]
            if outcomes.get(2):
                out["MS X"] = outcomes[2]
            if outcomes.get(3):
                out["MS 2"] = outcomes[3]
        elif t == 2 and st == 101 and sov in (2.5, "2.5"):
            if outcomes.get(1):
                out["2.5 Alt"] = outcomes[1]
            if outcomes.get(2):
                out["2.5 Üst"] = outcomes[2]
        elif t == 2 and st == 101 and sov in (1.5, "1.5"):
            if outcomes.get(2):
                out["1.5 Üst"] = outcomes[2]
        elif t == 2 and st == 101 and sov in (3.5, "3.5"):
            if outcomes.get(1):
                out["3.5 Alt"] = outcomes[1]
        elif t == 2 and st == 89:
            if outcomes.get(1):
                out["KG Var"] = outcomes[1]
            if outcomes.get(2):
                out["KG Yok"] = outcomes[2]
        elif t == 2 and st == 92:
            if outcomes.get(1):
                out["ÇŞ 1X"] = outcomes[1]
            if outcomes.get(3):
                out["ÇŞ X2"] = outcomes[3]
        elif t == 2 and st == 722 and sov in (1.5, "1.5"):
            if outcomes.get(1):
                out["Ev 1.5 Üst"] = outcomes[1]
        elif t == 2 and st == 723 and sov in (1.5, "1.5"):
            if outcomes.get(1):
                out["Dep 1.5 Üst"] = outcomes[1]
    return out


async def fetch_iddaa_events(force: bool = False) -> list[dict[str, Any]]:
    global _IDDAA_CACHE
    now = time.monotonic()
    if not force and _IDDAA_CACHE and (now - _IDDAA_CACHE[0]) < IDDAA_TTL:
        return _IDDAA_CACHE[1]

    headers = {"User-Agent": "Mozilla/5.0 (compatible; DegerAnaliz/4.0)"}
    events_out: list[dict[str, Any]] = []
    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(IDDAA_URL, timeout=aiohttp.ClientTimeout(total=12)) as resp:
                if resp.status != 200:
                    return []
                payload = await resp.json()
    except Exception:
        return []

    raw_events = ((payload.get("data") or {}).get("events")) or []
    for ev in raw_events:
        if not isinstance(ev, dict):
            continue
        hn = str(ev.get("hn") or "").strip()
        an = str(ev.get("an") or "").strip()
        if not hn or not an:
            continue
        markets = _parse_iddaa_markets(ev.get("m") or [])
        if not markets:
            continue
        events_out.append(
            {
                "iddaa_id": ev.get("i"),
                "home_team": hn,
                "away_team": an,
                "home_norm": _normalize_name(hn),
                "away_norm": _normalize_name(an),
                "is_youth_women": _is_youth_or_women(hn) or _is_youth_or_women(an),
                "markets": markets,
            }
        )

    _IDDAA_CACHE = (now, events_out)
    return events_out


def match_iddaa_odds(
    iddaa_events: list[dict[str, Any]], home_team: str, away_team: str
) -> dict[str, float] | None:
    if not iddaa_events:
        return None
    target_yw = _is_youth_or_women(home_team) or _is_youth_or_women(away_team)
    for ev in iddaa_events:
        if ev["is_youth_women"] != target_yw:
            continue
        if _team_match(ev["home_team"], home_team) and _team_match(ev["away_team"], away_team):
            return ev["markets"]
    return None
