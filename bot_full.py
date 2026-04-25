import asyncio
import os
import logging
import json
from datetime import datetime, timedelta
from io import BytesIO
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.bot import DefaultBotProperties

# ===== НАСТРОЙКИ =====
TOKEN = os.environ.get("TOKEN", "8671142052:AAE3wWkbgRjv_0WemQTGKPpBg0cVL-8PQhs")
ADMIN_IDS = [6265502445]  # ДОБАВЬТЕ ВАШ TELEGRAM ID СЮДА, например [123456789]
bot = Bot(token=TOKEN, default=DefaultBotProperties())
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)

# ===== НАСТРОЙКИ ОПЛАТЫ СБП =====
# ЗАМЕНИТЕ ЭТУ ССЫЛКУ НА ВАШУ РЕАЛЬНУЮ ССЫЛКУ СБП
# Как получить: в приложении банка (Сбер, Тинькофф, ВТБ и др.) 
# сгенерируйте ссылку на оплату по СБП
SBP_PAYMENT_LINK = "https://www.tbank.ru/cf/5xyobTRgzYL"  # ЗАМЕНИТЕ!

def create_payment_link(amount: int, order_id: int) -> str:
    """Создаёт ссылку для оплаты по СБП"""
    # Для большинства банков работает такой формат
    return f"{SBP_PAYMENT_LINK}?amount={amount}.00&comment=Заказ%20№{order_id}"

# ===== РАСШИРЕННЫЙ КАТАЛОГ ХЛЕБА =====
CATALOG = {
    "obi": {"name": "Оби-нон", "price": 65, "desc": "Классическая узбекская лепешка", "emoji": "🍞"},
    "patyr": {"name": "Патыр", "price": 150, "desc": "Сдобная праздничная лепешка", "emoji": "🥨"},
    "gijda": {"name": "Гиджа", "price": 100, "desc": "Пышная лепешка с корочкой", "emoji": "🥖"},
    "lochira": {"name": "Лочира", "price": 120, "desc": "Тонкая сдобная лепешка", "emoji": "🫓"},
    "kulcha": {"name": "Кульча", "price": 80, "desc": "Маленькая лепешка к чаю", "emoji": "🍪"},
    "samosai": {"name": "Самоса", "price": 90, "desc": "Лепешка с начинкой", "emoji": "🥟"},
    "tandyr": {"name": "Тандыр-нон", "price": 110, "desc": "Тандырная лепешка", "emoji": "🔥"},
    "zuvon": {"name": "Зувон", "price": 130, "desc": "Лепешка с сыром и зеленью", "emoji": "🧀"},
    "kattama": {"name": "Каттама", "price": 140, "desc": "Слоёная лепешка с маслом", "emoji": "🥐"},
    "samsa": {"name": "Самса мясная", "price": 60, "desc": "Самса с мясом", "emoji": "🥮"},
    "shirman": {"name": "Ширман", "price": 95, "desc": "Тонкая лепешка с кунжутом", "emoji": "🥠"},
    "yagly": {"name": "Яглы-нон", "price": 125, "desc": "Лепешка с маслом", "emoji": "🧈"}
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

# ===== ФАЙЛ ДЛЯ СОХРАНЕНИЯ ДАННЫХ =====
DATA_FILE = "users_data.json"

def load_data():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return {}
    return {}

def save_data(data):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

users_data = load_data()

# ===== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ =====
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
    return next_date.replace(hour=5, minute=0, second=0, microsecond=0)

def get_statistics():
    total_users = len(users_data)
    active_users = len([u for u in users_data.values() if u.get("orders")])
    total_orders = sum(len(u.get("orders", [])) for u in users_data.values())
    total_revenue = sum(o.get("total", 0) for u in users_data.values() for o in u.get("orders", []) if o.get("status") == "confirmed")
    total_subscriptions = sum(len(u.get("subscriptions", [])) for u in users_data.values())
    active_subscriptions = sum(1 for u in users_data.values() for s in u.get("subscriptions", []) if not s.get("paused"))
    users_with_subscription = sum(1 for u in users_data.values() if u.get("subscriptions"))
    avg_check = round(total_revenue / total_orders) if total_orders else 0
    conversion = round(users_with_subscription / total_users * 100) if total_users else 0
    return {
        "total_users": total_users, "active_users": active_users,
        "total_orders": total_orders, "total_revenue": total_revenue,
        "total_subscriptions": total_subscriptions, "active_subscriptions": active_subscriptions,
        "users_with_subscription": users_with_subscription,
        "avg_check": avg_check, "subscription_conversion": conversion
    }

async def send_notification_to_all(text):
    success, fail = 0, 0
    for user_id in users_data.keys():
        try:
            await bot.send_message(int(user_id), text, parse_mode="HTML")
            success += 1
            await asyncio.sleep(0.05)
        except:
            fail += 1
    return success, fail

# ===== КЛАВИАТУРЫ =====
def main_menu():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🛒 Разовый заказ", callback_data="catalog"))
    builder.row(types.InlineKeyboardButton(text="📋 Подписка", callback_data="subscription_menu"))
    builder.row(types.InlineKeyboardButton(text="📋 Мои подписки", callback_data="my_subscriptions"))
    builder.row(types.InlineKeyboardButton(text="👤 Профиль", callback_data="profile"))
    builder.row(types.InlineKeyboardButton(text="🎁 Пригласить друга", callback_data="referral"))
    builder.row(types.InlineKeyboardButton(text="📢 Новости", callback_data="news"))
    return builder.as_markup()

def admin_menu():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats"))
    builder.row(types.InlineKeyboardButton(text="📈 Excel отчет", callback_data="admin_excel"))
    builder.row(types.InlineKeyboardButton(text="🔔 Рассылка", callback_data="admin_broadcast"))
    builder.row(types.InlineKeyboardButton(text="🥖 Задание на выпечку", callback_data="admin_baking"))
    builder.row(types.InlineKeyboardButton(text="💰 Изменить цену", callback_data="admin_price"))
    builder.row(types.InlineKeyboardButton(text="💳 Подтвердить оплаты", callback_data="admin_payments"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    return builder.as_markup()

def catalog_menu():
    builder = InlineKeyboardBuilder()
    for key, item in CATALOG.items():
        builder.row(types.InlineKeyboardButton(
            text=f"{item['emoji']} {item['name']} — {item['price']} ₽",
            callback_data=f"product_{key}"
        ))
    builder.row(types.InlineKeyboardButton(text="⬅️ Главное меню", callback_data="main_menu"))
    return builder.as_markup()

def quantity_menu(product_key):
    builder = InlineKeyboardBuilder()
    for qty in VOLUME_OPTIONS:
        builder.row(types.InlineKeyboardButton(text=f"{qty} шт", callback_data=f"order_{product_key}_{qty}"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="catalog"))
    return builder.as_markup()

def subscription_plan_menu():
    builder = InlineKeyboardBuilder()
    for key, plan in SUBSCRIPTION_PLANS.items():
        builder.row(types.InlineKeyboardButton(
            text=f"{plan['name']} (скидка {plan['discount']}%)",
            callback_data=f"sub_plan_{key}"
        ))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
    return builder.as_markup()

def subscription_product_menu(plan_key):
    builder = InlineKeyboardBuilder()
    for key, item in CATALOG.items():
        builder.row(types.InlineKeyboardButton(
            text=f"{item['emoji']} {item['name']}",
            callback_data=f"sub_product_{plan_key}_{key}"
        ))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="subscription_menu"))
    return builder.as_markup()

def subscription_volume_menu(plan_key, product_key):
    builder = InlineKeyboardBuilder()
    for vol in VOLUME_OPTIONS:
        builder.row(types.InlineKeyboardButton(
            text=f"{vol} шт/доставка",
            callback_data=f"sub_vol_{plan_key}_{product_key}_{vol}"
        ))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="subscription_menu"))
    return builder.as_markup()

def payment_keyboard(order_id: int, amount: int):
    """Клавиатура для оплаты"""
    builder = InlineKeyboardBuilder()
    payment_url = create_payment_link(amount, order_id)
    builder.row(types.InlineKeyboardButton(text=f"💳 Оплатить {amount} ₽ по СБП", url=payment_url))
    builder.row(types.InlineKeyboardButton(text="✅ Я оплатил", callback_data=f"check_payment_{order_id}"))
    builder.row(types.InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment"))
    return builder.as_markup()

def admin_payment_buttons(pending_list):
    """Кнопки для подтверждения оплат админом"""
    builder = InlineKeyboardBuilder()
    for p in pending_list:
        builder.row(types.InlineKeyboardButton(
            text=f"✅ Заказ #{p['order_id']} - {p['user_name']} - {p['amount']} ₽",
            callback_data=f"admin_confirm_{p['order_id']}_{p['user_id']}"
        ))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад в админку", callback_data="admin_menu"))
    return builder.as_markup()

def my_subscriptions_menu(user_id):
    builder = InlineKeyboardBuilder()
    subs = users_data.get(str(user_id), {}).get("subscriptions", [])
    for sub in subs:
        status = "⏸" if sub.get("paused") else "✅"
        builder.row(types.InlineKeyboardButton(
            text=f"{status} {sub['plan_name']} - {sub['bread_name']} ({sub['volume']} шт)",
            callback_data=f"sub_detail_{sub['id']}"
        ))
    builder.row(types.InlineKeyboardButton(text="➕ Новая подписка", callback_data="subscription_menu"))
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

# ===== ОБРАБОТЧИКИ ПОЛЬЗОВАТЕЛЕЙ =====
@dp.message(Command("start"))
async def start(message: types.Message):
    user_id = str(message.from_user.id)
    if user_id not in users_data:
        users_data[user_id] = {
            "id": user_id, "name": message.from_user.full_name,
            "username": message.from_user.username or "",
            "phone": "", "address": "", "bonus": 0,
            "orders": [], "subscriptions": [],
            "joined": datetime.now().strftime("%d.%m.%Y %H:%M")
        }
        save_data(users_data)
    
    await message.answer(
        "🥖 <b>Добро пожаловать в доставку горячего хлеба Бохтара!</b>\n\n"
        "🍞 12 видов свежего хлеба\n✅ Доставка к 5 утра\n✅ Бесплатная доставка\n✅ Оплата по СБП\n\n"
        "🔥 Подписка со скидкой до 20%\n\nВыберите действие:",
        parse_mode="HTML", reply_markup=main_menu()
    )

@dp.callback_query(F.data == "catalog")
async def show_catalog(callback: types.CallbackQuery):
    await callback.message.edit_text("🥖 <b>Наш ассортимент</b> (12 видов):\n\nВыберите хлеб:", parse_mode="HTML", reply_markup=catalog_menu())

@dp.callback_query(F.data.startswith("product_"))
async def show_product(callback: types.CallbackQuery):
    product_key = callback.data.split("_")[1]
    product = CATALOG[product_key]
    text = f"{product['emoji']} <b>{product['name']}</b>\n\n📝 {product['desc']}\n💰 {product['price']} ₽\n\n📦 Выберите количество:"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=quantity_menu(product_key))

@dp.callback_query(F.data.startswith("order_"))
async def make_order(callback: types.CallbackQuery):
    _, product_key, qty = callback.data.split("_")
    qty = int(qty)
    product = CATALOG[product_key]
    total = product["price"] * qty
    user_id = str(callback.from_user.id)
    
    order_id = len(users_data[user_id].get("orders", [])) + 1
    order = {
        "id": order_id, "product": product["name"], "quantity": qty,
        "total": total, "status": "pending_payment",
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "delivery_date": (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y")
    }
    users_data[user_id].setdefault("orders", []).append(order)
    users_data[user_id].setdefault("pending_payments", []).append({
        "order_id": order_id, "amount": total, "created_at": datetime.now().isoformat()
    })
    save_data(users_data)
    
    text = (
        f"🛒 <b>Заказ #{order_id} создан!</b>\n\n📦 {product['name']} — {qty} шт\n💰 {total} ₽\n"
        f"🚚 Доставка: завтра в 05:00\n\n━━━━━━━━━━━━━━━━━━\n\n"
        f"💳 <b>Оплата по СБП</b>\n\n1️⃣ Нажмите «Оплатить»\n2️⃣ Оплатите в банке\n3️⃣ Нажмите «Я оплатил»\n\n"
        f"✅ После подтверждения заказ будет передан в пекарню!"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=payment_keyboard(order_id, total))

@dp.callback_query(F.data.startswith("check_payment_"))
async def check_payment(callback: types.CallbackQuery):
    order_id = int(callback.data.split("_")[2])
    user_id = str(callback.from_user.id)
    user = users_data.get(user_id, {})
    
    order = next((o for o in user.get("orders", []) if o["id"] == order_id), None)
    if not order:
        await callback.answer("Заказ не найден!")
        return
    
    admin_text = (
        f"🔔 <b>Новая оплата!</b>\n\n👤 {user.get('name')}\n🆔 {user_id}\n"
        f"📦 Заказ #{order_id}\n💰 {order['total']} ₽\n📅 {order['delivery_date']}\n{order['product']} — {order['quantity']} шт"
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, admin_text, parse_mode="HTML")
        except:
            pass
    
    await callback.message.edit_text(
        f"✅ <b>Заказ #{order_id} оплачен!</b>\n\nСпасибо! После подтверждения администратора заказ передадут в пекарню.\n🚚 Доставка завтра в 05:00",
        parse_mode="HTML", reply_markup=main_menu()
    )
    await callback.answer("Спасибо! Ожидайте подтверждения.")

@dp.callback_query(F.data == "cancel_payment")
async def cancel_payment(callback: types.CallbackQuery):
    await callback.message.edit_text("❌ Оплата отменена. Вы можете оформить заказ заново.", reply_markup=main_menu())

# ===== ПОДПИСКИ =====
@dp.callback_query(F.data == "subscription_menu")
async def subscription_menu(callback: types.CallbackQuery):
    await callback.message.edit_text("📋 <b>Выберите частоту доставки:</b>\n\nЧем чаще — тем больше скидка!", parse_mode="HTML", reply_markup=subscription_plan_menu())

@dp.callback_query(F.data.startswith("sub_plan_"))
async def sub_select_plan(callback: types.CallbackQuery):
    plan_key = callback.data.split("_")[2]
    user_id = str(callback.from_user.id)
    users_data.setdefault(user_id, {}).setdefault("temp", {})["plan"] = plan_key
    save_data(users_data)
    await callback.message.edit_text("Выберите хлеб:", reply_markup=subscription_product_menu(plan_key))

@dp.callback_query(F.data.startswith("sub_product_"))
async def sub_select_product(callback: types.CallbackQuery):
    _, _, plan_key, product_key = callback.data.split("_")
    user_id = str(callback.from_user.id)
    users_data.setdefault(user_id, {}).setdefault("temp", {})["product"] = product_key
    save_data(users_data)
    await callback.message.edit_text("📦 Выберите количество на доставку:", reply_markup=subscription_volume_menu(plan_key, product_key))

@dp.callback_query(F.data.startswith("sub_vol_"))
async def sub_create(callback: types.CallbackQuery):
    _, _, plan_key, product_key, volume = callback.data.split("_")
    volume = int(volume)
    user_id = str(callback.from_user.id)
    user = users_data[user_id]
    product = CATALOG[product_key]
    plan = SUBSCRIPTION_PLANS[plan_key]
    
    price = round(product["price"] * volume * (100 - plan["discount"]) / 100)
    sub_id = len(user.get("subscriptions", [])) + 1
    next_delivery = calculate_next_delivery(plan_key)
    
    user.setdefault("subscriptions", []).append({
        "id": sub_id, "plan_key": plan_key, "plan_name": plan["name"],
        "bread_name": product["name"], "volume": volume, "price_per_delivery": price,
        "discount": plan["discount"], "start_date": datetime.now().isoformat(),
        "next_delivery": next_delivery.isoformat(), "paused": False
    })
    user.pop("temp", None)
    save_data(users_data)
    
    await callback.message.edit_text(
        f"✅ <b>Подписка #{sub_id} оформлена!</b>\n\n🥖 {product['name']} — {volume} шт\n📅 {plan['name']} (скидка {plan['discount']}%)\n"
        f"💰 {price} ₽/доставка\n🚚 Первая: {next_delivery.strftime('%d.%m.%Y в 05:00')}",
        parse_mode="HTML", reply_markup=main_menu()
    )

@dp.callback_query(F.data == "my_subscriptions")
async def my_subscriptions(callback: types.CallbackQuery):
    subs = users_data.get(str(callback.from_user.id), {}).get("subscriptions", [])
    if subs:
        text = "📋 <b>Ваши подписки</b>\n\n" + "\n".join([f"#{s['id']}: {s['bread_name']} - {s['volume']} шт - {'✅' if not s.get('paused') else '⏸'}" for s in subs])
    else:
        text = "У вас нет подписок"
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=my_subscriptions_menu(callback.from_user.id))

@dp.callback_query(F.data.startswith("sub_detail_"))
async def sub_detail(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    sub = next((s for s in users_data.get(str(callback.from_user.id), {}).get("subscriptions", []) if s["id"] == sub_id), None)
    if sub:
        next_date = datetime.fromisoformat(sub["next_delivery"]).strftime("%d.%m.%Y")
        await callback.message.edit_text(
            f"📋 Подписка #{sub_id}\n🥖 {sub['bread_name']} — {sub['volume']} шт\n💰 {sub['price_per_delivery']} ₽\n🚚 Следующая: {next_date}",
            reply_markup=subscription_detail_menu(sub_id, sub.get("paused", False))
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
            await callback.message.edit_text("📅 График:\n" + "\n".join(dates), reply_markup=subscription_detail_menu(sub_id, sub.get("paused", False)))
            return

@dp.callback_query(F.data.startswith("sub_cancel_"))
async def sub_cancel(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    user_id = str(callback.from_user.id)
    users_data[user_id]["subscriptions"] = [s for s in users_data[user_id].get("subscriptions", []) if s["id"] != sub_id]
    save_data(users_data)
    await callback.answer("Подписка отменена")
    await my_subscriptions(callback)

# ===== ПРОФИЛЬ =====
@dp.callback_query(F.data == "profile")
async def profile(callback: types.CallbackQuery):
    u = users_data.get(str(callback.from_user.id), {})
    confirmed = [o for o in u.get("orders", []) if o.get("status") == "confirmed"]
    await callback.message.edit_text(
        f"👤 <b>Личный кабинет</b>\n\n{u.get('name')}\n📅 с {u.get('joined', '')[:10]}\n"
        f"📦 Заказов: {len(confirmed)}\n💰 Потрачено: {sum(o['total'] for o in confirmed)} ₽\n"
        f"📋 Подписок: {len(u.get('subscriptions', []))}\n🎁 Бонусов: {u.get('bonus', 0)} ₽",
        parse_mode="HTML", reply_markup=main_menu()
    )

@dp.callback_query(F.data == "referral")
async def referral(callback: types.CallbackQuery):
    bot_info = await bot.get_me()
    await callback.message.edit_text(
        f"🎁 <b>Реферальная программа</b>\n\nВаша ссылка:\n<code>https://t.me/{bot_info.username}?start=ref{callback.from_user.id}</code>\n\nЗа друга — 50 ₽ бонусов!",
        parse_mode="HTML", reply_markup=main_menu()
    )

@dp.callback_query(F.data == "news")
async def news(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "📢 <b>Новости</b>\n\n🔥 Акция! Подписка «Ежедневно» — скидка 20%\n🍞 Новинки: Каттама, Самса, Ширман\n⭐ Оплата по СБП!",
        parse_mode="HTML", reply_markup=main_menu()
    )

# ===== АДМИН-ПАНЕЛЬ =====
@dp.message(Command("admin"))
async def admin_panel(message: types.Message):
    if is_admin(message.from_user.id):
        await message.answer("🔐 Админ-панель", reply_markup=admin_menu())
    else:
        await message.answer("⛔ Доступ запрещён")

@dp.callback_query(F.data == "admin_stats")
async def admin_stats(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    s = get_statistics()
    await callback.message.edit_text(
        f"📊 Статистика\n\n👥 Пользователей: {s['total_users']}\n✨ Активных: {s['active_users']}\n"
        f"📦 Заказов: {s['total_orders']}\n💰 Выручка: {s['total_revenue']} ₽\n"
        f"📋 Подписок: {s['total_subscriptions']}\n✅ Активных: {s['active_subscriptions']}\n"
        f"📊 Конверсия: {s['subscription_conversion']}%", reply_markup=admin_menu()
    )

@dp.callback_query(F.data == "admin_baking")
async def admin_baking(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    tomorrow = (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y")
    items = []
    for u in users_data.values():
        for o in u.get("orders", []):
            if o.get("delivery_date") == tomorrow and o.get("status") == "confirmed":
                items.append(f"{o['product']} — {o['quantity']} шт")
        for s in u.get("subscriptions", []):
            if not s.get("paused") and s.get("next_delivery"):
                if datetime.fromisoformat(s["next_delivery"]).strftime("%d.%m.%Y") == tomorrow:
                    items.append(f"{s['bread_name']} (подписка) — {s['volume']} шт")
    text = f"🥖 Задание на выпечку на {tomorrow}\n\n" + "\n".join(items) if items else f"На {tomorrow} заказов нет"
    await callback.message.edit_text(text, reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_price")
async def admin_price(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    text = "💰 Цены:\n" + "\n".join([f"{v['emoji']} {v['name']}: {v['price']} ₽" for v in CATALOG.values()])
    text += "\n\nИзменить: /price [ключ] [цена]\nПример: /price obi 70"
    await callback.message.edit_text(text, reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_payments")
async def admin_payments(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    pending = []
    for uid, u in users_data.items():
        for p in u.get("pending_payments", []):
            order = next((o for o in u.get("orders", []) if o["id"] == p["order_id"]), None)
            if order and order.get("status") == "pending_payment":
                pending.append({"user_id": uid, "user_name": u.get("name", "?"), "order_id": p["order_id"], "amount": p["amount"]})
    if pending:
        text = "📋 Ожидают оплаты:\n"
        await callback.message.edit_text(text, reply_markup=admin_payment_buttons(pending))
    else:
        await callback.message.edit_text("Нет ожидающих оплаты", reply_markup=admin_menu())

@dp.callback_query(F.data.startswith("admin_confirm_"))
async def admin_confirm(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    _, _, order_id, user_id = callback.data.split("_")
    order_id = int(order_id)
    for order in users_data[user_id].get("orders", []):
        if order["id"] == order_id:
            order["status"] = "confirmed"
            break
    users_data[user_id]["pending_payments"] = [p for p in users_data[user_id].get("pending_payments", []) if p["order_id"] != order_id]
    save_data(users_data)
    try:
        await bot.send_message(int(user_id), f"✅ Заказ #{order_id} подтверждён! Передан в пекарню.🚚 Доставка завтра в 05:00", parse_mode="HTML")
    except:
        pass
    await callback.answer(f"Заказ #{order_id} подтверждён")
    await admin_payments(callback)

@dp.callback_query(F.data == "admin_excel")
async def admin_excel(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    await callback.message.edit_text("📈 Генерация отчета...")
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook()
        ws = wb.active
        ws.title = "Заказы"
        headers = ["ID", "Пользователь", "Товар", "Кол-во", "Сумма", "Статус", "Дата"]
        for c, h in enumerate(headers, 1):
            ws.cell(row=1, column=c, value=h).font = Font(bold=True)
        row = 2
        for uid, u in users_data.items():
            for o in u.get("orders", []):
                ws.cell(row=row, column=1, value=o.get("id"))
                ws.cell(row=row, column=2, value=u.get("name", ""))
                ws.cell(row=row, column=3, value=o.get("product"))
                ws.cell(row=row, column=4, value=o.get("quantity"))
                ws.cell(row=row, column=5, value=o.get("total"))
                ws.cell(row=row, column=6, value=o.get("status"))
                ws.cell(row=row, column=7, value=o.get("date"))
                row += 1
        output = BytesIO()
        wb.save(output)
        output.seek(0)
        await bot.send_document(callback.from_user.id, types.BufferedInputFile(output.read(), filename="orders.xlsx"))
        await callback.message.edit_text("✅ Отчет готов", reply_markup=admin_menu())
    except Exception as e:
        await callback.message.edit_text(f"❌ Ошибка: {e}", reply_markup=admin_menu())

@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_start(callback: types.CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён")
        return
    await callback.message.edit_text("📢 Введите текст рассылки (HTML разрешён):")
    global broadcast_msg
    broadcast_msg = callback.from_user.id

@dp.message(lambda m: hasattr(broadcast_msg, '__eq__') and m.from_user.id == broadcast_msg)
async def do_broadcast(message: types.Message):
    global broadcast_msg
    await message.answer("Начинаю рассылку...")
    s, f = await send_notification_to_all(message.text)
    await message.answer(f"✅ Готово!\n📨 Доставлено: {s}\n❌ Ошибок: {f}")
    broadcast_msg = None

@dp.callback_query(F.data == "admin_menu")
async def admin_menu_back(callback: types.CallbackQuery):
    if is_admin(callback.from_user.id):
        await callback.message.edit_text("🔐 Админ-панель", reply_markup=admin_menu())

@dp.callback_query(F.data == "main_menu")
async def back_to_main(callback: types.CallbackQuery):
    await callback.message.edit_text("🥖 Главное меню", reply_markup=main_menu())

@dp.message(Command("price"))
async def change_price(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split()
    if len(parts) == 3 and parts[1] in CATALOG:
        CATALOG[parts[1]]["price"] = int(parts[2])
        await message.answer(f"✅ Цена изменена")
    else:
        await message.answer("❌ /price [ключ] [цена]")

# ===== ЗАПУСК =====
broadcast_msg = None

async def main():
    print("=" * 55)
    print("🥖 ДОСТАВКА ХЛЕБА БОХТАРА - С ОПЛАТОЙ ПО СБП 🥖")
    print("=" * 55)
    print(f"\n✅ 12 видов хлеба")
    print(f"✅ Подписки со скидкой до 20%")
    print(f"✅ Админ-панель")
    print(f"✅ Оплата по СБП")
    print(f"\n🚀 Бот запущен!")
    print("=" * 55)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())