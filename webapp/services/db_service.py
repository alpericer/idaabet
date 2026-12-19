from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TR_TZ = timezone(timedelta(hours=3))
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = Path(os.environ.get("DB_PATH", str(DATA_DIR / "app.db")))

RAW_DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if RAW_DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = RAW_DATABASE_URL.replace("postgres://", "postgresql://", 1)
else:
    DATABASE_URL = RAW_DATABASE_URL

USE_POSTGRES = DATABASE_URL.startswith("postgresql://")

if USE_POSTGRES:
    import psycopg
    from psycopg.rows import dict_row

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,24}$")
ALLOWED_BANNERS = {"gold", "emerald", "ocean", "crimson", "violet", "midnight"}
ALLOWED_COLORS = {"#f5c518", "#22c55e", "#38bdf8", "#ef4444", "#a855f7", "#f97316", "#ec4899", "#14b8a6"}
ALLOWED_EMOJIS = {"⚽", "🔥", "🏆", "🦁", "🦅", "💛", "💙", "❤️", "🎯", "📈", "👑", "⚡"}


def get_db_backend_info() -> dict[str, Any]:
    return {
        "engine": "postgresql" if USE_POSTGRES else "sqlite",
        "persistent_cloud": bool(USE_POSTGRES),
    }


def _now_str() -> str:
    return datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M")


def _now_iso() -> str:
    return datetime.now(TR_TZ).isoformat()


def _q(sql: str) -> str:
    """Translate '?' placeholders to '%s' for PostgreSQL."""
    return sql.replace("?", "%s") if USE_POSTGRES else sql


@contextmanager
def _conn():
    if USE_POSTGRES:
        connect_kwargs: dict[str, Any] = {"row_factory": dict_row}
        if "localhost" not in DATABASE_URL and "127.0.0.1" not in DATABASE_URL and "sslmode=" not in DATABASE_URL:
            connect_kwargs["sslmode"] = "require"
        con = psycopg.connect(DATABASE_URL, **connect_kwargs)
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()
    else:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(DB_PATH))
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON;")
        try:
            yield con
            con.commit()
        finally:
            con.close()


def _exec(con: Any, sql: str, params: tuple[Any, ...] = ()) -> Any:
    cur = con.execute(_q(sql), params)
    return cur


def _fetchone(con: Any, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    row = con.execute(_q(sql), params).fetchone()
    return dict(row) if row is not None else None


def _fetchall(con: Any, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    rows = con.execute(_q(sql), params).fetchall()
    return [dict(r) for r in rows]


def init_db() -> None:
    id_col = "SERIAL PRIMARY KEY" if USE_POSTGRES else "INTEGER PRIMARY KEY AUTOINCREMENT"
    stmts = [
        f"""
        CREATE TABLE IF NOT EXISTS users (
            id {id_col},
            username TEXT UNIQUE NOT NULL,
            display_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            password_salt TEXT NOT NULL,
            bio TEXT DEFAULT '',
            favorite_team TEXT DEFAULT '',
            avatar_emoji TEXT DEFAULT '⚽',
            avatar_color TEXT DEFAULT '#f5c518',
            banner_theme TEXT DEFAULT 'gold',
            is_public INTEGER DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS shared_coupons (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            level TEXT NOT NULL,
            total_odd REAL NOT NULL,
            win_probability REAL NOT NULL,
            is_public INTEGER DEFAULT 1,
            is_demo INTEGER DEFAULT 0,
            matches_json TEXT NOT NULL,
            saved_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS user_eliminated (
            id {id_col},
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            match_id TEXT NOT NULL,
            league_code TEXT DEFAULT '',
            iso_date TEXT DEFAULT '',
            home_team TEXT NOT NULL,
            away_team TEXT NOT NULL,
            market TEXT NOT NULL,
            odd REAL NOT NULL,
            alt_sinir REAL NOT NULL,
            is_demo INTEGER DEFAULT 0,
            status TEXT DEFAULT 'Beklemede',
            score_text TEXT DEFAULT '',
            created_at TEXT NOT NULL,
            UNIQUE(user_id, match_id, market)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_state (
            user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            safety_margin INTEGER DEFAULT 0,
            last_analysis_json TEXT,
            updated_at TEXT NOT NULL
        )
        """,
    ]
    with _conn() as con:
        for stmt in stmts:
            con.execute(stmt)


def _hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    s = salt or secrets.token_hex(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=s.encode("utf-8"), n=16384, r=8, p=1)
    return dk.hex(), s


def _verify_password(password: str, expected_hash: str, salt: str) -> bool:
    actual_hash, _ = _hash_password(password, salt)
    return hmac.compare_digest(actual_hash, expected_hash)


def _derive_coupon_overall(matches: list[dict[str, Any]]) -> str:
    if not matches:
        return "Beklemede"
    if any(m.get("status") == "Yattı" for m in matches):
        return "Yattı"
    if all(m.get("status") == "Tuttu" for m in matches):
        return "Tuttu"
    if any(m.get("status") == "Canlı" for m in matches):
        return "Canlı"
    return "Beklemede"


def _compute_user_stats(con: Any, user_id: int) -> dict[str, Any]:
    rows = _fetchall(con, "SELECT matches_json FROM shared_coupons WHERE user_id = ?", (user_id,))
    total_coupons = len(rows)
    won_coupons = 0
    lost_coupons = 0
    won_legs = 0
    lost_legs = 0
    for r in rows:
        try:
            matches = json.loads(r["matches_json"])
        except Exception:
            matches = []
        ov = _derive_coupon_overall(matches)
        if ov == "Tuttu":
            won_coupons += 1
        elif ov == "Yattı":
            lost_coupons += 1
        for m in matches:
            if m.get("status") == "Tuttu":
                won_legs += 1
            elif m.get("status") == "Yattı":
                lost_legs += 1
    settled_c = won_coupons + lost_coupons
    settled_l = won_legs + lost_legs
    return {
        "coupon_count": total_coupons,
        "won_coupons": won_coupons,
        "lost_coupons": lost_coupons,
        "coupon_win_rate": round((won_coupons / settled_c) * 100.0, 1) if settled_c else 0.0,
        "leg_hit_rate": round((won_legs / settled_l) * 100.0, 1) if settled_l else 0.0,
    }


def _row_to_user(con: Any, row: dict[str, Any]) -> dict[str, Any]:
    stats = _compute_user_stats(con, int(row["id"]))
    return {
        "id": int(row["id"]),
        "username": row["username"],
        "display_name": row["display_name"],
        "bio": row["bio"] or "",
        "favorite_team": row["favorite_team"] or "",
        "avatar_emoji": row["avatar_emoji"] or "⚽",
        "avatar_color": row["avatar_color"] or "#f5c518",
        "banner_theme": row["banner_theme"] or "gold",
        "is_public": bool(row["is_public"]),
        "created_at": row["created_at"],
        "stats": stats,
    }


def _row_to_coupon(row: dict[str, Any], include_author: bool = False) -> dict[str, Any]:
    try:
        matches = json.loads(row["matches_json"])
    except Exception:
        matches = []
    out: dict[str, Any] = {
        "saved_id": row["id"],
        "title": row["title"],
        "level": row["level"],
        "total_odd": float(row["total_odd"]),
        "win_probability": float(row["win_probability"]),
        "is_public": bool(row["is_public"]),
        "is_demo": bool(row["is_demo"]),
        "matches": matches,
        "saved_at": row["saved_at"],
        "overall_status": _derive_coupon_overall(matches),
    }
    if include_author:
        out["author"] = {
            "username": row["username"],
            "display_name": row["display_name"],
            "avatar_emoji": row["avatar_emoji"] or "⚽",
            "avatar_color": row["avatar_color"] or "#f5c518",
            "favorite_team": row["favorite_team"] or "",
        }
    return out


def _coupon_signature(title: str, matches: list[dict[str, Any]]) -> str:
    legs = sorted(
        f"{str(m.get('match_id', ''))}::{str(m.get('market', ''))}"
        for m in (matches or [])
    )
    return f"{str(title or '').strip().lower()}|{'||'.join(legs)}"


# ---------------------------------------------------------------------------
# Auth & Profile
# ---------------------------------------------------------------------------

def register_user(username: str, password: str, display_name: str = "") -> tuple[str, dict[str, Any]]:
    uname = str(username or "").strip().lower().lstrip("@")
    if not USERNAME_RE.match(uname):
        raise ValueError("Kullanıcı adı 3–24 karakter olmalı ve sadece küçük harf, rakam, '_' içermeli.")
    if len(str(password or "")) < 4:
        raise ValueError("Şifre en az 4 karakter olmalıdır.")
    disp = str(display_name or "").strip()[:40] or uname
    pw_hash, salt = _hash_password(password)
    token = secrets.token_urlsafe(32)
    created = _now_str()

    with _conn() as con:
        existing = _fetchone(con, "SELECT id FROM users WHERE username = ?", (uname,))
        if existing:
            raise ValueError("Bu kullanıcı adı zaten alınmış.")
        if USE_POSTGRES:
            row = _fetchone(
                con,
                """
                INSERT INTO users (username, display_name, password_hash, password_salt, created_at)
                VALUES (?, ?, ?, ?, ?)
                RETURNING *
                """,
                (uname, disp, pw_hash, salt, created),
            )
            uid = int(row["id"])
        else:
            cur = _exec(
                con,
                """
                INSERT INTO users (username, display_name, password_hash, password_salt, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (uname, disp, pw_hash, salt, created),
            )
            uid = int(cur.lastrowid)
            row = _fetchone(con, "SELECT * FROM users WHERE id = ?", (uid,))

        _exec(con, "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)", (token, uid, _now_iso()))
        return token, _row_to_user(con, row)


def login_user(username: str, password: str) -> tuple[str, dict[str, Any]]:
    uname = str(username or "").strip().lower().lstrip("@")
    with _conn() as con:
        row = _fetchone(con, "SELECT * FROM users WHERE username = ?", (uname,))
        if not row or not _verify_password(str(password or ""), row["password_hash"], row["password_salt"]):
            raise ValueError("Kullanıcı adı veya şifre hatalı.")
        token = secrets.token_urlsafe(32)
        _exec(
            con,
            "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, int(row["id"]), _now_iso()),
        )
        return token, _row_to_user(con, row)


def logout_token(token: str) -> None:
    if not token:
        return
    with _conn() as con:
        _exec(con, "DELETE FROM sessions WHERE token = ?", (token,))


def get_user_by_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    with _conn() as con:
        row = _fetchone(
            con,
            """
            SELECT u.* FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        )
        return _row_to_user(con, row) if row else None


def update_user_profile(user_id: int, updates: dict[str, Any]) -> dict[str, Any]:
    with _conn() as con:
        row = _fetchone(con, "SELECT * FROM users WHERE id = ?", (user_id,))
        if not row:
            raise ValueError("Kullanıcı bulunamadı.")

        display_name = str(updates.get("display_name", row["display_name"])).strip()[:40] or row["username"]
        bio = str(updates.get("bio", row["bio"])).strip()[:220]
        favorite_team = str(updates.get("favorite_team", row["favorite_team"])).strip()[:40]
        emoji = str(updates.get("avatar_emoji", row["avatar_emoji"])).strip()
        if emoji not in ALLOWED_EMOJIS:
            emoji = row["avatar_emoji"]
        color = str(updates.get("avatar_color", row["avatar_color"])).strip()
        if color not in ALLOWED_COLORS:
            color = row["avatar_color"]
        banner = str(updates.get("banner_theme", row["banner_theme"])).strip()
        if banner not in ALLOWED_BANNERS:
            banner = row["banner_theme"]
        is_public = int(bool(updates.get("is_public", row["is_public"])))

        _exec(
            con,
            """
            UPDATE users
            SET display_name = ?, bio = ?, favorite_team = ?, avatar_emoji = ?,
                avatar_color = ?, banner_theme = ?, is_public = ?
            WHERE id = ?
            """,
            (display_name, bio, favorite_team, emoji, color, banner, is_public, user_id),
        )
        updated = _fetchone(con, "SELECT * FROM users WHERE id = ?", (user_id,))
        return _row_to_user(con, updated)


def get_public_profile(username: str) -> dict[str, Any] | None:
    uname = str(username or "").strip().lower().lstrip("@")
    with _conn() as con:
        row = _fetchone(con, "SELECT * FROM users WHERE username = ?", (uname,))
        if not row or not row["is_public"]:
            return None
        user = _row_to_user(con, row)
        c_rows = _fetchall(
            con,
            """
            SELECT * FROM shared_coupons
            WHERE user_id = ? AND is_public = 1
            ORDER BY created_at DESC
            LIMIT 40
            """,
            (int(row["id"]),),
        )
        return {"user": user, "coupons": [_row_to_coupon(r) for r in c_rows]}


def list_public_profiles(limit: int = 24) -> list[dict[str, Any]]:
    with _conn() as con:
        rows = _fetchall(con, "SELECT * FROM users WHERE is_public = 1 ORDER BY id DESC LIMIT ?", (limit,))
        return [_row_to_user(con, r) for r in rows]


def get_community_coupons(limit: int = 30) -> list[dict[str, Any]]:
    with _conn() as con:
        rows = _fetchall(
            con,
            """
            SELECT c.*, u.username, u.display_name, u.avatar_emoji, u.avatar_color, u.favorite_team
            FROM shared_coupons c
            JOIN users u ON u.id = c.user_id
            WHERE c.is_public = 1 AND u.is_public = 1
            ORDER BY c.created_at DESC
            LIMIT ?
            """,
            (limit,),
        )
        return [_row_to_coupon(r, include_author=True) for r in rows]


# ---------------------------------------------------------------------------
# Cross-Device User State Sync (safety margin + last analysis)
# ---------------------------------------------------------------------------

def get_user_state(user_id: int) -> dict[str, Any]:
    with _conn() as con:
        row = _fetchone(con, "SELECT safety_margin, last_analysis_json, updated_at FROM user_state WHERE user_id = ?", (user_id,))
        if not row:
            return {"safety_margin": 0, "last_analysis": None, "updated_at": None}
        last_analysis = None
        if row.get("last_analysis_json"):
            try:
                last_analysis = json.loads(row["last_analysis_json"])
            except Exception:
                last_analysis = None
        return {
            "safety_margin": int(row.get("safety_margin") or 0),
            "last_analysis": last_analysis,
            "updated_at": row.get("updated_at"),
        }


def save_user_state(user_id: int, safety_margin: int | None = None, last_analysis: dict[str, Any] | None = None) -> dict[str, Any]:
    with _conn() as con:
        existing = _fetchone(con, "SELECT safety_margin, last_analysis_json FROM user_state WHERE user_id = ?", (user_id,))
        cur_margin = int(existing["safety_margin"]) if existing else 0
        cur_analysis = existing["last_analysis_json"] if existing else None

        new_margin = int(safety_margin) if safety_margin in (0, 5, 10) else cur_margin
        new_analysis = json.dumps(last_analysis, ensure_ascii=False) if last_analysis is not None else cur_analysis
        now_s = _now_str()

        if existing:
            _exec(
                con,
                "UPDATE user_state SET safety_margin = ?, last_analysis_json = ?, updated_at = ? WHERE user_id = ?",
                (new_margin, new_analysis, now_s, user_id),
            )
        else:
            _exec(
                con,
                "INSERT INTO user_state (user_id, safety_margin, last_analysis_json, updated_at) VALUES (?, ?, ?, ?)",
                (user_id, new_margin, new_analysis, now_s),
            )
    return get_user_state(user_id)


# ---------------------------------------------------------------------------
# User Coupons & Eliminated Matches
# ---------------------------------------------------------------------------

def list_user_coupons(user_id: int) -> list[dict[str, Any]]:
    with _conn() as con:
        rows = _fetchall(
            con,
            "SELECT * FROM shared_coupons WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        )
        return [_row_to_coupon(r) for r in rows]


def save_user_coupon(user_id: int, coupon: dict[str, Any], is_public: bool = True) -> tuple[dict[str, Any], bool]:
    cid = str(coupon.get("saved_id") or f"cpn-{uuid.uuid4().hex[:10]}")
    title = str(coupon.get("title") or "Kupon")[:60]
    level = str(coupon.get("level") or "mid")[:20]
    total_odd = float(coupon.get("total_odd") or 1.0)
    win_prob = float(coupon.get("win_probability") or 0.0)
    is_demo = int(bool(coupon.get("is_demo", False)))
    matches = coupon.get("matches") or []
    saved_at = str(coupon.get("saved_at") or _now_str())
    created_at = _now_iso()
    target_sig = _coupon_signature(title, matches)

    with _conn() as con:
        existing_rows = _fetchall(con, "SELECT * FROM shared_coupons WHERE user_id = ?", (user_id,))
        for ex in existing_rows:
            try:
                ex_matches = json.loads(ex["matches_json"])
            except Exception:
                ex_matches = []
            if _coupon_signature(ex["title"], ex_matches) == target_sig:
                if bool(ex["is_public"]) != bool(is_public):
                    _exec(
                        con,
                        "UPDATE shared_coupons SET is_public = ? WHERE id = ?",
                        (int(bool(is_public)), ex["id"]),
                    )
                    ex = _fetchone(con, "SELECT * FROM shared_coupons WHERE id = ?", (ex["id"],))
                return _row_to_coupon(ex), True

        _exec(
            con,
            """
            INSERT INTO shared_coupons
            (id, user_id, title, level, total_odd, win_probability, is_public, is_demo, matches_json, saved_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, user_id, title, level, total_odd, win_prob, int(bool(is_public)), is_demo, json.dumps(matches, ensure_ascii=False), saved_at, created_at),
        )
        row = _fetchone(con, "SELECT * FROM shared_coupons WHERE id = ? AND user_id = ?", (cid, user_id))
        return _row_to_coupon(row), False


def update_user_coupon(
    user_id: int,
    coupon_id: str,
    is_public: bool | None = None,
    matches: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    with _conn() as con:
        row = _fetchone(
            con,
            "SELECT * FROM shared_coupons WHERE id = ? AND user_id = ?",
            (coupon_id, user_id),
        )
        if not row:
            return None
        new_pub = int(bool(is_public)) if is_public is not None else int(row["is_public"])
        new_matches = json.dumps(matches, ensure_ascii=False) if matches is not None else row["matches_json"]
        _exec(
            con,
            "UPDATE shared_coupons SET is_public = ?, matches_json = ? WHERE id = ? AND user_id = ?",
            (new_pub, new_matches, coupon_id, user_id),
        )
        updated = _fetchone(con, "SELECT * FROM shared_coupons WHERE id = ? AND user_id = ?", (coupon_id, user_id))
        return _row_to_coupon(updated)


def delete_user_coupon(user_id: int, coupon_id: str) -> bool:
    with _conn() as con:
        cur = _exec(con, "DELETE FROM shared_coupons WHERE id = ? AND user_id = ?", (coupon_id, user_id))
        return cur.rowcount > 0


def list_user_eliminated(user_id: int) -> list[dict[str, Any]]:
    with _conn() as con:
        rows = _fetchall(
            con,
            "SELECT * FROM user_eliminated WHERE user_id = ? ORDER BY id DESC LIMIT 100",
            (user_id,),
        )
        return [
            {
                "match_id": r["match_id"],
                "league_code": r["league_code"],
                "iso_date": r["iso_date"],
                "home_team": r["home_team"],
                "away_team": r["away_team"],
                "market": r["market"],
                "odd": float(r["odd"]),
                "alt_sinir": float(r["alt_sinir"]),
                "is_demo": bool(r["is_demo"]),
                "status": r["status"],
                "score_text": r["score_text"],
            }
            for r in rows
        ]


def upsert_user_eliminated(user_id: int, items: list[dict[str, Any]]) -> None:
    if not items:
        return
    with _conn() as con:
        for it in items:
            if USE_POSTGRES:
                _exec(
                    con,
                    """
                    INSERT INTO user_eliminated
                    (user_id, match_id, league_code, iso_date, home_team, away_team, market, odd, alt_sinir, is_demo, status, score_text, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (user_id, match_id, market) DO NOTHING
                    """,
                    (
                        user_id,
                        str(it.get("match_id", "")),
                        str(it.get("league_code", "")),
                        str(it.get("iso_date", "")),
                        str(it.get("home_team", "")),
                        str(it.get("away_team", "")),
                        str(it.get("market", "")),
                        float(it.get("odd") or 1.0),
                        float(it.get("alt_sinir") or 1.0),
                        int(bool(it.get("is_demo", False))),
                        str(it.get("status", "Beklemede")),
                        str(it.get("score_text", "")),
                        _now_iso(),
                    ),
                )
            else:
                _exec(
                    con,
                    """
                    INSERT OR IGNORE INTO user_eliminated
                    (user_id, match_id, league_code, iso_date, home_team, away_team, market, odd, alt_sinir, is_demo, status, score_text, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        str(it.get("match_id", "")),
                        str(it.get("league_code", "")),
                        str(it.get("iso_date", "")),
                        str(it.get("home_team", "")),
                        str(it.get("away_team", "")),
                        str(it.get("market", "")),
                        float(it.get("odd") or 1.0),
                        float(it.get("alt_sinir") or 1.0),
                        int(bool(it.get("is_demo", False))),
                        str(it.get("status", "Beklemede")),
                        str(it.get("score_text", "")),
                        _now_iso(),
                    ),
                )


def sync_statuses_for_user(user_id: int, results_map: dict[tuple[str, str], dict[str, Any]]) -> None:
    if not results_map:
        return
    with _conn() as con:
        c_rows = _fetchall(con, "SELECT id, matches_json FROM shared_coupons WHERE user_id = ?", (user_id,))
        for r in c_rows:
            try:
                matches = json.loads(r["matches_json"])
            except Exception:
                continue
            changed = False
            for m in matches:
                hit = results_map.get((str(m.get("match_id", "")), str(m.get("market", ""))))
                if hit:
                    m["status"] = hit["status"]
                    m["score_text"] = hit["score_text"]
                    changed = True
            if changed:
                _exec(
                    con,
                    "UPDATE shared_coupons SET matches_json = ? WHERE id = ?",
                    (json.dumps(matches, ensure_ascii=False), r["id"]),
                )
        for (mid, mkt), hit in results_map.items():
            _exec(
                con,
                """
                UPDATE user_eliminated
                SET status = ?, score_text = ?
                WHERE user_id = ? AND match_id = ? AND market = ?
                """,
                (hit["status"], hit["score_text"], user_id, mid, mkt),
            )
