import json
import os
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DATA_FILE = Path("data.json")
MSK_TZ = ZoneInfo("Europe/Moscow")

DEFAULT_CATEGORIES = [
    {"name": "В кармане", "percent": 25.0, "balance": 0.0},
    {"name": "На жилье", "percent": 15.0, "balance": 0.0},
    {"name": "На продукты", "percent": 20.0, "balance": 0.0},
    {"name": "На платежи", "percent": 15.0, "balance": 0.0},
    {"name": "На одежду", "percent": 10.0, "balance": 0.0},
    {"name": "Финансовая подушка", "percent": 15.0, "balance": 0.0},
]

DEFAULT_USER_DATA = {
    "next_task_number": 1,
    "tasks": [],
    "next_habit_number": 1,
    "habits": [],
    "daily_plan": [],
    "settings": {
        "sleep_mode": False,
        "sleep_reminder": "23:00",
        "morning_digest": False,
        "morning_digest_time": "08:30",
        "evening_digest": False,
        "evening_digest_time": "21:30",
    },
    "finance": {
        "categories": deepcopy(DEFAULT_CATEGORIES),
        "income_history": [],
    },
    "sent_markers": [],
}


def now_msk() -> datetime:
    """Текущее время по Москве (Europe/Moscow) в виде naive datetime для единых расчётов."""
    return datetime.now(MSK_TZ).replace(tzinfo=None)


def _load_all() -> dict:
    if not DATA_FILE.exists():
        return {}
    try:
        with DATA_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _save_all(data: dict) -> None:
    tmp_file = DATA_FILE.with_suffix(".tmp")
    with tmp_file.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_file, DATA_FILE)


def load_all_users() -> dict:
    return _load_all()


def _sync_task_counter(user_data: dict) -> None:
    tasks = user_data.get("tasks") or []
    max_num = max((t.get("number", 0) for t in tasks if isinstance(t, dict)), default=0)
    current_next = user_data.get("next_task_number")
    if not isinstance(current_next, int) or current_next < 1:
        current_next = max_num + 1
    elif current_next <= max_num:
        current_next = max_num + 1
    user_data["next_task_number"] = current_next


def _sync_habit_counter(user_data: dict) -> None:
    habits = user_data.get("habits") or []
    max_num = max((h.get("number", 0) for h in habits if isinstance(h, dict)), default=0)
    current_next = user_data.get("next_habit_number")
    if not isinstance(current_next, int) or current_next < 1:
        current_next = max_num + 1
    elif current_next <= max_num:
        current_next = max_num + 1
    user_data["next_habit_number"] = current_next


def get_user_data(user_id: int) -> dict:
    all_data = _load_all()
    key = str(user_id)
    if key not in all_data:
        all_data[key] = deepcopy(DEFAULT_USER_DATA)
        _save_all(all_data)
    else:
        base = deepcopy(DEFAULT_USER_DATA)
        for k, v in base.items():
            if k not in all_data[key]:
                all_data[key][k] = v
        for k, v in base["settings"].items():
            all_data[key]["settings"].setdefault(k, v)
        all_data[key]["finance"].setdefault("categories", deepcopy(DEFAULT_CATEGORIES))
        all_data[key]["finance"].setdefault("income_history", [])
        all_data[key].setdefault("sent_markers", [])
        all_data[key].setdefault("daily_plan", [])
        all_data[key].setdefault("habits", [])
        _sync_task_counter(all_data[key])
        _sync_habit_counter(all_data[key])
    return all_data[key]


def save_user_data(user_id: int, user_data: dict) -> None:
    _sync_task_counter(user_data)
    _sync_habit_counter(user_data)
    all_data = _load_all()
    all_data[str(user_id)] = user_data
    _save_all(all_data)


def _parse_dt(date_str: str) -> datetime | None:
    try:
        return datetime.strptime(date_str, "%d.%m.%Y")
    except (ValueError, TypeError):
        return None


def _start_sort_key(task: dict) -> tuple[str, int]:
    start_val = task.get("start")
    return (start_val if start_val else "99:99", int(task.get("number", 0)))


def _format_task_line(task: dict, include_date: bool = False) -> str:
    parts = []
    if task.get("start"):
        parts.append(task["start"])
    if include_date and task.get("date"):
        parts.append(f"[{task['date']}]")
    prefix = f"{' '.join(parts)} — " if parts else ""
    suffix = f" (до {task['deadline']})" if task.get("deadline") else ""
    return f"• #{task['number']} {prefix}{task['name']}{suffix}"


def get_task_dates(user_data: dict, include_today: bool = True) -> list[str]:
    today_dt = now_msk().replace(hour=0, minute=0, second=0, microsecond=0)
    unique_dates: dict[str, datetime] = {}

    for t in user_data.get("tasks", []):
        if t.get("done"):
            continue
        d_str = t.get("date")
        if not d_str:
            continue
        dt = _parse_dt(d_str)
        if not dt:
            continue
        if not include_today and dt <= today_dt:
            continue
        unique_dates[d_str] = dt

    sorted_pairs = sorted(unique_dates.items(), key=lambda item: item[1])
    return [d_str for d_str, _ in sorted_pairs]


def build_day_plan_text(user_data: dict, target_date: str | None = None) -> str:
    today_str = now_msk().strftime("%d.%m.%Y")
    if target_date is None:
        target_date = today_str

    lines: list[str] = list(user_data.get("daily_plan", []))
    active_tasks = [t for t in user_data.get("tasks", []) if not t.get("done")]

    day_tasks = [
        t for t in active_tasks
        if t.get("date") == target_date or (target_date == today_str and t.get("date") is None)
    ]
    day_tasks.sort(key=_start_sort_key)

    for t in day_tasks:
        lines.append(_format_task_line(t, include_date=False))

    if not lines:
        return f"На {target_date} задач в плане нет."
    return f"План на {target_date}:\n" + "\n".join(lines)


def build_plan_overview_text(user_data: dict) -> str:
    now = now_msk()
    today_str = now.strftime("%d.%m.%Y")
    today_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)

    today_plan = build_day_plan_text(user_data, today_str)

    future_tasks: list[tuple[datetime, dict]] = []
    for t in user_data.get("tasks", []):
        if t.get("done") or not t.get("date"):
            continue
        dt = _parse_dt(t["date"])
        if dt and dt > today_dt:
            future_tasks.append((dt, t))

    future_tasks.sort(key=lambda item: (item[0], item[1].get("start") or "99:99", item[1]["number"]))

    if not future_tasks:
        return f"{today_plan}\n\n---\nНа будущее задач пока нет."

    future_lines = ["---", "На будущее:"]
    for _, t in future_tasks:
        future_lines.append(_format_task_line(t, include_date=True))

    return f"{today_plan}\n" + "\n".join(future_lines)


def build_evening_digest_text(user_data: dict, target_date: str | None = None) -> str:
    if target_date is None:
        target_date = now_msk().strftime("%d.%m.%Y")

    done_today = [
        t for t in user_data.get("tasks", [])
        if t.get("done") and t.get("completed_at", "").startswith(target_date)
    ]
    if not done_today:
        done_today = [t for t in user_data.get("tasks", []) if t.get("done")]

    earned_today = round(
        sum(
            item.get("amount", 0.0)
            for item in user_data.get("finance", {}).get("income_history", [])
            if item.get("date") == target_date
        ),
        2,
    )

    lines = [f"Итоги дня ({target_date}) 📋", "", "Выполненные задачи:"]
    if done_today:
        for t in done_today:
            lines.append(f"• #{t['number']} {t['name']}")
    else:
        lines.append("• Пока пусто")

    lines.append("")
    lines.append(f"Заработано за сегодня: {earned_today:.2f} 💰")
    return "\n".join(lines)


def mark_habit_done_today(habit: dict, today_str: str | None = None) -> tuple[bool, int]:
    """Отмечает привычку за сегодня. Возвращает (успешно_ли_новая_отметка, текущий_стрик)."""
    if today_str is None:
        today_str = now_msk().strftime("%d.%m.%Y")

    today_dt = datetime.strptime(today_str, "%d.%m.%Y").date()
    last_done_str = habit.get("last_done")
    streak = int(habit.get("streak", 0))

    if last_done_str == today_str:
        return False, streak

    if last_done_str:
        try:
            last_dt = datetime.strptime(last_done_str, "%d.%m.%Y").date()
            if (today_dt - last_dt) == timedelta(days=1):
                streak += 1
            else:
                streak = 1
        except ValueError:
            streak = 1
    else:
        streak = 1

    habit["streak"] = streak
    habit["last_done"] = today_str
    return True, streak


def sync_habit_with_task(user_data: dict, task_name: str, today_str: str | None = None) -> str | None:
    """Если название задачи совпадает с привычкой, отмечает привычку за сегодня."""
    target = (task_name or "").strip().lower()
    if not target:
        return None

    for habit in user_data.get("habits", []):
        habit_name = (habit.get("name") or "").strip().lower()
        if habit_name == target:
            added, streak = mark_habit_done_today(habit, today_str)
            if added:
                return f"🔥 Привычка «{habit['name']}» отмечена! Серия: {streak} дн."
            return f"✅ Привычка «{habit['name']}» уже была отмечена сегодня (серия: {streak} дн.)."
    return None