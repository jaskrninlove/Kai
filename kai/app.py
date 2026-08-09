from __future__ import annotations

import asyncio

from telegram.ext import (
    Application,
    CallbackQueryHandler,
    ChatMemberHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from kai.core.config import settings
from kai.core.database import store
from kai.core.logger import log
from kai.core.bot_commands import set_commands
from kai.handlers.admin import my_id, ping, reset_memory, stats
from kai.handlers.callbacks import callbacks
from kai.handlers.chat import chat, track_activity, unknown
from kai.handlers.charm import flirt, leaderboard, profile, send, shield, steal, wallet
from kai.handlers.shayari import shayari
from kai.handlers.sync_names import sync_names
from kai.handlers.checkin import checkin
from kai.handlers.group_logger import on_my_chat_member
from kai.handlers.help import help_command
from kai.handlers.payments import handle_payment_screenshot
from kai.handlers.moderation import ban, ban_gate, unban
from kai.handlers.broadcast import broadcast
from kai.handlers.trust_game import handle_trust_choice, trust
from kai.handlers.auction import bid, start_auction
from kai.handlers.referral import invite
from kai.handlers.coupon import create_coupon, redeem
from kai.handlers.stickers import add_sticker, handle_sticker_reply
from kai.handlers.start import start
from kai.utils.brain import brain
from kai.utils.premium import render


async def _post_init(app: Application) -> None:
    await store.connect()
    me = await app.bot.get_me()
    log.info("Kai started as @%s", me.username)

    # Always trust Telegram's own answer over .env — this guarantees the
    # "Add Me in Your Chat" button never breaks from a missing/stale
    # BOT_USERNAME in .env.
    settings.bot_username = me.username

    await set_commands(app)

    if settings.log_group_id:
        try:
            await app.bot.send_message(
                settings.log_group_id,
                render(f":rocket: <b>Kai is online</b>\n\n:dot2: Started as @{me.username}"),
                parse_mode="HTML",
            )
        except Exception as exc:
            print(f"[app] Failed to send startup log: {exc!r}")


async def _post_shutdown(app: Application) -> None:
    await brain.close()
    await store.close()
    log.info("Kai shutdown complete")


def build_app() -> Application:
    settings.validate()
    app = (
        Application.builder()
        .token(settings.bot_token)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("ping", ping))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("syncnames", sync_names))
    app.add_handler(CommandHandler("resetmemory", reset_memory))
    app.add_handler(CommandHandler("myid", my_id))
    app.add_handler(CallbackQueryHandler(callbacks, pattern=r"^(?!trust_pick:).*"))

    # Charm Battle Arena / Economy
    app.add_handler(CommandHandler("flirt", flirt))
    app.add_handler(CommandHandler("shayari", shayari))
    app.add_handler(CommandHandler("steal", steal))
    app.add_handler(CommandHandler("shield", shield))
    app.add_handler(CommandHandler("wallet", wallet))
    app.add_handler(CommandHandler("send", send))
    app.add_handler(MessageHandler(filters.PHOTO & filters.ChatType.PRIVATE, handle_payment_screenshot))
    app.add_handler(CommandHandler("ban", ban))
    app.add_handler(CommandHandler("unban", unban))
    app.add_handler(CommandHandler("broadcast", broadcast))
    app.add_handler(CommandHandler("trust", trust))
    app.add_handler(CommandHandler("auction", start_auction))
    app.add_handler(CommandHandler("bid", bid))
    app.add_handler(CallbackQueryHandler(handle_trust_choice, pattern="^trust_pick:"))
    app.add_handler(CommandHandler("invite", invite))
    app.add_handler(CommandHandler("createcoupon", create_coupon))
    app.add_handler(CommandHandler("redeem", redeem))
    app.add_handler(CommandHandler("addsticker", add_sticker))
    app.add_handler(MessageHandler(filters.Sticker.ALL, handle_sticker_reply))
    # Runs before every other handler — blocks banned users bot-wide.
    app.add_handler(MessageHandler(filters.ALL, ban_gate), group=-1)
    app.add_handler(CommandHandler("profile", profile))
    app.add_handler(CommandHandler("leaderboard", leaderboard))
    app.add_handler(CommandHandler(["checkin", "daily"], checkin))

    # Fires when Kai is added to / removed from a group — logs to LOG_GROUP_ID.
    app.add_handler(ChatMemberHandler(on_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat))
    # Non-blocking activity counter for Chat Top / Global Chat leaderboards —
    # runs in parallel with the main chat handler, in its own group.
    app.add_handler(MessageHandler(filters.TEXT & filters.ChatType.GROUPS, track_activity, block=False), group=5)
    # Unknown-command fallback MUST stay last so it never shadows a real command.
    app.add_handler(MessageHandler(filters.COMMAND, unknown))
    return app


def main() -> None:
    app = build_app()
    if settings.webhook and settings.webhook_url:
        log.info("Starting webhook mode")
        app.run_webhook(
            listen="0.0.0.0",
            port=settings.port,
            webhook_url=settings.webhook_url,
            drop_pending_updates=True,
        )
    else:
        log.info("Starting polling mode")
        app.run_polling(drop_pending_updates=True, allowed_updates=None)