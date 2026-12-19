from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

TR_TZ = timezone(timedelta(hours=3))

ESPN_LEAGUES: list[dict[str, str]] = [
    {"code": "tur.1", "name": "Türkiye - Süper Lig", "short": "Süper Lig", "odds_key": "soccer_turkey_super_league"},
    {"code": "eng.1", "name": "İngiltere - Premier League", "short": "Premier League", "odds_key": "soccer_epl"},
    {"code": "esp.1", "name": "İspanya - La Liga", "short": "La Liga", "odds_key": "soccer_spain_la_liga"},
    {"code": "ger.1", "name": "Almanya - Bundesliga", "short": "Bundesliga", "odds_key": "soccer_germany_bundesliga"},
    {"code": "ita.1", "name": "İtalya - Serie A", "short": "Serie A", "odds_key": "soccer_italy_serie_a"},
    {"code": "fra.1", "name": "Fransa - Ligue 1", "short": "Ligue 1", "odds_key": "soccer_france_ligue_1"},
    {"code": "uefa.champions", "name": "UEFA Şampiyonlar Ligi", "short": "Şampiyonlar Ligi", "odds_key": "soccer_uefa_champs_league"},
]

LEAGUE_MAP = {lg["code"]: lg for lg in ESPN_LEAGUES}

_STANDINGS_CACHE: dict[str, tuple[float, dict[str, dict[str, Any]]]] = {}
_NEWS_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}
STANDINGS_TTL = 1800  # 30 dk
NEWS_TTL = 600        # 10 dk


def _normalize_name(name: str) -> str:
    return (
        str(name or "")
        .lower()
        .replace("ı", "i")
        .replace("ğ", "g")
        .replace("ü", "u")
        .replace("ş", "s")
        .replace("ö", "o")
        .replace("ç", "c")
        .replace("fc", "")
        .replace("sk", "")
        .replace("jk", "")
        .replace("spor", "")
        .strip()
    )


def _team_match(a: str, b: str) -> bool:
    na, nb = _normalize_name(a), _normalize_name(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True
    ta = {t for t in na.split() if len(t) >= 3}
    tb = {t for t in nb.split() if len(t) >= 3}
    return bool(ta and tb and (ta & tb))


def _american_to_decimal(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip().upper()
    if not s:
        return None
    if s in ("EVEN", "EV"):
        return 2.0
    try:
        num = float(s.replace("+", ""))
    except ValueError:
        return None
    if num == 0:
        return None
    dec = 1.0 + (num / 100.0) if num > 0 else 1.0 + (100.0 / abs(num))
    if dec <= 1.01 or dec > 100.0:
        return None
    return round(dec, 2)


def _get_nested_odd(obj: dict[str, Any] | None, *paths: tuple[str, ...]) -> float | None:
    if not isinstance(obj, dict):
        return None
    for path in paths:
        cur: Any = obj
        for key in path:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            else:
                cur = None
                break
        dec = _american_to_decimal(cur)
        if dec is not None:
            return dec
    return None


def _translate_form(form_str: str | None) -> list[str]:
    if not form_str:
        return []
    mapping = {"W": "G", "D": "B", "L": "M"}
    return [mapping[ch] for ch in str(form_str).upper() if ch in mapping][-5:]


def _parse_record(records: list[dict[str, Any]] | None) -> dict[str, int] | None:
    if not records:
        return None
    summary = str(records[0].get("summary", "")).strip()
    parts = summary.split("-")
    if len(parts) < 3:
        return None
    try:
        w, d, l_ = int(parts[0]), int(parts[1]), int(parts[2])
        if w + d + l_ <= 0:
            return None
        return {"w": w, "d": d, "l": l_, "played": w + d + l_}
    except ValueError:
        return None


async def fetch_standings(session: aiohttp.ClientSession, league_code: str) -> dict[str, dict[str, Any]]:
    now = time.monotonic()
    if league_code in _STANDINGS_CACHE:
        cached_at, cached_data = _STANDINGS_CACHE[league_code]
        if now - cached_at < STANDINGS_TTL:
            return cached_data

    url = f"https://site.api.espn.com/apis/v2/sports/soccer/{league_code}/standings"
    result: dict[str, dict[str, Any]] = {}
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return result
            data = await resp.json()
    except Exception:
        return result

    children = data.get("children") or []
    for child in children:
        entries = (child.get("standings") or {}).get("entries") or []
        for entry in entries:
            team_obj = entry.get("team") or {}
            display = str(team_obj.get("displayName") or team_obj.get("name") or "").strip()
            if not display:
                continue
            stats_map: dict[str, Any] = {}
            for st in entry.get("stats") or []:
                name = st.get("name")
                if name in ("rank", "points", "gamesPlayed", "pointsFor", "pointsAgainst", "wins", "ties", "losses"):
                    try:
                        stats_map[name] = int(float(st.get("value", st.get("displayValue", 0))))
                    except (TypeError, ValueError):
                        pass
            if stats_map:
                result[display] = {
                    "rank": stats_map.get("rank"),
                    "points": stats_map.get("points"),
                    "played": stats_map.get("gamesPlayed"),
                    "gf": stats_map.get("pointsFor"),
                    "ga": stats_map.get("pointsAgainst"),
                    "wins": stats_map.get("wins"),
                    "draws": stats_map.get("ties"),
                    "losses": stats_map.get("losses"),
                }

    _STANDINGS_CACHE[league_code] = (now, result)
    return result


def _lookup_standing(standings: dict[str, dict[str, Any]], team_name: str) -> dict[str, Any] | None:
    if not standings:
        return None
    if team_name in standings:
        return standings[team_name]
    for name, st in standings.items():
        if _team_match(name, team_name):
            return st
    return None


async def fetch_recent_news_48h(session: aiohttp.ClientSession, league_code: str) -> list[dict[str, str]]:
    now = time.monotonic()
    if league_code in _NEWS_CACHE:
        cached_at, cached_data = _NEWS_CACHE[league_code]
        if now - cached_at < NEWS_TTL:
            return cached_data

    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_code}/news?limit=25"
    articles_out: list[dict[str, str]] = []
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return articles_out
            data = await resp.json()
    except Exception:
        return articles_out

    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(hours=48)

    for art in data.get("articles") or []:
        pub_raw = str(art.get("published") or "").strip()
        if not pub_raw:
            continue
        try:
            pub_dt = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        # STRICT 48-HOUR RULE
        if pub_dt < cutoff or pub_dt > now_utc + timedelta(hours=2):
            continue

        headline = str(art.get("headline") or "").strip()
        if not headline:
            continue
        desc = str(art.get("description") or "").strip()
        links = art.get("links") or {}
        web_url = str(((links.get("web") or {}).get("href")) or "")
        articles_out.append(
            {
                "title": headline,
                "description": desc,
                "source": "ESPN",
                "date": pub_dt.astimezone(TR_TZ).strftime("%d.%m.%Y %H:%M"),
                "url": web_url,
            }
        )

    _NEWS_CACHE[league_code] = (now, articles_out)
    return articles_out


def _match_news_to_fixture(
    news_items: list[dict[str, str]], home_team: str, away_team: str
) -> list[dict[str, str]]:
    tokens: list[str] = []
    for name in (home_team, away_team):
        low = str(name or "").lower()
        if len(low) >= 4:
            tokens.append(low)
        for part in low.split():
            if len(part) >= 5 and part not in ("united", "city", "athletic", "atletico", "sporting", "inter", "real"):
                tokens.append(part)
    matched: list[dict[str, str]] = []
    seen: set[str] = set()
    for art in news_items:
        hay = f"{art.get('title', '')} {art.get('description', '')}".lower()
        if any(tok in hay for tok in tokens):
            title = art["title"]
            if title not in seen:
                seen.add(title)
                matched.append(
                    {
                        "title": title,
                        "source": art["source"],
                        "date": art["date"],
                        "url": art.get("url", ""),
                    }
                )
        if len(matched) >= 3:
            break
    return matched


async def _fetch_league_scoreboard(
    session: aiohttp.ClientSession, league_code: str, date_yyyymmdd: str
) -> list[dict[str, Any]]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_code}/scoreboard?dates={date_yyyymmdd}"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []
            data = await resp.json()
            return data.get("events") or []
    except Exception:
        return []


async def fetch_day_fixtures(day_offset: int = 0, league_filter: str = "all") -> list[dict[str, Any]]:
    target_date = (datetime.now(TR_TZ) + timedelta(days=day_offset)).date()
    date_yyyymmdd = target_date.strftime("%Y%m%d")

    selected_leagues = (
        [lg for lg in ESPN_LEAGUES if lg["code"] == league_filter]
        if league_filter and league_filter != "all"
        else ESPN_LEAGUES
    )

    headers = {"User-Agent": "Mozilla/5.0 (compatible; DegerAnalizPWA/3.0)"}
    async with aiohttp.ClientSession(headers=headers) as session:
        tasks = []
        for lg in selected_leagues:
            code = lg["code"]
            tasks.append(_fetch_league_scoreboard(session, code, date_yyyymmdd))
            tasks.append(fetch_standings(session, code))
            tasks.append(fetch_recent_news_48h(session, code))
        raw_results = await asyncio.gather(*tasks)

    fixtures: list[dict[str, Any]] = []
    for idx, lg in enumerate(selected_leagues):
        events = raw_results[idx * 3]
        standings = raw_results[idx * 3 + 1]
        news_48h = raw_results[idx * 3 + 2]

        for ev in events:
            try:
                comp = (ev.get("competitions") or [None])[0]
                if not comp:
                    continue
                competitors = comp.get("competitors") or []
                home = next((c for c in competitors if c.get("homeAway") == "home"), None)
                away = next((c for c in competitors if c.get("homeAway") == "away"), None)
                if not home or not away:
                    continue

                raw_date = str(ev.get("date") or "")
                dt_utc = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
                dt_tr = dt_utc.astimezone(TR_TZ)

                status_obj = (comp.get("status") or {}).get("type") or {}
                state = str(status_obj.get("state", "pre")).lower()
                clock = str((comp.get("status") or {}).get("displayClock", "")).strip()

                odds_arr = comp.get("odds") or []
                odds_obj = odds_arr[0] if odds_arr and isinstance(odds_arr[0], dict) else None
                raw_open_odds = {
                    "MS 1": _get_nested_odd(odds_obj, ("moneyline", "home", "open", "odds")),
                    "MS X": _get_nested_odd(odds_obj, ("moneyline", "draw", "open", "odds")),
                    "MS 2": _get_nested_odd(odds_obj, ("moneyline", "away", "open", "odds")),
                }
                raw_odds = {
                    "MS 1": _get_nested_odd(odds_obj, ("moneyline", "home", "close", "odds"), ("moneyline", "home", "open", "odds")),
                    "MS X": _get_nested_odd(
                        odds_obj,
                        ("moneyline", "draw", "close", "odds"),
                        ("moneyline", "draw", "open", "odds"),
                        ("drawOdds", "moneyLine"),
                    ),
                    "MS 2": _get_nested_odd(odds_obj, ("moneyline", "away", "close", "odds"), ("moneyline", "away", "open", "odds")),
                }

                # Strictly check total line (2.5 vs 3.5) — NEVER map 3.5 odds into 2.5!
                def _parse_line_val(v: Any) -> float | None:
                    if v is None:
                        return None
                    s = str(v).lower().replace("o", "").replace("u", "").strip()
                    try:
                        return float(s)
                    except ValueError:
                        return None

                close_line = _parse_line_val(
                    ((odds_obj or {}).get("total") or {}).get("over", {}).get("close", {}).get("line")
                    if isinstance(odds_obj, dict)
                    else None
                )
                if close_line is None and isinstance(odds_obj, dict):
                    close_line = _parse_line_val(odds_obj.get("overUnder"))
                open_line = _parse_line_val(
                    ((odds_obj or {}).get("total") or {}).get("over", {}).get("open", {}).get("line")
                    if isinstance(odds_obj, dict)
                    else None
                )

                close_over = _get_nested_odd(odds_obj, ("total", "over", "close", "odds"), ("total", "over", "open", "odds"))
                close_under = _get_nested_odd(odds_obj, ("total", "under", "close", "odds"), ("total", "under", "open", "odds"))
                open_over = _get_nested_odd(odds_obj, ("total", "over", "open", "odds"))
                open_under = _get_nested_odd(odds_obj, ("total", "under", "open", "odds"))

                if close_line == 2.5:
                    if close_over:
                        raw_odds["2.5 Üst"] = close_over
                    if close_under:
                        raw_odds["2.5 Alt"] = close_under
                elif close_line == 3.5:
                    if close_under:
                        raw_odds["3.5 Alt"] = close_under

                if open_line == 2.5:
                    if open_over:
                        raw_open_odds["2.5 Üst"] = open_over
                    if open_under:
                        raw_open_odds["2.5 Alt"] = open_under
                elif open_line == 3.5 and open_under:
                    raw_open_odds["3.5 Alt"] = open_under

                home_team_obj = home.get("team") or {}
                away_team_obj = away.get("team") or {}
                home_name = str(home_team_obj.get("displayName") or home_team_obj.get("name") or "Ev Sahibi")
                away_name = str(away_team_obj.get("displayName") or away_team_obj.get("name") or "Deplasman")

                home_standing = _lookup_standing(standings, home_name)
                away_standing = _lookup_standing(standings, away_name)
                home_rec = _parse_record(home.get("records"))
                away_rec = _parse_record(away.get("records"))
                matched_news = _match_news_to_fixture(news_48h, home_name, away_name)

                fixtures.append(
                    {
                        "id": str(ev.get("id")),
                        "league_code": lg["code"],
                        "league": lg["name"],
                        "league_short": lg["short"],
                        "date": dt_tr.strftime("%d.%m.%Y"),
                        "iso_date": dt_tr.strftime("%Y-%m-%d"),
                        "time": dt_tr.strftime("%H:%M"),
                        "sort_ts": float(dt_tr.timestamp()),
                        "state": state,
                        "clock": clock,
                        "home_team": home_name,
                        "away_team": away_name,
                        "home_logo": str(home_team_obj.get("logo") or ""),
                        "away_logo": str(away_team_obj.get("logo") or ""),
                        "home_score": str(home.get("score", "0")) if state != "pre" else None,
                        "away_score": str(away.get("score", "0")) if state != "pre" else None,
                        "home_form": _translate_form(home.get("form")),
                        "away_form": _translate_form(away.get("form")),
                        "home_record": home_rec,
                        "away_record": away_rec,
                        "home_standing": home_standing,
                        "away_standing": away_standing,
                        "espn_open_odds": raw_open_odds,
                        "espn_odds": raw_odds,
                        "espn_total_line": close_line,
                        "espn_total_over_odd": close_over,
                        "espn_total_under_odd": close_under,
                        "bookmakers": [],
                        "last5_stats": None,
                        "h2h": None,
                        "news_48h": matched_news,
                        "secondary_sources_used": [],
                        "is_demo": False,
                    }
                )
            except Exception:
                continue

    fixtures.sort(key=lambda m: (m["sort_ts"], m["league_short"], m["home_team"]))
    return fixtures


async def fetch_match_scores(tracked_items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    groups: set[tuple[str, str]] = set()
    for item in tracked_items:
        if item.get("is_demo"):
            continue
        code = str(item.get("league_code") or "").strip()
        iso_date = str(item.get("iso_date") or "").strip()
        if code and iso_date:
            groups.add((code, iso_date.replace("-", "")))

    if not groups:
        return {}

    headers = {"User-Agent": "Mozilla/5.0 (compatible; DegerAnalizPWA/3.0)"}
    group_list = list(groups)
    async with aiohttp.ClientSession(headers=headers) as session:
        results = await asyncio.gather(
            *[_fetch_league_scoreboard(session, code, ymd) for code, ymd in group_list]
        )

    score_map: dict[str, dict[str, Any]] = {}
    for events in results:
        for ev in events:
            ev_id = str(ev.get("id") or "")
            if not ev_id:
                continue
            comp = (ev.get("competitions") or [None])[0]
            if not comp:
                continue
            competitors = comp.get("competitors") or []
            home = next((c for c in competitors if c.get("homeAway") == "home"), None)
            away = next((c for c in competitors if c.get("homeAway") == "away"), None)
            if not home or not away:
                continue
            status_obj = (comp.get("status") or {}).get("type") or {}
            state = str(status_obj.get("state", "pre")).lower()
            clock = str((comp.get("status") or {}).get("displayClock", "")).strip()
            try:
                hs = int(float(home.get("score", 0))) if state != "pre" else None
                as_ = int(float(away.get("score", 0))) if state != "pre" else None
            except (TypeError, ValueError):
                hs, as_ = None, None
            score_map[ev_id] = {
                "state": state,
                "home_score": hs,
                "away_score": as_,
                "clock": clock,
            }
    return score_map
