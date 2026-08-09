from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.ext import ContextTypes

from kai.core.database import store
from kai.utils.premium import render


async def trust(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/trust <amount> — reply to someone to challenge them. Both players
    stake the same amount, then privately choose Trust or Betray in DM.
    Both Trust -> both profit. Both Betray -> both lose it. One betrays
    -> they take the whole pot."""
    msg = update.effective_message
    chat = update.effective_chat
    proposer = update.effective_user

    if not chat or chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await msg.reply_html(render("The Trust Game only works in groups :smile:"))
        return

    if not msg.reply_to_message or not msg.reply_to_message.from_user:
        await msg.reply_html(render("Reply to someone's message with <code>/trust [amount]</code> to challenge them :dot2:"))
        return
    target = msg.reply_to_message.from_user

    if target.id == proposer.id:
        await msg.reply_html(render("You can't play Trust with yourself :laugh:"))
        return
    if target.is_bot:
        await msg.reply_html(render("You can't play Trust with bots :dot2:"))
        return
    if not context.args or not context.args[0].isdigit():
        await msg.reply_html(render("Usage: reply with <code>/trust 100</code> :dot2:"))
        return
    amount = int(context.args[0])
    if amount <= 0:
        await msg.reply_html(render("Enter a positive amount :dot2:"))
        return

    proposer_balance = await store.get_coins(proposer.id, name=proposer.first_name)
    if proposer_balance < amount:
        await msg.reply_html(render(f":warning: You need <b>${amount}</b> to propose this — you have <b>${proposer_balance}</b>."))
        return
    target_balance = await store.get_coins(target.id, name=target.first_name)
    if target_balance < amount:
        await msg.reply_html(render(f":warning: {escape(target.first_name)} doesn't have <b>${amount}</b> to match this stake."))
        return

    # Escrow both contributions immediately so neither side can back out
    # or spend the money mid-game.
    await store.add_coins(proposer.id, -amount, name=proposer.first_name)
    await store.add_coins(target.id, -amount, name=target.first_name)

    game_id = await store.create_trust_game(chat.id, proposer.id, target.id, amount)

    announce = render(
        f":dot2: <b>Trust Game started!</b>\n\n"
        f"<b>{escape(proposer.first_name)}</b> challenged <b>{escape(target.first_name)}</b> "
        f"with a <b>${amount}</b> stake each (pot: <b>${amount * 2}</b>).\n\n"
        f"Both players got a private choice in DM :sparkle:\n"
        f"Both Trust → both profit. Both Betray → both lose it. One betrays → they take everything."
    )
    await msg.reply_html(announce)

    for player, other in ((proposer, target), (target, proposer)):
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🤝 Trust", callback_data=f"trust_pick:{game_id}:trust"),
                InlineKeyboardButton("🔪 Betray", callback_data=f"trust_pick:{game_id}:betray"),
            ]
        ])
        try:
            await context.bot.send_message(
                player.id,
                render(
                    f":dot2: <b>Trust Game</b>\n\n"
                    f"Stake: <b>${amount}</b>\n"
                    f"This is between you and {escape(other.first_name)}. Choose wisely."
                ),
                parse_mode="HTML",
                reply_markup=keyboard,
            )
        except Exception:
            await msg.reply_html(
                render(f":warning: Couldn't DM {escape(player.first_name)} — they need to start a DM with Kai first. Game cancelled, refunding both.")
            )
            await store.add_coins(proposer.id, amount, name=proposer.first_name)
            await store.add_coins(target.id, amount, name=target.first_name)
            await store.close_trust_game(game_id)
            return


async def handle_trust_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, game_id, choice = query.data.split(":", 2)
    user = query.from_user

    game = await store.set_trust_choice(game_id, user.id, choice)
    if not game:
        await query.edit_message_text("This game is no longer active.")
        return

    await query.edit_message_text(
        render(f":check: You chose <b>{choice.title()}</b>. Waiting for the other player…"),
        parse_mode="HTML",
    )

    if game["proposer_choice"] and game["target_choice"]:
        await _resolve_trust_game(game, context)


async def _resolve_trust_game(game: dict, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = game["chat_id"]
    proposer_id = game["proposer_id"]
    target_id = game["target_id"]
    amount = game["amount"]
    pc = game["proposer_choice"]
    tc = game["target_choice"]
    pot = amount * 2

    try:
        proposer_name = (await context.bot.get_chat(proposer_id)).first_name or "Player"
    except Exception:
        proposer_name = "Player"
    try:
        target_name = (await context.bot.get_chat(target_id)).first_name or "Player"
    except Exception:
        target_name = "Player"

    if pc == "trust" and tc == "trust":
        payout = int(pot * 0.6)  # modest profit for both when they cooperate
        await store.add_coins(proposer_id, payout, name=proposer_name)
        await store.add_coins(target_id, payout, name=target_name)
        result = render(
            f":sparkle: <b>Both trusted each other!</b>\n\n"
            f"{escape(proposer_name)} and {escape(target_name)} each walk away with <b>${payout}</b> :heart:"
        )
    elif pc == "betray" and tc == "betray":
        result = render(
            f":warning: <b>Both betrayed!</b>\n\n"
            f"{escape(proposer_name)} and {escape(target_name)} both lose their <b>${amount}</b> stake. The pot is gone :dot2:"
        )
    else:
        betrayer_id = proposer_id if pc == "betray" else target_id
        betrayer_name = proposer_name if pc == "betray" else target_name
        victim_name = target_name if pc == "betray" else proposer_name
        await store.add_coins(betrayer_id, pot, name=betrayer_name)
        result = render(
            f":devil: <b>Betrayal!</b>\n\n"
            f"{escape(betrayer_name)} betrayed {escape(victim_name)} and takes the whole pot: <b>${pot}</b>"
        )

    await store.close_trust_game(game["game_id"])
    try:
        await context.bot.send_message(chat_id, result, parse_mode="HTML")
    except Exception:
        pass