"""Bot factory: builds the Application and registers handlers."""
from __future__ import annotations

import logging
from datetime import time, timezone

from telegram.ext import (
    Application, CallbackQueryHandler, CommandHandler, MessageHandler,
    PicklePersistence, filters,
)

from .config import settings
from .database import init_db
from .handlers import admin as admin_h
from .handlers import user as user_h
from .handlers.dispatcher import text_dispatcher
from .services.backup_service import send_db_backup
from .services.bank_polling_service import poll_and_process

log = logging.getLogger(__name__)


async def _scheduled_backup(context) -> None:
    """Daily DM backup to the primary admin (03:00 UTC)."""
    if not settings.primary_admin_id:
        return
    ok, msg = await send_db_backup(context.bot, triggered_by="daily-scheduler")
    if ok:
        log.info("Scheduled backup OK: %s", msg)
    else:
        log.error("Scheduled backup failed: %s", msg)


async def _scheduled_bank_poll(context) -> None:
    """Periodic bank-history polling for auto-confirm payments."""
    await poll_and_process(context.bot)


def build_application() -> Application:
    settings.validate()
    init_db()

    # Persist user_data/chat_data to disk so multi-step flows
    # (e.g. "Thêm danh mục" → type name) survive bot restarts.
    persistence = PicklePersistence(filepath="bot_state.pkl")

    app = (
        Application.builder()
        .token(settings.bot_token)
        .persistence(persistence)
        .build()
    )

    # ── User commands ──────────────────────────────────────────────────────
    app.add_handler(CommandHandler("start", user_h.cmd_start))
    app.add_handler(CommandHandler("menu", user_h.cmd_menu))
    app.add_handler(CommandHandler("help", user_h.cmd_help))

    # ── Admin commands ─────────────────────────────────────────────────────
    app.add_handler(CommandHandler("admin", admin_h.cmd_admin))
    app.add_handler(CommandHandler("add_balance", admin_h.cmd_add_balance))
    app.add_handler(CommandHandler("remove_balance", admin_h.cmd_remove_balance))
    app.add_handler(CommandHandler("orders", admin_h.cmd_orders))
    app.add_handler(CommandHandler("order", admin_h.cmd_order))
    app.add_handler(CommandHandler("confirm_order", admin_h.cmd_confirm_order))
    app.add_handler(CommandHandler("cancel_order", admin_h.cmd_cancel_order))
    app.add_handler(CommandHandler("backup", admin_h.cmd_backup))

    # ── Callback queries ───────────────────────────────────────────────────
    app.add_handler(CallbackQueryHandler(user_h.on_menu_callback, pattern=r"^menu:"))
    app.add_handler(CallbackQueryHandler(user_h.on_language_callback, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(user_h.on_category_callback, pattern=r"^cat:"))
    app.add_handler(CallbackQueryHandler(user_h.on_product_callback, pattern=r"^product:"))
    app.add_handler(CallbackQueryHandler(user_h.on_payment_callback, pattern=r"^pay:"))
    app.add_handler(CallbackQueryHandler(admin_h.on_admin_callback, pattern=r"^admin:"))
    app.add_handler(CallbackQueryHandler(admin_h.on_admin_category_callback, pattern=r"^admincat:"))
    app.add_handler(CallbackQueryHandler(admin_h.on_admin_user_callback, pattern=r"^adminuser:"))
    app.add_handler(CallbackQueryHandler(admin_h.on_admin_order_callback, pattern=r"^adminorder:"))
    app.add_handler(CallbackQueryHandler(admin_h.on_admin_product_callback, pattern=r"^adminp:"))

    # ── Free-text (must be last) ───────────────────────────────────────────
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_dispatcher))

    app.add_error_handler(_on_error)

    # ── Daily DB backup → DM primary admin ────────────────────────────────
    if settings.primary_admin_id:
        app.job_queue.run_daily(
            _scheduled_backup,
            time=time(hour=3, minute=0, tzinfo=timezone.utc),
            name="daily_db_backup",
        )
        log.info("Daily DB backup scheduled at 03:00 UTC → DM admin %s",
                 settings.primary_admin_id)

    # ── Bank-history polling for auto-confirm payments ────────────────────
    if settings.sieuthicode_api_url and "<your_api_key>" not in settings.sieuthicode_api_url:
        app.job_queue.run_repeating(
            _scheduled_bank_poll,
            interval=settings.bank_poll_interval,
            first=10,  # initial delay, give bot time to fully start
            name="bank_history_poll",
        )
        log.info("Bank polling enabled (every %ss) via sieuthicode API",
                 settings.bank_poll_interval)
    else:
        log.warning("SIEUTHICODE_API_URL not configured — auto-confirm DISABLED")

    return app


async def _on_error(update, context) -> None:
    from telegram.error import Conflict, NetworkError
    err = context.error
    if isinstance(err, Conflict):
        log.warning("Conflict (duplicate instance?): %s", err)
        return
    if isinstance(err, NetworkError):
        log.warning("Network error (will retry): %s", err)
        return
    log.exception("Unhandled error: %s", err)

