from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .services.analysis_engine import (
    analyze_fixture,
    build_three_tier_coupons,
    evaluate_market_result,
)
from .services.db_service import (
    delete_user_coupon,
    get_community_coupons,
    get_db_backend_info,
    get_public_profile,
    get_user_by_token,
    get_user_state,
    init_db,
    list_public_profiles,
    list_user_coupons,
    list_user_eliminated,
    login_user,
    logout_token,
    register_user,
    save_user_coupon,
    save_user_state,
    sync_statuses_for_user,
    update_user_coupon,
    update_user_profile,
    upsert_user_eliminated,
)
from .services.demo_data import get_demo_analysis, get_demo_status_for_item
from .services.espn_service import ESPN_LEAGUES, fetch_day_fixtures, fetch_match_scores
from .services.iddaa_service import fetch_iddaa_events, match_iddaa_odds
from .services.secondary_research import run_secondary_research

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TR_TZ = timezone(timedelta(hours=3))

init_db()

app = FastAPI(title="Değer Odaklı Maç Analiz ve Topluluk Platformu", version="6.0.0")
app.add_middleware(GZipMiddleware, minimum_size=800)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class AnalyzeRequest(BaseModel):
    day: Literal["today", "tomorrow"] = "today"
    league: str = "all"
    mode: Literal["live", "demo"] = "live"
    safety_margin: Literal[0, 5, 10] = 0


class StatusItem(BaseModel):
    match_id: str
    league_code: str = ""
    iso_date: str = ""
    home_team: str = ""
    away_team: str = ""
    market: str
    is_demo: bool = False


class StatusRequest(BaseModel):
    items: list[StatusItem] = Field(default_factory=list)


class RegisterRequest(BaseModel):
    username: str
    password: str
    display_name: str = ""


class LoginRequest(BaseModel):
    username: str
    password: str


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = None
    bio: str | None = None
    favorite_team: str | None = None
    avatar_emoji: str | None = None
    avatar_color: str | None = None
    banner_theme: str | None = None
    is_public: bool | None = None


class CouponSaveRequest(BaseModel):
    coupon: dict[str, Any]
    is_public: bool = True


class CouponUpdateRequest(BaseModel):
    is_public: bool | None = None
    matches: list[dict[str, Any]] | None = None


class EliminatedUpsertRequest(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)


class UserStateRequest(BaseModel):
    safety_margin: Literal[0, 5, 10] | None = None
    last_analysis: dict[str, Any] | None = None


def _extract_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return authorization.strip()


def _require_user(authorization: str | None) -> dict[str, Any]:
    token = _extract_token(authorization)
    user = get_user_by_token(token)
    if not user:
        raise HTTPException(status_code=401, detail="Bu işlem için giriş yapmalısınız.")
    return user


# ---------------------------------------------------------------------------
# PWA Root Routes
# ---------------------------------------------------------------------------

@app.get("/")
def serve_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/manifest.json")
def serve_manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def serve_sw():
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")


@app.get("/icon.svg")
def serve_icon():
    return FileResponse(STATIC_DIR / "icon.svg", media_type="image/svg+xml")


@app.get("/icon-180.png")
def serve_icon_180():
    return FileResponse(STATIC_DIR / "icon-180.png", media_type="image/png")


@app.get("/icon-512.png")
def serve_icon_512():
    return FileResponse(STATIC_DIR / "icon-512.png", media_type="image/png")


@app.get("/api/health")
def api_health():
    return {"status": "ok", "version": "6.0.0", "db": get_db_backend_info()}


# ---------------------------------------------------------------------------
# Auth & Profile Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/auth/register")
def api_register(req: RegisterRequest):
    try:
        token, user = register_user(req.username, req.password, req.display_name)
        return {"token": token, "user": user}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/auth/login")
def api_login(req: LoginRequest):
    try:
        token, user = login_user(req.username, req.password)
        return {"token": token, "user": user}
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


@app.post("/api/auth/logout")
def api_logout(authorization: str | None = Header(default=None)):
    token = _extract_token(authorization)
    if token:
        logout_token(token)
    return {"ok": True}


@app.get("/api/auth/me")
def api_me(authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    return {"user": user}


@app.patch("/api/profile")
def api_update_profile(req: ProfileUpdateRequest, authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    updated = update_user_profile(user["id"], updates)
    return {"user": updated}


@app.get("/api/users/{username}")
def api_public_profile(username: str):
    data = get_public_profile(username)
    if not data:
        raise HTTPException(status_code=404, detail="Profil bulunamadı veya gizli.")
    return data


@app.get("/api/community/profiles")
def api_community_profiles():
    return {"profiles": list_public_profiles(limit=24)}


@app.get("/api/community/coupons")
def api_community_coupons():
    return {"coupons": get_community_coupons(limit=30)}


@app.get("/api/my/coupons")
def api_my_coupons(authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    return {"coupons": list_user_coupons(user["id"])}


@app.post("/api/my/coupons")
def api_save_my_coupon(req: CouponSaveRequest, authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    saved, already_saved = save_user_coupon(user["id"], req.coupon, is_public=req.is_public)
    return {
        "coupon": saved,
        "already_saved": already_saved,
        "user": get_user_by_token(_extract_token(authorization)),
    }


@app.patch("/api/my/coupons/{coupon_id}")
def api_update_my_coupon(
    coupon_id: str,
    req: CouponUpdateRequest,
    authorization: str | None = Header(default=None),
):
    user = _require_user(authorization)
    updated = update_user_coupon(user["id"], coupon_id, is_public=req.is_public, matches=req.matches)
    if not updated:
        raise HTTPException(status_code=404, detail="Kupon bulunamadı.")
    return {"coupon": updated, "user": get_user_by_token(_extract_token(authorization))}


@app.delete("/api/my/coupons/{coupon_id}")
def api_delete_my_coupon(coupon_id: str, authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    ok = delete_user_coupon(user["id"], coupon_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Kupon bulunamadı.")
    return {"deleted": coupon_id, "user": get_user_by_token(_extract_token(authorization))}


@app.get("/api/my/eliminated")
def api_my_eliminated(authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    return {"items": list_user_eliminated(user["id"])}


@app.post("/api/my/eliminated")
def api_upsert_my_eliminated(req: EliminatedUpsertRequest, authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    upsert_user_eliminated(user["id"], req.items)
    return {"items": list_user_eliminated(user["id"])}


@app.get("/api/my/state")
def api_get_my_state(authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    return get_user_state(user["id"])


@app.put("/api/my/state")
def api_put_my_state(req: UserStateRequest, authorization: str | None = Header(default=None)):
    user = _require_user(authorization)
    return save_user_state(user["id"], safety_margin=req.safety_margin, last_analysis=req.last_analysis)


# ---------------------------------------------------------------------------
# Analysis & Live Status Endpoints (NO external API keys required!)
# ---------------------------------------------------------------------------

@app.get("/api/meta")
def get_meta():
    return {"leagues": ESPN_LEAGUES}


@app.post("/api/analyze")
async def analyze_matches(req: AnalyzeRequest):
    now_tr = datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M:%S")

    if req.mode == "demo":
        matches = get_demo_analysis(day=req.day, safety_margin=req.safety_margin)
        if req.league and req.league != "all":
            matches = [m for m in matches if m["league_code"] == req.league]
        coupons = build_three_tier_coupons(matches, safety_margin=req.safety_margin)
        weak_items = [
            {
                "match": f"{m['home_team']} - {m['away_team']}",
                "secondary_sources": m.get("secondary_sources_used") or [],
                "gaps": m["data_gaps"],
            }
            for m in matches
            if m.get("data_gaps") or m.get("secondary_sources_used")
        ]
        return {
            "analyzed_at": now_tr,
            "day": req.day,
            "mode": "demo",
            "mode_label": "Demo / Test Modu",
            "safety_margin": req.safety_margin,
            "warnings": [],
            "iddaa_matched_count": sum(1 for m in matches if m.get("is_iddaa")),
            "secondary_research_count": sum(1 for m in matches if m.get("secondary_sources_used")),
            "total_matches": len(matches),
            "valuable_count": sum(1 for m in matches if m["decision"] == "Değerli"),
            "eliminated_count": sum(1 for m in matches if m["decision"] == "Oynanmaz"),
            "matches": matches,
            "coupons": coupons,
            "transparency_summary": weak_items,
        }

    # Live Mode: Fetch ESPN fixtures + official İddaa odds concurrently
    day_offset = 0 if req.day == "today" else 1
    fixtures, iddaa_events = await asyncio.gather(
        fetch_day_fixtures(day_offset=day_offset, league_filter=req.league),
        fetch_iddaa_events(),
    )

    warnings: list[str] = []
    if not iddaa_events:
        warnings.append("Resmi İddaa akışı geçici olarak alınamadı; DraftKings / tahmini oranlar gösteriliyor.")

    if not fixtures:
        return {
            "analyzed_at": now_tr,
            "day": req.day,
            "mode": "live",
            "mode_label": "Canlı Akış",
            "safety_margin": req.safety_margin,
            "warnings": ["Seçili gün ve lig için maç bulunamadı."],
            "iddaa_matched_count": 0,
            "secondary_research_count": 0,
            "total_matches": 0,
            "valuable_count": 0,
            "eliminated_count": 0,
            "matches": [],
            "coupons": build_three_tier_coupons([], safety_margin=req.safety_margin),
            "transparency_summary": [],
        }

    # Automatically run 2nd-priority deep research for matches with missing data
    secondary_count = await run_secondary_research(fixtures)

    analyzed_matches: list[dict[str, Any]] = []
    iddaa_matched = 0
    for fx in fixtures:
        iddaa_quote = match_iddaa_odds(iddaa_events, fx["home_team"], fx["away_team"]) if iddaa_events else None
        if iddaa_quote:
            iddaa_matched += 1
        analyzed_matches.append(
            analyze_fixture(fx, iddaa_odds=iddaa_quote, safety_margin=req.safety_margin)
        )

    coupons = build_three_tier_coupons(analyzed_matches, safety_margin=req.safety_margin)
    transparency = [
        {
            "match": f"{m['home_team']} - {m['away_team']}",
            "secondary_sources": m.get("secondary_sources_used") or [],
            "gaps": m["data_gaps"],
        }
        for m in analyzed_matches
        if m.get("data_gaps") or m.get("secondary_sources_used")
    ]

    mode_parts = ["İddaa Resmi" if iddaa_matched > 0 else "DraftKings"]
    mode_parts.append("ESPN")
    if secondary_count > 0:
        mode_parts.append(f"2. Kaynak ({secondary_count})")

    return {
        "analyzed_at": now_tr,
        "day": req.day,
        "mode": "live",
        "mode_label": " + ".join(mode_parts),
        "safety_margin": req.safety_margin,
        "warnings": warnings,
        "iddaa_matched_count": iddaa_matched,
        "secondary_research_count": secondary_count,
        "total_matches": len(analyzed_matches),
        "valuable_count": sum(1 for m in analyzed_matches if m["decision"] == "Değerli"),
        "eliminated_count": sum(1 for m in analyzed_matches if m["decision"] == "Oynanmaz"),
        "matches": analyzed_matches,
        "coupons": coupons,
        "transparency_summary": transparency,
    }


@app.post("/api/status")
async def check_tracked_status(
    req: StatusRequest,
    authorization: str | None = Header(default=None),
):
    if not req.items:
        return {"results": [], "checked_at": datetime.now(TR_TZ).strftime("%H:%M:%S")}

    live_items = [item.model_dump() for item in req.items if not item.is_demo]
    score_map = await fetch_match_scores(live_items) if live_items else {}

    results: list[dict[str, Any]] = []
    results_map: dict[tuple[str, str], dict[str, Any]] = {}
    for item in req.items:
        if item.is_demo:
            r = get_demo_status_for_item(item.match_id, item.market)
        else:
            sc = score_map.get(item.match_id)
            if not sc:
                r = {
                    "match_id": item.match_id,
                    "market": item.market,
                    "status": "Beklemede",
                    "score_text": "",
                    "clock": "",
                }
            else:
                st, score_text = evaluate_market_result(
                    item.market,
                    sc.get("home_score"),
                    sc.get("away_score"),
                    sc.get("state", "pre"),
                    sc.get("clock", ""),
                )
                r = {
                    "match_id": item.match_id,
                    "market": item.market,
                    "status": st,
                    "score_text": score_text,
                    "clock": sc.get("clock", ""),
                }
        results.append(r)
        results_map[(item.match_id, item.market)] = r

    # If user is logged in, sync updated statuses into SQLite too
    user = get_user_by_token(_extract_token(authorization))
    if user:
        sync_statuses_for_user(user["id"], results_map)

    return {
        "results": results,
        "checked_at": datetime.now(TR_TZ).strftime("%H:%M:%S"),
    }
