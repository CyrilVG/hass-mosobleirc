"""Service hours in Moscow, independent of HA timezone."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo("Europe/Moscow")
NIGHT_MESSAGE = "Ночная пауза МосОблЕИРЦ: с 23:00 до 06:00 МСК. Используются сохранённые данные. Передача приостановлена."

def is_open(now=None):
    now = (now or datetime.now(MOSCOW)).astimezone(MOSCOW)
    return 6 <= now.hour < 23

def next_poll(now=None, minutes=120):
    now = (now or datetime.now(MOSCOW)).astimezone(MOSCOW)
    morning = now.replace(hour=6, minute=0, second=0, microsecond=0)
    if now.hour < 6:
        return morning
    if now.hour >= 23:
        return morning + timedelta(days=1)
    target = now + timedelta(minutes=minutes)
    closing = now.replace(hour=23, minute=0, second=0, microsecond=0)
    return min(target, closing)
