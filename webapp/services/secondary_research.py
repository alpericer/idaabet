from __future__ import annotations

import asyncio
import email.utils
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from .espn_service import _team_match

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
        if not pub_raw:
            continue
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

        src_el = item.find("source")
        src_name = src_el.text.strip() if src_el is not None and src_el.text else default_source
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
        async with session.get(BBC_RSS_URL, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []
            xml_text = await resp.text()
    except Exception:
        return []
    items = _parse_rss_items(xml_text, "BBC Sport")
    _BBC_CACHE = (now, items)
    return items


async def _fetch_google_news_rss(
    session: aiohttp.ClientSession,
    home_team: str,
    away_team: str,
    lang: str = "tr",
) -> list[dict[str, str]]:
    if lang == "tr":
        query = f"{home_team} {away_team} sakat OR cezalı OR kadro OR ilk 11"
        url = (
            "https://news.google.com/rss/search?"
            f"q={urllib.parse.quote(query)}&hl=tr&gl=TR&ceid=TR:tr"
        )
        default_src = "Google Haberler TR"
        pri_label = "2. Öncelikli Kaynak: Google Haberler TR"
    else:
        query = f"{home_team} {away_team} injury OR lineup OR team news"
        url = (
            "https://news.google.com/rss/search?"
            f"q={urllib.parse.quote(query)}&hl=en&gl=US&ceid=US:en"
        )
        default_src = "Google News EN"
        pri_label = "2. Öncelikli Kaynak: Google News EN"

    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []
            xml_text = await resp.text()
    except Exception:
        return []

    items = _parse_rss_items(xml_text, default_src)
    tokens = _team_tokens(home_team) + _team_tokens(away_team)
    filtered = []
    seen = set()
    for it in items:
        hay = f"{it['title']} {it.get('description', '')}".lower()
        if any(t in hay for t in tokens):
            clean_title = it["title"].split(" - ")[0].strip() if " - " in it["title"] else it["title"]
            if clean_title in seen:
                continue
            seen.add(clean_title)
            filtered.append(
                {
                    "title": clean_title,
                    "source": it["source"],
                    "date": it["date"],
                    "url": it["url"],
                    "priority_source": pri_label,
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
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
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
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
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


def _parse_single_team_l5(block: dict[str, Any]) -> tuple[list[str], dict[str, Any] | None]:
    res_map = {"W": "G", "D": "B", "L": "M"}
    team_id = str((block.get("team") or {}).get("id") or "")
    events = block.get("events") or []
    form_seq: list[str] = []
    gf_list: list[int] = []
    ga_list: list[int] = []
    over25_hits = 0
    btts_hits = 0
    match_lines: list[str] = []

    for e in events[:5]:
        gr = str(e.get("gameResult") or "").upper()
        tr_res = res_map.get(gr, "")
        if tr_res:
            form_seq.append(tr_res)

        try:
            hs = int(float(e.get("homeTeamScore")))
            as_ = int(float(e.get("awayTeamScore")))
        except (TypeError, ValueError):
            continue

        is_home = str(e.get("homeTeamId") or "") == team_id or str(e.get("atVs") or "").lower() == "vs"
        gf, ga = (hs, as_) if is_home else (as_, hs)
        gf_list.append(gf)
        ga_list.append(ga)
        if gf + ga >= 3:
            over25_hits += 1
        if gf >= 1 and ga >= 1:
            btts_hits += 1

        opp = str((e.get("opponent") or {}).get("displayName") or "Rakip")
        prefix = "vs" if is_home else "@"
        res_tag = f" ({tr_res})" if tr_res else ""
        match_lines.append(f"{prefix} {opp} {gf}-{ga}{res_tag}")

    if not gf_list:
        return form_seq, None

    n = len(gf_list)
    stats = {
        "matches_count": n,
        "gf_avg": round(sum(gf_list) / n, 2),
        "ga_avg": round(sum(ga_list) / n, 2),
        "over25_pct": round((over25_hits / n) * 100.0, 0),
        "btts_pct": round((btts_hits / n) * 100.0, 0),
        "matches": match_lines,
    }
    return form_seq, stats


def _parse_last_five_from_summary(
    summary: dict[str, Any], home_team: str, away_team: str
) -> tuple[list[str], list[str], dict[str, Any] | None, dict[str, Any] | None]:
    h_form: list[str] = []
    a_form: list[str] = []
    h_stats: dict[str, Any] | None = None
    a_stats: dict[str, Any] | None = None

    for block in summary.get("lastFiveGames") or []:
        tname = str((block.get("team") or {}).get("displayName") or "")
        seq, st = _parse_single_team_l5(block)
        if _team_match(tname, home_team):
            h_form = seq
            h_stats = st
        elif _team_match(tname, away_team):
            a_form = seq
            a_stats = st
    return h_form, a_form, h_stats, a_stats


def _parse_h2h_from_summary(
    summary: dict[str, Any], home_team: str, away_team: str
) -> dict[str, Any] | None:
    series_list = summary.get("seasonseries") or []
    h2h_block = next(
        (s for s in series_list if "head" in str(s.get("type", "")).lower()),
        series_list[0] if series_list else None,
    )
    if not isinstance(h2h_block, dict):
        return None

    events = h2h_block.get("events") or []
    matches: list[dict[str, Any]] = []
    goal_totals: list[int] = []
    over25_hits = 0
    btts_hits = 0
    home_wins = 0
    draws = 0
    away_wins = 0

    for ev in events[:5]:
        comps = ev.get("competitors") or []
        if len(comps) < 2:
            continue
        c_home = next((c for c in comps if c.get("homeAway") == "home"), comps[0])
        c_away = next((c for c in comps if c.get("homeAway") == "away"), comps[1])
        try:
            sh = int(float(c_home.get("score")))
            sa = int(float(c_away.get("score")))
        except (TypeError, ValueError):
            continue

        hn = str((c_home.get("team") or {}).get("displayName") or "Ev")
        an = str((c_away.get("team") or {}).get("displayName") or "Dep")
        date_raw = str(ev.get("date") or "")[:10]

        goal_totals.append(sh + sa)
        if sh + sa >= 3:
            over25_hits += 1
        if sh >= 1 and sa >= 1:
            btts_hits += 1

        if sh == sa:
            draws += 1
        else:
            winner_name = hn if sh > sa else an
            if _team_match(winner_name, home_team):
                home_wins += 1
            elif _team_match(winner_name, away_team):
                away_wins += 1

        matches.append(
            {
                "date": date_raw,
                "home": hn,
                "away": an,
                "score": f"{sh}-{sa}",
            }
        )

    if not matches:
        return None

    n = len(matches)
    return {
        "matches_count": n,
        "home_wins": home_wins,
        "draws": draws,
        "away_wins": away_wins,
        "avg_goals": round(sum(goal_totals) / n, 2),
        "over25_pct": round((over25_hits / n) * 100.0, 0),
        "btts_pct": round((btts_hits / n) * 100.0, 0),
        "matches": matches,
        "summary": f"{home_team} {home_wins}G • {draws}B • {away_wins}G {away_team}",
    }


def _parse_summary_news_48h(summary: dict[str, Any], home_team: str, away_team: str) -> list[dict[str, str]]:
    news_obj = summary.get("news")
    articles = news_obj.get("articles") if isinstance(news_obj, dict) else (news_obj if isinstance(news_obj, list) else [])
    if not articles:
        return []
    toks = _team_tokens(home_team) + _team_tokens(away_team)
    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(hours=48)
    out: list[dict[str, str]] = []
    for art in articles:
        if not isinstance(art, dict):
            continue
        pub_raw = str(art.get("published") or "").strip()
        if not pub_raw:
            continue
        try:
            pub_dt = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if pub_dt < cutoff or pub_dt > now_utc + timedelta(hours=2):
            continue
        headline = str(art.get("headline") or "").strip()
        desc = str(art.get("description") or "").strip()
        if not headline:
            continue
        hay = f"{headline} {desc}".lower()
        if toks and not any(t in hay for t in toks):
            continue
        out.append(
            {
                "title": headline,
                "description": desc,
                "source": "ESPN Maç Özeti",
                "date": pub_dt.astimezone(TR_TZ).strftime("%d.%m.%Y %H:%M"),
                "url": "",
                "priority_source": "2. Öncelikli Kaynak: ESPN Maç Özeti",
            }
        )
        if len(out) >= 3:
            break
    return out


NEG_KEYWORDS = (
    "sakat", "sakatlandı", "sakatlık", "cezalı", "kırmızı kart", "kadro dışı",
    "forma giyemeyecek", "oynamayacak", "oynayamayacak", "ameliyat", "eksik",
    "şüpheli", "rotasyon", "injured", "injury", "injuries", "ruled out",
    "suspended", "suspension", "red card", "sidelined", "doubtful",
    "hamstring", "knee", "ankle", "absent", "miss",
)
POS_KEYWORDS = (
    "tam kadro", "iyileşti", "döndü", "hazır", "returns", "back in training",
    "fit to play", "full strength", "boost",
)


async def _fetch_team_injury_rss(
    session: aiohttp.ClientSession,
    team_name: str,
    team_tag: str,
    lang: str = "tr",
) -> list[dict[str, str]]:
    if lang == "tr":
        query = f'"{team_name}" (sakat OR cezalı OR "kadro dışı" OR "ilk 11" OR eksik)'
        url = (
            "https://news.google.com/rss/search?"
            f"q={urllib.parse.quote(query)}&hl=tr&gl=TR&ceid=TR:tr"
        )
        default_src = "Google Haberler TR"
        pri_label = "2. Öncelikli Kaynak: Google Haberler TR"
    else:
        query = f'"{team_name}" (injured OR injury OR suspended OR "ruled out" OR lineup OR doubt)'
        url = (
            "https://news.google.com/rss/search?"
            f"q={urllib.parse.quote(query)}&hl=en&gl=US&ceid=US:en"
        )
        default_src = "Google News EN"
        pri_label = "2. Öncelikli Kaynak: Google News EN"

    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                return []
            xml_text = await resp.text()
    except Exception:
        return []

    items = _parse_rss_items(xml_text, default_src)
    tokens = _team_tokens(team_name)
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for it in items:
        hay = f"{it['title']} {it.get('description', '')}".lower()
        if tokens and not any(t in hay for t in tokens):
            continue
        clean_title = it["title"].split(" - ")[0].strip() if " - " in it["title"] else it["title"]
        if clean_title in seen:
            continue
        seen.add(clean_title)
        out.append(
            {
                "title": clean_title,
                "description": it.get("description", ""),
                "source": it["source"],
                "date": it["date"],
                "url": it["url"],
                "priority_source": pri_label,
                "team_tag": team_tag,
            }
        )
        if len(out) >= 2:
            break
    return out


def _analyze_news_signals(
    news_items: list[dict[str, Any]], home_team: str, away_team: str
) -> dict[str, Any]:
    h_toks = _team_tokens(home_team)
    a_toks = _team_tokens(away_team)
    home_neg = 0
    away_neg = 0
    home_pos = 0
    away_pos = 0
    home_alerts: list[str] = []
    away_alerts: list[str] = []

    for art in news_items or []:
        text = f"{art.get('title', '')} {art.get('description', '')}".lower()
        neg_hits = [kw for kw in NEG_KEYWORDS if kw in text]
        pos_hits = [kw for kw in POS_KEYWORDS if kw in text]
        if not neg_hits and not pos_hits:
            continue

        tag = art.get("team_tag")
        is_home = tag == "home" or (not tag and any(t in text for t in h_toks))
        is_away = tag == "away" or (not tag and any(t in text for t in a_toks))
        if not is_home and not is_away:
            continue

        if is_home:
            if neg_hits:
                home_neg += 1
                for kw in neg_hits[:2]:
                    if kw not in home_alerts:
                        home_alerts.append(kw)
            elif pos_hits:
                home_pos += 1
        if is_away:
            if neg_hits:
                away_neg += 1
                for kw in neg_hits[:2]:
                    if kw not in away_alerts:
                        away_alerts.append(kw)
            elif pos_hits:
                away_pos += 1

    home_mult = round(max(0.915, min(1.03, 1.0 - 0.03 * home_neg + 0.015 * home_pos)), 3)
    away_mult = round(max(0.915, min(1.03, 1.0 - 0.03 * away_neg + 0.015 * away_pos)), 3)

    summary_parts: list[str] = []
    if home_neg:
        kw_txt = f" ({', '.join(home_alerts[:3])})" if home_alerts else ""
        summary_parts.append(f"Ev: {home_neg} eksik/sakatlık haberi{kw_txt}")
    elif home_pos:
        summary_parts.append(f"Ev: {home_pos} olumlu kadro haberi")
    if away_neg:
        kw_txt = f" ({', '.join(away_alerts[:3])})" if away_alerts else ""
        summary_parts.append(f"Dep: {away_neg} eksik/sakatlık haberi{kw_txt}")
    elif away_pos:
        summary_parts.append(f"Dep: {away_pos} olumlu kadro haberi")

    return {
        "home_neg_count": home_neg,
        "away_neg_count": away_neg,
        "home_pos_count": home_pos,
        "away_pos_count": away_pos,
        "home_lambda_mult": home_mult,
        "away_lambda_mult": away_mult,
        "home_alerts": home_alerts[:4],
        "away_alerts": away_alerts[:4],
        "summary": " • ".join(summary_parts) if summary_parts else "Bulamadım",
    }


async def run_secondary_research(fixtures: list[dict[str, Any]]) -> int:
    """Deep research across ALL fixtures: L5 real goal stats, H2H history, Core Odds & 48h news."""
    if not fixtures:
        return 0

    sem = asyncio.Semaphore(6)
    headers = {"User-Agent": "Mozilla/5.0 (compatible; DegerAnaliz/6.0)"}

    async with aiohttp.ClientSession(headers=headers) as session:
        bbc_articles = await _fetch_bbc_news(session)

        async def _enrich_one(fx: dict[str, Any]) -> bool:
            async with sem:
                used: list[str] = []

                # 1. ESPN Match Summary for EVERY match (L5 goal averages, H2H & 48h news)
                summary = await _fetch_espn_summary(session, fx["league_code"], fx["id"])
                if summary:
                    hf, af, h_l5, a_l5 = _parse_last_five_from_summary(summary, fx["home_team"], fx["away_team"])
                    if h_l5 or a_l5:
                        fx["last5_stats"] = {"home": h_l5, "away": a_l5}
                        used.append("2. Öncelikli Kaynak: ESPN Maç Özeti (Son 5 maç gol/KG/Üst)")
                    if not fx.get("home_form") and hf:
                        fx["home_form"] = hf
                    if not fx.get("away_form") and af:
                        fx["away_form"] = af

                    h2h = _parse_h2h_from_summary(summary, fx["home_team"], fx["away_team"])
                    if h2h:
                        fx["h2h"] = h2h
                        used.append(f"2. Öncelikli Kaynak: ESPN H2H ({h2h['matches_count']} geçmiş maç)")

                    sum_news = _parse_summary_news_48h(summary, fx["home_team"], fx["away_team"])
                    if sum_news:
                        existing_titles = {n["title"] for n in (fx.get("news_48h") or [])}
                        added = 0
                        for sn in sum_news:
                            if sn["title"] not in existing_titles:
                                fx.setdefault("news_48h", []).append(sn)
                                existing_titles.add(sn["title"])
                                added += 1
                        if added:
                            used.append(f"2. Öncelikli Kaynak: ESPN Maç Haberleri ({added} haber)")

                # 2. ESPN Core Odds if opening odds missing/incomplete
                if not any((fx.get("espn_open_odds") or {}).values()):
                    core = await _fetch_espn_core_odds(session, fx["league_code"], fx["id"])
                    items = core.get("items") or []
                    if items:
                        dk = items[0]
                        open_map = fx.setdefault("espn_open_odds", {})
                        cur_map = fx.setdefault("espn_odds", {})

                        providers = [str((it.get("provider") or {}).get("name") or "") for it in items if isinstance(it, dict)]
                        providers = [p for p in providers if p]
                        if providers:
                            fx["bookmakers"] = providers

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
                        for k, v in (("MS 1", o1), ("MS X", ox), ("MS 2", o2)):
                            if v:
                                open_map[k] = v
                                got_any = True
                        for k, v in (("MS 1", c1), ("MS X", cx), ("MS 2", c2)):
                            if v and not cur_map.get(k):
                                cur_map[k] = v

                        def _core_line(section: str) -> float | None:
                            t = (dk.get(section) or {}).get("total") or {}
                            raw = t.get("alternateDisplayValue") or t.get("american")
                            try:
                                return float(str(raw).strip()) if raw is not None else None
                            except ValueError:
                                return None

                        open_line = _core_line("open")
                        cur_line = _core_line("current")
                        if open_line == 2.5:
                            if oo:
                                open_map["2.5 Üst"] = oo
                                got_any = True
                            if ou:
                                open_map["2.5 Alt"] = ou
                                got_any = True
                        elif open_line == 3.5 and ou:
                            open_map["3.5 Alt"] = ou
                            got_any = True

                        if cur_line == 2.5:
                            if co and not cur_map.get("2.5 Üst"):
                                cur_map["2.5 Üst"] = co
                            if cu and not cur_map.get("2.5 Alt"):
                                cur_map["2.5 Alt"] = cu
                        elif cur_line == 3.5 and cu and not cur_map.get("3.5 Alt"):
                            cur_map["3.5 Alt"] = cu

                        if cur_line and not fx.get("espn_total_line"):
                            fx["espn_total_line"] = cur_line
                            if co:
                                fx["espn_total_over_odd"] = co
                            if cu:
                                fx["espn_total_under_odd"] = cu

                        if got_any:
                            used.append("2. Öncelikli Kaynak: ESPN Core Odds (Açılış oranları)")

                # 3. Team-specific 48h injury/suspension/lineup RSS for BOTH teams
                news_lang = "tr" if fx.get("league_code") == "tur.1" else "en"
                existing_news = list(fx.get("news_48h") or [])
                existing_titles = {n.get("title", "") for n in existing_news}

                h_team_news, a_team_news = await asyncio.gather(
                    _fetch_team_injury_rss(session, fx["home_team"], "home", lang=news_lang),
                    _fetch_team_injury_rss(session, fx["away_team"], "away", lang=news_lang),
                )
                added_team_news = 0
                team_news_fresh: list[dict[str, str]] = []
                for item in h_team_news + a_team_news:
                    if item["title"] not in existing_titles:
                        team_news_fresh.append(item)
                        existing_titles.add(item["title"])
                        added_team_news += 1
                if team_news_fresh:
                    existing_news = team_news_fresh + existing_news
                if added_team_news:
                    lbl = "Google Haberler TR" if news_lang == "tr" else "Google News EN"
                    used.append(f"2. Öncelikli Kaynak: {lbl} takım taraması ({added_team_news} haber)")

                if not existing_news:
                    g_tr = await _fetch_google_news_rss(session, fx["home_team"], fx["away_team"], lang="tr")
                    for item in g_tr:
                        if item["title"] not in existing_titles:
                            existing_news.append(item)
                            existing_titles.add(item["title"])
                    if g_tr:
                        used.append(f"2. Öncelikli Kaynak: Google Haberler TR ({len(g_tr)} haber)")

                if not existing_news:
                    toks = _team_tokens(fx["home_team"]) + _team_tokens(fx["away_team"])
                    bbc_hits = []
                    for art in bbc_articles:
                        hay = f"{art['title']} {art.get('description', '')}".lower()
                        if any(t in hay for t in toks):
                            bbc_hits.append(
                                {
                                    "title": art["title"],
                                    "description": art.get("description", ""),
                                    "source": "BBC Sport",
                                    "date": art["date"],
                                    "url": art["url"],
                                    "priority_source": "2. Öncelikli Kaynak: BBC Sport RSS",
                                }
                            )
                        if len(bbc_hits) >= 2:
                            break
                    for item in bbc_hits:
                        if item["title"] not in existing_titles:
                            existing_news.append(item)
                            existing_titles.add(item["title"])
                    if bbc_hits:
                        used.append(f"2. Öncelikli Kaynak: BBC Sport RSS ({len(bbc_hits)} haber)")

                # Analyze bilingual injury/suspension signals across ALL gathered 48h items
                impact = _analyze_news_signals(existing_news, fx["home_team"], fx["away_team"])
                fx["news_impact"] = impact

                # Strip raw description before sending to frontend (keep top 6 unique items)
                fx["news_48h"] = [
                    {
                        "title": n.get("title", ""),
                        "source": n.get("source", ""),
                        "date": n.get("date", ""),
                        "url": n.get("url", ""),
                        **({"priority_source": n["priority_source"]} if n.get("priority_source") else {}),
                    }
                    for n in existing_news[:6]
                ]

                fx["secondary_sources_used"] = used
                return bool(used)

        results = await asyncio.gather(*[_enrich_one(fx) for fx in fixtures])

    return sum(1 for r in results if r)
