from __future__ import annotations

from telegram import BotCommand
from telegram.ext import Application

from kai.core.config import settings

# Shown to everyone in the "/" autocomplete menu.
PUBLIC_COMMANDS: list[tuple[str, str]] = [
    ("start", "Wake Kai up"),
    ("help", "Open the help center"),
    ("ping", "Check bot status"),
    ("resetmemory", "Clear your chat memory"),
    ("myid", "Show your Telegram ID"),
    ("flirt", "Reply to someone — Kai flirts with them (group only)"),
    ("shayari", "Reply to someone — Kai writes them a shayari"),
    ("steal", "Steal coins from someone (reply + amount)"),
    ("shield", "Buy 2h protection for $500"),
    ("wallet", "Check your wallet balance"),
    ("send", "Send money to someone (reply or @username)"),
    ("trust", "Reply to challenge someone — Prisoner's Dilemma"),
    ("bid", "Bid on Kai's active auction item"),
    ("invite", "Get your referral link and see your progress"),
    ("redeem", "Redeem a coupon code"),
    ("profile", "View your profile"),
    ("leaderboard", "Charm Top / Richest / Chat Top / Global Top"),
    ("checkin", "Daily check-in for rewards"),
    ("daily", "Same as /checkin"),
]

# Extra commands shown ONLY to the owner (in their private chat with Kai) —
# these stay off the public menu.
OWNER_ONLY_COMMANDS: list[tuple[str, str]] = [
    ("stats", "Bot statistics (owner only)"),
    ("syncnames", "Force-refresh display names in this group (owner only)"),
    ("auction", "Start an item auction in this group (owner only)"),
    ("createcoupon", "Create a redeemable coupon code (owner only)"),
]


async def set_commands(app: Application) -> None:
    public = [BotCommand(cmd, desc) for cmd, desc in PUBLIC_COMMANDS]
    await app.bot.set_my_commands(public)

    if settings.owner_id:
        from telegram import BotCommandScopeChat

        owner_commands = [BotCommand(cmd, desc) for cmd, desc in PUBLIC_COMMANDS + OWNER_ONLY_COMMANDS]
        await app.bot.set_my_commands(owner_commands, scope=BotCommandScopeChat(chat_id=settings.owner_id))