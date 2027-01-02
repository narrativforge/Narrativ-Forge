from __future__ import annotations

import logging
import os

import httpx

from ..core.config import settings

logger = logging.getLogger(__name__)

_DEFAULT_RENDER_URL = "https://narrativ-forge.onrender.com"


async def configure_telegram_webhook() -> None:
    """Keep Telegram's webhook URL and secret synchronized with backend settings."""
    if not settings.telegram_enabled:
        logger.info("Telegram webhook setup skipped: Telegram integration is disabled")
        return

    token = settings.telegram_bot_token.get_secret_value()
    secret = settings.telegram_gateway_secret
    if not token:
        logger.warning("Telegram webhook setup skipped: bot token is not configured")
        return
    if len(secret) < 32:
        logger.warning("Telegram webhook setup skipped: gateway secret must be at least 32 characters")
        return
    if not all(ch.isalnum() or ch in "_-" for ch in secret):
        logger.error("Telegram webhook setup skipped: secret contains characters Telegram does not accept")
        return

    base_url = os.getenv("TELEGRAM_WEBHOOK_URL", "") or os.getenv("RENDER_EXTERNAL_URL", "") or _DEFAULT_RENDER_URL
    base_url = base_url.rstrip("/")
    webhook_url = base_url if base_url.endswith("/api/v1/telegram/webhook") else base_url + "/api/v1/telegram/webhook"

    url = f"https://api.telegram.org/bot{token}/setWebhook"
    payload = {
        "url": webhook_url,
        "secret_token": secret,
        "allowed_updates": ["message", "edited_message", "callback_query"],
        "drop_pending_updates": False,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            result = response.json()
            if result.get("ok") is True:
                logger.info("Telegram webhook configured successfully for the Narrativ Forge backend")
            else:
                # Never log the request URL or payload: both contain credentials.
                logger.error("Telegram webhook setup failed: Telegram API returned ok=false")
                return

            # Publish the command menu for this group. Telegram command menus are
            # chat-scoped (not forum-topic-scoped); handlers still enforce the
            # configured project/topic and user allowlist before doing any work.
            try:
                command_response = await client.post(
                    f"https://api.telegram.org/bot{token}/setMyCommands",
                    json={
                        "commands": [
                            {"command": "start", "description": "Connect & show all Narrativ Forge commands"},
                        ],
                        "scope": {
                            "type": "chat",
                            "chat_id": int(settings.telegram_chat_id),
                        },
                    },
                )
                command_response.raise_for_status()
                command_result = command_response.json()
                if command_result.get("ok") is True:
                    logger.info("Telegram command menu configured for the Narrativ Forge group")
                else:
                    logger.warning("Telegram command menu setup failed: Telegram API returned ok=false")
            except Exception as exc:
                # Keep webhook delivery available even if command-menu setup fails.
                logger.warning("Telegram command menu setup failed (%s)", type(exc).__name__)

            # This is the same Telegram menu button exposed by BotFather's
            # "Menu Button" box.  Keeping it in startup configuration makes
            # a future deployment reproducible instead of manually configured.
            try:
                frontend_url = settings.frontend_base_url.strip()
                if frontend_url.startswith("https://"):
                    menu_response = await client.post(
                        f"https://api.telegram.org/bot{token}/setChatMenuButton",
                        json={
                            "menu_button": {
                                "type": "web_app",
                                "text": "Open Flow",
                                "web_app": {"url": frontend_url},
                            }
                        },
                    )
                    menu_response.raise_for_status()
                    logger.info("Telegram menu button configured for Narrativ Forge")
                else:
                    logger.warning("Telegram menu button skipped: FRONTEND_BASE_URL must use HTTPS")
            except Exception as exc:
                logger.warning("Telegram menu button setup failed (%s)", type(exc).__name__)
    except Exception as exc:
        # Exception strings can include request URLs, so log only the exception type.
        logger.error("Telegram webhook setup failed (%s)", type(exc).__name__)
