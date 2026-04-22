"""
Tatkal Alert Scheduler
Schedules 30-min-before-Tatkal notifications for users.
"""

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


class TatkalNotifier:
    def __init__(self):
        # {chat_id: [alert_dict, ...]}
        self._alerts: dict[int, list] = {}

    def schedule_alert(self, app, chat_id: int, train_no: str, cls: str,
                       alert_time: datetime, travel_date: datetime) -> str:
        """Schedule a Tatkal alert. Returns alert_id."""
        alert_id = str(uuid.uuid4())[:8].upper()

        alert = {
            "id":           alert_id,
            "train_no":     train_no,
            "cls":          cls,
            "alert_time":   alert_time,
            "travel_date":  travel_date,
            "task":         None,
        }

        if chat_id not in self._alerts:
            self._alerts[chat_id] = []
        self._alerts[chat_id].append(alert)

        # Schedule the async task
        task = asyncio.create_task(
            self._fire_alert(app, chat_id, alert_id, train_no, cls, alert_time, travel_date)
        )
        alert["task"] = task

        logger.info(f"Alert {alert_id} scheduled for {chat_id} at {alert_time}")
        return alert_id

    async def _fire_alert(self, app, chat_id: int, alert_id: str, train_no: str,
                          cls: str, alert_time: datetime, travel_date: datetime):
        """Wait until alert_time then send notification."""
        now = datetime.now()
        delay = (alert_time - now).total_seconds()

        if delay < 0:
            logger.warning(f"Alert {alert_id} is in the past, firing immediately.")
            delay = 0

        await asyncio.sleep(delay)

        # Check if cancelled
        alerts = self._alerts.get(chat_id, [])
        if not any(a["id"] == alert_id for a in alerts):
            return  # was cancelled

        tatkal_open_time = alert_time.replace(
            hour=10 if cls == "AC" else 11,
            minute=0
        )

        class_emoji = "🏃" if cls == "AC" else "🛏️"
        message = (
            f"⏰ *TATKAL ALERT — 30 Minutes!*\n\n"
            f"{class_emoji} *{cls} Classes* Tatkal opens at "
            f"*{tatkal_open_time.strftime('%I:%M %p')}* today!\n\n"
            f"🚆 Train: *{train_no}*\n"
            f"📅 Travel Date: *{travel_date.strftime('%d %b %Y')}*\n\n"
            f"⚡ *Be ready to book on IRCTC!*\n"
            f"🔗 irctc.co.in / IRCTC Rail Connect app\n\n"
            f"💡 Keep your IRCTC login ready.\n"
            f"Alert ID: `{alert_id}`"
        )

        try:
            await app.bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode="Markdown"
            )
            logger.info(f"Alert {alert_id} fired for chat {chat_id}")
        except Exception as e:
            logger.error(f"Failed to send alert {alert_id}: {e}")

        # Remove from active alerts after firing
        self._remove_alert(chat_id, alert_id)

    def get_user_alerts(self, chat_id: int) -> list:
        """Return active alerts for a user."""
        alerts = self._alerts.get(chat_id, [])
        now = datetime.now()
        return [a for a in alerts if a["alert_time"] > now]

    def cancel_alert(self, chat_id: int, alert_id: str) -> bool:
        """Cancel a scheduled alert."""
        alerts = self._alerts.get(chat_id, [])
        for a in alerts:
            if a["id"] == alert_id:
                if a.get("task") and not a["task"].done():
                    a["task"].cancel()
                return self._remove_alert(chat_id, alert_id)
        return False

    def _remove_alert(self, chat_id: int, alert_id: str) -> bool:
        alerts = self._alerts.get(chat_id, [])
        before = len(alerts)
        self._alerts[chat_id] = [a for a in alerts if a["id"] != alert_id]
        return len(self._alerts[chat_id]) < before
