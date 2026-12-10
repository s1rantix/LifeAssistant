import asyncio
import logging
from datetime import datetime, timedelta

from aiogram import Bot

from app.storage import (
    build_day_plan_text,
    build_evening_digest_text,
    load_all_users,
    now_msk,
    save_user_data,
)

REMINDER_OFFSETS = {
    "за час": timedelta(hours=1),
    "за 30 минут": timedelta(minutes=30),
    "за 15 минут": timedelta(minutes=15),
}


def _mark_sent(user_data: dict, marker: str) -> bool:
    sent = user_data.setdefault("sent_markers", [])
    if marker in sent:
        return False
    sent.append(marker)
    if len(sent) > 500:
        user_data["sent_markers"] = sent[-500:]
    return True


async def _check_tick(bot: Bot, now: datetime) -> None:
    date_str = now.strftime("%d.%m.%Y")
    hm_str = now.strftime("%H:%M")

    all_users = load_all_users()
    for user_id_str, raw_data in all_users.items():
        if not isinstance(raw_data, dict):
            continue
        user_id = int(user_id_str)
        changed = False
        settings = raw_data.get("settings", {})

        # 1. Напоминания по задачам
        for task in raw_data.get("tasks", []):
            if task.get("done"):
                continue
            start_hm = task.get("start")
            notif = (task.get("notification") or "").strip().lower()
            if not start_hm or notif not in REMINDER_OFFSETS:
                continue

            task_date_str = task.get("date") or date_str
            try:
                start_dt = datetime.strptime(f"{task_date_str} {start_hm}", "%d.%m.%Y %H:%M")
            except ValueError:
                continue

            trigger_dt = start_dt - REMINDER_OFFSETS[notif]
            if now >= trigger_dt and (now - trigger_dt) < timedelta(minutes=2):
                marker = f"task:{task['number']}:{task_date_str}:{start_hm}:{notif}"
                if _mark_sent(raw_data, marker):
                    try:
                        await bot.send_message(
                            user_id,
                            f"Напоминаю по задаче #{task['number']} «{task['name']}» — старт в {start_hm} ({task_date_str}).",
                        )
                        changed = True
                    except Exception as exc:
                        logging.warning("Failed to send task reminder to %s: %s", user_id, exc)

        # 2. Режим сна
        if settings.get("sleep_mode") and settings.get("sleep_reminder") == hm_str:
            marker = f"sleep:{date_str}:{hm_str}"
            if _mark_sent(raw_data, marker):
                try:
                    await bot.send_message(
                        user_id,
                        f"Время {hm_str} — пора закругляться и идти спать.",
                    )
                    changed = True
                except Exception as exc:
                    logging.warning("Failed to send sleep reminder to %s: %s", user_id, exc)

        # 3. Утренний дайджест
        if settings.get("morning_digest") and settings.get("morning_digest_time") == hm_str:
            marker = f"morning_digest:{date_str}:{hm_str}"
            if _mark_sent(raw_data, marker):
                try:
                    plan_text = build_day_plan_text(raw_data, date_str)
                    await bot.send_message(
                        user_id,
                        f"Утренний дайджест ({hm_str}):\n\n{plan_text}",
                    )
                    changed = True
                except Exception as exc:
                    logging.warning("Failed to send morning digest to %s: %s", user_id, exc)

        # 4. Вечерний дайджест
        if settings.get("evening_digest") and settings.get("evening_digest_time") == hm_str:
            marker = f"evening_digest:{date_str}:{hm_str}"
            if _mark_sent(raw_data, marker):
                try:
                    digest_text = build_evening_digest_text(raw_data, date_str)
                    await bot.send_message(user_id, digest_text)
                    changed = True
                except Exception as exc:
                    logging.warning("Failed to send evening digest to %s: %s", user_id, exc)

        if changed:
            save_user_data(user_id, raw_data)


async def reminder_worker(bot: Bot) -> None:
    while True:
        try:
            await _check_tick(bot, now_msk())
        except Exception as exc:
            logging.exception("Error in reminder_worker: %s", exc)
        await asyncio.sleep(20)