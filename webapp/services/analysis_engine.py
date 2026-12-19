from __future__ import annotations

import math
from typing import Any

ALL_MARKETS: list[str] = [
    "MS 1",
    "MS X",
    "MS 2",
    "ÇŞ 1X",
    "ÇŞ X2",
    "2.5 Üst",
    "2.5 Alt",
    "1.5 Üst",
    "3.5 Alt",
    "KG Var",
    "KG Yok",
    "Ev 1.5 Üst",
    "Dep 1.5 Üst",
    "MS 1 & 1.5 Üst",
    "MS 2 & 1.5 Üst",
]


def _poisson_pmf(k: int, lam: float) -> float:
    return math.exp(-lam) * (lam ** k) / math.factorial(k)


def _dixon_coles_tau(h: int, a: int, lh: float, la: float, rho: float = -0.10) -> float:
    """Dixon-Coles low-score correlation adjustment for (0,0), (0,1), (1,0), (1,1)."""
    if h == 0 and a == 0:
        return max(0.05, 1.0 - lh * la * rho)
    if h == 0 and a == 1:
        return max(0.05, 1.0 + lh * rho)
    if h == 1 and a == 0:
        return max(0.05, 1.0 + la * rho)
    if h == 1 and a == 1:
        return max(0.05, 1.0 - rho)
    return 1.0


def _form_score(form_tr: list[str]) -> float:
    if not form_tr:
        return 1.35
    pts = {"G": 3.0, "B": 1.0, "M": 0.0}
    return sum(pts.get(ch, 1.0) for ch in form_tr) / len(form_tr)


def _record_ppg(rec: dict[str, int] | None, standing: dict[str, Any] | None) -> float:
    if standing and standing.get("played") and standing.get("points") is not None:
        played = float(standing["played"])
        if played > 0:
            return float(standing["points"]) / played
    if rec and rec.get("played"):
        return (3.0 * rec["w"] + rec["d"]) / float(rec["played"])
    return 1.35


def _estimate_lambdas(fixture: dict[str, Any]) -> tuple[float, float]:
    sh = fixture.get("home_standing")
    sa = fixture.get("away_standing")
    league_avg = 1.36

    # 1. Season standings attack/defense (weight 0.50 when available)
    if sh and sa and sh.get("played") and sa.get("played") and sh["played"] >= 3 and sa["played"] >= 3:
        h_gf = float(sh.get("gf", sh["played"] * league_avg)) / float(sh["played"])
        h_ga = float(sh.get("ga", sh["played"] * league_avg)) / float(sh["played"])
        a_gf = float(sa.get("gf", sa["played"] * league_avg)) / float(sa["played"])
        a_ga = float(sa.get("ga", sa["played"] * league_avg)) / float(sa["played"])
        st_lh = 0.55 * h_gf + 0.45 * a_ga
        st_la = 0.55 * a_gf + 0.45 * h_ga
    else:
        ppg_h = _record_ppg(fixture.get("home_record"), sh)
        ppg_a = _record_ppg(fixture.get("away_record"), sa)
        st_lh = 1.15 + 0.24 * (ppg_h - 1.3) - 0.14 * (ppg_a - 1.3)
        st_la = 1.05 + 0.24 * (ppg_a - 1.3) - 0.14 * (ppg_h - 1.3)

    components_h: list[tuple[float, float]] = [(st_lh, 0.50)]
    components_a: list[tuple[float, float]] = [(st_la, 0.50)]

    # 2. Real last-5-match goals scored/conceded (weight 0.35 when available)
    l5 = fixture.get("last5_stats") or {}
    hl5 = l5.get("home")
    al5 = l5.get("away")
    if hl5 and al5:
        l5_lh = 0.55 * float(hl5["gf_avg"]) + 0.45 * float(al5["ga_avg"])
        l5_la = 0.55 * float(al5["gf_avg"]) + 0.45 * float(hl5["ga_avg"])
        components_h.append((l5_lh, 0.35))
        components_a.append((l5_la, 0.35))

    # 3. H2H goal & dominance signal (weight 0.15 when >= 2 H2H games exist)
    h2h = fixture.get("h2h")
    if h2h and int(h2h.get("matches_count", 0)) >= 2:
        avg_total = float(h2h["avg_goals"])
        total_n = max(1, int(h2h["matches_count"]))
        dom = (int(h2h["home_wins"]) - int(h2h["away_wins"])) / total_n  # -1..+1
        h2h_share_h = max(0.32, min(0.68, 0.52 + 0.14 * dom))
        components_h.append((avg_total * h2h_share_h, 0.15))
        components_a.append((avg_total * (1.0 - h2h_share_h), 0.15))

    wh_sum = sum(w for _, w in components_h)
    wa_sum = sum(w for _, w in components_a)
    base_lh = sum(v * w for v, w in components_h) / wh_sum
    base_la = sum(v * w for v, w in components_a) / wa_sum

    fh = _form_score(fixture.get("home_form") or [])
    fa = _form_score(fixture.get("away_form") or [])
    form_adj = (fh - fa) * 0.06

    # Home advantage multiplier
    lh = (base_lh * 1.09) + form_adj
    la = (base_la * 0.93) - form_adj
    return max(0.35, min(3.4, lh)), max(0.30, min(3.1, la))


def compute_poisson_markets(lh: float, la: float) -> dict[str, float]:
    max_g = 7
    p_h = [_poisson_pmf(i, lh) for i in range(max_g)]
    p_a = [_poisson_pmf(j, la) for j in range(max_g)]

    totals = {k: 0.0 for k in ALL_MARKETS}
    norm = 0.0
    for h in range(max_g):
        for a in range(max_g):
            tau = _dixon_coles_tau(h, a, lh, la, rho=-0.10)
            p = p_h[h] * p_a[a] * tau
            norm += p
            if h > a:
                totals["MS 1"] += p
                if h + a >= 2:
                    totals["MS 1 & 1.5 Üst"] += p
            elif h == a:
                totals["MS X"] += p
            else:
                totals["MS 2"] += p
                if h + a >= 2:
                    totals["MS 2 & 1.5 Üst"] += p
            if h >= a:
                totals["ÇŞ 1X"] += p
            if a >= h:
                totals["ÇŞ X2"] += p
            sg = h + a
            if sg >= 3:
                totals["2.5 Üst"] += p
            else:
                totals["2.5 Alt"] += p
            if sg >= 2:
                totals["1.5 Üst"] += p
            if sg <= 3:
                totals["3.5 Alt"] += p
            if h >= 1 and a >= 1:
                totals["KG Var"] += p
            else:
                totals["KG Yok"] += p
            if h >= 2:
                totals["Ev 1.5 Üst"] += p
            if a >= 2:
                totals["Dep 1.5 Üst"] += p

    return {k: round((v / norm) * 100.0, 1) for k, v in totals.items()}


def _build_play_distribution(
    blended_probs: dict[str, float],
    bookie_1x2: dict[str, float],
    open_1x2: dict[str, float | None],
) -> dict[str, Any]:
    if all(bookie_1x2.get(k) and float(bookie_1x2[k]) > 1.01 for k in ("MS 1", "MS X", "MS 2")):
        inv1 = 1.0 / float(bookie_1x2["MS 1"])
        invx = 1.0 / float(bookie_1x2["MS X"])
        inv2 = 1.0 / float(bookie_1x2["MS 2"])
        s = inv1 + invx + inv2
        share_1 = round(inv1 / s * 100.0, 1)
        share_x = round(invx / s * 100.0, 1)
        share_2 = round(100.0 - share_1 - share_x, 1)
        source_label = "Piyasa Oran Dağılımı"
    else:
        share_1 = blended_probs["MS 1"]
        share_x = blended_probs["MS X"]
        share_2 = blended_probs["MS 2"]
        source_label = "Model Tahmini Dağılımı"

    sharp_side = None
    best_drop = 0.0
    for k in ("MS 1", "MS X", "MS 2"):
        op = open_1x2.get(k)
        cu = bookie_1x2.get(k)
        if op and cu and float(op) > 1.01:
            pct = ((float(cu) - float(op)) / float(op)) * 100.0
            if pct < best_drop and pct <= -3.0:
                best_drop = pct
                sharp_side = k

    return {
        "MS 1": share_1,
        "MS X": share_x,
        "MS 2": share_2,
        "source": source_label,
        "sharp_side": sharp_side,
        "sharp_drop_pct": round(best_drop, 1) if sharp_side else None,
    }


def _over_prob_for_line(lh: float, la: float, line: float) -> float:
    probs = compute_poisson_markets(lh, la)
    if line == 2.5:
        return probs["2.5 Üst"] / 100.0
    if line == 3.5:
        return (100.0 - probs["3.5 Alt"]) / 100.0
    if line == 1.5:
        return probs["1.5 Üst"] / 100.0
    # Generic Poisson fallback for other half lines (e.g. 3.0)
    threshold = int(math.floor(line)) + 1
    p_h = [_poisson_pmf(i, lh) for i in range(8)]
    p_a = [_poisson_pmf(j, la) for j in range(8)]
    over_p = 0.0
    norm = 0.0
    for h in range(8):
        for a in range(8):
            p = p_h[h] * p_a[a] * _dixon_coles_tau(h, a, lh, la, rho=-0.10)
            norm += p
            if h + a >= threshold:
                over_p += p
    return over_p / max(1e-9, norm)


def _solve_market_lambdas(
    fixture: dict[str, Any],
    iddaa_odds: dict[str, float] | None,
    espn_odds: dict[str, float | None],
) -> tuple[float, float] | None:
    """Solve (lambda_home, lambda_away) matching vig-removed bookmaker 1X2 & total lines."""
    iddaa_map = iddaa_odds or {}
    ref_1x2 = {
        k: (espn_odds.get(k) if espn_odds.get(k) else iddaa_map.get(k))
        for k in ("MS 1", "MS X", "MS 2")
    }
    has_1x2 = all(ref_1x2.get(k) and float(ref_1x2[k]) > 1.01 for k in ("MS 1", "MS X", "MS 2"))

    # Determine sharpest total line & vig-removed over probability
    total_line: float | None = None
    target_over: float | None = None
    if iddaa_map.get("2.5 Üst") and iddaa_map.get("2.5 Alt"):
        oo, ou = float(iddaa_map["2.5 Üst"]), float(iddaa_map["2.5 Alt"])
        if oo > 1.01 and ou > 1.01:
            total_line = 2.5
            target_over = (1.0 / oo) / ((1.0 / oo) + (1.0 / ou))
    if (
        fixture.get("espn_total_line")
        and fixture.get("espn_total_over_odd")
        and fixture.get("espn_total_under_odd")
    ):
        el = float(fixture["espn_total_line"])
        eo = float(fixture["espn_total_over_odd"])
        eu = float(fixture["espn_total_under_odd"])
        if el in (1.5, 2.5, 3.0, 3.5) and eo > 1.01 and eu > 1.01:
            total_line = el
            target_over = (1.0 / eo) / ((1.0 / eo) + (1.0 / eu))

    if not has_1x2 and target_over is None:
        return None

    # Step 1: Solve total expected goals to match vig-removed Over/Under line
    total_g = 2.72
    if total_line is not None and target_over is not None:
        best_err = 999.0
        g = 1.4
        while g <= 4.7:
            p_ov = _over_prob_for_line(g * 0.54, g * 0.46, total_line)
            err = abs(p_ov - target_over)
            if err < best_err:
                best_err = err
                total_g = g
            g += 0.08

    if not has_1x2:
        return round(total_g * 0.54, 3), round(total_g * 0.46, 3)

    # Step 2: Solve home goal share to match vig-removed 1X2 probabilities
    o1, ox, o2 = float(ref_1x2["MS 1"]), float(ref_1x2["MS X"]), float(ref_1x2["MS 2"])
    inv_s = (1.0 / o1) + (1.0 / ox) + (1.0 / o2)
    t1, tx, t2 = (1.0 / o1) / inv_s, (1.0 / ox) / inv_s, (1.0 / o2) / inv_s

    best_share = 0.54
    best_loss = 999.0
    sh = 0.14
    while sh <= 0.88:
        p = compute_poisson_markets(max(0.20, total_g * sh), max(0.20, total_g * (1.0 - sh)))
        loss = (p["MS 1"] / 100.0 - t1) ** 2 + (p["MS X"] / 100.0 - tx) ** 2 + (p["MS 2"] / 100.0 - t2) ** 2
        if loss < best_loss:
            best_loss = loss
            best_share = sh
        sh += 0.015

    # Fine-tune total_g once share is known for extreme lopsided matches
    if total_line is not None and target_over is not None:
        best_err = 999.0
        best_g = total_g
        g = max(1.4, total_g - 0.6)
        while g <= min(4.8, total_g + 0.6):
            p_ov = _over_prob_for_line(max(0.20, g * best_share), max(0.20, g * (1.0 - best_share)), total_line)
            err = abs(p_ov - target_over)
            if err < best_err:
                best_err = err
                best_g = g
            g += 0.06
        total_g = best_g

    return max(0.22, min(3.8, total_g * best_share)), max(0.22, min(3.4, total_g * (1.0 - best_share)))


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _merge_odds_and_blend(
    raw_probs: dict[str, float],
    iddaa_odds: dict[str, float] | None,
    espn_odds: dict[str, float | None],
) -> tuple[dict[str, float], dict[str, float], dict[str, str], dict[str, bool]]:
    blended = dict(raw_probs)
    out_odds: dict[str, float] = {}
    out_sources: dict[str, str] = {}
    out_is_iddaa: dict[str, bool] = {}

    iddaa_map = iddaa_odds or {}

    for mkt in ALL_MARKETS:
        id_val = float(iddaa_map[mkt]) if iddaa_map.get(mkt) and float(iddaa_map[mkt]) > 1.01 else None
        es_val = float(espn_odds[mkt]) if espn_odds.get(mkt) and float(espn_odds[mkt]) > 1.01 else None
        if id_val and es_val:
            # Pick the higher real bookmaker odd while tagging non-Iddaa clearly
            if id_val >= es_val:
                out_odds[mkt] = round(id_val, 2)
                out_sources[mkt] = "İddaa Resmi"
                out_is_iddaa[mkt] = True
            else:
                out_odds[mkt] = round(es_val, 2)
                out_sources[mkt] = "DraftKings (İddaa değil)"
                out_is_iddaa[mkt] = False
        elif id_val:
            out_odds[mkt] = round(id_val, 2)
            out_sources[mkt] = "İddaa Resmi"
            out_is_iddaa[mkt] = True
        elif es_val:
            out_odds[mkt] = round(es_val, 2)
            out_sources[mkt] = "DraftKings (İddaa değil)"
            out_is_iddaa[mkt] = False

    # Vig-removed sanity clamp (±10.5%) on every real market pair — allows real value while blocking absurd edges!
    def _clamp_pair(k_a: str, k_b: str) -> None:
        oa = espn_odds.get(k_a) if (espn_odds.get(k_a) and espn_odds.get(k_b)) else iddaa_map.get(k_a)
        ob = espn_odds.get(k_b) if (espn_odds.get(k_a) and espn_odds.get(k_b)) else iddaa_map.get(k_b)
        if oa and ob and float(oa) > 1.01 and float(ob) > 1.01:
            pa_m = (1.0 / float(oa)) / ((1.0 / float(oa)) + (1.0 / float(ob))) * 100.0
            pa_b = 0.65 * pa_m + 0.35 * blended[k_a]
            pa_b = _clamp(pa_b, pa_m - 10.5, pa_m + 10.5)
            pa_b = _clamp(pa_b, 4.0, 96.0)
            blended[k_a] = round(pa_b, 1)
            blended[k_b] = round(100.0 - pa_b, 1)

    ref_1x2 = {
        k: (espn_odds.get(k) if espn_odds.get(k) else iddaa_map.get(k))
        for k in ("MS 1", "MS X", "MS 2")
    }
    if all(ref_1x2.get(k) and float(ref_1x2[k]) > 1.01 for k in ("MS 1", "MS X", "MS 2")):
        o1, ox, o2 = float(ref_1x2["MS 1"]), float(ref_1x2["MS X"]), float(ref_1x2["MS 2"])
        inv_s = (1.0 / o1) + (1.0 / ox) + (1.0 / o2)
        m1, mx, m2 = (1.0 / o1) / inv_s * 100.0, (1.0 / ox) / inv_s * 100.0, (1.0 / o2) / inv_s * 100.0
        p1 = _clamp(0.65 * m1 + 0.35 * raw_probs["MS 1"], m1 - 10.5, m1 + 10.5)
        px = _clamp(0.65 * mx + 0.35 * raw_probs["MS X"], mx - 10.5, mx + 10.5)
        p2 = _clamp(0.65 * m2 + 0.35 * raw_probs["MS 2"], m2 - 10.5, m2 + 10.5)
        s = max(1e-6, p1 + px + p2)
        blended["MS 1"] = round(p1 / s * 100.0, 1)
        blended["MS X"] = round(px / s * 100.0, 1)
        blended["MS 2"] = round(max(0.1, 100.0 - blended["MS 1"] - blended["MS X"]), 1)
        blended["ÇŞ 1X"] = round(blended["MS 1"] + blended["MS X"], 1)
        blended["ÇŞ X2"] = round(blended["MS X"] + blended["MS 2"], 1)

    _clamp_pair("2.5 Üst", "2.5 Alt")
    _clamp_pair("KG Var", "KG Yok")

    # Single-side 3.5 Alt gentle anchor if available
    if espn_odds.get("3.5 Alt") and espn_odds.get("3.5 Alt") > 1.01:
        p_u35 = _clamp((1.0 / float(espn_odds["3.5 Alt"])) * 95.0, 12.0, 94.0)
        blended["3.5 Alt"] = round(_clamp(0.65 * p_u35 + 0.35 * blended["3.5 Alt"], p_u35 - 10.5, p_u35 + 10.5), 1)

    margin = 1.05
    for mkt in ALL_MARKETS:
        if mkt not in out_odds:
            p = max(10.0, min(92.0, blended[mkt]))
            out_odds[mkt] = round(max(1.08, (100.0 / p) / margin), 2)
            out_sources[mkt] = "Tahmini Piyasa (İddaa değil)"
            out_is_iddaa[mkt] = False

    return blended, out_odds, out_sources, out_is_iddaa


def _format_standing_text(st: dict[str, Any] | None) -> str:
    if not st or not st.get("rank"):
        return "Bulamadım"
    return f"{st['rank']}. sıra • {st.get('points', '?')}P ({st.get('played', '?')}M, {st.get('gf', '?')}:{st.get('ga', '?')})"


def analyze_fixture(
    fixture: dict[str, Any],
    iddaa_odds: dict[str, float] | None = None,
    safety_margin: int = 0,
) -> dict[str, Any]:
    espn_odds = fixture.get("espn_odds") or {}
    espn_open = fixture.get("espn_open_odds") or {}

    lh_stat, la_stat = _estimate_lambdas(fixture)
    mkt_lambdas = _solve_market_lambdas(fixture, iddaa_odds, espn_odds)
    if mkt_lambdas:
        lh = round(0.68 * mkt_lambdas[0] + 0.32 * lh_stat, 2)
        la = round(0.68 * mkt_lambdas[1] + 0.32 * la_stat, 2)
    else:
        lh, la = round(lh_stat, 2), round(la_stat, 2)

    # Apply conservative 48h injury/suspension impact before computing Dixon-Coles probs
    news_impact = fixture.get("news_impact") or {}
    h_mult = float(news_impact.get("home_lambda_mult", 1.0) or 1.0)
    a_mult = float(news_impact.get("away_lambda_mult", 1.0) or 1.0)
    lh = round(max(0.25, lh * h_mult), 2)
    la = round(max(0.22, la * a_mult), 2)

    raw_probs = compute_poisson_markets(lh, la)

    probs, market_odds, market_sources, market_is_iddaa = _merge_odds_and_blend(
        raw_probs, iddaa_odds, espn_odds
    )

    def _is_val_mkt(mkt: str) -> bool:
        p = probs[mkt]
        o = market_odds[mkt]
        alt = round(100.0 / p, 2)
        eff = round(alt * (1.0 + safety_margin / 100.0), 2)
        return o >= eff

    def _score_market(mkt: str) -> float:
        p = probs[mkt]
        o = market_odds[mkt]
        raw_edge = (p / 100.0) * o - 1.0
        clamped_edge = _clamp(raw_edge, -0.08, 0.14)
        iddaa_bonus = 0.03 if market_is_iddaa[mkt] else 0.0
        real_bonus = 0.025 if "Tahmini" not in market_sources[mkt] else 0.0
        variety_bonus = 0.015 if mkt not in ("MS 1", "MS X", "MS 2") else 0.0
        return clamped_edge * 1.4 + (p / 100.0) * 0.25 + iddaa_bonus + real_bonus + variety_bonus

    # Value-first football-logical filter: never miss a real valuable market on a match
    candidates = [
        m for m in ALL_MARKETS
        if 42.0 <= probs[m] <= 80.0 and 1.28 <= market_odds[m] <= 3.30
    ]
    if not candidates:
        candidates = [
            m for m in ALL_MARKETS
            if 38.0 <= probs[m] <= 85.0 and 1.18 <= market_odds[m] <= 3.50
        ]

    real_candidates = [m for m in candidates if "Tahmini" not in market_sources[m]]
    valuable_real = [m for m in real_candidates if _is_val_mkt(m)]
    valuable_any = [m for m in candidates if _is_val_mkt(m)]

    if valuable_real:
        selected_market = max(valuable_real, key=_score_market)
    elif valuable_any:
        selected_market = max(valuable_any, key=_score_market)
    else:
        selected_market = max(real_candidates or candidates or ALL_MARKETS, key=_score_market)

    selected_prob = probs[selected_market]
    current_odd = float(market_odds[selected_market])

    alt_sinir = round(100.0 / selected_prob, 2)
    effective_threshold = round(alt_sinir * (1.0 + safety_margin / 100.0), 2)
    edge_pct = round(((selected_prob / 100.0) * current_odd - 1.0) * 100.0, 1)
    decision = "Değerli" if current_odd >= effective_threshold else "Oynanmaz"

    opening_odd = espn_open.get(selected_market)
    bookie_cur = espn_odds.get(selected_market)
    iddaa_cur = (iddaa_odds or {}).get(selected_market)
    change_pct = None
    trend = "Bulamadım"
    if opening_odd and bookie_cur and float(opening_odd) > 1.01:
        change_pct = round(((float(bookie_cur) - float(opening_odd)) / float(opening_odd)) * 100.0, 1)
        trend = "Düşüş (Para Girişi)" if change_pct <= -3.0 else ("Yükseliş" if change_pct >= 3.0 else "Stabil")
    elif opening_odd and iddaa_cur and float(opening_odd) > 1.01:
        change_pct = round(((float(iddaa_cur) - float(opening_odd)) / float(opening_odd)) * 100.0, 1)
        trend = "Düşüş (Para Girişi)" if change_pct <= -3.0 else ("Yükseliş" if change_pct >= 3.0 else "Stabil")

    odds_movement = {
        "opening_odd": round(float(opening_odd), 2) if opening_odd else None,
        "current_bookie_odd": round(float(bookie_cur), 2) if bookie_cur else None,
        "iddaa_odd": round(float(iddaa_cur), 2) if iddaa_cur else None,
        "change_pct": change_pct,
        "trend": trend,
    }

    play_ref = {
        k: (espn_odds.get(k) or (iddaa_odds or {}).get(k) or 0.0)
        for k in ("MS 1", "MS X", "MS 2")
    }
    play_distribution = _build_play_distribution(probs, play_ref, espn_open)

    last5_stats = fixture.get("last5_stats")
    h2h = fixture.get("h2h")

    data_gaps: list[str] = []
    if not fixture.get("home_standing") or not fixture.get("away_standing"):
        data_gaps.append("Puan durumu: Bulamadım")
    if not last5_stats:
        data_gaps.append("Son 5 maç gol istatistiği: Bulamadım")
    if not h2h:
        data_gaps.append("H2H geçmiş maçlar: Bulamadım")
    if not opening_odd:
        data_gaps.append("Açılış oranı: Bulamadım")
    if not fixture.get("news_48h"):
        data_gaps.append("Son 48 saat haber/kadro: Bulamadım")
    if not iddaa_odds:
        data_gaps.append("Resmi İddaa eşleşmesi: Bulamadım (yabancı/tahmini oran kullanıldı)")

    # Rich Turkish reasoning citing real L5 goals, H2H, odds movement
    parts_txt = [f"Dixon-Coles xG: {lh:.2f} - {la:.2f}."]
    if last5_stats and last5_stats.get("home") and last5_stats.get("away"):
        hl5 = last5_stats["home"]
        al5 = last5_stats["away"]
        parts_txt.append(f"Son 5 maç gol ort: Ev {hl5['gf_avg']}/{hl5['ga_avg']}, Dep {al5['gf_avg']}/{al5['ga_avg']}.")
    if h2h:
        parts_txt.append(f"H2H ({h2h['matches_count']} maç): ort {h2h['avg_goals']} gol, KG %{int(h2h['btts_pct'])}.")
    parts_txt.append(f"{selected_market} olasılığı %{selected_prob:.1f}.")
    if change_pct is not None:
        sign = "+" if change_pct > 0 else ""
        parts_txt.append(f"Açılış {opening_odd:.2f} → {bookie_cur or iddaa_cur:.2f} ({sign}{change_pct}%).")
    if news_impact.get("home_neg_count", 0) or news_impact.get("away_neg_count", 0):
        parts_txt.append(f"48s kadro/sakatlık taraması: {news_impact.get('summary')}.")

    secondary_used = list(fixture.get("secondary_sources_used") or [])
    engine_label = "İddaa + Dixon-Coles" if iddaa_odds else "DraftKings + Dixon-Coles"
    if h2h or last5_stats:
        engine_label += " + L5/H2H"

    return {
        "id": fixture["id"],
        "league_code": fixture["league_code"],
        "league": fixture["league"],
        "league_short": fixture["league_short"],
        "date": fixture["date"],
        "iso_date": fixture["iso_date"],
        "time": fixture["time"],
        "sort_ts": fixture["sort_ts"],
        "state": fixture["state"],
        "clock": fixture.get("clock", ""),
        "home_team": fixture["home_team"],
        "away_team": fixture["away_team"],
        "home_logo": fixture.get("home_logo", ""),
        "away_logo": fixture.get("away_logo", ""),
        "home_score": fixture.get("home_score"),
        "away_score": fixture.get("away_score"),
        "home_form": fixture.get("home_form") or [],
        "away_form": fixture.get("away_form") or [],
        "home_standing_text": _format_standing_text(fixture.get("home_standing")),
        "away_standing_text": _format_standing_text(fixture.get("away_standing")),
        "expected_goals": {"home": round(lh, 2), "away": round(la, 2)},
        "last5_stats": last5_stats,
        "h2h": h2h,
        "bookmakers": list(fixture.get("bookmakers") or []),
        "news_48h": list(fixture.get("news_48h") or []),
        "news_impact": news_impact or None,
        "injuries_summary": news_impact.get("summary") or "Bulamadım",
        "secondary_sources_used": secondary_used,
        "odds_movement": odds_movement,
        "play_distribution": play_distribution,
        "analysis_source": engine_label,
        "reasoning": " ".join(parts_txt),
        "data_gaps": data_gaps,
        "all_markets": {
            m: {
                "prob": probs[m],
                "odd": market_odds[m],
                "source": market_sources[m],
                "is_iddaa": market_is_iddaa[m],
            }
            for m in ALL_MARKETS
        },
        "selection": selected_market,
        "probability": selected_prob,
        "alt_sinir": alt_sinir,
        "effective_threshold": effective_threshold,
        "current_odd": current_odd,
        "original_odd": current_odd,
        "odd_source": market_sources[selected_market],
        "is_iddaa": market_is_iddaa[selected_market],
        "is_manual_odd": False,
        "edge_pct": edge_pct,
        "decision": decision,
        "is_demo": bool(fixture.get("is_demo", False)),
    }


def _pack_coupon(level: str, title: str, subtitle: str, picked: list[dict[str, Any]], empty_reason: str) -> dict[str, Any]:
    if not picked:
        return {
            "level": level,
            "title": title,
            "subtitle": subtitle,
            "status": "Kupon çıkmaz",
            "reason": empty_reason,
            "total_odd": 0.0,
            "win_probability": 0.0,
            "matches": [],
        }

    total_odd = 1.0
    win_prob = 1.0
    items = []
    for m in picked:
        total_odd *= float(m["current_odd"])
        win_prob *= float(m["probability"]) / 100.0
        items.append(
            {
                "match_id": m["id"],
                "league_code": m["league_code"],
                "league_short": m["league_short"],
                "date": m["date"],
                "iso_date": m["iso_date"],
                "time": m["time"],
                "home_team": m["home_team"],
                "away_team": m["away_team"],
                "market": m["selection"],
                "probability": m["probability"],
                "alt_sinir": m["alt_sinir"],
                "odd": m["current_odd"],
                "odd_source": m["odd_source"],
                "is_demo": bool(m.get("is_demo", False)),
                "status": "Beklemede",
                "score_text": "",
            }
        )

    return {
        "level": level,
        "title": title,
        "subtitle": subtitle,
        "status": "Hazır",
        "reason": "",
        "total_odd": round(total_odd, 2),
        "win_probability": round(win_prob * 100.0, 1),
        "matches": items,
    }


def build_three_tier_coupons(matches: list[dict[str, Any]], safety_margin: int = 0) -> list[dict[str, Any]]:
    valuable = [m for m in matches if m.get("decision") == "Değerli"]

    low_pool = sorted(
        [m for m in valuable if float(m["probability"]) >= 50.0],
        key=lambda m: (float(m["probability"]), float(m["edge_pct"])),
        reverse=True,
    )
    low_pick = low_pool[:3] if len(low_pool) >= 2 else []
    low_ids = {m["id"] for m in low_pick}

    mid_pool = sorted(
        valuable,
        key=lambda m: (1 if 44.0 <= float(m["probability"]) <= 74.0 else 0, float(m["edge_pct"])),
        reverse=True,
    )
    mid_pick = mid_pool[:4] if len(mid_pool) >= 3 else []

    high_pool = sorted(
        [m for m in valuable if float(m["current_odd"]) >= 1.75 or float(m["edge_pct"]) >= 3.5],
        key=lambda m: (0 if m["id"] in low_ids else 1, float(m["edge_pct"]), float(m["current_odd"])),
        reverse=True,
    )
    high_pick = high_pool[:3] if len(high_pool) >= 2 else []

    return [
        _pack_coupon(
            "low",
            "Düşük Riskli",
            "En yüksek olasılıklı 2–3 değerli maç",
            low_pick,
            f"Güvenlik payı %{safety_margin} sonrası en az 2 yüksek olasılıklı değerli maç bulunamadı.",
        ),
        _pack_coupon(
            "mid",
            "Orta Riskli",
            "Dengeli olasılık ve değer odaklı 3–4 maç",
            mid_pick,
            f"Güvenlik payı %{safety_margin} sonrası en az 3 dengeli değerli maç bulunamadı.",
        ),
        _pack_coupon(
            "high",
            "Yüksek Riskli",
            "Sürpriz / yüksek değer odaklı 2–3 maç",
            high_pick,
            f"Güvenlik payı %{safety_margin} sonrası en az 2 yüksek oranlı değerli maç bulunamadı.",
        ),
    ]


def evaluate_market_result(
    market: str, home_score: int | None, away_score: int | None, state: str, clock: str = ""
) -> tuple[str, str]:
    if state == "pre" or home_score is None or away_score is None:
        return "Beklemede", ""
    score_str = f"{home_score}-{away_score}"
    if state == "in":
        return "Canlı", f"{score_str} ({clock})" if clock else score_str

    h, a = int(home_score), int(away_score)
    total = h + a
    mkt = str(market or "").strip()

    won_map = {
        "MS 1": h > a,
        "MS X": h == a,
        "MS 2": h < a,
        "ÇŞ 1X": h >= a,
        "ÇŞ X2": a >= h,
        "2.5 Üst": total >= 3,
        "2.5 Alt": total <= 2,
        "1.5 Üst": total >= 2,
        "3.5 Alt": total <= 3,
        "KG Var": h >= 1 and a >= 1,
        "KG Yok": h == 0 or a == 0,
        "Ev 1.5 Üst": h >= 2,
        "Dep 1.5 Üst": a >= 2,
        "MS 1 & 1.5 Üst": h > a and total >= 2,
        "MS 2 & 1.5 Üst": h < a and total >= 2,
    }
    if mkt not in won_map:
        return "Beklemede", score_str
    return ("Tuttu" if won_map[mkt] else "Yattı"), score_str
