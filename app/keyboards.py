from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

BACK_BUTTON = KeyboardButton(text="Назад в меню")
SKIP_BUTTON = KeyboardButton(text="Пропустить")


def build_main_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="План на день 📅"), KeyboardButton(text="Задачи 📌")],
            [KeyboardButton(text="Новая задача ➕"), KeyboardButton(text="Привычки 🔥")],
            [KeyboardButton(text="Финансы 💵"), KeyboardButton(text="Настройки ⚙️")],
        ],
        resize_keyboard=True,
        input_field_placeholder="Выбирай действие",
    )


main = build_main_kb()

habits_menu = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Мои привычки 📋"), KeyboardButton(text="Новая привычка ➕")],
        [BACK_BUTTON],
    ],
    resize_keyboard=True,
    input_field_placeholder="Трекер привычек",
)


def habit_actions(habit_num: int, done_today: bool = False) -> InlineKeyboardMarkup:
    mark_text = "Отмечено сегодня ✅" if done_today else "Отметить сегодня ✔️"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=mark_text, callback_data=f"habit_done:{habit_num}"),
                InlineKeyboardButton(text="Сбросить серию 🔄", callback_data=f"habit_reset:{habit_num}"),
            ],
            [
                InlineKeyboardButton(text="Удалить 🗑", callback_data=f"habit_del:{habit_num}"),
            ],
        ]
    )


TaskSettings = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Новая задача ➕"), KeyboardButton(text="Выполненные задачи ✅")],
        [KeyboardButton(text="Очистить выполненные 🧹"), BACK_BUTTON],
    ],
    resize_keyboard=True,
    input_field_placeholder="Задачи",
)

task_date_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Сегодня"), KeyboardButton(text="Завтра")],
        [SKIP_BUTTON, BACK_BUTTON],
    ],
    resize_keyboard=True,
    input_field_placeholder="Выбери дату, введи ДД.ММ.ГГГГ или нажми «Пропустить»",
)

skip_kb = ReplyKeyboardMarkup(
    keyboard=[
        [SKIP_BUTTON, BACK_BUTTON],
    ],
    resize_keyboard=True,
    input_field_placeholder="Введи значение или нажми «Пропустить»",
)

reminder_kb = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="За час"), KeyboardButton(text="За 30 минут")],
        [KeyboardButton(text="За 15 минут"), KeyboardButton(text="Без напоминания")],
        [BACK_BUTTON],
    ],
    resize_keyboard=True,
    input_field_placeholder="Когда напомнить",
)


def plan_dates_kb(dates: list[str]) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    for i in range(0, len(dates), 2):
        row = [KeyboardButton(text=f"📅 {d}") for d in dates[i : i + 2]]
        rows.append(row)
    rows.append([BACK_BUTTON])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder="Выбери дату, чтобы посмотреть план",
    )


def task_actions(task_num: int, is_done: bool = False) -> InlineKeyboardMarkup:
    done_text = "В работу" if is_done else "Выполнить"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=done_text, callback_data=f"done:{task_num}"),
                InlineKeyboardButton(text="Удалить", callback_data=f"delete:{task_num}"),
            ],
            [
                InlineKeyboardButton(text="Редактировать", callback_data=f"edit:{task_num}"),
            ],
        ]
    )


finance = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="Добавить доход"), KeyboardButton(text="Добавить расход")],
        [
            KeyboardButton(text="Добавить категорию"),
            KeyboardButton(text="Категории"),
            KeyboardButton(text="Удалить категорию"),
        ],
        [KeyboardButton(text="Всего средств"), KeyboardButton(text="Обнулить финансы")],
        [BACK_BUTTON],
    ],
    resize_keyboard=True,
    input_field_placeholder="Финансы",
)


def delete_category_kb(category_names: list[str]) -> ReplyKeyboardMarkup:
    rows: list[list[KeyboardButton]] = []
    for i in range(0, len(category_names), 2):
        row = [KeyboardButton(text=name) for name in category_names[i : i + 2]]
        rows.append(row)
    rows.append([BACK_BUTTON])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        input_field_placeholder="Какую категорию удалить",
    )


def build_settings_kb(settings: dict) -> ReplyKeyboardMarkup:
    sleep_dot = "🟢" if settings.get("sleep_mode") else "🔴"
    morning_dot = "🟢" if settings.get("morning_digest") else "🔴"
    evening_dot = "🟢" if settings.get("evening_digest") else "🔴"

    sleep_btn = f"{sleep_dot} Режим сна"
    morning_btn = f"{morning_dot} Утренний дайджест"
    evening_btn = f"{evening_dot} Вечерний дайджест"
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=sleep_btn), KeyboardButton(text=morning_btn)],
            [KeyboardButton(text=evening_btn), BACK_BUTTON],
        ],
        resize_keyboard=True,
        input_field_placeholder="Настройки",
    )