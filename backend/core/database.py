"""
core/database.py — Async SQLite database with aiosqlite.

Tables:
  users         — user accounts (hashed passwords, JWT sessions)
  garden_profiles — multiple profiles per user
  saved_plans   — full plan JSON linked to a profile
"""

import json
import logging
from datetime import datetime, timezone

import aiosqlite
import bcrypt

logger = logging.getLogger(__name__)

DB_PATH = "ecoguardian.db"


async def init_db():
    """Create all tables on startup if they don't exist."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                username     TEXT    UNIQUE NOT NULL,
                password_hash TEXT   NOT NULL,
                email        TEXT,
                created_at   TEXT    NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS garden_profiles (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id         INTEGER NOT NULL REFERENCES users(id),
                profile_name    TEXT    NOT NULL,
                city            TEXT,
                latitude        REAL,
                longitude       REAL,
                space_type      TEXT,
                space_sqft      REAL,
                sunlight_hours  REAL,
                experience_level TEXT,
                goals           TEXT,   -- JSON array
                time_per_week   REAL,
                soil_type       TEXT,
                created_at      TEXT    NOT NULL,
                updated_at      TEXT    NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS saved_plans (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id      INTEGER NOT NULL REFERENCES users(id),
                profile_id   INTEGER REFERENCES garden_profiles(id),
                plan_title   TEXT,
                plan_data    TEXT NOT NULL,  -- full JSON blob
                created_at   TEXT NOT NULL
            )
        """)
        await db.commit()
    logger.info("[DB] Tables initialised ✓")


# ── User management ───────────────────────────────────────────────────────────

async def create_user(username: str, password: str, email: str = "") -> dict | None:
    """Register a new user. Returns user dict or None if username taken."""
    pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    now = datetime.now(timezone.utc).isoformat()
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute(
                "INSERT INTO users (username, password_hash, email, created_at) VALUES (?, ?, ?, ?)",
                (username, pw_hash, email, now)
            )
            await db.commit()
            return {"id": cursor.lastrowid, "username": username, "email": email}
    except aiosqlite.IntegrityError:
        return None


async def authenticate_user(username: str, password: str) -> dict | None:
    """Verify credentials. Returns user dict or None if invalid."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT id, username, password_hash, email FROM users WHERE username = ?", (username,)
        ) as cursor:
            row = await cursor.fetchone()
    if row and bcrypt.checkpw(password.encode(), row["password_hash"].encode()):
        return {"id": row["id"], "username": row["username"], "email": row["email"]}
    return None


# ── Garden profiles ───────────────────────────────────────────────────────────

async def save_profile(user_id: int, profile: dict) -> dict:
    """Create or update a garden profile."""
    now = datetime.now(timezone.utc).isoformat()
    goals_json = json.dumps(profile.get("goals", []))
    profile_id = profile.get("profile_id")

    async with aiosqlite.connect(DB_PATH) as db:
        if profile_id:
            await db.execute("""
                UPDATE garden_profiles SET
                    profile_name=?, city=?, latitude=?, longitude=?,
                    space_type=?, space_sqft=?, sunlight_hours=?,
                    experience_level=?, goals=?, time_per_week=?, soil_type=?, updated_at=?
                WHERE id=? AND user_id=?
            """, (
                profile.get("profile_name", "My Garden"),
                profile.get("city"), profile.get("latitude"), profile.get("longitude"),
                profile.get("space_type"), profile.get("space_sqft"), profile.get("sunlight_hours"),
                profile.get("experience_level"), goals_json,
                profile.get("time_per_week_hours"), profile.get("soil_type"), now,
                profile_id, user_id
            ))
        else:
            cursor = await db.execute("""
                INSERT INTO garden_profiles
                    (user_id, profile_name, city, latitude, longitude, space_type,
                     space_sqft, sunlight_hours, experience_level, goals,
                     time_per_week, soil_type, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id, profile.get("profile_name", "My Garden"),
                profile.get("city"), profile.get("latitude"), profile.get("longitude"),
                profile.get("space_type"), profile.get("space_sqft"), profile.get("sunlight_hours"),
                profile.get("experience_level"), goals_json,
                profile.get("time_per_week_hours"), profile.get("soil_type"), now, now
            ))
            profile_id = cursor.lastrowid
        await db.commit()
    return {**profile, "profile_id": profile_id, "user_id": user_id}


async def get_profiles(user_id: int) -> list[dict]:
    """Return all garden profiles for a user."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM garden_profiles WHERE user_id = ? ORDER BY updated_at DESC", (user_id,)
        ) as cursor:
            rows = await cursor.fetchall()
    result = []
    for row in rows:
        d = dict(row)
        d["goals"] = json.loads(d.get("goals") or "[]")
        result.append(d)
    return result


# ── Saved plans ───────────────────────────────────────────────────────────────

async def save_plan(user_id: int, profile_id: int | None, plan_data: dict) -> int:
    """Persist a complete plan JSON. Returns plan ID."""
    now = datetime.now(timezone.utc).isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "INSERT INTO saved_plans (user_id, profile_id, plan_title, plan_data, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, profile_id, plan_data.get("plan", {}).get("plan_title", "My Plan"), json.dumps(plan_data), now)
        )
        await db.commit()
        return cursor.lastrowid


async def get_saved_plans(user_id: int) -> list[dict]:
    """Return all saved plan summaries (without full JSON) for a user."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT id, profile_id, plan_title, created_at FROM saved_plans WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,)
        ) as cursor:
            rows = await cursor.fetchall()
    return [dict(row) for row in rows]


async def get_plan_by_id(plan_id: int, user_id: int) -> dict | None:
    """Return full plan JSON for a specific plan, ensuring ownership."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT plan_data FROM saved_plans WHERE id = ? AND user_id = ?", (plan_id, user_id)
        ) as cursor:
            row = await cursor.fetchone()
    if row:
        return json.loads(row["plan_data"])
    return None
