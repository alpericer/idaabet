from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from .analysis_engine import ALL_MARKETS, evaluate_market_result

TR_TZ = timezone(timedelta(hours=3))


def get_demo_analysis(day: str = "today", safety_margin: int = 0) -> list[dict[str, Any]]:
    now_tr = datetime.now(TR_TZ)
    base_date = now_tr.date() if day == "today" else (now_tr + timedelta(days=1)).date()
    date_str = base_date.strftime("%d.%m.%Y")
    iso_str = base_date.strftime("%Y-%m-%d")
    news_date = now_tr.strftime("%d.%m.%Y")
    prev_news = (now_tr - timedelta(hours=16)).strftime("%d.%m.%Y")

    specs: list[dict[str, Any]] = [
        {
            "id": f"demo-{day}-1",
            "league_code": "tur.1",
            "league": "Türkiye - Süper Lig",
            "league_short": "Süper Lig",
            "time": "19:00",
            "home_team": "Galatasaray",
            "away_team": "Alanyaspor",
            "home_form": ["G", "B", "G", "B", "G"],
            "away_form": ["M", "B", "M", "M", "M"],
            "home_standing_text": "1. sıra • 38P (15M, 37:19)",
            "away_standing_text": "15. sıra • 13P (15M, 14:27)",
            "selection": "MS 1 & 1.5 Üst",
            "probability": 72.0,
            "current_odd": 1.56,
            "odd_source": "İddaa Resmi",
            "is_iddaa": True,
            "odds_movement": {"opening_odd": 1.68, "current_bookie_odd": 1.58, "iddaa_odd": 1.56, "change_pct": -6.0, "trend": "Düşüş (Para Girişi)"},
            "play_distribution": {"MS 1": 74.2, "MS X": 15.1, "MS 2": 10.7, "source": "Piyasa Oran Dağılımı", "sharp_side": "MS 1", "sharp_drop_pct": -6.0},
            "news_48h": [
                {"title": "Galatasaray'da ilk 11 netleşti, hücum hattı tam kadro", "source": "Google Haberler TR", "date": f"{news_date} 10:15", "url": "", "priority_source": "2. Öncelikli Kaynak: Google Haberler TR"}
            ],
            "secondary_sources_used": ["2. Öncelikli Kaynak: Google Haberler TR (1 haber)"],
            "injuries_summary": "Ev sahibinde kritik eksik yok; deplasmanda 2 savunma oyuncusu şüpheli.",
            "reasoning": "Lider Galatasaray son 5 maçta yenilmedi. Açılış 1.68 → güncel 1.56 (-6.0% para girişi).",
            "data_gaps": [],
        },
        {
            "id": f"demo-{day}-2",
            "league_code": "eng.1",
            "league": "İngiltere - Premier League",
            "league_short": "Premier League",
            "time": "18:00",
            "home_team": "Brentford",
            "away_team": "Newcastle United",
            "home_form": ["G", "B", "B", "G", "G"],
            "away_form": ["B", "M", "G", "G", "B"],
            "home_standing_text": "7. sıra • 25P (15M, 26:21)",
            "away_standing_text": "9. sıra • 22P (15M, 23:20)",
            "selection": "KG Var",
            "probability": 66.0,
            "current_odd": 1.68,
            "odd_source": "İddaa Resmi",
            "is_iddaa": True,
            "odds_movement": {"opening_odd": 1.79, "current_bookie_odd": 1.70, "iddaa_odd": 1.68, "change_pct": -5.0, "trend": "Düşüş (Para Girişi)"},
            "play_distribution": {"MS 1": 46.8, "MS X": 26.4, "MS 2": 26.8, "source": "Piyasa Oran Dağılımı", "sharp_side": "MS 1", "sharp_drop_pct": -4.2},
            "news_48h": [
                {"title": "Brentford vs Newcastle team news & lineups", "source": "BBC Sport", "date": f"{prev_news} 21:40", "url": "", "priority_source": "2. Öncelikli Kaynak: BBC Sport RSS"}
            ],
            "secondary_sources_used": ["2. Öncelikli Kaynak: BBC Sport RSS (1 haber)"],
            "injuries_summary": "İki takımda da as forvetler kadroda.",
            "reasoning": "Brentford'un son 5 iç saha maçının 4'ünde karşılıklı gol oldu; iki ekip de yüksek tempolu oynuyor.",
            "data_gaps": [],
        },
        {
            "id": f"demo-{day}-3",
            "league_code": "esp.1",
            "league": "İspanya - La Liga",
            "league_short": "La Liga",
            "time": "23:00",
            "home_team": "Atletico Madrid",
            "away_team": "Getafe",
            "home_form": ["G", "G", "B", "G", "G"],
            "away_form": ["B", "M", "B", "M", "G"],
            "home_standing_text": "2. sıra • 35P (16M, 29:11)",
            "away_standing_text": "16. sıra • 14P (16M, 12:20)",
            "selection": "2.5 Alt",
            "probability": 63.0,
            "current_odd": 1.72,
            "odd_source": "İddaa Resmi",
            "is_iddaa": True,
            "odds_movement": {"opening_odd": 1.74, "current_bookie_odd": 1.73, "iddaa_odd": 1.72, "change_pct": -0.6, "trend": "Stabil"},
            "play_distribution": {"MS 1": 65.4, "MS X": 21.6, "MS 2": 13.0, "source": "Piyasa Oran Dağılımı", "sharp_side": None, "sharp_drop_pct": None},
            "news_48h": [],
            "secondary_sources_used": ["2. Öncelikli Kaynak: Google Haberler TR (son 48s sonuç yok)"],
            "injuries_summary": "Bulamadım",
            "reasoning": "Ligin en az gol yiyen iki savunma bloğu. Kontrollü ve düşük skorlu maç beklentisi yüksek.",
            "data_gaps": ["Son 48 saat haber/kadro: Bulamadım"],
        },
        {
            "id": f"demo-{day}-4",
            "league_code": "ger.1",
            "league": "Almanya - Bundesliga",
            "league_short": "Bundesliga",
            "time": "20:30",
            "home_team": "Bayer Leverkusen",
            "away_team": "RB Leipzig",
            "home_form": ["G", "G", "B", "G", "M"],
            "away_form": ["G", "M", "G", "B", "G"],
            "home_standing_text": "3. sıra • 30P (14M, 31:18)",
            "away_standing_text": "4. sıra • 28P (14M, 27:17)",
            "selection": "2.5 Üst",
            "probability": 58.0,
            "current_odd": 2.08,
            "odd_source": "DraftKings (İddaa değil)",
            "is_iddaa": False,
            "odds_movement": {"opening_odd": 2.22, "current_bookie_odd": 2.08, "iddaa_odd": None, "change_pct": -6.3, "trend": "Düşüş (Para Girişi)"},
            "play_distribution": {"MS 1": 49.0, "MS X": 25.0, "MS 2": 26.0, "source": "Piyasa Oran Dağılımı", "sharp_side": "MS 1", "sharp_drop_pct": -3.8},
            "news_48h": [
                {"title": "Leverkusen'de as stoper takımdan ayrı çalıştı", "source": "ESPN", "date": f"{news_date} 11:05", "url": ""}
            ],
            "secondary_sources_used": ["2. Öncelikli Kaynak: ESPN Core Odds (Açılış oranları)"],
            "injuries_summary": "Ev sahibi savunmada rotasyona gidebilir.",
            "reasoning": "Açılış 2.22 → güncel 2.08 (-6.3% düşüş). Alt Sınır (1.72) üzerinde güçlü değer sunuyor.",
            "data_gaps": ["Resmi İddaa eşleşmesi: Bulamadım"],
        },
        {
            "id": f"demo-{day}-5",
            "league_code": "ita.1",
            "league": "İtalya - Serie A",
            "league_short": "Serie A",
            "time": "22:45",
            "home_team": "Fiorentina",
            "away_team": "Napoli",
            "home_form": ["B", "G", "B", "M", "G"],
            "away_form": ["G", "G", "G", "B", "G"],
            "home_standing_text": "8. sıra • 23P (15M, 21:18)",
            "away_standing_text": "1. sıra • 36P (15M, 29:10)",
            "selection": "MS 2",
            "probability": 47.0,
            "current_odd": 2.38,
            "odd_source": "İddaa Resmi",
            "is_iddaa": True,
            "odds_movement": {"opening_odd": 2.55, "current_bookie_odd": 2.40, "iddaa_odd": 2.38, "change_pct": -5.9, "trend": "Düşüş (Para Girişi)"},
            "play_distribution": {"MS 1": 28.5, "MS X": 27.9, "MS 2": 43.6, "source": "Piyasa Oran Dağılımı", "sharp_side": "MS 2", "sharp_drop_pct": -5.9},
            "news_48h": [
                {"title": "Napoli deplasmanda tam kadro sahaya çıkıyor", "source": "Google Haberler TR", "date": f"{prev_news} 19:20", "url": "", "priority_source": "2. Öncelikli Kaynak: Google Haberler TR"}
            ],
            "secondary_sources_used": ["2. Öncelikli Kaynak: Google Haberler TR (1 haber)"],
            "injuries_summary": "Napoli tam kadro; Fiorentina'da orta saha cezalı.",
            "reasoning": "Lider Napoli son 5 maçta 13 puan topladı. 2.38 oranı yüksek riskli değer fırsatı üretiyor.",
            "data_gaps": [],
        },
        {
            "id": f"demo-{day}-6",
            "league_code": "eng.1",
            "league": "İngiltere - Premier League",
            "league_short": "Premier League",
            "time": "20:30",
            "home_team": "Arsenal",
            "away_team": "Everton",
            "home_form": ["G", "G", "B", "G", "G"],
            "away_form": ["M", "B", "M", "B", "M"],
            "home_standing_text": "2. sıra • 34P (15M, 33:14)",
            "away_standing_text": "17. sıra • 12P (15M, 13:25)",
            "selection": "MS 1",
            "probability": 74.0,
            "current_odd": 1.24,
            "odd_source": "İddaa Resmi",
            "is_iddaa": True,
            "odds_movement": {"opening_odd": 1.20, "current_bookie_odd": 1.25, "iddaa_odd": 1.24, "change_pct": 4.2, "trend": "Yükseliş"},
            "play_distribution": {"MS 1": 76.5, "MS X": 15.0, "MS 2": 8.5, "source": "Piyasa Oran Dağılımı", "sharp_side": None, "sharp_drop_pct": None},
            "news_48h": [],
            "secondary_sources_used": [],
            "injuries_summary": "Bulamadım",
            "reasoning": "Arsenal ağır favori ancak 1.24 oranı Alt Sınır (1.35) altında kaldığı için değer taşımıyor.",
            "data_gaps": ["Son 48 saat haber/kadro: Bulamadım"],
        },
        {
            "id": f"demo-{day}-7",
            "league_code": "tur.1",
            "league": "Türkiye - Süper Lig",
            "league_short": "Süper Lig",
            "time": "16:00",
            "home_team": "Başakşehir",
            "away_team": "Erzurum BB",
            "home_form": ["M", "B", "G", "G", "G"],
            "away_form": ["M", "B", "M", "M", "M"],
            "home_standing_text": "5. sıra • 24P (15M, 23:19)",
            "away_standing_text": "14. sıra • 15P (15M, 15:24)",
            "selection": "Ev 1.5 Üst",
            "probability": 57.0,
            "current_odd": 1.60,
            "odd_source": "DraftKings (İddaa değil)",
            "is_iddaa": False,
            "odds_movement": {"opening_odd": None, "current_bookie_odd": 1.60, "iddaa_odd": None, "change_pct": None, "trend": "Bulamadım"},
            "play_distribution": {"MS 1": 59.0, "MS X": 23.0, "MS 2": 18.0, "source": "Piyasa Oran Dağılımı", "sharp_side": None, "sharp_drop_pct": None},
            "news_48h": [],
            "secondary_sources_used": [],
            "injuries_summary": "Bulamadım",
            "reasoning": "Ev sahibi formda ancak 1.60 oranı Alt Sınır (1.75) altında; manuel İddaa oranı daha yüksekse değerliye dönebilir.",
            "data_gaps": ["Açılış oranı: Bulamadım", "Son 48 saat haber/kadro: Bulamadım"],
        },
        {
            "id": f"demo-{day}-8",
            "league_code": "fra.1",
            "league": "Fransa - Ligue 1",
            "league_short": "Ligue 1",
            "time": "22:00",
            "home_team": "Lyon",
            "away_team": "Monaco",
            "home_form": ["G", "M", "B", "G", "B"],
            "away_form": ["G", "G", "B", "M", "G"],
            "home_standing_text": "Bulamadım",
            "away_standing_text": "Bulamadım",
            "selection": "ÇŞ X2",
            "probability": 60.0,
            "current_odd": 1.54,
            "odd_source": "İddaa Resmi",
            "is_iddaa": True,
            "odds_movement": {"opening_odd": 1.52, "current_bookie_odd": 1.55, "iddaa_odd": 1.54, "change_pct": 2.0, "trend": "Stabil"},
            "play_distribution": {"MS 1": 34.0, "MS X": 26.5, "MS 2": 39.5, "source": "Piyasa Oran Dağılımı", "sharp_side": None, "sharp_drop_pct": None},
            "news_48h": [],
            "secondary_sources_used": ["2. Öncelikli Kaynak: ESPN Maç Özeti (Son 5 maç formu)"],
            "injuries_summary": "Bulamadım",
            "reasoning": "Monaco dengeli oyunla öne çıksa da 1.54 oranı Alt Sınır (1.67) altında kalıyor.",
            "data_gaps": ["Puan durumu: Bulamadım", "Son 48 saat haber/kadro: Bulamadım"],
        },
    ]

    matches: list[dict[str, Any]] = []
    for idx, sp in enumerate(specs):
        prob = float(sp["probability"])
        odd = float(sp["current_odd"])
        alt_sinir = round(100.0 / prob, 2)
        eff = round(alt_sinir * (1.0 + safety_margin / 100.0), 2)
        edge_pct = round(((prob / 100.0) * odd - 1.0) * 100.0, 1)
        decision = "Değerli" if odd >= eff else "Oynanmaz"

        fake_all = {
            m: {
                "prob": round(prob if m == sp["selection"] else max(18.0, min(78.0, 50.0 - (idx % 3) * 5)), 1),
                "odd": round(odd if m == sp["selection"] else max(1.25, round(100.0 / 50.0, 2)), 2),
                "source": sp["odd_source"],
                "is_iddaa": sp["is_iddaa"],
            }
            for m in ALL_MARKETS
        }

        matches.append(
            {
                **sp,
                "date": date_str,
                "iso_date": iso_str,
                "sort_ts": float((now_tr + timedelta(hours=idx)).timestamp()),
                "state": "pre",
                "clock": "",
                "home_logo": "",
                "away_logo": "",
                "home_score": None,
                "away_score": None,
                "expected_goals": {"home": 1.75, "away": 1.15},
                "analysis_source": "Demo / Test Modu (Simüle)",
                "all_markets": fake_all,
                "alt_sinir": alt_sinir,
                "effective_threshold": eff,
                "original_odd": odd,
                "is_manual_odd": False,
                "edge_pct": edge_pct,
                "decision": decision,
                "is_demo": True,
            }
        )
    return matches


def get_demo_status_for_item(match_id: str, market: str) -> dict[str, Any]:
    sim_scores: dict[str, tuple[str, int | None, int | None, str]] = {
        "1": ("post", 3, 1, ""),
        "2": ("post", 2, 2, ""),
        "3": ("post", 1, 0, ""),
        "4": ("in", 2, 1, "68'"),
        "5": ("post", 2, 1, ""),
        "6": ("post", 0, 0, ""),
        "7": ("post", 1, 0, ""),
        "8": ("pre", None, None, ""),
    }
    suffix = str(match_id).split("-")[-1]
    state, hs, as_, clock = sim_scores.get(suffix, ("pre", None, None, ""))
    status, score_text = evaluate_market_result(market, hs, as_, state, clock)
    return {
        "match_id": match_id,
        "market": market,
        "status": status,
        "score_text": score_text,
        "clock": clock,
    }
