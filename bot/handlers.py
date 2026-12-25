"""Assemble Telegram workflows, keeping unrestricted text handling last."""
from aiogram import F, Router
from aiogram.types import CallbackQuery
from bot.routes import budget, operations, reports, analytics, settings, messages, wallets
from bot.routes.common import answer_callback, pending, clear_pending
from bot.routes import income_matching, voice, quick_operations

router = Router()
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")


@router.callback_query.middleware()
async def acknowledge_callback(handler, event: CallbackQuery, data):
    await answer_callback(event)
    item=pending.get(event.from_user.id)
    if item and item.get("kind")=="quick_operation" and not (event.data or "").startswith(("q:","quick:")):
        clear_pending(event.from_user.id)
    return await handler(event, data)


@router.message.middleware()
async def cancel_quick_on_command(handler,event,data):
    if event.text and event.text.startswith("/"):
        item=pending.get(event.from_user.id)
        if item and item.get("kind")=="quick_operation":clear_pending(event.from_user.id)
    return await handler(event,data)


router.include_routers(
    budget.router, quick_operations.router, wallets.router, operations.router, reports.router,
    analytics.router, settings.router, income_matching.router, voice.router, messages.router,
)
