import asyncio
import os
import json
import re
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from aiogram.client.bot import DefaultBotProperties
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton

TOKEN = "8671142052:AAE3wWkbgRjv_0WemQTGKPpBg0cVL-8PQhs"
ADMIN_IDS = [6265502445]

storage = MemoryStorage()
bot = Bot(token=TOKEN, default=DefaultBotProperties())
dp = Dispatcher(storage=storage)

# ===== СОСТОЯНИЯ ДЛЯ FSM =====
class OrderStates(StatesGroup):
    waiting_for_product = State()
    waiting_for_quantity = State()
    waiting_for_time = State()
    waiting_for_address = State()
    waiting_for_promo = State()

class AddressStates(StatesGroup):
    waiting_for_address_input = State()

class TimeStates(StatesGroup):
    waiting_for_time_input = State()

# ===== КАТАЛОГ ХЛЕБА =====
CATALOG = {
    "obi": {"name": "Оби-нон", "price": 65, "emoji": "🍞", "desc": "Классическая лепешка"},
    "patyr": {"name": "Патыр", "price": 150, "emoji": "🥨", "desc": "Сдобная лепешка"},
    "gijda": {"name": "Гиджа", "price": 100, "emoji": "🥖", "desc": "Пышная лепешка"},
    "lochira": {"name": "Лочира", "price": 120, "emoji": "🫓", "desc": "Тонкая лепешка"},
    "kulcha": {"name": "Кульча", "price": 80, "emoji": "🍪", "desc": "Маленькая лепешка"},
    "samosai": {"name": "Самоса", "price": 90, "emoji": "🥟", "desc": "С начинкой"},
    "tandyr": {"name": "Тандыр-нон", "price": 110, "emoji": "🔥", "desc": "Тандырная"},
    "zuvon": {"name": "Зувон", "price": 130, "emoji": "🧀", "desc": "С сыром"},
    "kattama": {"name": "Каттама", "price": 140, "emoji": "🥐", "desc": "Слоёная"},
    "samsa": {"name": "Самса мясная", "price": 60, "emoji": "🥮", "desc": "С мясом"},
    "shirman": {"name": "Ширман", "price": 95, "emoji": "🥠", "desc": "С кунжутом"},
    "yagly": {"name": "Яглы-нон", "price": 125, "emoji": "🧈", "desc": "С маслом"}
}

# ===== ТАРИФЫ ПОДПИСКИ =====
SUBSCRIPTION_PLANS = {
    "daily": {"name": "📅 Ежедневно", "discount": 20, "days_between": 1},
    "every_other": {"name": "📆 Через день", "discount": 15, "days_between": 2},
    "weekdays": {"name": "🏢 Только будни", "discount": 10, "days_between": 1, "weekdays_only": True},
    "weekly": {"name": "📅 Раз в неделю", "discount": 5, "days_between": 7},
    "monthly": {"name": "📅 Раз в месяц", "discount": 0, "days_between": 30}
}

VOLUME_OPTIONS = [1, 2, 3, 5, 7, 10]

# ===== РЕАЛЬНЫЕ УЛИЦЫ ЛЕСОСИБИРСКА =====
# (на основе реальных данных города)
LESOSIBIRSK_STREETS = {
    "центральные": [
        "ленина", "кирова", "горького", "пушкина", "лермонтова", "маяковского",
        "советская", "октябрьская", "крупской", "чапаева", "фрунзе", "дзержинского",
        "карла маркса", "карла либкнехта", "радищева", "чернышевского", "добролюбова"
    ],
    "микрорайоны": [
        "южный", "северный", "строителей", "молодежная", "солнечная", "зеленая",
        "парковая", "садовая", "береговая", "набережная", "вокзальная", "привокзальная"
    ],
    "переулки": [
        "первомайский", "лесной", "речной", "школьный", "больничный", "почтовый"
    ],
    "проспекты": [
        "мира", "победы", "космонавтов", "комсомольский"
    ]
}

# Все улицы для быстрой проверки
ALL_STREETS = []
for streets in LESOSIBIRSK_STREETS.values():
    ALL_STREETS.extend(streets)

def normalize_street_name(name: str) -> str:
    """Нормализует название улицы для сравнения"""
    # Убираем "ул.", "проспект", "пр.", "переулок", "пер." и т.д.
    name = name.lower().strip()
    # Убираем окончания
    name = re.sub(r'(улица|ул|проспект|пр|переулок|пер|микрорайон|мкр)\.?\s*', '', name)
    # Убираем номера домов и корпусов
    name = re.sub(r'\s*\d+.*$', '', name)
    return name.strip()

def validate_lesosibirsk_address(address: str) -> dict:
    """
    Проверяет, принадлежит ли адрес Лесосибирску
    Возвращает: {"valid": bool, "normalized": str, "street": str, "error": str}
    """
    if not address or len(address) < 3:
        return {
            "valid": False,
            "normalized": None,
            "street": None,
            "error": "Адрес слишком короткий"
        }
    
    address_lower = address.lower().strip()
    normalized = normalize_street_name(address)
    
    # Проверка на наличие номера дома
    has_house = re.search(r'\d+', address_lower)
    if not has_house:
        return {
            "valid": False,
            "normalized": normalized,
            "street": None,
            "error": "Укажите номер дома (например: ул. Ленина, 15)"
        }
    
    # Проверяем, есть ли улица в списке
    found_street = None
    for street in ALL_STREETS:
        if street in normalized or normalized in street:
            found_street = street
            break
    
    if found_street:
        return {
            "valid": True,
            "normalized": found_street,
            "street": found_street,
            "error": None
        }
    else:
        # Создаем подсказку с похожими улицами
        suggestions = []
        for street in ALL_STREETS:
            if street[:3] in normalized or normalized[:3] in street:
                suggestions.append(street)
        
        suggestion_text = ""
        if suggestions:
            suggestion_text = f"\n\nВозможно, вы имели в виду: {', '.join(suggestions[:5])}"
        
        return {
            "valid": False,
            "normalized": normalized,
            "street": None,
            "error": f"Улица не найдена в Лесосибирске.{suggestion_text}\n\nСписок доступных улиц:\n" + ", ".join(ALL_STREETS[:20])
        }

# ===== ФУНКЦИЯ ДЛЯ ПАРСИНГА ВРЕМЕНИ =====
def parse_time_string(time_str: str):
    time_str = time_str.lower().strip().replace(" ", "")
    time_str = time_str.replace(".", ":").replace("-", ":").replace(",", ":")
    is_pm = "pm" in time_str or "p.m" in time_str
    is_am = "am" in time_str or "a.m" in time_str
    clean_time = re.sub(r'[ap]\.?m\.?', '', time_str).strip()
    try:
        if ":" in clean_time:
            parts = clean_time.split(":")
            hour = int(parts[0])
            minute = int(parts[1][:2]) if len(parts) > 1 else 0
        else:
            hour = int(clean_time)
            minute = 0
        if is_pm and hour != 12:
            hour += 12
        elif is_am and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            time_24 = f"{hour:02d}:{minute:02d}"
            display_hour = hour % 12
            if display_hour == 0:
                display_hour = 12
            ampm = "AM" if hour < 12 else "PM"
            time_12 = f"{display_hour}:{minute:02d} {ampm}"
            return {"time_24": time_24, "time_12": time_12, "valid": True}
    except:
        pass
    return {"valid": False}

# ===== КЛАВИАТУРЫ =====
def get_location_keyboard():
    builder = ReplyKeyboardBuilder()
    builder.row(KeyboardButton(text="📍 Отправить геолокацию", request_location=True))
    builder.row(KeyboardButton(text="✍️ Ввести адрес вручную"))
    builder.row(KeyboardButton(text="📋 Список улиц"))
    builder.row(KeyboardButton(text="⬅️ Назад"))
    return builder.as_markup(resize_keyboard=True)

def remove_keyboard():
    return ReplyKeyboardMarkup(keyboard=[], resize_keyboard=True)

def main_menu():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🛒 Заказать", callback_data="start_order"))
    builder.row(types.InlineKeyboardButton(text="📍 Адрес", callback_data="change_address"))
    builder.row(types.InlineKeyboardButton(text="⏰ Время", callback_data="change_time"))
    builder.row(types.InlineKeyboardButton(text="📋 Подписка", callback_data="subscription_menu"))
    builder.row(types.InlineKeyboardButton(text="👤 Профиль", callback_data="profile"))
    builder.row(types.InlineKeyboardButton(text="🎁 Промокод", callback_data="promo_menu"))
    return builder.as_markup()

def admin_menu():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats"))
    builder.row(types.InlineKeyboardButton(text="🥖 Задание на выпечку", callback_data="admin_baking"))
    builder.row(types.InlineKeyboardButton(text="🚚 Маршруты", callback_data="admin_routes"))
    builder.row(types.InlineKeyboardButton(text="📈 Excel отчет", callback_data="admin_excel"))
    builder.row(types.InlineKeyboardButton(text="🔔 Рассылка", callback_data="admin_broadcast"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    return builder.as_markup()

def catalog_menu():
    builder = InlineKeyboardBuilder()
    for key, item in CATALOG.items():
        builder.row(types.InlineKeyboardButton(text=f"{item['emoji']} {item['name']} — {item['price']} ₽", callback_data=f"product_{key}"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    return builder.as_markup()

def quantity_menu(product_key):
    builder = InlineKeyboardBuilder()
    for qty in [1, 2, 3, 5, 7, 10]:
        builder.row(types.InlineKeyboardButton(text=f"{qty} шт", callback_data=f"quantity_{product_key}_{qty}"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="catalog"))
    return builder.as_markup()

def subscription_plan_menu():
    builder = InlineKeyboardBuilder()
    for key, plan in SUBSCRIPTION_PLANS.items():
        builder.row(types.InlineKeyboardButton(text=f"{plan['name']} (скидка {plan['discount']}%)", callback_data=f"sub_plan_{key}"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    return builder.as_markup()

def subscription_product_menu(plan_key):
    builder = InlineKeyboardBuilder()
    for key, item in CATALOG.items():
        builder.row(types.InlineKeyboardButton(text=f"{item['emoji']} {item['name']}", callback_data=f"sub_product_{plan_key}_{key}"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="subscription_menu"))
    return builder.as_markup()

def subscription_volume_menu(plan_key, product_key):
    builder = InlineKeyboardBuilder()
    for vol in [1, 2, 3, 5, 7, 10]:
        builder.row(types.InlineKeyboardButton(text=f"{vol} шт/день", callback_data=f"sub_vol_{plan_key}_{product_key}_{vol}"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="subscription_menu"))
    return builder.as_markup()

def my_subscriptions_menu(user_id):
    builder = InlineKeyboardBuilder()
    subs = users_data.get(str(user_id), {}).get("subscriptions", [])
    for sub in subs:
        status = "⏸" if sub.get("paused") else "✅"
        builder.row(types.InlineKeyboardButton(text=f"{status} {sub['plan_name']} - {sub['bread_name']} ({sub['volume']} шт)", callback_data=f"sub_detail_{sub['id']}"))
    builder.row(types.InlineKeyboardButton(text="➕ Новая", callback_data="subscription_menu"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    return builder.as_markup()

def subscription_detail_menu(sub_id, is_paused):
    builder = InlineKeyboardBuilder()
    pause_text = "▶️ Возобновить" if is_paused else "⏸ Приостановить"
    builder.row(types.InlineKeyboardButton(text=pause_text, callback_data=f"sub_toggle_{sub_id}"))
    builder.row(types.InlineKeyboardButton(text="📅 Календарь", callback_data=f"sub_calendar_{sub_id}"))
    builder.row(types.InlineKeyboardButton(text="❌ Отменить", callback_data=f"sub_cancel_{sub_id}"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="my_subscriptions"))
    return builder.as_markup()

def promo_keyboard():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🎫 Ввести промокод", callback_data="enter_promo"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    return builder.as_markup()

def streets_list_keyboard():
    """Клавиатура со списком улиц по категориям"""
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🏛️ Центральные улицы", callback_data="streets_central"))
    builder.row(types.InlineKeyboardButton(text="🏘️ Микрорайоны", callback_data="streets_mkr"))
    builder.row(types.InlineKeyboardButton(text="🛤️ Переулки", callback_data="streets_per"))
    builder.row(types.InlineKeyboardButton(text="🛣️ Проспекты", callback_data="streets_pr"))
    builder.row(types.InlineKeyboardButton(text="📋 Все улицы", callback_data="streets_all"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="change_address"))
    return builder.as_markup()

# ===== ФАЙЛ ДАННЫХ =====
DATA_FILE = "users_data.json"

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                for user_id, user_data in data.items():
                    if "delivery_time_12" not in user_data:
                        user_data["delivery_time_12"] = "5:00 AM"
                    if "delivery_time_24" not in user_data:
                        user_data["delivery_time_24"] = "05:00"
                    if "address" not in user_data:
                        user_data["address"] = ""
                    if "latitude" not in user_data:
                        user_data["latitude"] = None
                    if "longitude" not in user_data:
                        user_data["longitude"] = None
                    if "bonus" not in user_data:
                        user_data["bonus"] = 0
                    if "orders" not in user_data:
                        user_data["orders"] = []
                    if "subscriptions" not in user_data:
                        user_data["subscriptions"] = []
                return data
        except:
            return {}
    return {}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

users_data = load_data()

def is_admin(user_id):
    return user_id in ADMIN_IDS

def calculate_next_delivery(plan_key, start_date=None):
    if start_date is None:
        start_date = datetime.now()
    plan = SUBSCRIPTION_PLANS[plan_key]
    next_date = start_date + timedelta(days=plan["days_between"])
    if plan.get("weekdays_only"):
        while next_date.weekday() >= 5:
            next_date += timedelta(days=1)
    return next_date

def get_statistics():
    total_users = len(users_data)
    total_orders = sum(len(u.get("orders", [])) for u in users_data.values())
    total_revenue = sum(o.get("total", 0) for u in users_data.values() for o in u.get("orders", []))
    active_subs = sum(1 for u in users_data.values() for s in u.get("subscriptions", []) if not s.get("paused"))
    return {
        "total_users": total_users,
        "total_orders": total_orders,
        "total_revenue": total_revenue,
        "active_subs": active_subs
    }

# ===== ОСНОВНЫЕ ОБРАБОТЧИКИ =====
@dp.message(Command("start"))
async def start(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    if user_id not in users_data:
        users_data[user_id] = {
            "id": user_id,
            "name": message.from_user.full_name,
            "username": message.from_user.username or "",
            "address": "",
            "latitude": None,
            "longitude": None,
            "delivery_time_12": "5:00 AM",
            "delivery_time_24": "05:00",
            "bonus": 0,
            "orders": [],
            "subscriptions": [],
            "joined": datetime.now().strftime("%d.%m.%Y %H:%M")
        }
        save_data(users_data)
    
    await state.clear()
    await message.answer(
        f"🥖 <b>Доставка свежего хлеба в Лесосибирске!</b>\n\n"
        f"🍞 12 видов выпечки\n✅ Бесплатная доставка\n✅ Оплата при получении\n\n"
        f"⏰ Время: {users_data[user_id]['delivery_time_12']}\n"
        f"📍 Адрес: {users_data[user_id]['address'] or 'Не указан'}\n\n"
        f"🔥 Подписка - скидка до 20%\n\n"
        f"📋 Доступные улицы: {', '.join(ALL_STREETS[:15])}...",
        parse_mode="HTML", reply_markup=main_menu()
    )

# ===== ПОКАЗ СПИСКА УЛИЦ =====
@dp.message(AddressStates.waiting_for_address_input, F.text == "📋 Список улиц")
async def show_streets_list(message: types.Message, state: FSMContext):
    await message.answer(
        "📋 <b>Улицы Лесосибирска</b>\n\n"
        "Выберите категорию для просмотра:",
        parse_mode="HTML", reply_markup=streets_list_keyboard()
    )

@dp.callback_query(F.data.startswith("streets_"))
async def show_streets_by_category(callback: types.CallbackQuery):
    category = callback.data.split("_")[1]
    
    if category == "central":
        streets = LESOSIBIRSK_STREETS["центральные"]
        title = "🏛️ Центральные улицы"
    elif category == "mkr":
        streets = LESOSIBIRSK_STREETS["микрорайоны"]
        title = "🏘️ Микрорайоны"
    elif category == "per":
        streets = LESOSIBIRSK_STREETS["переулки"]
        title = "🛤️ Переулки"
    elif category == "pr":
        streets = LESOSIBIRSK_STREETS["проспекты"]
        title = "🛣️ Проспекты"
    else:
        all_streets = []
        for cat, streets_list in LESOSIBIRSK_STREETS.items():
            all_streets.extend(streets_list)
        streets = all_streets
        title = "📋 Все улицы Лесосибирска"
    
    text = f"<b>{title}</b>\n\n" + "\n".join([f"• {s.title()}" for s in streets[:25]])
    if len(streets) > 25:
        text += f"\n\n...и ещё {len(streets) - 25} улиц"
    
    text += "\n\n📍 Введите адрес в формате: <b>улица, номер дома</b>\nПример: Ленина, 15"
    
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=streets_list_keyboard())

# ===== АДРЕС (С ГЕОЛОКАЦИЕЙ И ПРОВЕРКОЙ) =====
@dp.callback_query(F.data == "change_address")
async def change_address(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.delete()
    await callback.message.answer(
        "📍 <b>Укажите адрес доставки в Лесосибирске</b>\n\n"
        "• <b>Отправьте геолокацию</b> (рекомендуется, самый точный способ)\n"
        "• <b>Введите адрес вручную</b> (будет проверен по списку улиц)\n"
        "• <b>Посмотреть список улиц</b>\n\n"
        "⚠️ Адрес будет проверен! Дом без улицы не примем.",
        parse_mode="HTML", reply_markup=get_location_keyboard()
    )
    await state.set_state(AddressStates.waiting_for_address_input)

@dp.message(AddressStates.waiting_for_address_input, F.location)
async def process_location(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    lat = message.location.latitude
    lon = message.location.longitude
    maps_link = f"https://maps.google.com/?q={lat},{lon}"
    
    users_data[user_id]["latitude"] = lat
    users_data[user_id]["longitude"] = lon
    users_data[user_id]["address"] = f"📍 Геолокация: {lat}, {lon}"
    save_data(users_data)
    
    # Отправляем админу
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_location(admin_id, latitude=lat, longitude=lon)
            await bot.send_message(admin_id, 
                f"📍 <b>Новый адрес (геолокация)!</b>\n👤 {users_data[user_id]['name']}\n🆔 {user_id}\n🗺️ <a href='{maps_link}'>Открыть карту</a>",
                parse_mode="HTML")
        except:
            pass
    
    await message.answer("✅ Адрес сохранён!", reply_markup=remove_keyboard())
    await message.answer(
        f"📍 Адрес сохранён по геолокации\n⏰ Время: {users_data[user_id]['delivery_time_12']}\n\nТеперь можно заказывать!",
        reply_markup=main_menu()
    )
    await state.clear()

@dp.message(AddressStates.waiting_for_address_input, F.text == "✍️ Ввести адрес вручную")
async def process_manual_button(message: types.Message, state: FSMContext):
    await message.answer(
        "📝 <b>Введите адрес в Лесосибирске вручную</b>\n\n"
        "Формат: <b>улица, номер дома</b>\n\n"
        "Примеры:\n"
        "• Ленина, 15\n"
        "• Южный микрорайон, 10\n"
        "• Мира, 25\n\n"
        "📍 <b>Или отправьте геолокацию</b> — это проще и точнее!",
        parse_mode="HTML", reply_markup=remove_keyboard()
    )

@dp.message(AddressStates.waiting_for_address_input, F.text == "📋 Список улиц")
async def handle_streets_from_state(message: types.Message, state: FSMContext):
    await show_streets_list(message, state)

@dp.message(AddressStates.waiting_for_address_input, F.text == "⬅️ Назад")
async def process_address_back(message: types.Message, state: FSMContext):
    await message.answer("🥖 Главное меню", reply_markup=main_menu())
    await state.clear()

@dp.message(AddressStates.waiting_for_address_input, F.text)
async def process_address_text(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    address = message.text.strip()
    
    # Проверяем адрес
    result = validate_lesosibirsk_address(address)
    
    if result["valid"]:
        # Адрес существует в Лесосибирске!
        full_address = f"{result['street'].title()}, {address.split(',')[-1].strip() if ',' in address else address}"
        users_data[user_id]["address"] = full_address
        users_data[user_id]["latitude"] = None
        users_data[user_id]["longitude"] = None
        save_data(users_data)
        
        # Отправляем админу
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(admin_id, 
                    f"✅ <b>Новый адрес (проверен)!</b>\n👤 {users_data[user_id]['name']}\n🆔 {user_id}\n📝 {full_address}",
                    parse_mode="HTML")
            except:
                pass
        
        await message.answer(
            f"✅ <b>Адрес подтверждён!</b>\n\n"
            f"📍 {full_address}\n"
            f"⏰ Время: {users_data[user_id]['delivery_time_12']}\n\n"
            f"Теперь можно заказывать!",
            parse_mode="HTML", reply_markup=main_menu()
        )
        await state.clear()
    else:
        # Адрес не найден
        await message.answer(
            f"❌ <b>Адрес не найден в Лесосибирске!</b>\n\n"
            f"Вы ввели: <code>{address}</code>\n\n"
            f"❌ {result['error']}\n\n"
            f"💡 <b>Советы:</b>\n"
            f"• Используйте формат: улица, номер дома\n"
            f"• Нажмите «📋 Список улиц» для просмотра доступных улиц\n"
            f"• <b>Отправьте геолокацию</b> — это самый надёжный способ!",
            parse_mode="HTML"
        )

# ===== ВРЕМЯ =====
@dp.callback_query(F.data == "change_time")
async def change_time(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        "⏰ <b>Введите время доставки</b>\n\n"
        "Примеры:\n• 14:30\n• 2:30 PM\n• 2pm\n• 8:00 AM",
        parse_mode="HTML"
    )
    await state.set_state(TimeStates.waiting_for_time_input)

@dp.message(TimeStates.waiting_for_time_input)
async def process_time_input(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    parsed = parse_time_string(message.text)
    
    if parsed["valid"]:
        users_data[user_id]["delivery_time_24"] = parsed["time_24"]
        users_data[user_id]["delivery_time_12"] = parsed["time_12"]
        save_data(users_data)
        await message.answer(f"✅ Время изменено: {parsed['time_12']}", reply_markup=main_menu())
        await state.clear()
    else:
        await message.answer("❌ Не распознано. Попробуйте: 14:30 или 2:30 PM")

# ===== ЗАКАЗ =====
temp_order = {}

@dp.callback_query(F.data == "start_order")
async def start_order(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    
    if not users_data[user_id].get("address"):
        await callback.message.edit_text(
            "❌ <b>Сначала укажите адрес доставки!</b>\n\n"
            "Нажмите «📍 Адрес» в главном меню",
            parse_mode="HTML", reply_markup=main_menu()
        )
        return
    
    temp_order[user_id] = {}
    await callback.message.edit_text("🥖 <b>Выберите хлеб:</b>", parse_mode="HTML", reply_markup=catalog_menu())

@dp.callback_query(F.data.startswith("product_"))
async def select_product(callback: types.CallbackQuery):
    product_key = callback.data.split("_")[1]
    user_id = str(callback.from_user.id)
    temp_order[user_id]["product_key"] = product_key
    temp_order[user_id]["product_name"] = CATALOG[product_key]["name"]
    temp_order[user_id]["product_price"] = CATALOG[product_key]["price"]
    
    await callback.message.edit_text(
        f"📦 <b>Выберите количество:</b>\n\n{CATALOG[product_key]['emoji']} {CATALOG[product_key]['name']} — {CATALOG[product_key]['price']} ₽",
        parse_mode="HTML", reply_markup=quantity_menu(product_key)
    )

@dp.callback_query(F.data.startswith("quantity_"))
async def select_quantity(callback: types.CallbackQuery):
    _, product_key, qty = callback.data.split("_")
    qty = int(qty)
    user_id = str(callback.from_user.id)
    temp_order[user_id]["quantity"] = qty
    temp_order[user_id]["total"] = temp_order[user_id]["product_price"] * qty
    
    delivery_time = users_data[user_id].get("delivery_time_12", "5:00 AM")
    delivery_date = (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y")
    address = users_data[user_id].get("address", "Не указан")
    
    await callback.message.edit_text(
        f"🛒 <b>Ваш заказ:</b>\n\n"
        f"🥖 {temp_order[user_id]['product_name']} — {qty} шт\n"
        f"💰 Сумма: {temp_order[user_id]['total']} ₽\n"
        f"🚚 Доставка: {delivery_date} в {delivery_time}\n"
        f"📍 Адрес: {address[:50]}\n\n"
        f"✅ Подтверждаете?",
        parse_mode="HTML",
        reply_markup=InlineKeyboardBuilder()
        .row(types.InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_order"))
        .row(types.InlineKeyboardButton(text="🔙 Назад в каталог", callback_data="catalog"))
        .as_markup()
    )

@dp.callback_query(F.data == "confirm_order")
async def confirm_order(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    
    if user_id not in temp_order:
        await callback.message.edit_text("❌ Ошибка. Начните заказ заново.", reply_markup=main_menu())
        return
    
    order_data = temp_order[user_id]
    user = users_data[user_id]
    
    order_id = len(user.get("orders", [])) + 1
    order = {
        "id": order_id,
        "product": order_data["product_name"],
        "quantity": order_data["quantity"],
        "total": order_data["total"],
        "status": "confirmed",
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "delivery_date": (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y"),
        "delivery_time": user.get("delivery_time_12", "5:00 AM"),
        "address": user.get("address", "Не указан"),
        "latitude": user.get("latitude"),
        "longitude": user.get("longitude")
    }
    
    user.setdefault("orders", []).append(order)
    save_data(users_data)
    
    # Отправляем админу
    for admin_id in ADMIN_IDS:
        try:
            text = f"🛒 <b>НОВЫЙ ЗАКАЗ #{order_id}</b>\n👤 {user['name']}\n📦 {order['product']} - {order['quantity']} шт\n💰 {order['total']} ₽\n⏰ {order['delivery_time']}\n📍 {order['address'][:50]}"
            await bot.send_message(admin_id, text, parse_mode="HTML")
            if user.get("latitude") and user.get("longitude"):
                await bot.send_location(admin_id, latitude=user["latitude"], longitude=user["longitude"])
        except:
            pass
    
    del temp_order[user_id]
    
    await callback.message.edit_text(
        f"✅ <b>Заказ #{order_id} оформлен!</b>\n\n"
        f"🚚 Доставка {order['delivery_date']} в {order['delivery_time']}\n"
        f"💳 Оплата при получении\n\n"
        f"🔥 Спасибо за заказ!",
        parse_mode="HTML", reply_markup=main_menu()
    )

@dp.callback_query(F.data == "catalog")
async def back_to_catalog(callback: types.CallbackQuery):
    await callback.message.edit_text("🥖 <b>Выберите хлеб:</b>", parse_mode="HTML", reply_markup=catalog_menu())

# ===== ПОДПИСКИ =====
@dp.callback_query(F.data == "subscription_menu")
async def subscription_menu(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "📋 <b>Подписка на хлеб</b>\n\nЧем чаще - тем больше скидка!\n\nВыберите частоту:",
        parse_mode="HTML", reply_markup=subscription_plan_menu()
    )

@dp.callback_query(F.data.startswith("sub_plan_"))
async def sub_select_plan(callback: types.CallbackQuery):
    plan_key = callback.data.split("_")[2]
    user_id = str(callback.from_user.id)
    users_data.setdefault(user_id, {}).setdefault("temp", {})["plan"] = plan_key
    save_data(users_data)
    await callback.message.edit_text("🥖 Выберите хлеб:", reply_markup=subscription_product_menu(plan_key))

@dp.callback_query(F.data.startswith("sub_product_"))
async def sub_select_product(callback: types.CallbackQuery):
    _, _, plan_key, product_key = callback.data.split("_")
    user_id = str(callback.from_user.id)
    users_data[user_id]["temp"]["product"] = product_key
    save_data(users_data)
    await callback.message.edit_text("📦 Количество на доставку:", reply_markup=subscription_volume_menu(plan_key, product_key))

@dp.callback_query(F.data.startswith("sub_vol_"))
async def sub_create(callback: types.CallbackQuery):
    _, _, plan_key, product_key, volume = callback.data.split("_")
    volume = int(volume)
    user_id = str(callback.from_user.id)
    user = users_data[user_id]
    product = CATALOG[product_key]
    plan = SUBSCRIPTION_PLANS[plan_key]
    
    if not user.get("address"):
        await callback.message.edit_text("❌ Сначала укажите адрес!", reply_markup=main_menu())
        return
    
    price = round(product["price"] * volume * (100 - plan["discount"]) / 100)
    sub_id = len(user.get("subscriptions", [])) + 1
    next_delivery = calculate_next_delivery(plan_key)
    
    sub = {
        "id": sub_id,
        "plan_key": plan_key,
        "plan_name": plan["name"],
        "bread_name": product["name"],
        "volume": volume,
        "price_per_delivery": price,
        "discount": plan["discount"],
        "start_date": datetime.now().isoformat(),
        "next_delivery": next_delivery.isoformat(),
        "delivery_time": user.get("delivery_time_12", "5:00 AM"),
        "address": user["address"],
        "latitude": user.get("latitude"),
        "longitude": user.get("longitude"),
        "paused": False
    }
    
    user.setdefault("subscriptions", []).append(sub)
    user.pop("temp", None)
    save_data(users_data)
    
    await callback.message.edit_text(
        f"✅ <b>Подписка #{sub_id} оформлена!</b>\n\n"
        f"🥖 {product['name']} — {volume} шт\n"
        f"📅 {plan['name']} (скидка {plan['discount']}%)\n"
        f"💰 {price} ₽/доставка\n"
        f"🚚 Первая доставка: {next_delivery.strftime('%d.%m.%Y')} в {user['delivery_time_12']}",
        parse_mode="HTML", reply_markup=main_menu()
    )

@dp.callback_query(F.data == "my_subscriptions")
async def my_subscriptions(callback: types.CallbackQuery):
    subs = users_data.get(str(callback.from_user.id), {}).get("subscriptions", [])
    if subs:
        text = "📋 <b>Ваши подписки</b>\n\n"
        for s in subs:
            status = "✅" if not s.get("paused") else "⏸"
            text += f"{status} #{s['id']}: {s['bread_name']} - {s['volume']} шт - {s['delivery_time']}\n"
    else:
        text = "📋 У вас нет активных подписок"
    
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=my_subscriptions_menu(callback.from_user.id))

@dp.callback_query(F.data.startswith("sub_detail_"))
async def sub_detail(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    sub = next((s for s in users_data.get(str(callback.from_user.id), {}).get("subscriptions", []) if s["id"] == sub_id), None)
    if sub:
        next_date = datetime.fromisoformat(sub["next_delivery"]).strftime("%d.%m.%Y")
        await callback.message.edit_text(
            f"📋 <b>Подписка #{sub_id}</b>\n\n"
            f"🥖 {sub['bread_name']} — {sub['volume']} шт\n"
            f"💰 {sub['price_per_delivery']} ₽\n"
            f"⏰ Время: {sub['delivery_time']}\n"
            f"🚚 Следующая: {next_date}",
            parse_mode="HTML", reply_markup=subscription_detail_menu(sub_id, sub.get("paused", False))
        )

@dp.callback_query(F.data.startswith("sub_toggle_"))
async def sub_toggle(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    for sub in users_data.get(str(callback.from_user.id), {}).get("subscriptions", []):
        if sub["id"] == sub_id:
            sub["paused"] = not sub.get("paused", False)
            save_data(users_data)
            await callback.answer("Статус изменён")
            break
    await sub_detail(callback)

@dp.callback_query(F.data.startswith("sub_calendar_"))
async def sub_calendar(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    for sub in users_data.get(str(callback.from_user.id), {}).get("subscriptions", []):
        if sub["id"] == sub_id:
            dates = []
            d = datetime.fromisoformat(sub["next_delivery"])
            for _ in range(10):
                dates.append(d.strftime("%d.%m.%Y"))
                d = calculate_next_delivery(sub["plan_key"], d)
            await callback.message.edit_text(
                "📅 <b>Календарь доставок</b>\n\n" + "\n".join(f"{i+1}. {date}" for i, date in enumerate(dates)),
                parse_mode="HTML", reply_markup=subscription_detail_menu(sub_id, sub.get("paused", False))
            )
            return

@dp.callback_query(F.data.startswith("sub_cancel_"))
async def sub_cancel(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    user_id = str(callback.from_user.id)
    users_data[user_id]["subscriptions"] = [s for s in users_data[user_id].get("subscriptions", []) if s["id"] != sub_id]
    save_data(users_data)
    await callback.answer("Подписка отменена")
    await my_subscriptions(callback)

# ===== ПРОМОКОДЫ =====
@dp.callback_query(F.data == "promo_menu")
async def promo_menu(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "🎫 <b>Промокоды</b>\n\n"
        "Введите промокод:\n"
        "• <code>ХЛЕБ2024</code> - 50 бонусов",
        parse_mode="HTML", reply_markup=promo_keyboard()
    )

@dp.callback_query(F.data == "enter_promo")
async def enter_promo(callback: types.CallbackQuery, state: FSMContext):
    await callback.message.edit_text("📝 Напишите промокод в чат:")
    await state.set_state(OrderStates.waiting_for_promo)

@dp.message(OrderStates.waiting_for_promo)
async def apply_promo(message: types.Message, state: FSMContext):
    promo = message.text.upper()
    user_id = str(message.from_user.id)
    
    if promo == "ХЛЕБ2024":
        users_data[user_id]["bonus"] = users_data[user_id].get("bonus", 0) + 50
        save_data(users_data)
        await message.answer("✅ Промокод активирован! +50 бонусов", reply_markup=main_menu())
    else:
        await message.answer("❌ Неверный промокод", reply_markup=main_menu())
    
    await state.clear()

# ===== ПРОФИЛЬ =====
@dp.callback_query(F.data == "profile")
async def profile(callback: types.CallbackQuery):
    u = users_data.get(str(callback.from_user.id), {})
    orders = u.get("orders", [])
    subs = u.get("subscriptions", [])
    
    await callback.message.edit_text(
        f"👤 <b>Личный кабинет</b>\n\n"
        f"👋 {u.get('name')}\n"
        f"📍 Адрес: {u.get('address', 'Не указан')[:50]}\n"
        f"⏰ Время: {u.get('delivery_time_12')}\n\n"
        f"📦 Заказов: {len(orders)}\n"
        f"💰 Потрачено: {sum(o['total'] for o in orders)} ₽\n"
        f"📋 Подписок: {len(subs)}\n"
        f"🎁 Бонусов: {u.get('bonus', 0)} ₽",
        parse_mode="HTML", reply_markup=main_menu()
    )

@dp.callback_query(F.data == "main_menu")
async def back_to_main(callback: types.CallbackQuery):
    await callback.message.edit_text("🥖 <b>Главное меню</b>", parse_mode="HTML", reply_markup=main_menu())

# ===== АДМИН-ПАНЕЛЬ =====
@dp.message(Command("admin"))
async def admin_panel(message: types.Message):
    if is_admin(message.from_user.id):
        await message.answer("🔐 <b>Админ-панель</b>", parse_mode="HTML", reply_markup=admin_menu())
    else:
        await message.answer("⛔ Доступ запрещён")

@dp.callback_query(F.data == "admin_stats")
async def admin_stats(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    s = get_statistics()
    await callback.message.edit_text(
        f"📊 <b>Статистика</b>\n\n"
        f"👥 Пользователей: {s['total_users']}\n"
        f"📦 Заказов: {s['total_orders']}\n"
        f"💰 Выручка: {s['total_revenue']} ₽\n"
        f"📋 Активных подписок: {s['active_subs']}",
        parse_mode="HTML", reply_markup=admin_menu()
    )

@dp.callback_query(F.data == "admin_baking")
async def admin_baking(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y")
    items = []
    total = 0
    
    for u in users_data.values():
        for o in u.get("orders", []):
            if o.get("delivery_date") == tomorrow:
                items.append(f"• {o['product']} — {o['quantity']} шт — {o.get('delivery_time', '5:00 AM')}")
                total += o['quantity']
        for s in u.get("subscriptions", []):
            if not s.get("paused") and s.get("next_delivery"):
                if datetime.fromisoformat(s["next_delivery"]).strftime("%d.%m.%Y") == tomorrow:
                    items.append(f"• {s['bread_name']} (подп) — {s['volume']} шт — {s.get('delivery_time', '5:00 AM')}")
                    total += s['volume']
    
    text = f"🥖 <b>Задание на выпечку</b>\n📅 {tomorrow}\n📊 Всего: {total} шт\n\n"
    if items:
        text += "\n".join(items[:20])
    else:
        text += "Заказов на завтра нет"
    
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_routes")
async def admin_routes(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y")
    routes = []
    
    for u in users_data.values():
        for o in u.get("orders", []):
            if o.get("delivery_date") == tomorrow:
                addr = o.get("address", u.get("address", "?"))
                routes.append(f"📍 {addr[:50]} — {o['product']} — {o['quantity']} шт — {o.get('delivery_time', '5:00 AM')}")
        for s in u.get("subscriptions", []):
            if not s.get("paused") and s.get("next_delivery"):
                if datetime.fromisoformat(s["next_delivery"]).strftime("%d.%m.%Y") == tomorrow:
                    addr = s.get("address", u.get("address", "?"))
                    routes.append(f"📍 {addr[:50]} — {s['bread_name']} (подп) — {s['volume']} шт — {s.get('delivery_time', '5:00 AM')}")
    
    text = f"🚚 <b>Маршрутные листы</b>\n📅 {tomorrow}\n\n"
    if routes:
        text += "\n".join(routes[:25])
    else:
        text += "Заказов нет"
    
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_excel")
async def admin_excel(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    
    await callback.message.edit_text("📈 Генерация отчета...")
    
    from io import BytesIO
    from openpyxl import Workbook
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Заказы Лесосибирск"
    
    headers = ["ID", "Пользователь", "Товар", "Кол-во", "Сумма", "Дата", "Время", "Адрес", "Геолокация"]
    for c, h in enumerate(headers, 1):
        ws.cell(row=1, column=c, value=h)
    
    row = 2
    for uid, u in users_data.items():
        for o in u.get("orders", []):
            ws.cell(row=row, column=1, value=o.get("id"))
            ws.cell(row=row, column=2, value=u.get("name", "")[:20])
            ws.cell(row=row, column=3, value=o.get("product"))
            ws.cell(row=row, column=4, value=o.get("quantity"))
            ws.cell(row=row, column=5, value=o.get("total"))
            ws.cell(row=row, column=6, value=o.get("delivery_date"))
            ws.cell(row=row, column=7, value=o.get("delivery_time"))
            ws.cell(row=row, column=8, value=u.get("address", "")[:50])
            if u.get("latitude") and u.get("longitude"):
                ws.cell(row=row, column=9, value=f"{u['latitude']}, {u['longitude']}")
            row += 1
    
    output = BytesIO()
    wb.save(output)
    output.seek(0)
    await bot.send_document(callback.from_user.id, types.BufferedInputFile(output.read(), filename=f"lesosibirsk_orders_{datetime.now().strftime('%Y%m%d')}.xlsx"))
    await callback.message.edit_text("✅ Отчет отправлен!", reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_start(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    await callback.message.edit_text("📢 Введите текст рассылки (HTML поддерживается):")
    global waiting_for_broadcast
    waiting_for_broadcast = callback.from_user.id

@dp.callback_query(F.data == "admin_menu")
async def admin_menu_back(callback: types.CallbackQuery):
    if is_admin(callback.from_user.id):
        await callback.message.edit_text("🔐 Админ-панель", reply_markup=admin_menu())

waiting_for_broadcast = None

@dp.message(lambda m: hasattr(globals(), 'waiting_for_broadcast') and m.from_user.id == waiting_for_broadcast)
async def do_broadcast(message: types.Message):
    global waiting_for_broadcast
    await message.answer("📢 Начинаю рассылку...")
    success = 0
    for user_id in users_data.keys():
        try:
            await bot.send_message(int(user_id), message.text, parse_mode="HTML")
            success += 1
            await asyncio.sleep(0.05)
        except:
            pass
    await message.answer(f"✅ Рассылка завершена!\n📨 Доставлено: {success}")
    waiting_for_broadcast = None

# ===== ЗАПУСК =====
async def main():
    print("=" * 60)
    print("🥖 ДОСТАВКА ХЛЕБА - ЛЕСОСИБИРСК 🥖")
    print("=" * 60)
    print("\n✅ ЛОКАЛЬНАЯ ПРОВЕРКА АДРЕСОВ (по списку реальных улиц)")
    print("✅ Кнопка «Список улиц» с категориями")
    print("✅ Отправка геолокации в 1 клик")
    print("✅ 12 видов выпечки")
    print("✅ Подписки со скидкой до 20%")
    print("✅ Промокоды и бонусы")
    print("✅ Админ-панель")
    print("✅ Excel отчеты")
    print("\n🚀 Бот запущен!")
    print("=" * 60)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())