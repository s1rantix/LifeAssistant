import re
from copy import deepcopy
from datetime import timedelta

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

import app.keyboards as kb
from app.storage import (
    DEFAULT_CATEGORIES,
    build_day_plan_text,
    build_plan_overview_text,
    get_task_dates,
    get_user_data,
    mark_habit_done_today,
    now_msk,
    save_user_data,
    sync_habit_with_task,
)

router = Router()

TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")
DATE_RE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")
DATE_BTN_RE = re.compile(r"^(?:📅\s*)?(\d{1,2}\.\d{1,2}\.\d{4})$")


class NewTask(StatesGroup):
    name = State()
    date = State()
    start = State()
    deadline = State()
    notification = State()


class EditTask(StatesGroup):
    task_num = State()
    field = State()
    value = State()


class HabitStates(StatesGroup):
    new_name = State()


class FinanceStates(StatesGroup):
    income_amount = State()
    expense_category = State()
    expense_amount = State()
    add_cat_name = State()
    add_cat_percent = State()
    delete_cat_name = State()


class SettingsStates(StatesGroup):
    sleep_time = State()
    morning_time = State()
    evening_time = State()


def _normalize_time(text: str) -> str | None:
    cleaned = text.strip()
    match = TIME_RE.match(cleaned)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    return f"{hour:02d}:{minute:02d}"


def _normalize_date(text: str) -> str | None:
    cleaned = text.strip().lower()
    today = now_msk().date()
    if cleaned in {"сегодня", "today"}:
        return today.strftime("%d.%m.%Y")
    if cleaned in {"завтра", "tomorrow"}:
        return (today + timedelta(days=1)).strftime("%d.%m.%Y")
    if cleaned in {"послезавтра"}:
        return (today + timedelta(days=2)).strftime("%d.%m.%Y")

    match = DATE_RE.match(cleaned)
    if not match:
        return None
    day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        dt = now_msk().replace(year=year, month=month, day=day)
    except ValueError:
        return None
    return dt.strftime("%d.%m.%Y")


def _is_skip(text: str) -> bool:
    return text.strip().lower() in {
        "пропустить",
        "нет",
        "-",
        "не указывать",
    }


def _parse_amount(text: str) -> float | None:
    cleaned = text.replace(" ", "").replace(",", ".").strip()
    try:
        val = float(cleaned)
    except ValueError:
        return None
    if val <= 0:
        return None
    return round(val, 2)


def _format_task(task: dict) -> str:
    status = "Выполнена ✅" if task.get("done") else "В работе ⏳"
    date_str = task["date"] if task.get("date") else "не указана"
    start_str = task["start"] if task.get("start") else "не указано"
    deadline_str = task["deadline"] if task.get("deadline") else "не указан"
    notif_str = task["notification"] if task.get("notification") else "без напоминания"
    return (
        f"<b>#{task['number']} — {task['name']}</b> ({status})\n"
        f"Дата: {date_str}\n"
        f"Начало: {start_str}\n"
        f"Дедлайн: {deadline_str}\n"
        f"Напоминание: {notif_str}"
    )


def _format_habit(habit: dict, today_str: str | None = None) -> str:
    if today_str is None:
        today_str = now_msk().strftime("%d.%m.%Y")
    done_today = habit.get("last_done") == today_str
    status = "сегодня отмечено ✅" if done_today else "ждёт отметки ⏳"
    streak = int(habit.get("streak", 0))
    last_done = habit.get("last_done") or "ещё не отмечалась"
    return (
        f"<b>#{habit['number']} — {habit['name']}</b>\n"
        f"Серия подряд: <b>{streak} дн.</b> 🔥\n"
        f"Статус: {status} (последняя отметка: {last_done})"
    )


def _find_category(categories: list[dict], name: str) -> dict | None:
    target = name.strip().lower()
    for cat in categories:
        if cat["name"].lower() == target:
            return cat
    return None


def _ensure_pocket(categories: list[dict]) -> dict:
    pocket = _find_category(categories, "В кармане")
    if pocket is None:
        pocket = {"name": "В кармане", "percent": 0.0, "balance": 0.0}
        categories.insert(0, pocket)
    return pocket


def _format_settings_text(user_data: dict) -> str:
    s = user_data["settings"]
    sleep_dot = "🟢" if s["sleep_mode"] else "🔴"
    morning_dot = "🟢" if s["morning_digest"] else "🔴"
    evening_dot = "🟢" if s["evening_digest"] else "🔴"

    sleep_line = f"{sleep_dot} вкл ({s['sleep_reminder']})" if s["sleep_mode"] else f"{sleep_dot} выкл"
    morning_line = f"{morning_dot} вкл ({s['morning_digest_time']})" if s["morning_digest"] else f"{morning_dot} выкл"
    evening_line = f"{evening_dot} вкл ({s['evening_digest_time']})" if s["evening_digest"] else f"{evening_dot} выкл"
    return (
        "<b>Настройки ⚙️</b>\n"
        f"• Режим сна: {sleep_line}\n"
        f"• Утренний дайджест: {morning_line}\n"
        f"• Вечерний дайджест: {evening_line}"
    )


# --- Навигация и старт ---

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    get_user_data(message.from_user.id)
    await message.reply(
        "Здарова 🤝 Задачи, привычки, план дня, финансы и напоминания на месте.",
        reply_markup=kb.build_main_kb(),
    )


@router.message(F.text == "Назад в меню")
async def back_to_main(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Главное меню.", reply_markup=kb.build_main_kb())


# --- Привычки ---

@router.message(F.text.startswith("Привычки"))
async def habits_section(message: Message):
    get_user_data(message.from_user.id)
    await message.answer("Трекер привычек 🔥 Держим ритм.", reply_markup=kb.habits_menu)


@router.message(F.text.startswith("Новая привычка"))
async def new_habit_start(message: Message, state: FSMContext):
    await state.set_state(HabitStates.new_name)
    await message.answer("Какую привычку добавляем? Напиши название:")


@router.message(HabitStates.new_name)
async def new_habit_save(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        await message.answer("Название не может быть пустым. Напиши привычку:")
        return

    user_data = get_user_data(message.from_user.id)
    habit_num = user_data["next_habit_number"]
    user_data["next_habit_number"] = habit_num + 1

    habit = {
        "number": habit_num,
        "name": name,
        "streak": 0,
        "last_done": None,
    }
    user_data["habits"].append(habit)
    save_user_data(message.from_user.id, user_data)
    await state.clear()

    await message.answer(
        f"Привычка #{habit_num} «{name}» добавлена 🔥",
        reply_markup=kb.habits_menu,
    )


@router.message(F.text.startswith("Мои привычки"))
async def habits_list(message: Message):
    user_data = get_user_data(message.from_user.id)
    habits = user_data.get("habits", [])
    today_str = now_msk().strftime("%d.%m.%Y")

    await message.answer("Твои привычки 🔥:", reply_markup=kb.habits_menu)
    if not habits:
        await message.answer("Привычек пока нет. Жми «Новая привычка ➕».")
        return

    for habit in habits:
        done_today = habit.get("last_done") == today_str
        await message.answer(
            _format_habit(habit, today_str),
            parse_mode="HTML",
            reply_markup=kb.habit_actions(habit["number"], done_today=done_today),
        )


@router.callback_query(F.data.startswith("habit_done:"))
async def cb_habit_done(callback: CallbackQuery):
    habit_num = int(callback.data.split(":", 1)[1])
    user_data = get_user_data(callback.from_user.id)
    today_str = now_msk().strftime("%d.%m.%Y")

    for habit in user_data.get("habits", []):
        if habit["number"] == habit_num:
            added, streak = mark_habit_done_today(habit, today_str)
            save_user_data(callback.from_user.id, user_data)
            if added:
                await callback.answer(f"Засчитано! Серия: {streak} дн. 🔥")
            else:
                await callback.answer("Сегодня уже отмечено ✅")

            await callback.message.edit_text(
                _format_habit(habit, today_str),
                parse_mode="HTML",
                reply_markup=kb.habit_actions(habit["number"], done_today=True),
            )
            return

    await callback.answer("Привычка не найдена.", show_alert=True)


@router.callback_query(F.data.startswith("habit_reset:"))
async def cb_habit_reset(callback: CallbackQuery):
    habit_num = int(callback.data.split(":", 1)[1])
    user_data = get_user_data(callback.from_user.id)
    today_str = now_msk().strftime("%d.%m.%Y")

    for habit in user_data.get("habits", []):
        if habit["number"] == habit_num:
            habit["streak"] = 0
            habit["last_done"] = None
            save_user_data(callback.from_user.id, user_data)
            await callback.answer("Серия обнулена.")
            await callback.message.edit_text(
                _format_habit(habit, today_str),
                parse_mode="HTML",
                reply_markup=kb.habit_actions(habit["number"], done_today=False),
            )
            return

    await callback.answer("Привычка не найдена.", show_alert=True)


@router.callback_query(F.data.startswith("habit_del:"))
async def cb_habit_del(callback: CallbackQuery):
    habit_num = int(callback.data.split(":", 1)[1])
    user_data = get_user_data(callback.from_user.id)
    new_habits = [h for h in user_data.get("habits", []) if h["number"] != habit_num]

    if len(new_habits) == len(user_data.get("habits", [])):
        await callback.answer("Уже удалена.", show_alert=True)
        return

    user_data["habits"] = new_habits
    save_user_data(callback.from_user.id, user_data)
    await callback.answer("Удалено.")
    await callback.message.edit_text("Привычка удалена 🗑")


# --- Задачи ---

@router.message(F.text.startswith("Задачи"))
async def tasks_list(message: Message):
    user_data = get_user_data(message.from_user.id)
    active_tasks = [t for t in user_data["tasks"] if not t.get("done")]

    await message.answer("Активные задачи 📌:", reply_markup=kb.TaskSettings)

    if not active_tasks:
        await message.answer("Активных задач нет.")
        return

    for task in active_tasks:
        await message.answer(
            _format_task(task),
            parse_mode="HTML",
            reply_markup=kb.task_actions(task["number"], is_done=False),
        )


@router.message(F.text.startswith("Выполненные задачи"))
async def completed_tasks_list(message: Message):
    user_data = get_user_data(message.from_user.id)
    done_tasks = [t for t in user_data["tasks"] if t.get("done")]

    if not done_tasks:
        await message.answer("Выполненных задач пока нет.", reply_markup=kb.TaskSettings)
        return

    await message.answer("Выполненные задачи ✅:", reply_markup=kb.TaskSettings)
    for task in done_tasks:
        await message.answer(
            _format_task(task),
            parse_mode="HTML",
            reply_markup=kb.task_actions(task["number"], is_done=True),
        )


@router.message(F.text.startswith("Очистить выполненные"))
async def clear_done_tasks(message: Message):
    user_data = get_user_data(message.from_user.id)
    before = len(user_data["tasks"])
    user_data["tasks"] = [t for t in user_data["tasks"] if not t.get("done")]
    save_user_data(message.from_user.id, user_data)
    removed = before - len(user_data["tasks"])
    await message.answer(f"Снёс выполненных задач: {removed} 🧹", reply_markup=kb.TaskSettings)


@router.callback_query(F.data.startswith("done:"))
async def cb_done(callback: CallbackQuery):
    task_num = int(callback.data.split(":", 1)[1])
    user_data = get_user_data(callback.from_user.id)
    today_str = now_msk().strftime("%d.%m.%Y")

    for task in user_data["tasks"]:
        if task["number"] == task_num:
            now_done = not task.get("done", False)
            task["done"] = now_done
            habit_note: str | None = None

            if now_done:
                task["completed_at"] = now_msk().strftime("%d.%m.%Y %H:%M")
                habit_note = sync_habit_with_task(user_data, task.get("name", ""), today_str)
            else:
                task.pop("completed_at", None)

            save_user_data(callback.from_user.id, user_data)

            try:
                await callback.message.delete()
            except Exception:
                pass

            if now_done:
                await callback.answer("Готово ✅")
                text = f"Задача #{task['number']} «{task['name']}» закрыта ✅"
                if habit_note:
                    text = f"{text}\n{habit_note}"
                await callback.message.answer(text)
            else:
                await callback.answer("В работе")
                await callback.message.answer(
                    f"Задача #{task['number']} «{task['name']}» снова в работе.",
                )
            return

    await callback.answer("Задача не найдена.", show_alert=True)


@router.callback_query(F.data.startswith("delete:"))
async def cb_delete(callback: CallbackQuery):
    task_num = int(callback.data.split(":", 1)[1])
    user_data = get_user_data(callback.from_user.id)
    new_tasks = [t for t in user_data["tasks"] if t["number"] != task_num]

    if len(new_tasks) == len(user_data["tasks"]):
        await callback.answer("Уже удалена.", show_alert=True)
        return

    user_data["tasks"] = new_tasks
    save_user_data(callback.from_user.id, user_data)
    await callback.answer("Удалено")
    await callback.message.edit_text("Задача удалена 🗑")


@router.callback_query(F.data.startswith("edit:"))
async def cb_edit(callback: CallbackQuery, state: FSMContext):
    task_num = int(callback.data.split(":", 1)[1])
    user_data = get_user_data(callback.from_user.id)
    task = next((t for t in user_data["tasks"] if t["number"] == task_num), None)
    if not task:
        await callback.answer("Задача не найдена.", show_alert=True)
        return

    await state.set_state(EditTask.field)
    await state.update_data(task_num=task_num)
    await callback.answer()
    await callback.message.answer(
        "Что меняем? Напиши: <b>название</b>, <b>дата</b>, <b>начало</b>, <b>дедлайн</b> или <b>напоминание</b>.",
        parse_mode="HTML",
    )


@router.message(EditTask.field)
async def edit_task_field(message: Message, state: FSMContext):
    mapping = {
        "название": ("name", "Новое название задачи:"),
        "дата": ("date", "Новая дата в формате ДД.ММ.ГГГГ (или «Пропустить»):"),
        "начало": ("start", "Время начала в формате ЧЧ:ММ (или «Пропустить»):"),
        "дедлайн": ("deadline", "Время дедлайна в формате ЧЧ:ММ (или «Пропустить»):"),
        "напоминание": ("notification", "Напоминание (За час / За 30 минут / За 15 минут / Без напоминания):"),
    }
    key = (message.text or "").strip().lower()
    if key not in mapping:
        await message.answer("Напиши одно из полей: название, дата, начало, дедлайн, напоминание.")
        return

    field_name, prompt = mapping[key]
    await state.update_data(field=field_name)
    await state.set_state(EditTask.value)
    await message.answer(prompt)


@router.message(EditTask.value)
async def edit_task_value(message: Message, state: FSMContext):
    data = await state.get_data()
    task_num = data["task_num"]
    field = data["field"]
    raw_text = (message.text or "").strip()

    if field == "date":
        if _is_skip(raw_text):
            new_val = None
        else:
            parsed = _normalize_date(raw_text)
            if not parsed:
                await message.answer("Неверная дата. Введи в формате ДД.ММ.ГГГГ (например, 15.12.2026) или «Пропустить».")
                return
            new_val = parsed
    elif field in {"start", "deadline"}:
        if _is_skip(raw_text):
            new_val = None
        else:
            parsed = _normalize_time(raw_text)
            if not parsed:
                await message.answer("Неверное время. Введи в формате ЧЧ:ММ (например, 10:30) или «Пропустить».")
                return
            new_val = parsed
    else:
        if not raw_text:
            await message.answer("Пустое значение не подойдёт, введи текст.")
            return
        new_val = raw_text

    user_data = get_user_data(message.from_user.id)
    for task in user_data["tasks"]:
        if task["number"] == task_num:
            task[field] = new_val
            save_user_data(message.from_user.id, user_data)
            await state.clear()
            await message.answer("Обновил 👌", reply_markup=kb.build_main_kb())
            await message.answer(
                _format_task(task),
                parse_mode="HTML",
                reply_markup=kb.task_actions(task["number"], is_done=task.get("done", False)),
            )
            return

    await state.clear()
    await message.answer("Задача не найдена.", reply_markup=kb.build_main_kb())


@router.message(F.text.startswith("Новая задача"))
async def new_task_name(message: Message, state: FSMContext):
    await state.set_state(NewTask.name)
    await message.answer("Название задачи:")


@router.message(NewTask.name)
async def new_task_date(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        await message.answer("Введи название задачи.")
        return
    await state.update_data(name=name)
    await state.set_state(NewTask.date)
    await message.answer(
        "На какую дату задача? Выбери «Сегодня» / «Завтра», введи ДД.ММ.ГГГГ (например, 12.12.2026) или нажми «Пропустить».",
        reply_markup=kb.task_date_kb,
    )


@router.message(NewTask.date)
async def new_task_start(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if _is_skip(text):
        task_date = None
    else:
        parsed_date = _normalize_date(text)
        if not parsed_date:
            await message.answer(
                "Не понял дату. Выбери «Сегодня» / «Завтра», введи ДД.ММ.ГГГГ (например, 12.12.2026) или нажми «Пропустить».",
                reply_markup=kb.task_date_kb,
            )
            return
        task_date = parsed_date

    await state.update_data(date=task_date)
    await state.set_state(NewTask.start)
    await message.answer(
        "Во сколько начать? Введи время в формате ЧЧ:ММ (например, 10:00) или нажми «Пропустить».",
        reply_markup=kb.skip_kb,
    )


@router.message(NewTask.start)
async def new_task_deadline(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if _is_skip(text):
        start_time = None
    else:
        parsed = _normalize_time(text)
        if not parsed:
            await message.answer(
                "Некорректное время. Введи в формате ЧЧ:ММ (например, 09:00) или нажми «Пропустить».",
                reply_markup=kb.skip_kb,
            )
            return
        start_time = parsed

    await state.update_data(start=start_time)
    await state.set_state(NewTask.deadline)
    await message.answer(
        "Дедлайн (во сколько закончить)? Введи время в формате ЧЧ:ММ (например, 18:00) или нажми «Пропустить».",
        reply_markup=kb.skip_kb,
    )


@router.message(NewTask.deadline)
async def new_task_notification(message: Message, state: FSMContext):
    text = (message.text or "").strip()
    if _is_skip(text):
        deadline_time = None
    else:
        parsed = _normalize_time(text)
        if not parsed:
            await message.answer(
                "Некорректное время. Введи в формате ЧЧ:ММ (например, 18:00) или нажми «Пропустить».",
                reply_markup=kb.skip_kb,
            )
            return
        deadline_time = parsed

    await state.update_data(deadline=deadline_time)
    await state.set_state(NewTask.notification)
    await message.answer(
        "Когда напомнить? 🔔",
        reply_markup=kb.reminder_kb,
    )


@router.message(NewTask.notification)
async def new_task_end(message: Message, state: FSMContext):
    notif_text = (message.text or "").strip()
    if not notif_text:
        await message.answer("Выбери вариант напоминания.", reply_markup=kb.reminder_kb)
        return

    data = await state.get_data()
    user_data = get_user_data(message.from_user.id)

    task_num = user_data["next_task_number"]
    user_data["next_task_number"] = task_num + 1

    task = {
        "number": task_num,
        "name": data["name"],
        "date": data.get("date"),
        "start": data.get("start"),
        "deadline": data.get("deadline"),
        "notification": notif_text,
        "done": False,
    }
    user_data["tasks"].append(task)
    save_user_data(message.from_user.id, user_data)

    await state.clear()
    await message.answer(
        f"Записал задачу #{task['number']} ✅\n"
        f"Название: {task['name']}\n"
        f"Дата: {task['date'] or 'не задана'}\n"
        f"Начало: {task['start'] or 'не задано'}\n"
        f"Дедлайн: {task['deadline'] or 'не задан'}\n"
        f"Напоминание: {task['notification']}",
        reply_markup=kb.build_main_kb(),
    )


# --- План на день ---

@router.message(F.text.startswith("План на день"))
async def plans(message: Message):
    user_data = get_user_data(message.from_user.id)
    text = build_plan_overview_text(user_data)
    dates = get_task_dates(user_data, include_today=True)
    await message.answer(text, reply_markup=kb.plan_dates_kb(dates))


@router.message(F.text.regexp(DATE_BTN_RE))
async def plan_for_selected_date(message: Message):
    match = DATE_BTN_RE.match((message.text or "").strip())
    if not match:
        return
    normalized_date = _normalize_date(match.group(1))
    if not normalized_date:
        return

    user_data = get_user_data(message.from_user.id)
    text = build_day_plan_text(user_data, normalized_date)
    dates = get_task_dates(user_data, include_today=True)
    await message.answer(text, reply_markup=kb.plan_dates_kb(dates))


# --- Настройки ---

@router.message(F.text.startswith("Настройки"))
async def settings_menu(message: Message):
    user_data = get_user_data(message.from_user.id)
    await message.answer(
        _format_settings_text(user_data),
        parse_mode="HTML",
        reply_markup=kb.build_settings_kb(user_data["settings"]),
    )


@router.message(F.text.endswith("Режим сна"))
async def toggle_sleep_mode(message: Message, state: FSMContext):
    user_data = get_user_data(message.from_user.id)
    s = user_data["settings"]
    if not s["sleep_mode"]:
        await state.set_state(SettingsStates.sleep_time)
        await message.answer("Во сколько присылать напоминание о сне? Формат ЧЧ:ММ (например, 23:00) 😴")
    else:
        s["sleep_mode"] = False
        save_user_data(message.from_user.id, user_data)
        await message.answer(
            f"Режим сна 🔴 выключен.\n\n{_format_settings_text(user_data)}",
            parse_mode="HTML",
            reply_markup=kb.build_settings_kb(s),
        )


@router.message(SettingsStates.sleep_time)
async def save_sleep_time(message: Message, state: FSMContext):
    parsed = _normalize_time(message.text or "")
    if not parsed:
        await message.answer("Введи время в формате ЧЧ:ММ (например, 23:00).")
        return

    user_data = get_user_data(message.from_user.id)
    user_data["settings"]["sleep_mode"] = True
    user_data["settings"]["sleep_reminder"] = parsed
    save_user_data(message.from_user.id, user_data)
    await state.clear()
    await message.answer(
        f"Режим сна 🟢 включён ({parsed}) 😴\n\n{_format_settings_text(user_data)}",
        parse_mode="HTML",
        reply_markup=kb.build_settings_kb(user_data["settings"]),
    )


@router.message(F.text.endswith("Утренний дайджест"))
async def toggle_morning_digest(message: Message, state: FSMContext):
    user_data = get_user_data(message.from_user.id)
    s = user_data["settings"]
    if not s["morning_digest"]:
        await state.set_state(SettingsStates.morning_time)
        await message.answer("Во сколько присылать утренний дайджест? Формат ЧЧ:ММ (например, 08:30) ☀️")
    else:
        s["morning_digest"] = False
        save_user_data(message.from_user.id, user_data)
        await message.answer(
            f"Утренний дайджест 🔴 выключен.\n\n{_format_settings_text(user_data)}",
            parse_mode="HTML",
            reply_markup=kb.build_settings_kb(s),
        )


@router.message(SettingsStates.morning_time)
async def save_morning_time(message: Message, state: FSMContext):
    parsed = _normalize_time(message.text or "")
    if not parsed:
        await message.answer("Введи время в формате ЧЧ:ММ (например, 08:30).")
        return

    user_data = get_user_data(message.from_user.id)
    user_data["settings"]["morning_digest"] = True
    user_data["settings"]["morning_digest_time"] = parsed
    save_user_data(message.from_user.id, user_data)
    await state.clear()
    await message.answer(
        f"Утренний дайджест 🟢 включён ({parsed}) ☀️\n\n{_format_settings_text(user_data)}",
        parse_mode="HTML",
        reply_markup=kb.build_settings_kb(user_data["settings"]),
    )


@router.message(F.text.endswith("Вечерний дайджест"))
async def toggle_evening_digest(message: Message, state: FSMContext):
    user_data = get_user_data(message.from_user.id)
    s = user_data["settings"]
    if not s["evening_digest"]:
        await state.set_state(SettingsStates.evening_time)
        await message.answer("Во сколько присылать вечерний дайджест? Формат ЧЧ:ММ (например, 21:30) 🌙")
    else:
        s["evening_digest"] = False
        save_user_data(message.from_user.id, user_data)
        await message.answer(
            f"Вечерний дайджест 🔴 выключен.\n\n{_format_settings_text(user_data)}",
            parse_mode="HTML",
            reply_markup=kb.build_settings_kb(s),
        )


@router.message(SettingsStates.evening_time)
async def save_evening_time(message: Message, state: FSMContext):
    parsed = _normalize_time(message.text or "")
    if not parsed:
        await message.answer("Введи время в формате ЧЧ:ММ (например, 21:30).")
        return

    user_data = get_user_data(message.from_user.id)
    user_data["settings"]["evening_digest"] = True
    user_data["settings"]["evening_digest_time"] = parsed
    save_user_data(message.from_user.id, user_data)
    await state.clear()
    await message.answer(
        f"Вечерний дайджест 🟢 включён ({parsed}) 🌙\n\n{_format_settings_text(user_data)}",
        parse_mode="HTML",
        reply_markup=kb.build_settings_kb(user_data["settings"]),
    )


# --- Финансы ---

@router.message(F.text.startswith("Финансы"))
async def finance_menu(message: Message):
    get_user_data(message.from_user.id)
    await message.answer("Раздел финансов 💵", reply_markup=kb.finance)


@router.message(F.text == "Добавить доход")
async def finance_add_income_start(message: Message, state: FSMContext):
    await state.set_state(FinanceStates.income_amount)
    await message.answer("Сколько пришло? Введи сумму:")


@router.message(FinanceStates.income_amount)
async def finance_add_income_finish(message: Message, state: FSMContext):
    amount = _parse_amount(message.text or "")
    if amount is None:
        await message.answer("Введи корректное положительное число, например: 50000")
        return

    user_data = get_user_data(message.from_user.id)
    categories = user_data["finance"]["categories"]
    pocket = _ensure_pocket(categories)

    total_percent = sum(c["percent"] for c in categories)
    distributed = 0.0
    lines = [f"Доход +{amount:.2f} распределён 💰:"]

    for cat in categories:
        if cat["name"].lower() == "в кармане":
            continue
        delta = round(amount * cat["percent"] / 100.0, 2)
        cat["balance"] = round(cat["balance"] + delta, 2)
        distributed = round(distributed + delta, 2)
        lines.append(f"• {cat['name']} ({cat['percent']}%): +{delta:.2f}")

    if total_percent <= 100.0:
        pocket_delta = round(max(0.0, amount - distributed), 2)
        pocket["balance"] = round(pocket["balance"] + pocket_delta, 2)
    else:
        pocket_delta = round(amount * pocket["percent"] / 100.0, 2)
        pocket["balance"] = round(pocket["balance"] + pocket_delta, 2)

    lines.append(f"• {pocket['name']}: +{pocket_delta:.2f}")

    now = now_msk()
    user_data["finance"].setdefault("income_history", []).append(
        {
            "date": now.strftime("%d.%m.%Y"),
            "time": now.strftime("%H:%M"),
            "amount": amount,
        }
    )

    save_user_data(message.from_user.id, user_data)
    await state.clear()
    await message.answer("\n".join(lines), reply_markup=kb.finance)


@router.message(F.text == "Добавить категорию")
async def finance_add_cat_name(message: Message, state: FSMContext):
    await state.set_state(FinanceStates.add_cat_name)
    await message.answer("Название новой категории:")


@router.message(FinanceStates.add_cat_name)
async def finance_add_cat_percent(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if not name:
        await message.answer("Введи название категории.")
        return

    user_data = get_user_data(message.from_user.id)
    if _find_category(user_data["finance"]["categories"], name):
        await message.answer("Такая категория уже есть. Введи другое название:")
        return

    await state.update_data(cat_name=name)
    await state.set_state(FinanceStates.add_cat_percent)
    await message.answer(f"Какой процент от дохода кидать в «{name}»? (например, 5)")


@router.message(FinanceStates.add_cat_percent)
async def finance_add_cat_save(message: Message, state: FSMContext):
    cleaned = (message.text or "").replace("%", "").replace(",", ".").strip()
    try:
        percent = round(float(cleaned), 2)
    except ValueError:
        await message.answer("Введи число, например: 5 или 10")
        return

    if percent < 0 or percent > 100:
        await message.answer("Процент должен быть от 0 до 100.")
        return

    data = await state.get_data()
    user_data = get_user_data(message.from_user.id)
    categories = user_data["finance"]["categories"]
    pocket = _ensure_pocket(categories)

    if pocket["percent"] >= percent:
        pocket["percent"] = round(pocket["percent"] - percent, 2)

    categories.append({"name": data["cat_name"], "percent": percent, "balance": 0.0})
    save_user_data(message.from_user.id, user_data)
    await state.clear()
    await message.answer(
        f"Категория «{data['cat_name']}» ({percent}%) добавлена ✅ «В кармане»: {pocket['percent']}%.",
        reply_markup=kb.finance,
    )


@router.message(F.text == "Категории")
async def finance_list_categories(message: Message):
    user_data = get_user_data(message.from_user.id)
    categories = user_data["finance"]["categories"]
    if not categories:
        await message.answer("Категорий нет.", reply_markup=kb.finance)
        return

    lines = ["Категории:"]
    for cat in categories:
        lines.append(f"• {cat['name']} — {cat['percent']}% | Баланс: {cat['balance']:.2f}")
    await message.answer("\n".join(lines), reply_markup=kb.finance)


@router.message(F.text == "Удалить категорию")
async def finance_delete_cat_ask(message: Message, state: FSMContext):
    user_data = get_user_data(message.from_user.id)
    deletable = [
        c["name"] for c in user_data["finance"]["categories"] if c["name"].lower() != "в кармане"
    ]
    if not deletable:
        await message.answer("Удалять нечего.", reply_markup=kb.finance)
        return

    await state.set_state(FinanceStates.delete_cat_name)
    await message.answer(
        "Выбери категорию для удаления. Деньги и процент уйдут «В карман»:",
        reply_markup=kb.delete_category_kb(deletable),
    )


@router.message(FinanceStates.delete_cat_name)
async def finance_delete_cat_finish(message: Message, state: FSMContext):
    name = (message.text or "").strip()
    if name.lower() == "в кармане":
        await message.answer("«В кармане» удалить нельзя. Выбери другую категорию:")
        return

    user_data = get_user_data(message.from_user.id)
    categories = user_data["finance"]["categories"]
    target = _find_category(categories, name)
    if not target:
        deletable = [c["name"] for c in categories if c["name"].lower() != "в кармане"]
        await message.answer(
            "Нет такой категории. Выбери из списка:",
            reply_markup=kb.delete_category_kb(deletable),
        )
        return

    pocket = _ensure_pocket(categories)
    pocket["balance"] = round(pocket["balance"] + target["balance"], 2)
    pocket["percent"] = round(pocket["percent"] + target["percent"], 2)
    moved = target["balance"]
    user_data["finance"]["categories"] = [c for c in categories if c is not target]

    save_user_data(message.from_user.id, user_data)
    await state.clear()
    await message.answer(
        f"Категория «{target['name']}» удалена. Переведено «В карман»: {moved:.2f} 💰",
        reply_markup=kb.finance,
    )


@router.message(F.text == "Добавить расход")
async def finance_expense_cat(message: Message, state: FSMContext):
    user_data = get_user_data(message.from_user.id)
    names = [c["name"] for c in user_data["finance"]["categories"]]
    await state.set_state(FinanceStates.expense_category)
    await message.answer("Из какой категории списываем?\nКатегории: " + ", ".join(names))


@router.message(FinanceStates.expense_category)
async def finance_expense_amount(message: Message, state: FSMContext):
    user_data = get_user_data(message.from_user.id)
    cat = _find_category(user_data["finance"]["categories"], message.text or "")
    if not cat:
        await message.answer("Нет такой категории. Напиши название из списка:")
        return

    await state.update_data(expense_cat=cat["name"])
    await state.set_state(FinanceStates.expense_amount)
    await message.answer(f"Сколько списать из «{cat['name']}» (доступно {cat['balance']:.2f})?")


@router.message(FinanceStates.expense_amount)
async def finance_expense_save(message: Message, state: FSMContext):
    amount = _parse_amount(message.text or "")
    if amount is None:
        await message.answer("Введи корректное положительное число:")
        return

    data = await state.get_data()
    user_data = get_user_data(message.from_user.id)
    cat = _find_category(user_data["finance"]["categories"], data["expense_cat"])
    if not cat:
        await state.clear()
        await message.answer("Категория не найдена.", reply_markup=kb.finance)
        return

    if amount > cat["balance"]:
        await message.answer(
            f"Не хватает средств в «{cat['name']}» (доступно {cat['balance']:.2f}). Введи сумму поменьше:"
        )
        return

    cat["balance"] = round(cat["balance"] - amount, 2)
    save_user_data(message.from_user.id, user_data)
    await state.clear()
    await message.answer(
        f"Списано {amount:.2f} из «{cat['name']}». Остаток: {cat['balance']:.2f}.",
        reply_markup=kb.finance,
    )


@router.message(F.text == "Всего средств")
async def finance_total(message: Message):
    user_data = get_user_data(message.from_user.id)
    total = round(sum(c["balance"] for c in user_data["finance"]["categories"]), 2)
    await message.answer(f"Всего средств: {total:.2f} 💰", reply_markup=kb.finance)


@router.message(F.text == "Обнулить финансы")
async def finance_reset(message: Message):
    user_data = get_user_data(message.from_user.id)
    user_data["finance"]["categories"] = deepcopy(DEFAULT_CATEGORIES)
    user_data["finance"]["income_history"] = []
    save_user_data(message.from_user.id, user_data)
    await message.answer(
        "Финансы обнулены, категории восстановлены.",
        reply_markup=kb.finance,
    )