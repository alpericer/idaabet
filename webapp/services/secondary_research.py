from __future__ import annotations

import asyncio
import email.utils
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

TR_TZ = timezone(timedelta(hours=3))
BBC_RSS_URL = "https://feeds.bbci.co.uk/sport/football/rss.xml"
_BBC_CACHE: tuple[float, list[dict[str, str]]] | None = None
BBC_TTL = 600


def _team_tokens(name: str) -> list[str]:
    low = str(name or "").lower()
    stop = {"united", "city", "athletic", "atletico", "sporting", "inter", "real", "club", "fc", "sc", "afc"}
    toks = []
    if len(low) >= 4:
        toks.append(low)
    for part in low.split():
        if len(part) >= 5 and part not in stop:
            toks.append(part)
    return toks


def _parse_rss_items(xml_text: str, default_source: str, max_age_hours: int = 48) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(hours=max_age_hours)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out

    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        if not title:
            continue
        pub_raw = (item.findtext("pubDate") or "").strip()
        if pub_raw:
            try:
                pub_dt = email.utils.parsedate_to_datetime(pub_raw)
                if pub_dt.tzinfo is None:
                    pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                pub_dt_utc = pub_dt.astimezone(timezone.utc)
                if pub_dt_utc < cutoff or pub_dt_utc > now_utc + timedelta(hours=3):
                    continue
                date_tr = pub_dt_utc.astimezone(TR_TZ).strftime("%d.%m.%Y %H:%M")
            except Exception:
                continue
        else:
            continue

        src_el = item.find("source")
        src_name = (src_el.text.strip() if src_el is not None and src_el.text else default_source)
        desc = (item.findtext("description") or "").strip()
        link = (item.findtext("link") or "").strip()
        out.append(
            {
                "title": title,
                "description": desc,
                "source": src_name,
                "date": date_tr,
                "url": link,
            }
        )
    return out


async def _fetch_bbc_news(session: aiohttp.ClientSession) -> list[dict[str, str]]:
    global _BBC_CACHE
    now = time.monotonic()
    if _BBC_CACHE and (now - _BBC_CACHE[0]) < BBC_TTL:
        return _BBC_CACHE[1]
    try:
        async with session.get(BBC_RSS_URL, timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                return []
            xml_text = await resp.text()
    except Exception:
        return []
    items = _parse_rss_items(xml_text, "BBC Sport")
    _BBC_CACHE = (now, items)
    return items


async def _fetch_google_news_tr(
    session: aiohttp.ClientSession, home_team: str, away_team: str
) -> list[dict[str, str]]:
    query = f"{home_team} {away_team} sakat OR kadro OR mac"
    url = (
        "https://news.google.com/rss/search?"
        f"q={urllib.parse.quote(query)}&hl=tr&gl=TR&ceid=TR:tr"
    )
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                return []
            xml_text = await resp.text()
    except Exception:
        return []

    items = _parse_rss_items(xml_text, "Google Haberler TR")
    tokens = _team_tokens(home_team) + _team_tokens(away_team)
    filtered = []
    for it in items:
        hay = f"{it['title']} {it.get('description', '')}".lower()
        if any(t in hay for t in tokens):
            filtered.append(
                {
                    "title": it["title"].split(" - ")[0].strip() if " - " in it["title"] else it["title"],
                    "source": it["source"],
                    "date": it["date"],
                    "url": it["url"],
                    "priority_source": "2. Öncelikli Kaynak: Google Haberler TR",
                }
            )
        if len(filtered) >= 3:
            break
    return filtered


async def _fetch_espn_summary(
    session: aiohttp.ClientSession, league_code: str, event_id: str
) -> dict[str, Any]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league_code}/summary?event={event_id}"
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                return {}
            return await resp.json()
    except Exception:
        return {}


async def _fetch_espn_core_odds(
    session: aiohttp.ClientSession, league_code: str, event_id: str
) -> dict[str, Any]:
    url = (
        f"https://sports.core.api.espn.com/v2/sports/soccer/leagues/"
        f"{league_code}/events/{event_id}/competitions/{event_id}/odds"
    )
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
            if resp.status != 200:
                return {}
            return await resp.json()
    except Exception:
        return {}


def _extract_core_decimal(obj: Any, *keys: str) -> float | None:
    cur = obj
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        else:
            return None
    try:
        val = float(cur)
        return round(val, 2) if 1.01 < val < 100.0 else None
    except (TypeError, ValueError):
        return None


def _extract_form_from_summary(summary: dict[str, Any], home_team: str, away_team: str) -> tuple[list[str], list[str]]:
    res_map = {"W": "G", "D": "B", "L": "M"}
    h_form: list[str] = []
    a_form: list[str] = []
    for block in summary.get("lastFiveGames") or []:
        tname = str(((block.get("team") or {}).get("displayName")) or "").lower()
        evs = block.get("events") or []
        seq = []
        for e in evs[:5]:
            gr = str(e.get("gameResult") or "").upper()
            if gr in res_map:
                seq.append(res_map[gr])
        if seq:
            if home_team.lower()[:5] in tname:
                h_form = seq
            elif away_team.lower()[:5] in tname:
                a_form = seq
    return h_form, a_form


def _needs_secondary(fx: dict[str, Any]) -> bool:
    missing_news = not fx.get("news_48h")
    missing_form = not fx.get("home_form") or not fx.get("away_form")
    missing_open = not any((fx.get("espn_open_odds") or {}).values())
    missing_standing = not fx.get("home_standing") or not fx.get("away_standing")
    return missing_news or missing_form or missing_open or missing_standing


async def run_secondary_research(fixtures: list[dict[str, Any]]) -> int:
    """For any fixture with missing data, automatically query 2nd-priority sources."""
    targets = [fx for fx in fixtures if _needs_secondary(fx)][:12]
    if not targets:
        return 0

    sem = asyncio.Semaphore(5)
    headers = {"User-Agent": "Mozilla/5.0 (compatible; DegerAnaliz/4.0)"}

    async with aiohttp.ClientSession(headers=headers) as session:
        bbc_articles = await _fetch_bbc_news(session)

        async def _enrich_one(fx: dict[str, Any]) -> bool:
            async with sem:
                used: list[str] = []
                # 1. Secondary news: Google Haberler TR RSS + BBC Sport RSS
                if not fx.get("news_48h"):
                    g_news = await _fetch_google_news_tr(session, fx["home_team"], fx["away_team"])
                    if g_news:
                        fx.setdefault("news_48h", []).extend(g_news)
                        used.append(f"2. Öncelikli Kaynak: Google Haberler TR ({len(g_news)} haber)")

                    toks = _team_tokens(fx["home_team"]) + _team_tokens(fx["away_team"])
                    bbc_hits = []
                    for art in bbc_articles:
                        hay = f"{art['title']} {art.get('description', '')}".lower()
                        if any(t in hay for t in toks):
                            bbc_hits.append(
                                {
                                    "title": art["title"],
                                    "source": "BBC Sport",
                                    "date": art["date"],
                                    "url": art["url"],
                                    "priority_source": "2. Öncelikli Kaynak: BBC Sport RSS",
                                }
                            )
                        if len(bbc_hits) >= 2:
                            break
                    if bbc_hits:
                        fx.setdefault("news_48h", []).extend(bbc_hits)
                        used.append(f"2. Öncelikli Kaynak: BBC Sport RSS ({len(bbc_hits)} haber)")

                # 2. Secondary form & summary via ESPN Match Summary
                if not fx.get("home_form") or not fx.get("away_form"):
                    summary = await _fetch_espn_summary(session, fx["league_code"], fx["id"])
                    if summary:
                        hf, af = _extract_form_from_summary(summary, fx["home_team"], fx["away_team"])
                        recovered = False
                        if not fx.get("home_form") and hf:
                            fx["home_form"] = hf
                            recovered = True
                        if not fx.get("away_form") and af:
                            fx["away_form"] = af
                            recovered = True
                        if recovered:
                            used.append("2. Öncelikli Kaynak: ESPN Maç Özeti (Son 5 maç formu)")

                # 3. Secondary opening odds via ESPN Core Odds
                if not any((fx.get("espn_open_odds") or {}).values()):
                    core = await _fetch_espn_core_odds(session, fx["league_code"], fx["id"])
                    items = core.get("items") or []
                    if items:
                        dk = items[0]
                        open_map = fx.setdefault("espn_open_odds", {})
                        cur_map = fx.setdefault("espn_odds", {})

                        o1 = _extract_core_decimal(dk, "homeTeamOdds", "open", "moneyLine", "decimal")
                        ox = _extract_core_decimal(dk, "open", "draw", "decimal")
                        o2 = _extract_core_decimal(dk, "awayTeamOdds", "open", "moneyLine", "decimal")
                        oo = _extract_core_decimal(dk, "open", "over", "decimal")
                        ou = _extract_core_decimal(dk, "open", "under", "decimal")

                        c1 = _extract_core_decimal(dk, "homeTeamOdds", "current", "moneyLine", "decimal")
                        cx = _extract_core_decimal(dk, "current", "draw", "decimal")
                        c2 = _extract_core_decimal(dk, "awayTeamOdds", "current", "moneyLine", "decimal")
                        co = _extract_core_decimal(dk, "current", "over", "decimal")
                        cu = _extract_core_decimal(dk, "current", "under", "decimal")

                        got_any = False
                        for k, v in (("MS 1", o1), ("MS X", ox), ("MS 2", o2), ("2.5 Üst", oo), ("2.5 Alt", ou)):
                            if v:
                                open_map[k] = v
                                got_any = True
                        for k, v in (("MS 1", c1), ("MS X", cx), ("MS 2", c2), ("2.5 Üst", co), ("2.5 Alt", cu)):
                            if v and not cur_map.get(k):
                                cur_map[k] = v
                        if got_any:
                            used.append("2. Öncelikli Kaynak: ESPN Core Odds (Açılış oranları)")

                fx["secondary_sources_used"] = used
                return bool(used)

        results = await asyncio.gather(*[_enrich_one(fx) for fx in targets])

    return sum(1 for r in results if r)
