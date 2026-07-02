"""
billing/middleware.py — Rate limiting + subscription plan resolution.

Uses SQLite (via aiosqlite) for async-safe daily usage tracking.
No external dependency for state — works on Railway/Render free tier.
"""

import os
import asyncio
import aiosqlite
from datetime import date, datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path("data/usage.db")
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
FREE_TIER_LIMIT = int(os.getenv("FREE_TIER_DAILY_LIMIT", "10"))

# In-memory set of Pro user emails (populated from webhook events)
# In production, use a proper DB or Redis. This is sufficient for the free-tier SaaS demo.
_pro_users: set[str] = set()

# ── DB Setup ─────────────────────────────────────────────────────────────────

async def _get_db():
    db = await aiosqlite.connect(DB_PATH)
    await db.execute("""
        CREATE TABLE IF NOT EXISTS usage (
            email TEXT NOT NULL,
            date TEXT NOT NULL,
            count INTEGER DEFAULT 0,
            PRIMARY KEY (email, date)
        )
    """)
    await db.commit()
    return db


# ── Public API ────────────────────────────────────────────────────────────────

def activate_pro(email: str):
    """Mark a user as Pro (called from webhook handler)."""
    _pro_users.add(email.lower())


def deactivate_pro(email: str):
    """Remove Pro status (subscription cancelled)."""
    _pro_users.discard(email.lower())


def is_pro(email: str) -> bool:
    """Check if a user has an active Pro subscription."""
    return email.lower() in _pro_users


async def get_plan_and_usage(email: str) -> dict:
    """
    Return the user's plan and today's usage count.

    Returns:
        { plan: "free"|"pro", usage_today: int, limit: int, remaining: int }
    """
    plan = "pro" if is_pro(email) else "free"
    today = date.today().isoformat()

    db = await _get_db()
    async with db:
        cursor = await db.execute(
            "SELECT count FROM usage WHERE email = ? AND date = ?",
            (email.lower(), today),
        )
        row = await cursor.fetchone()
        usage_today = row[0] if row else 0

    limit = FREE_TIER_LIMIT if plan == "free" else 9999
    remaining = max(0, limit - usage_today) if plan == "free" else 9999

    return {
        "plan": plan,
        "usage_today": usage_today,
        "limit": limit,
        "remaining": remaining,
    }


async def check_and_increment(email: str) -> dict:
    """
    Check if user can run an analysis; if so, increment their counter.

    Returns:
        { allowed: bool, plan: str, usage_today: int, limit: int }
    """
    info = await get_plan_and_usage(email)

    if info["plan"] == "pro":
        # Pro users: just increment, no limit
        await _increment(email)
        return {**info, "allowed": True}

    if info["usage_today"] >= info["limit"]:
        return {**info, "allowed": False}

    await _increment(email)
    info["usage_today"] += 1
    info["remaining"] = max(0, info["limit"] - info["usage_today"])
    return {**info, "allowed": True}


async def _increment(email: str):
    today = date.today().isoformat()
    db = await _get_db()
    async with db:
        await db.execute(
            """
            INSERT INTO usage (email, date, count) VALUES (?, ?, 1)
            ON CONFLICT(email, date) DO UPDATE SET count = count + 1
            """,
            (email.lower(), today),
        )
        await db.commit()
