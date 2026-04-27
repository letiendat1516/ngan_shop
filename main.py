"""Entry point: python main.py"""
from __future__ import annotations

import logging
import socket
import sys

from app.bot import build_application

# ── Single-instance lock ──────────────────────────────────────────────────────
# Bind a local socket so only ONE instance can run at a time.
_LOCK_PORT = 47891
_lock_socket: socket.socket | None = None

def _acquire_lock() -> bool:
    global _lock_socket
    try:
        _lock_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        _lock_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 0)
        _lock_socket.bind(("127.0.0.1", _LOCK_PORT))
        return True
    except OSError:
        return False


def setup_logging() -> None:
    fmt = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    # Use UTF-8 for stdout to support Vietnamese/emoji characters on Windows
    stdout_handler = logging.StreamHandler(
        open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1, closefd=False)
    )
    handlers = [
        stdout_handler,
        logging.FileHandler("bot.log", encoding="utf-8"),
    ]
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def main() -> None:
    if not _acquire_lock():
        print("ERROR: Another bot instance is already running! Stop it first.", file=sys.stderr)
        sys.exit(1)
    setup_logging()
    app = build_application()
    logging.info("Bot starting (long polling)...")
    app.run_polling(allowed_updates=None, drop_pending_updates=True)


if __name__ == "__main__":
    main()
