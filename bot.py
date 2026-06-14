import asyncio
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
import logging
import database
from dotenv import load_dotenv
import os

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = [1064843207, 7212455232]

bot = Bot(TOKEN)
dp = Dispatcher(storage=MemoryStorage())


class Booking(StatesGroup):
    name = State()
    phone = State()
    username = State()
    wishes = State()
    photo = State()


class AddSlot(StatesGroup):
    service = State()
    date = State()
    time = State()


def main_menu(user_id: int):
    buttons = [
        [InlineKeyboardButton(text="Записаться💅", callback_data="book")],
        [InlineKeyboardButton(text="Моя запись📋", callback_data="my")]
    ]
    if user_id in ADMIN_ID:
        buttons.append([InlineKeyboardButton(text="Админ⚙️", callback_data="admin")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@dp.message(F.text == "/start")
async def start(message: Message):
    await message.answer(
        f"Добро пожаловать, <b>{message.from_user.first_name}</b> 💞\n\nВыберите действие ниже:",
        parse_mode="HTML",
        reply_markup=main_menu(message.from_user.id)
    )

#запись
@dp.callback_query(F.data == "book")
async def choose_service(callback: CallbackQuery):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Маникюр💅", callback_data="srv:manicure")],
        [InlineKeyboardButton(text="Педикюр🦶", callback_data="srv:pedicure")],
        [InlineKeyboardButton(text="Назад⬅️", callback_data="back_main")]
    ])
    await callback.message.edit_text("Выберите услугу:", reply_markup=kb)


@dp.callback_query(F.data == "back_main")
async def back_main(callback: CallbackQuery):
    await callback.message.edit_text(
        "Главное меню:",
        reply_markup=main_menu(callback.from_user.id)
    )


@dp.callback_query(F.data.startswith("srv:"))
async def choose_date(callback: CallbackQuery, state: FSMContext):
    service = callback.data.split(":")[1]
    await state.update_data(service=service)

    dates = await database.get_free_dates(service)

    if not dates:
        return await callback.message.edit_text(
            f"Нет свободных дат☹️.\n"
            f"Можете уточнить у мастера, остались ли места:\n"
            f"@killmepleseeeee",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Назад⬅️", callback_data="book")]
            ])
        )

    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=d, callback_data=f"date:{d}")]for d in dates] 
    + [[InlineKeyboardButton(text="Назад⬅️", callback_data="book")]])

    await callback.message.edit_text("Выберите дату:", reply_markup=kb)


@dp.callback_query(F.data.startswith("date:"))
async def choose_time(callback: CallbackQuery, state: FSMContext):
    date = callback.data.split(":")[1]
    await state.update_data(date=date)

    data = await state.get_data()
    slots = await database.get_free_slots(data["service"], date)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t[1], callback_data=f"time:{t[0]}")] for t in slots
    ] + [[InlineKeyboardButton(text="Назад⬅️", callback_data=f"srv:{data['service']}")]])

    await callback.message.edit_text("Выберите время:", reply_markup=kb)


@dp.callback_query(F.data.startswith("time:"))
async def ask_name(callback: CallbackQuery, state: FSMContext):
    await state.update_data(slot_id=int(callback.data.split(":")[1]))
    await state.set_state(Booking.name)
    await callback.message.edit_text("Введите ваше имя:")

@dp.message(Booking.name)
async def ask_phone(message: Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(Booking.phone)
    await message.answer("Введите номер телефона:")

@dp.message(Booking.phone)
async def ask_username(message: Message, state: FSMContext):
    await state.update_data(phone=message.text)
    await state.set_state(Booking.username)
    await message.answer("Введите ваш Telegram username (например: @example):")

@dp.message(Booking.username)
async def ask_wishes(message: Message, state: FSMContext):
    await state.update_data(username=message.text)
    await state.set_state(Booking.wishes)
    await message.answer("Пожелания (можно пропустить — напишите 'нет'):")

@dp.message(Booking.wishes)
async def ask_photo(message: Message, state: FSMContext):
    wishes = message.text.strip()
    if wishes.lower() in ("нет", "не", "no", "-"):
        wishes = ""
    await state.update_data(wishes=wishes)

    await state.set_state(Booking.photo)
    await message.answer("Отправьте ОДНО фото или напишите 'нет'.")

@dp.message(Booking.photo)
async def ask_photo_single(message: Message, state: FSMContext):
    if message.photo:
        await state.update_data(photo=message.photo[-1].file_id)
        return await finish_booking(message, state)

    if message.text and message.text.lower() in ("нет", "не", "no", "-", "готово"):
        await state.update_data(photo=None)
        return await finish_booking(message, state)

    await message.answer("Отправьте ОДНО фото или напишите 'нет'.")

async def finish_booking(message: Message, state: FSMContext):
    data = await state.get_data()
    photo = data.get("photo")
    wishes = data.get("wishes", "")
    user_id = await database.add_or_get_user(
        message.from_user.id,
        data["username"],
        data["name"],
        data["phone"]
    )
    slot = await database.get_slot_by_id(data["slot_id"])
    await database.mark_slot_busy(data["slot_id"])
    appointment_id = await database.create_appointment(
        user_id,
        data["slot_id"],
        slot[1],
        slot[2],
        slot[3],
        wishes,
        photo
    )
    await state.clear()
    await message.answer(
        f"Вы успешно записаны💞\n"
        f"Если есть вопросы, можете связаться с мастером: @killmepleseeeee",
        reply_markup=main_menu(message.from_user.id)
    )
    caption = (
        f"Новая запись!\n"
        f"Имя: {data['name']}\n"
        f"Телефон: {data['phone']}\n"
        f"Username: {data['username']}\n"
        f"Услуга: {slot[1]}\n"
        f"Дата: {slot[2]}\n"
        f"Время: {slot[3]}\n"
        f"Пожелания: {wishes or '—'}"
    )
    if photo:
        for admin_id in ADMIN_ID:
            await bot.send_photo(admin_id, photo, caption=caption)
    else:
        for admin_id in ADMIN_ID:
            await bot.send_message(admin_id, caption)

#моя запись
@dp.callback_query(F.data == "my")
async def my_record(callback: CallbackQuery):
    app = await database.get_user_appointment(callback.from_user.id)

    if not app:
        return await callback.message.edit_text(
            "У вас нет активной записи.",
            reply_markup=main_menu(callback.from_user.id)
        )

    text = (
        f"Ваша запись:\n\n"
        f"Услуга: {app[1]}\n"
        f"Дата: {app[2]}\n"
        f"Время: {app[3]}\n"
        f"Пожелания: {app[4]}"
    )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Отменить❌", callback_data=f"cancel:{app[0]}")],
        [InlineKeyboardButton(text="Назад⬅️", callback_data="back_main")]
    ])

    await callback.message.edit_text(text, reply_markup=kb)


@dp.callback_query(F.data.startswith("cancel:"))
async def cancel_user(callback: CallbackQuery):
    app_id = int(callback.data.split(":")[1])

    app = await database.get_appointment_by_id(app_id)
    if not app:
        return await callback.message.edit_text(
            "Запись не найдена.",
            reply_markup=main_menu(callback.from_user.id)
        )

    slot_id = app[2]

    await database.cancel_appointment(app_id)
    await database.mark_slot_free(slot_id)

    for admin_id in ADMIN_ID:
        await bot.send_message(
            admin_id,
        f"Клиент отменил запись:\n"
        f"Услуга: {app[3]}\n"
        f"Дата: {app[4]}\n"
        f"Время: {app[5]}"
    )

    await callback.message.edit_text(
        "Запись отменена.",
        reply_markup=main_menu(callback.from_user.id)
    )

#админка
@dp.callback_query(F.data == "admin")
async def admin(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_ID:
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Все записи📋", callback_data="adm_all")],
        [InlineKeyboardButton(text="Добавить слот➕", callback_data="adm_add")],
        [InlineKeyboardButton(text="Удалить слот🗑", callback_data="adm_del")],
        [InlineKeyboardButton(text="Назад⬅️", callback_data="back_main")]
    ])
    await callback.message.edit_text("Админ‑панель:", reply_markup=kb)

@dp.callback_query(F.data == "adm_all")
async def adm_all(callback: CallbackQuery):
    apps = await database.get_all_appointments()
    now = datetime.now()
    future_apps = []
    for a in apps:
        try:
            dt = datetime.strptime(f"{a[5]} {a[6]}", "%d.%m.%Y %H:%M")
            if dt >= now:
                future_apps.append(a)
        except Exception:
            future_apps.append(a)
    if not future_apps:
        return await callback.message.edit_text(
            "Записей нет.",
            reply_markup=main_menu(callback.from_user.id)
        )
    text = "Все актуальные записи:\n\n"
    for a in future_apps:
        text += (
            f"ID: {a[0]}\n"
            f"Username: {a[1]}\n"
            f"Имя: {a[2]}\n"
            f"Телефон: {a[3]}\n"
            f"Услуга: {a[4]}\n"
            f"Дата: {a[5]}\n"
            f"Время: {a[6]}\n"
            f"Пожелания: {a[7]}\n"
            f"{'Фото есть' if a[8] else 'Фото нет'}\n"
            f"----------------------\n"
        )
    await callback.message.edit_text(text, reply_markup=main_menu(callback.from_user.id))


@dp.callback_query(F.data == "adm_add")
async def adm_add(callback: CallbackQuery, state: FSMContext):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Маникюр💅", callback_data="addsrv:manicure")],
        [InlineKeyboardButton(text="Педикюр🦶", callback_data="addsrv:pedicure")],
        [InlineKeyboardButton(text="Назад⬅️", callback_data="admin")]
    ])
    await callback.message.edit_text("Выберите услугу:", reply_markup=kb)

@dp.callback_query(F.data.startswith("addsrv:"))
async def adm_add_date(callback: CallbackQuery, state: FSMContext):
    service = callback.data.split(":")[1]
    await state.update_data(service=service)
    await state.set_state(AddSlot.date)
    await callback.message.edit_text("Введите дату в формате ДД.ММ.ГГГГ:")

@dp.message(AddSlot.date)
async def adm_add_time(message: Message, state: FSMContext):
    await state.update_data(date=message.text)
    await state.set_state(AddSlot.time)
    await message.answer("Введите время в формате ЧЧ:ММ:")

@dp.message(AddSlot.time)
async def adm_add_finish(message: Message, state: FSMContext):
    await state.update_data(time=message.text)
    data = await state.get_data()
    await database.add_slot(
        data["service"],
        data["date"],
        data["time"]
    )
    await state.clear()
    await message.answer(
        f"Слот добавлен:\n\n"
        f"Услуга: {data['service']}\n"
        f"Дата: {data['date']}\n"
        f"Время: {data['time']}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Назад⬅️", callback_data="admin")]
        ])
    )

@dp.callback_query(F.data == "adm_del")
async def adm_del(callback: CallbackQuery):
    slots = await database.get_all_slots()
    if not slots:
        return await callback.message.edit_text(
            "Слотов нет.",
            reply_markup=main_menu(callback.from_user.id)
        )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{s[1]} | {s[2]} | {s[3]}", callback_data=f"slot_action:{s[0]}")]
        for s in slots
    ] + [[InlineKeyboardButton(text="Назад⬅️", callback_data="admin")]])
    await callback.message.edit_text("Выберите слот для удаления:", reply_markup=kb)

@dp.callback_query(F.data.startswith("slot_action:"))
async def slot_action(callback: CallbackQuery):
    slot_id = int(callback.data.split(":")[1])

    app = await database.get_appointment_by_slot(slot_id)
    if app:
        user = await database.get_user_by_id(app[1])

        await database.cancel_appointment(app[0])

        if user:
            await bot.send_message(
                user[1],
                f"Ваша запись была отменена мастером.\n"
                f"Для уточнения вопросов связанных с записью, свяжитесь с мастером:\n"
                f"@killmepleseeeee\n\n"
                f"Услуга: {app[3]}\n"
                f"Дата: {app[4]}\n"
                f"Время: {app[5]}"
            )

    await database.delete_slot(slot_id)

    await callback.message.edit_text(
        "Слот удалён.",
        reply_markup=main_menu(callback.from_user.id)
    )
#запуск
async def main():
    logger.info("Bot started")
    await database.init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
