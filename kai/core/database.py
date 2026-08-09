from __future__ import annotations

import time
from collections import defaultdict, deque
from typing import Any, Deque

from kai.core.config import settings
from kai.core.logger import log

try:
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import ReturnDocument
except Exception:  # pragma: no cover
    AsyncIOMotorClient = None  # type: ignore
    ReturnDocument = None  # type: ignore


class MemoryStore:
    """Mongo-backed memory with an in-memory fallback for local testing."""

    def __init__(self) -> None:
        self.client = None
        self.db = None
        self.memory: dict[int, Deque[dict[str, str]]] = defaultdict(lambda: deque(maxlen=settings.max_history_messages))
        self.user_profiles: dict[int, dict[str, Any]] = {}
        self.groups: dict[int, dict[str, Any]] = {}  # in-memory fallback only
        self.charm: dict[tuple[int, int], dict[str, Any]] = {}  # (chat_id, user_id) -> {points, name, cd_*}
        self.chat_activity: dict[tuple[int, int], dict[str, Any]] = {}  # (chat_id, user_id) -> {count, name}
        self.global_activity: dict[int, dict[str, Any]] = {}  # user_id -> {count, name}
        self.pending_shield_requests: dict[int, dict[str, Any]] = {}
        self.dm_user_ids: set[int] = set()
        self.trust_games: dict[str, dict[str, Any]] = {}
        self.auctions: dict[int, dict[str, Any]] = {}  # in-memory fallback for real DM starters
        self.coupons: dict[str, dict[str, Any]] = {}
        self.stickers: list[str] = []
        self.stats = {"messages": 0, "ai_replies": 0, "users": set()}

    async def connect(self) -> None:
        if settings.mongo_uri and AsyncIOMotorClient:
            self.client = AsyncIOMotorClient(settings.mongo_uri)
            self.db = self.client[settings.mongo_db_name]
            await self.db.command("ping")
            await self.db.users.create_index("user_id", unique=True)
            await self.db.dm_users.create_index("user_id", unique=True)
            await self.db.messages.create_index([("user_id", 1), ("created_at", -1)])
            await self.db.groups.create_index("chat_id", unique=True)
            await self.db.charm.create_index([("chat_id", 1), ("user_id", 1)], unique=True)
            await self.db.charm.create_index([("chat_id", 1), ("points", -1)])
            await self.db.auctions.create_index("key", unique=True)
            await self.db.activity.create_index([("chat_id", 1), ("user_id", 1)], unique=True)
            await self.db.activity.create_index([("chat_id", 1), ("count", -1)])
            await self.db.global_activity.create_index("user_id", unique=True)
            await self.db.global_activity.create_index([("count", -1)])
            await self.db.users.create_index([("coins", -1)])
            log.info("MongoDB connected: %s", settings.mongo_db_name)
        else:
            log.warning("MongoDB not configured. Using temporary in-memory storage.")

    async def close(self) -> None:
        if self.client:
            self.client.close()

    # ── Users ────────────────────────────────────────────────────────────

    async def touch_user(self, user_id: int, name: str | None, username: str | None) -> bool:
        """Upserts the user profile. Returns True if this user was just
        created for the first time (new DM start), False if they already
        existed. Also clears blocked_bot=False since if they can message
        us right now, they clearly haven't blocked the bot."""
        profile = {
            "user_id": user_id,
            "name": name or "friend",
            "username": username,
            "updated_at": time.time(),
            "blocked_bot": False,
            "has_dm": True,  # marks this user as reachable for /broadcast
        }

        if self.db is not None:
            result = await self.db.users.update_one(
                {"user_id": user_id},
                {
                    "$set": profile,
                    "$setOnInsert": {"created_at": time.time(), "banned": False},
                },
                upsert=True,
            )
            # Dedicated collection for "real" DM users — this is the ONLY
            # place that writes here. Wallet/charm/steal touches in a
            # group never create an entry here, so /stats and /broadcast
            # only ever see people who actually pressed /start with Kai.
            await self.db.dm_users.update_one(
                {"user_id": user_id},
                {"$set": {"user_id": user_id, "name": name or "friend", "username": username, "updated_at": time.time()}},
                upsert=True,
            )
            return result.upserted_id is not None

        is_new = user_id not in self.user_profiles
        self.user_profiles[user_id] = {**self.user_profiles.get(user_id, {}), **profile}
        self.stats["users"].add(user_id)
        self.dm_user_ids.add(user_id)
        return is_new

    async def ban_user(self, user_id: int) -> None:
        """Owner-initiated ban (abuse handling), separate from Telegram-level blocks."""
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$set": {"banned": True}}, upsert=True)
        else:
            self.user_profiles.setdefault(user_id, {})["banned"] = True

    async def unban_user(self, user_id: int) -> None:
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$set": {"banned": False}})
        else:
            self.user_profiles.setdefault(user_id, {})["banned"] = False

    async def is_banned(self, user_id: int) -> bool:
        if self.db is not None:
            user = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "banned": 1})
            return bool((user or {}).get("banned"))
        return bool(self.user_profiles.get(user_id, {}).get("banned"))

    async def mark_blocked(self, user_id: int) -> None:
        """Call this from wherever you catch telegram.error.Forbidden when
        trying to message a user — that's Telegram's signal they blocked
        the bot."""
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$set": {"blocked_bot": True}}, upsert=True)
        else:
            self.user_profiles.setdefault(user_id, {})["blocked_bot"] = True

    # ── Groups ───────────────────────────────────────────────────────────

    async def track_group(self, chat_id: int, title: str | None) -> None:
        doc = {"chat_id": chat_id, "title": title or str(chat_id), "updated_at": time.time()}
        if self.db is not None:
            await self.db.groups.update_one(
                {"chat_id": chat_id},
                {"$set": doc, "$setOnInsert": {"created_at": time.time()}},
                upsert=True,
            )
        else:
            self.groups[chat_id] = {**self.groups.get(chat_id, {}), **doc}

    async def remove_group(self, chat_id: int) -> None:
        if self.db is not None:
            await self.db.groups.delete_one({"chat_id": chat_id})
        else:
            self.groups.pop(chat_id, None)

    # ── Messages / Memory ────────────────────────────────────────────────

    async def add_message(self, user_id: int, role: str, content: str) -> None:
        clean = content.strip()[:3500]
        if not clean:
            return
        self.stats["messages"] += 1
        doc = {"user_id": user_id, "role": role, "content": clean, "created_at": time.time()}
        if self.db is not None:
            await self.db.messages.insert_one(doc)
        else:
            self.memory[user_id].append({"role": role, "content": clean})

    async def get_recent_messages(self, user_id: int, limit: int | None = None) -> list[dict[str, str]]:
        limit = limit or settings.max_history_messages
        if self.db is not None:
            cursor = self.db.messages.find({"user_id": user_id}, {"_id": 0, "role": 1, "content": 1}).sort("created_at", -1).limit(limit)
            rows = await cursor.to_list(length=limit)
            rows.reverse()
            return rows
        return list(self.memory[user_id])[-limit:]

    async def remember_fact(self, user_id: int, fact: str) -> None:
        fact = fact.strip()[:300]
        if not fact:
            return
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$addToSet": {"facts": fact}}, upsert=True)
        else:
            self.user_profiles.setdefault(user_id, {}).setdefault("facts", [])
            if fact not in self.user_profiles[user_id]["facts"]:
                self.user_profiles[user_id]["facts"].append(fact)

    async def get_facts(self, user_id: int) -> list[str]:
        if self.db is not None:
            user = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "facts": 1})
            return (user or {}).get("facts", [])[:12]
        return self.user_profiles.get(user_id, {}).get("facts", [])[:12]

    async def clear_user_memory(self, user_id: int) -> None:
        if self.db is not None:
            await self.db.messages.delete_many({"user_id": user_id})
            await self.db.users.update_one({"user_id": user_id}, {"$unset": {"facts": ""}}, upsert=True)
        else:
            self.memory[user_id].clear()
            self.user_profiles.setdefault(user_id, {}).pop("facts", None)

    # ── Charm Battle Arena ───────────────────────────────────────────────
    # Per-group economy: users earn "charm points" by impressing Kai, and
    # can attempt to steal points from each other with /steal.

    async def get_charm(self, chat_id: int, user_id: int) -> int:
        if self.db is not None:
            doc = await self.db.charm.find_one({"chat_id": chat_id, "user_id": user_id}, {"_id": 0, "points": 1})
            return int((doc or {}).get("points", 0))
        return int(self.charm.get((chat_id, user_id), {}).get("points", 0))

    async def add_charm(self, chat_id: int, user_id: int, delta: int, name: str | None = None) -> int:
        """Adds delta (can be negative) to a user's charm balance in a
        group, floored at 0. Returns the new balance."""
        if self.db is not None:
            doc = await self.db.charm.find_one({"chat_id": chat_id, "user_id": user_id}, {"_id": 0, "points": 1})
            current = int((doc or {}).get("points", 0))
            new_balance = max(0, current + delta)
            await self.db.charm.update_one(
                {"chat_id": chat_id, "user_id": user_id},
                {"$set": {"points": new_balance, "name": name or (doc or {}).get("name", "friend")}},
                upsert=True,
            )
            return new_balance

        entry = self.charm.setdefault((chat_id, user_id), {"points": 0, "name": name or "friend"})
        entry["points"] = max(0, entry["points"] + delta)
        if name:
            entry["name"] = name
        return entry["points"]

    async def get_charm_leaderboard(self, chat_id: int, limit: int = 10) -> list[dict[str, Any]]:
        if self.db is not None:
            cursor = self.db.charm.find({"chat_id": chat_id}, {"_id": 0, "user_id": 1, "name": 1, "points": 1}) \
                .sort("points", -1).limit(limit)
            return await cursor.to_list(length=limit)
        rows = [
            {"user_id": uid, "name": v.get("name", "friend"), "points": v.get("points", 0)}
            for (cid, uid), v in self.charm.items() if cid == chat_id
        ]
        rows.sort(key=lambda r: r["points"], reverse=True)
        return rows[:limit]

    async def get_total_charm(self, user_id: int) -> int:
        """Sum of a user's charm points across every group — used on
        /profile so charm always shows something, even in a DM."""
        if self.db is not None:
            cursor = self.db.charm.find({"user_id": user_id}, {"_id": 0, "points": 1})
            rows = await cursor.to_list(length=None)
            return sum(int(r.get("points", 0)) for r in rows)
        return sum(v.get("points", 0) for (cid, uid), v in self.charm.items() if uid == user_id)

    async def get_known_user_ids(self, chat_id: int) -> list[int]:
        """All user_ids ever seen in this group across charm + activity
        records — used by /syncnames to know who to refresh."""
        ids: set[int] = set()
        if self.db is not None:
            async for doc in self.db.charm.find({"chat_id": chat_id}, {"_id": 0, "user_id": 1}):
                ids.add(doc["user_id"])
            async for doc in self.db.activity.find({"chat_id": chat_id}, {"_id": 0, "user_id": 1}):
                ids.add(doc["user_id"])
        else:
            ids.update(uid for (cid, uid) in self.charm.keys() if cid == chat_id)
            ids.update(uid for (cid, uid) in self.chat_activity.keys() if cid == chat_id)
        return list(ids)

    async def get_all_dm_user_ids(self) -> list[int]:
        """Real DM users only — anyone who has ever pressed /start with
        Kai, minus anyone who has since blocked the bot. This is the
        safe, accurate /broadcast list — it never includes people who
        only ever showed up via a wallet/charm/steal touch in a group."""
        if self.db is not None:
            cursor = self.db.dm_users.find({}, {"_id": 0, "user_id": 1})
            docs = await cursor.to_list(length=None)
            ids = [d["user_id"] for d in docs]
            if not ids:
                return []
            blocked_cursor = self.db.users.find(
                {"user_id": {"$in": ids}, "blocked_bot": True}, {"_id": 0, "user_id": 1}
            )
            blocked_ids = {d["user_id"] async for d in blocked_cursor}
            return [uid for uid in ids if uid not in blocked_ids]

        return [uid for uid in self.dm_user_ids if not self.user_profiles.get(uid, {}).get("blocked_bot")]

    async def get_dm_user_count(self) -> int:
        """Accurate 'Total Users' count for /stats — real DM starters only."""
        if self.db is not None:
            return await self.db.dm_users.count_documents({})
        return len(self.dm_user_ids)

    async def get_all_group_ids(self) -> list[int]:
        """Every group Kai is currently tracked as being in — used so
        /broadcast can post to groups as well as DM users."""
        if self.db is not None:
            cursor = self.db.groups.find({}, {"_id": 0, "chat_id": 1})
            docs = await cursor.to_list(length=None)
            return [d["chat_id"] for d in docs]
        return list(self.groups.keys())

    async def sync_name(self, user_id: int, name: str | None) -> None:
        """Lightweight name backfill — call this from anywhere we see a
        user active (e.g. every group message) so leaderboards never get
        stuck showing 'friend' for users who never ran a wallet command
        themselves (e.g. someone who was only ever a /steal target)."""
        if not name:
            return
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$set": {"name": name}}, upsert=True)
        else:
            self.user_profiles.setdefault(user_id, {})["name"] = name

    PERMANENT_SHIELD_DURATION = 100 * 365 * 24 * 3600  # "permanent" ~ 100 years

    async def is_permanent_shield(self, user_id: int) -> bool:
        until = await self.get_shield_until(user_id)
        return until > time.time() + 50 * 365 * 24 * 3600  # anything absurdly far out = permanent

    async def set_pending_shield_payment(self, user_id: int, name: str, username: str | None) -> None:
        doc = {"user_id": user_id, "name": name, "username": username, "requested_at": time.time()}
        if self.db is not None:
            await self.db.shield_requests.update_one({"user_id": user_id}, {"$set": doc}, upsert=True)
        else:
            self.pending_shield_requests[user_id] = doc

    async def get_pending_shield_payment(self, user_id: int) -> dict[str, Any] | None:
        if self.db is not None:
            return await self.db.shield_requests.find_one({"user_id": user_id}, {"_id": 0})
        return self.pending_shield_requests.get(user_id)

    async def clear_pending_shield_payment(self, user_id: int) -> None:
        if self.db is not None:
            await self.db.shield_requests.delete_one({"user_id": user_id})
        else:
            self.pending_shield_requests.pop(user_id, None)

    async def get_cooldown(self, chat_id: int, user_id: int, action: str) -> float | None:
        """Returns the unix timestamp of the last time this action was
        used, or None if never used."""
        if self.db is not None:
            doc = await self.db.charm.find_one({"chat_id": chat_id, "user_id": user_id}, {"_id": 0, f"cd_{action}": 1})
            return (doc or {}).get(f"cd_{action}")
        return self.charm.get((chat_id, user_id), {}).get(f"cd_{action}")

    async def set_cooldown(self, chat_id: int, user_id: int, action: str, ts: float) -> None:
        if self.db is not None:
            await self.db.charm.update_one(
                {"chat_id": chat_id, "user_id": user_id},
                {"$set": {f"cd_{action}": ts}},
                upsert=True,
            )
        else:
            self.charm.setdefault((chat_id, user_id), {"points": 0})[f"cd_{action}"] = ts

    # ── Wallet (dollar currency) ─────────────────────────────────────────
    # Global per-user balance, shown with a $ sign everywhere. New users
    # get a $500 starting balance the first time their wallet is touched.

    WALLET_STARTING_BALANCE = 500
    WALLET_MIN_FLOOR = 100  # a user's balance can never be stolen below this

    async def get_coins(self, user_id: int, name: str | None = None) -> int:
        if self.db is not None:
            doc = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "coins": 1})
            set_fields: dict[str, Any] = {}
            if doc is None or "coins" not in doc:
                set_fields["coins"] = self.WALLET_STARTING_BALANCE
            if name:
                # Keep "name" fresh on every wallet touch so leaderboards
                # never show the "friend" fallback for active users.
                set_fields["name"] = name
            if set_fields:
                await self.db.users.update_one(
                    {"user_id": user_id},
                    {"$set": set_fields, "$setOnInsert": {"created_at": time.time()}},
                    upsert=True,
                )
            if doc is None or "coins" not in doc:
                return self.WALLET_STARTING_BALANCE
            return int(doc.get("coins", self.WALLET_STARTING_BALANCE))

        profile = self.user_profiles.setdefault(user_id, {})
        if "coins" not in profile:
            profile["coins"] = self.WALLET_STARTING_BALANCE
        if name:
            profile["name"] = name
        return profile["coins"]

    async def add_coins(self, user_id: int, delta: int, name: str | None = None) -> int:
        """Adds delta (can be negative) to a user's wallet, floored at 0.
        Returns the new balance."""
        current = await self.get_coins(user_id, name=name)
        new_balance = max(0, current + delta)
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$set": {"coins": new_balance}}, upsert=True)
        else:
            self.user_profiles.setdefault(user_id, {})["coins"] = new_balance
        return new_balance

    async def add_total_stolen(self, user_id: int, amount: int) -> None:
        """Lifetime tracker of how much this user has successfully stolen
        from others — shown on /wallet."""
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$inc": {"total_stolen": amount}}, upsert=True)
        else:
            profile = self.user_profiles.setdefault(user_id, {})
            profile["total_stolen"] = profile.get("total_stolen", 0) + amount

    async def get_total_stolen(self, user_id: int) -> int:
        if self.db is not None:
            doc = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "total_stolen": 1})
            return int((doc or {}).get("total_stolen", 0))
        return int(self.user_profiles.get(user_id, {}).get("total_stolen", 0))

    async def get_shield_until(self, user_id: int) -> float:
        if self.db is not None:
            doc = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "shield_until": 1})
            return float((doc or {}).get("shield_until", 0))
        return float(self.user_profiles.get(user_id, {}).get("shield_until", 0))

    async def set_shield_until(self, user_id: int, until_ts: float) -> None:
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$set": {"shield_until": until_ts}}, upsert=True)
        else:
            self.user_profiles.setdefault(user_id, {})["shield_until"] = until_ts

    async def get_richest_leaderboard(self, limit: int = 10) -> list[dict[str, Any]]:
        if self.db is not None:
            cursor = self.db.users.find({}, {"_id": 0, "user_id": 1, "name": 1, "coins": 1}) \
                .sort("coins", -1).limit(limit)
            return await cursor.to_list(length=limit)
        rows = [
            {"user_id": uid, "name": p.get("name", "friend"), "coins": p.get("coins", 0)}
            for uid, p in self.user_profiles.items()
        ]
        rows.sort(key=lambda r: r["coins"], reverse=True)
        return rows[:limit]

    # ── Activity (Chat Top / Global Chat leaderboards) ──────────────────

    async def record_activity(self, chat_id: int, user_id: int, name: str | None) -> None:
        """Call this on every group text message (not just AI replies) to
        power the Chat Top / Global Chat leaderboards."""
        if self.db is not None:
            await self.db.activity.update_one(
                {"chat_id": chat_id, "user_id": user_id},
                {"$inc": {"count": 1}, "$set": {"name": name or "friend"}},
                upsert=True,
            )
            await self.db.global_activity.update_one(
                {"user_id": user_id},
                {"$inc": {"count": 1}, "$set": {"name": name or "friend"}},
                upsert=True,
            )
        else:
            entry = self.chat_activity.setdefault((chat_id, user_id), {"count": 0, "name": name or "friend"})
            entry["count"] += 1
            if name:
                entry["name"] = name
            gentry = self.global_activity.setdefault(user_id, {"count": 0, "name": name or "friend"})
            gentry["count"] += 1
            if name:
                gentry["name"] = name

    async def get_chat_top(self, chat_id: int, limit: int = 10) -> list[dict[str, Any]]:
        if self.db is not None:
            cursor = self.db.activity.find({"chat_id": chat_id}, {"_id": 0, "user_id": 1, "name": 1, "count": 1}) \
                .sort("count", -1).limit(limit)
            return await cursor.to_list(length=limit)
        rows = [
            {"user_id": uid, "name": v["name"], "count": v["count"]}
            for (cid, uid), v in self.chat_activity.items() if cid == chat_id
        ]
        rows.sort(key=lambda r: r["count"], reverse=True)
        return rows[:limit]

    async def get_global_chat_top(self, limit: int = 10) -> list[dict[str, Any]]:
        if self.db is not None:
            cursor = self.db.global_activity.find({}, {"_id": 0, "user_id": 1, "name": 1, "count": 1}) \
                .sort("count", -1).limit(limit)
            return await cursor.to_list(length=limit)
        rows = [{"user_id": uid, "name": v["name"], "count": v["count"]} for uid, v in self.global_activity.items()]
        rows.sort(key=lambda r: r["count"], reverse=True)
        return rows[:limit]

    # ── Daily Check-in ───────────────────────────────────────────────────
    # Personal, global (not per-group) streak — lives on the user profile.

    async def do_checkin(self, user_id: int) -> dict[str, Any]:
        """Records a check-in and returns:
        {status: 'ok'|'already', streak, longest, is_record}
        Streak logic: within 20-48h of last check-in -> streak continues;
        beyond 48h (missed a day) -> streak resets to 1.
        """
        now = time.time()

        if self.db is not None:
            doc = await self.db.users.find_one(
                {"user_id": user_id}, {"_id": 0, "last_checkin": 1, "checkin_streak": 1, "longest_checkin_streak": 1}
            ) or {}
        else:
            doc = self.user_profiles.get(user_id, {})

        last = doc.get("last_checkin")
        streak = int(doc.get("checkin_streak", 0))
        longest = int(doc.get("longest_checkin_streak", 0))

        if last and (now - last) < 20 * 3600:
            return {"status": "already", "streak": streak, "longest": longest, "is_record": False}

        if last and (now - last) <= 48 * 3600:
            streak += 1
        else:
            streak = 1

        is_record = streak > longest
        longest = max(longest, streak)

        update = {"last_checkin": now, "checkin_streak": streak, "longest_checkin_streak": longest}
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$set": update}, upsert=True)
        else:
            self.user_profiles.setdefault(user_id, {}).update(update)

        return {"status": "ok", "streak": streak, "longest": longest, "is_record": is_record}

    # ── Stats ────────────────────────────────────────────────────────────

    # ── Trust Game (Prisoner's Dilemma) ─────────────────────────────────

    async def create_trust_game(self, chat_id: int, proposer_id: int, target_id: int, amount: int) -> str:
        game_id = f"tg_{chat_id}_{int(time.time() * 1000)}"
        doc = {
            "game_id": game_id, "chat_id": chat_id,
            "proposer_id": proposer_id, "target_id": target_id,
            "amount": amount, "proposer_choice": None, "target_choice": None,
            "status": "pending", "created_at": time.time(),
        }
        if self.db is not None:
            await self.db.trust_games.insert_one(doc)
        else:
            self.trust_games[game_id] = doc
        return game_id

    async def get_trust_game(self, game_id: str) -> dict[str, Any] | None:
        if self.db is not None:
            return await self.db.trust_games.find_one({"game_id": game_id}, {"_id": 0})
        return self.trust_games.get(game_id)

    async def set_trust_choice(self, game_id: str, user_id: int, choice: str) -> dict[str, Any] | None:
        game = await self.get_trust_game(game_id)
        if not game or game.get("status") != "pending":
            return None
        if user_id == game["proposer_id"]:
            field = "proposer_choice"
        elif user_id == game["target_id"]:
            field = "target_choice"
        else:
            return None
        if self.db is not None:
            await self.db.trust_games.update_one({"game_id": game_id}, {"$set": {field: choice}})
        else:
            self.trust_games[game_id][field] = choice
        return await self.get_trust_game(game_id)

    async def close_trust_game(self, game_id: str) -> None:
        if self.db is not None:
            await self.db.trust_games.update_one({"game_id": game_id}, {"$set": {"status": "closed"}})
        elif game_id in self.trust_games:
            self.trust_games[game_id]["status"] = "closed"

    # ── Kai's Auction (global — one bot-wide auction, not per-group) ────

    GLOBAL_AUCTION_KEY = "global"

    async def start_auction(self, item_name: str, starting_bid: int, ends_at: float, started_by: int) -> None:
        doc = {
            "item_name": item_name,
            "current_bid": starting_bid, "current_bidder": None, "current_bidder_name": None,
            "ends_at": ends_at, "status": "active", "started_by": started_by,
        }
        if self.db is not None:
            await self.db.auctions.update_one({"key": self.GLOBAL_AUCTION_KEY}, {"$set": doc}, upsert=True)
        else:
            self.auctions[self.GLOBAL_AUCTION_KEY] = doc

    async def get_active_auction(self) -> dict[str, Any] | None:
        if self.db is not None:
            return await self.db.auctions.find_one({"key": self.GLOBAL_AUCTION_KEY, "status": "active"}, {"_id": 0})
        a = self.auctions.get(self.GLOBAL_AUCTION_KEY)
        return a if a and a.get("status") == "active" else None

    async def place_bid(self, user_id: int, name: str, amount: int) -> tuple[bool, str, int | None]:
        auction = await self.get_active_auction()
        if not auction:
            return False, "no_auction", None
        if amount <= auction["current_bid"]:
            return False, "too_low", auction["current_bid"]

        balance = await self.get_coins(user_id, name=name)
        if balance < amount:
            return False, "insufficient", balance

        await self.add_coins(user_id, -amount, name=name)

        prev_bidder = auction.get("current_bidder")
        prev_bid = auction.get("current_bid")
        if prev_bidder:
            await self.add_coins(prev_bidder, prev_bid)  # refund outbid player

        update = {"current_bid": amount, "current_bidder": user_id, "current_bidder_name": name}
        if self.db is not None:
            await self.db.auctions.update_one({"key": self.GLOBAL_AUCTION_KEY}, {"$set": update})
        else:
            self.auctions[self.GLOBAL_AUCTION_KEY].update(update)
        return True, "ok", amount

    async def end_auction(self) -> dict[str, Any] | None:
        auction = await self.get_active_auction()
        if not auction:
            return None
        if self.db is not None:
            await self.db.auctions.update_one({"key": self.GLOBAL_AUCTION_KEY}, {"$set": {"status": "ended"}})
        else:
            self.auctions[self.GLOBAL_AUCTION_KEY]["status"] = "ended"

        winner_id = auction.get("current_bidder")
        if winner_id:
            if self.db is not None:
                await self.db.users.update_one(
                    {"user_id": winner_id}, {"$addToSet": {"collectibles": auction["item_name"]}}, upsert=True
                )
            else:
                col = self.user_profiles.setdefault(winner_id, {}).setdefault("collectibles", [])
                if auction["item_name"] not in col:
                    col.append(auction["item_name"])
        return auction

    async def get_collectibles(self, user_id: int) -> list[str]:
        if self.db is not None:
            doc = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "collectibles": 1})
            return (doc or {}).get("collectibles", [])
        return self.user_profiles.get(user_id, {}).get("collectibles", [])

    # ── Referral system ──────────────────────────────────────────────────

    async def increment_referral_count(self, referrer_id: int) -> int:
        if self.db is not None:
            doc = await self.db.users.find_one_and_update(
                {"user_id": referrer_id},
                {"$inc": {"referral_count": 1}},
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
            return int(doc.get("referral_count", 1)) if doc else 1
        profile = self.user_profiles.setdefault(referrer_id, {})
        profile["referral_count"] = profile.get("referral_count", 0) + 1
        return profile["referral_count"]

    async def get_referral_count(self, user_id: int) -> int:
        if self.db is not None:
            doc = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "referral_count": 1})
            return int((doc or {}).get("referral_count", 0))
        return int(self.user_profiles.get(user_id, {}).get("referral_count", 0))

    async def has_claimed_milestone(self, user_id: int, milestone: int) -> bool:
        if self.db is not None:
            doc = await self.db.users.find_one({"user_id": user_id}, {"_id": 0, "claimed_milestones": 1})
            return milestone in (doc or {}).get("claimed_milestones", [])
        return milestone in self.user_profiles.get(user_id, {}).get("claimed_milestones", [])

    async def mark_milestone_claimed(self, user_id: int, milestone: int) -> None:
        if self.db is not None:
            await self.db.users.update_one({"user_id": user_id}, {"$addToSet": {"claimed_milestones": milestone}}, upsert=True)
        else:
            profile = self.user_profiles.setdefault(user_id, {})
            profile.setdefault("claimed_milestones", [])
            if milestone not in profile["claimed_milestones"]:
                profile["claimed_milestones"].append(milestone)

    # ── Coupon codes (owner-created, loot-box style) ────────────────────

    async def create_coupon(self, code: str, amount: int, max_uses: int, expires_at: float, created_by: int) -> None:
        doc = {
            "code": code, "amount": amount, "max_uses": max_uses, "used_count": 0,
            "expires_at": expires_at, "created_by": created_by, "redeemed_by": [],
        }
        if self.db is not None:
            await self.db.coupons.update_one({"code": code}, {"$set": doc}, upsert=True)
        else:
            self.coupons[code] = doc

    async def redeem_coupon(self, code: str, user_id: int, name: str) -> tuple[bool, str, int | None]:
        """Returns (success, reason, amount). reason in:
        'not_found' | 'expired' | 'maxed_out' | 'already_used' | 'ok'"""
        now = time.time()

        if self.db is not None:
            doc = await self.db.coupons.find_one({"code": code})
            if not doc:
                return False, "not_found", None
            if doc.get("expires_at", 0) < now:
                return False, "expired", None
            if user_id in doc.get("redeemed_by", []):
                return False, "already_used", None
            if doc.get("used_count", 0) >= doc.get("max_uses", 0):
                return False, "maxed_out", None

            result = await self.db.coupons.update_one(
                {
                    "code": code,
                    "redeemed_by": {"$ne": user_id},
                    "$expr": {"$lt": ["$used_count", "$max_uses"]},
                },
                {"$inc": {"used_count": 1}, "$push": {"redeemed_by": user_id}},
            )
            if result.modified_count == 0:
                return False, "maxed_out", None  # lost a race — someone else claimed the last slot

            await self.add_coins(user_id, doc["amount"], name=name)
            return True, "ok", doc["amount"]

        doc = self.coupons.get(code)
        if not doc:
            return False, "not_found", None
        if doc["expires_at"] < now:
            return False, "expired", None
        if user_id in doc["redeemed_by"]:
            return False, "already_used", None
        if doc["used_count"] >= doc["max_uses"]:
            return False, "maxed_out", None
        doc["used_count"] += 1
        doc["redeemed_by"].append(user_id)
        await self.add_coins(user_id, doc["amount"], name=name)
        return True, "ok", doc["amount"]

    # ── Sticker Pool (owner-curated, sent randomly / on sticker replies) ──

    async def add_sticker(self, file_id: str, added_by: int) -> bool:
        """Returns False if this sticker is already in the pool."""
        if self.db is not None:
            existing = await self.db.stickers.find_one({"file_id": file_id})
            if existing:
                return False
            await self.db.stickers.insert_one({"file_id": file_id, "added_by": added_by, "added_at": time.time()})
            return True
        if file_id in self.stickers:
            return False
        self.stickers.append(file_id)
        return True

    async def get_random_sticker(self) -> str | None:
        import random as _random
        if self.db is not None:
            doc = await self.db.stickers.aggregate([{"$sample": {"size": 1}}]).to_list(length=1)
            return doc[0]["file_id"] if doc else None
        return _random.choice(self.stickers) if self.stickers else None

    async def get_sticker_count(self) -> int:
        if self.db is not None:
            return await self.db.stickers.count_documents({})
        return len(self.stickers)

    async def get_stats(self) -> dict[str, int]:
        if self.db is not None:
            users = await self.db.dm_users.count_documents({})
            groups = await self.db.groups.count_documents({})
            messages = await self.db.messages.count_documents({})
            banned = await self.db.users.count_documents({"banned": True})
            blocked = await self.db.users.count_documents({"blocked_bot": True})
            return {
                "users": users,
                "groups": groups,
                "messages": messages,
                "ai_replies": int(self.stats["ai_replies"]),
                "banned_users": banned,
                "blocked_bot": blocked,
            }
        return {
            "users": len(self.dm_user_ids),
            "groups": len(self.groups),
            "messages": int(self.stats["messages"]),
            "ai_replies": int(self.stats["ai_replies"]),
            "banned_users": sum(1 for p in self.user_profiles.values() if p.get("banned")),
            "blocked_bot": sum(1 for p in self.user_profiles.values() if p.get("blocked_bot")),
        }


store = MemoryStore()