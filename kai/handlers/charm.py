from __future__ import annotations

import random
import time
from html import escape

from telegram import InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from kai.core.config import settings
from kai.core.database import store
from kai.utils.brain import brain
from kai.utils.keyboards import pbtn
from kai.utils.premium import render

FLIRT_COOLDOWN = 4 * 3600
STEAL_COOLDOWN = 20 * 60
FLIRT_MIN, FLIRT_MAX = 5, 25
STEAL_SUCCESS_CHANCE = 0.9  # ~90% success — getting caught should be rare, not coin-flip
FAIL_PENALTY_MIN, FAIL_PENALTY_MAX = 5, 15
SHIELD_COST = 200
SHIELD_DURATION = 2 * 3600


def _group_only(update: Update) -> bool:
    chat = update.effective_chat
    return bool(chat and chat.type in (ChatType.GROUP, ChatType.SUPERGROUP))


def _fmt_cooldown(seconds_left: int) -> str:
    h, m = divmod(int(seconds_left) // 60, 60)
    return f"{h}h {m}m" if h else f"{m}m"


def _rank_icon(i: int) -> str:
    return [":gold:", ":silver:", ":bronze:"][i] if i < 3 else ":medi:"


# ── /flirt — earn charm points (group only) ─────────────────────────────

async def flirt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _group_only(update):
        await update.effective_message.reply_html(render("The Charm Battle Arena only works in groups :smile:"))
        return

    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not msg.reply_to_message or not msg.reply_to_message.from_user:
        await msg.reply_html(render("Reply to someone's message with /flirt so Kai can flirt with them :heart:"))
        return
    target = msg.reply_to_message.from_user

    if target.id == user.id:
        await msg.reply_html(render("Kai can't flirt with you about yourself :laugh: reply to someone else's message."))
        return
    if target.is_bot:
        await msg.reply_html(render("Kai doesn't flirt with bots :dot2:"))
        return

    now = time.time()
    last = await store.get_cooldown(chat.id, user.id, "flirt")
    if last and (now - last) < FLIRT_COOLDOWN:
        remaining = FLIRT_COOLDOWN - (now - last)
        await msg.reply_html(
            render(f"Kai's a little busy right now :sweat: try again in {_fmt_cooldown(remaining)}.")
        )
        return

    pts = random.randint(FLIRT_MIN, FLIRT_MAX)
    new_balance = await store.add_charm(chat.id, user.id, pts, name=user.first_name)
    await store.set_cooldown(chat.id, user.id, "flirt", now)

    instruction = (
        f"Write one short, sweet, respectful, playful flirty line in ENGLISH where you (Kai) "
        f"flirt with {target.first_name}. Under 20 words. PG only, never explicit."
    )
    line = await brain.generate_line(instruction, max_tokens=60)

    await msg.reply_html(
        render(f":sparkle: {escape(line)}\n\n{escape(user.first_name)} earned <b>+{pts}</b> charm points! Total: <b>{new_balance}</b>")
    )


# ── /steal <amount> — reply to target, attempt to steal that amount ─────

async def steal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _group_only(update):
        await update.effective_message.reply_html(render("This command only works in groups :smile:"))
        return

    msg = update.effective_message
    attacker = update.effective_user
    chat = update.effective_chat

    if not msg.reply_to_message:
        await msg.reply_html(render("Reply to someone's message with <code>/steal [amount]</code> :target:"))
        return
    if not msg.reply_to_message.from_user:
        # Happens when replying to an anonymous-admin or channel-linked
        # message — Telegram doesn't expose a real user there, so there's
        # no one to actually steal from.
        await msg.reply_html(render("Can't steal from an anonymous admin/channel post — reply to a real user's message :warning:"))
        return
    target = msg.reply_to_message.from_user

    if not context.args or not context.args[0].isdigit():
        await msg.reply_html(render("Usage: <code>/steal 200</code> (reply to your target) :target:"))
        return
    requested = int(context.args[0])
    if requested <= 0:
        await msg.reply_html(render("Enter a positive amount :dot2:"))
        return

    if target.id == attacker.id:
        await msg.reply_html(render("You can't steal from yourself :laugh:"))
        return
    if target.is_bot:
        await msg.reply_html(render("You can't steal from bots :dot2:"))
        return

    now = time.time()
    cooldown_action = f"steal_{target.id}"
    last = await store.get_cooldown(chat.id, attacker.id, cooldown_action)
    if last and (now - last) < STEAL_COOLDOWN:
        remaining = STEAL_COOLDOWN - (now - last)
        await msg.reply_html(
            render(f"You already tried {escape(target.first_name)} recently — wait {_fmt_cooldown(remaining)} to try them again :dot2:")
        )
        return

    shield_until = await store.get_shield_until(target.id)
    if shield_until > now:
        if await store.is_permanent_shield(target.id):
            await msg.reply_html(
                render(f":shield: {escape(target.first_name)} has a <b>Permanent Shield</b> — steal blocked.")
            )
        else:
            remaining = shield_until - now
            await msg.reply_html(
                render(f":shield: {escape(target.first_name)} is protected by a shield for {_fmt_cooldown(remaining)} more. Steal blocked.")
            )
        return

    target_balance = await store.get_coins(target.id, name=target.first_name)
    max_stealable = target_balance - store.WALLET_MIN_FLOOR
    if max_stealable <= 0:
        await msg.reply_html(
            render(f"{escape(target.first_name)}'s wallet is protected by the ${store.WALLET_MIN_FLOOR} floor — nothing to steal :sweat:")
        )
        return

    amount = min(requested, max_stealable)
    await store.set_cooldown(chat.id, attacker.id, cooldown_action, now)

    if random.random() < STEAL_SUCCESS_CHANCE:
        await store.add_coins(target.id, -amount, name=target.first_name)
        new_balance = await store.add_coins(attacker.id, amount, name=attacker.first_name)
        await store.add_total_stolen(attacker.id, amount)
        capped_note = f" (you asked for ${requested}, capped since target's balance can't go below $100)" if amount < requested else ""
        await msg.reply_html(
            render(
                f":fire: <b>{escape(attacker.first_name)}</b> stole <b>${amount}</b> from "
                f"<b>{escape(target.first_name)}</b>! :devil:{capped_note}\n\nNew balance: <b>${new_balance}</b>"
            )
        )
    else:
        penalty = random.randint(FAIL_PENALTY_MIN, FAIL_PENALTY_MAX)
        new_balance = await store.add_coins(attacker.id, -penalty, name=attacker.first_name)
        await msg.reply_html(
            render(
                f":warning: <b>{escape(attacker.first_name)}</b> tried to steal <b>${amount}</b> from "
                f"<b>{escape(target.first_name)}</b> and got caught! :shy: "
                f"<b>-${penalty}</b>\n\nNew balance: <b>${new_balance}</b>"
            )
        )


# ── /shield — buy 2h protection from being stolen from ──────────────────

async def shield(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    now = time.time()

    if await store.is_permanent_shield(user.id):
        await update.effective_message.reply_html(render(":shield: You already have a <b>Permanent Shield</b> — you're covered forever :sparkle:"))
        return

    existing = await store.get_shield_until(user.id)
    if existing > now:
        remaining = existing - now
        await update.effective_message.reply_html(
            render(f":shield: You already have a shield active for {_fmt_cooldown(remaining)} more.")
        )
        return

    text = render(
        f":shield: <b>Kai's Protection Shop</b>\n\n"
        f"Pick how you'd like to stay protected from steals :sparkle:\n\n"
        f":dot2: <b>2-Hour Shield</b> — ${SHIELD_COST} (from your wallet)\n"
        f":dot2: <b>Permanent Shield</b> — ₹{settings.permanent_shield_price_inr} (real payment, one-time, forever)"
    )
    keyboard = InlineKeyboardMarkup([
        [pbtn(f"2-Hour Shield — ${SHIELD_COST}", callback_data="shield_2hr", style="primary", icon_key="shield")],
        [pbtn(f"Permanent Shield — ₹{settings.permanent_shield_price_inr}", callback_data="shield_permanent", style="success", icon_key="shield")],
    ])
    await update.effective_message.reply_html(text, reply_markup=keyboard)


async def buy_shield_2hr(user) -> str:
    """Called from the callback handler when the user taps '2-Hour Shield'."""
    now = time.time()
    balance = await store.get_coins(user.id, name=user.first_name)
    if balance < SHIELD_COST:
        return render(f":warning: You need <b>${SHIELD_COST}</b> for a shield. You have <b>${balance}</b>.")

    await store.add_coins(user.id, -SHIELD_COST, name=user.first_name)
    await store.set_shield_until(user.id, now + SHIELD_DURATION)
    return render(f":shield: Shield activated for 2 hours! <b>-${SHIELD_COST}</b>")


# ── /wallet ────────────────────────────────────────────────────────────

async def render_wallet(user, is_self: bool = True) -> str:
    balance = await store.get_coins(user.id, name=user.first_name)
    stolen = await store.get_total_stolen(user.id)
    shield_until = await store.get_shield_until(user.id)
    is_permanent = await store.is_permanent_shield(user.id)
    now = time.time()

    if is_permanent:
        shield_line = render(":shield: <b>Permanent Shield active</b> — protected forever :sparkle:")
    elif shield_until > now:
        shield_line = render(f":shield: Shield active ({_fmt_cooldown(shield_until - now)} left)")
    else:
        shield_line = render(":dot2: No active shield")

    title = "Your Wallet" if is_self else f"{escape(user.first_name)}'s Wallet"
    return render(
        f":wallet: <b>{title}</b>\n\n"
        f":money: <b>Balance:</b> ${balance}\n"
        f":fire: <b>Total Stolen (lifetime):</b> ${stolen}\n"
        f"{shield_line}"
    )


async def wallet(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    msg = update.effective_message

    # Reply to someone's message with /wallet to check THEIR wallet instead.
    target = user
    is_self = True
    if msg.reply_to_message and msg.reply_to_message.from_user and not msg.reply_to_message.from_user.is_bot:
        target = msg.reply_to_message.from_user
        is_self = (target.id == user.id)

    text = await render_wallet(target, is_self=is_self)
    keyboard = InlineKeyboardMarkup([[pbtn("Profile", callback_data="profile_view", style="primary", icon_key="profile")]])
    await update.effective_message.reply_html(text, reply_markup=keyboard)


# ── /profile ───────────────────────────────────────────────────────────

async def render_profile(user, chat) -> str:
    balance = await store.get_coins(user.id, name=user.first_name)
    total_charm = await store.get_total_charm(user.id)
    collectibles = await store.get_collectibles(user.id)

    # FIX: previous version had an unclosed <b> tag here
    # (":heart: <b>Charm Points: {total_charm}" — no </b>, no group-specific
    # charm_pts usage) which crashed /profile with a BadRequest from
    # Telegram ("can't find end tag corresponding to start tag 'b'").
    if chat and chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        charm_pts = await store.get_charm(chat.id, user.id)
        charm_line = render(
            f":heart: <b>Charm (this group):</b> {charm_pts}  •  <b>Total (all groups):</b> {total_charm}"
        )
    else:
        charm_line = render(f":heart: <b>Total Charm (all groups):</b> {total_charm}")

    if collectibles:
        items = ", ".join(escape(c) for c in collectibles)
        collectibles_line = render(f":crown: <b>Collectibles:</b> {items}")
    else:
        collectibles_line = render(":dot2: <b>Collectibles:</b> none yet — win a Kai's Auction to get one!")

    return render(
        f":profile: <b>{escape(user.first_name)}'s Profile</b>\n\n"
        f":money: <b>Wallet:</b> ${balance}\n"
        f"{charm_line}\n"
        f"{collectibles_line}"
    )


async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    chat = update.effective_chat
    text = await render_profile(user, chat)
    keyboard = InlineKeyboardMarkup([
        [pbtn("Wallet", callback_data="wallet_view", style="primary", icon_key="wallet"),
         pbtn("Leaderboard", callback_data="lb_rich", style="primary")],
    ])
    await update.effective_message.reply_html(text, reply_markup=keyboard)


# ── /leaderboard — multi-tab, buttons edit the same message ─────────────

LB_TABS = {
    "rich": "Richest",
    "charm": "Charm Top",
    "chattop": "Chat Top",
    "global": "Global Chat",
}


def leaderboard_keyboard(active: str) -> InlineKeyboardMarkup:
    def b(key: str, label: str, icon_key: str):
        style = "success" if key == active else "primary"
        return pbtn(label, callback_data=f"lb_{key}", style=style, icon_key=icon_key)

    return InlineKeyboardMarkup([
        [b("rich", "Richest", "money")],
        [b("chattop", "Chat Top", "chat"), b("charm", "Charm Top", "heart")],
        [b("global", "Global Top", "signal")],
    ])


async def render_leaderboard(kind: str, chat_id: int | None) -> str:
    if kind == "charm":
        if not chat_id:
            return render(":warning: Charm Top only works inside a group.")
        rows = await store.get_charm_leaderboard(chat_id, limit=10)
        value_key, label = "points", "charm"
        prefix = ""
    elif kind == "chattop":
        if not chat_id:
            return render(":warning: Chat Top only works inside a group.")
        rows = await store.get_chat_top(chat_id, limit=10)
        value_key, label = "count", "messages"
        prefix = ""
    elif kind == "global":
        rows = await store.get_global_chat_top(limit=10)
        value_key, label = "count", "messages"
        prefix = ""
    else:  # rich
        rows = await store.get_richest_leaderboard(limit=10)
        value_key, label = "coins", ""
        prefix = "$"

    if not rows:
        return render(f":dot2: No data yet for {LB_TABS.get(kind, kind)}.")

    lines = []
    for i, row in enumerate(rows):
        icon = _rank_icon(i)
        name = escape(row.get("name", "friend"))
        value = row.get(value_key, 0)
        lines.append(f"{icon} {name} — <b>{prefix}{value}</b>{(' ' + label) if label else ''}")

    title = LB_TABS.get(kind, kind)
    return render(f":crown: <b>{title} Leaderboard</b>\n\n" + "\n".join(lines))


async def leaderboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    text = await render_leaderboard("rich", chat.id if chat else None)
    await update.effective_message.reply_html(text, reply_markup=leaderboard_keyboard("rich"))


# ── /send <amount> — gift money to someone (reply or @username) ─────────

async def send(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.effective_message
    sender = update.effective_user

    # Resolve target: reply takes priority, then @username in the command.
    target = None
    if msg.reply_to_message and msg.reply_to_message.from_user:
        target = msg.reply_to_message.from_user
        amount_args = context.args
    elif context.args and context.args[0].startswith("@"):
        username = context.args[0].lstrip("@")
        try:
            chat_obj = await context.bot.get_chat(f"@{username}")
            target = chat_obj
        except Exception:
            await msg.reply_html(render(f"Couldn't find @{escape(username)} — they may need to have messaged Kai before, or try replying to their message instead :dot2:"))
            return
        amount_args = context.args[1:]
    else:
        await msg.reply_html(
            render("Usage: reply to someone with <code>/send 100</code>, or <code>/send @username 100</code> :money:")
        )
        return

    if not amount_args or not amount_args[0].isdigit():
        await msg.reply_html(render("Specify an amount, e.g. <code>/send 100</code> :money:"))
        return
    amount = int(amount_args[0])
    if amount <= 0:
        await msg.reply_html(render("Enter a positive amount :dot2:"))
        return

    if target.id == sender.id:
        await msg.reply_html(render("You can't send money to yourself :laugh:"))
        return
    if getattr(target, "is_bot", False):
        await msg.reply_html(render("You can't send money to bots :dot2:"))
        return

    sender_balance = await store.get_coins(sender.id, name=sender.first_name)
    if sender_balance < amount:
        await msg.reply_html(
            render(f":warning: You only have <b>${sender_balance}</b>, can't send <b>${amount}</b>.")
        )
        return

    target_name = getattr(target, "first_name", None) or getattr(target, "full_name", None) or getattr(target, "title", "friend")

    new_sender_balance = await store.add_coins(sender.id, -amount, name=sender.first_name)
    new_target_balance = await store.add_coins(target.id, amount, name=target_name)

    await msg.reply_html(
        render(
            f":gift: <b>{escape(sender.first_name)}</b> sent <b>${amount}</b> to "
            f"<b>{escape(target_name)}</b>! :heart:\n\nYour new balance: <b>${new_sender_balance}</b>"
        )
    )