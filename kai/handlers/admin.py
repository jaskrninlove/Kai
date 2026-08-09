from __future__ import annotations

import time
from html import escape

import psutil
import telegram
from telegram import Update
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.core.locals import t
from kai.utils.premium import render

STARTED_AT = time.time()


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id and settings.owner_id and user_id == settings.owner_id)


def _fmt_uptime(seconds: int) -> str:
    d, seconds = divmod(seconds, 86400)
    h, seconds = divmod(seconds, 3600)
    m, s = divmod(seconds, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h:
        parts.append(f"{h}h")
    if m:
        parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)


# ── /ping ──────────────────────────────────────────────────────────────

async def ping(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    start_t = time.perf_counter()
    msg = await update.effective_message.reply_text("Pinging…")
    latency_ms = (time.perf_counter() - start_t) * 1000

    uptime = _fmt_uptime(int(time.time() - STARTED_AT))
    ram = psutil.Process().memory_info().rss / 1024 / 1024
    cpu = psutil.Process().cpu_percent(interval=0.1)

    title = t("commands.ping.title")
    body = render(
        f"<b>{title}</b>\n\n"
        f"<blockquote>"
        f":users: <b>Latency:</b> {latency_ms:.0f} ms\n"
        f":clock: <b>Uptime:</b> {uptime}\n"
        f":database: <b>RAM:</b> {ram:.1f} MB\n"
        f":clock: <b>CPU:</b> {cpu:.1f}%\n"
        f":id: <b>PTB:</b> v{telegram.__version__}"
        f"</blockquote>"
    )
    await msg.edit_text(body, parse_mode="HTML")


# ── /stats (owner only) ───────────────────────────────────────────────

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not _is_owner(user.id if user else None):
        await update.effective_message.reply_html(t("commands.owner_only"))
        return

    data = await store.get_stats()
    # Expected keys from store.get_stats() — see note below the code.
    users_count = data.get("users", 0)
    groups_count = data.get("groups", 0)
    messages_count = data.get("messages", 0)
    banned_count = data.get("banned_users", 0)
    blocked_count = data.get("blocked_bot", 0)

    title = t("commands.stats.title")
    body = render(
        f"<b>{title}</b>\n\n"
        f"<blockquote>"
        f":users: <b>Total Users:</b> {users_count:,}\n"
        f":group: <b>Total Groups:</b> {groups_count:,}\n"
        f":chart: <b>Users Banned (abuse):</b> {banned_count:,}\n"
        f":warning: <b>Users Who Blocked Bot:</b> {blocked_count:,}"
        f"</blockquote>"
    )
    await update.effective_message.reply_html(body)


# ── /resetmemory ───────────────────────────────────────────────────────

async def reset_memory(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not user:
        return
    await store.clear_user_memory(user.id)
    await update.effective_message.reply_html(t("prompts.memory_cleared"))


# ── /myid ──────────────────────────────────────────────────────────────

async def my_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat

    title = t("commands.my_id.title")
    body = render(
        f"<b>{title}</b>\n\n"
        f"<blockquote>"
        f":dot2: <b>User ID:</b> <code>{escape(str(user.id if user else 'unknown'))}</code>\n"
        f":dot2: <b>Chat ID:</b> <code>{escape(str(chat.id if chat else 'unknown'))}</code>"
        f"</blockquote>"
    )
    await update.effective_message.reply_html(body)