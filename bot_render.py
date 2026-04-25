import asyncio
import logging
import json
import os
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.client.bot import DefaultBotProperties

# ===== НАСТРОЙКИ =====
TOKEN = os.environ.get("TOKEN", "8671142052:AAE3wWkbgRjv_0WemQTGKPpBg0cVL-8PQhs")
bot = Bot(token=TOKEN, default=DefaultBotProperties())
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)

# ===== КАТАЛОГ ХЛЕБА =====
CATALOG = {
    "obi": {"name": "Оби-нон", "price": 65, "desc": "Классическая узбекская лепешка", "emoji": "🍞"},
    "patyr": {"name": "Патыр", "price": 150, "desc": "Сдобная праздничная с маслом", "emoji": "🥨"},
    "gijda": {"name": "Гиджа", "price": 100, "desc": "Пышная лепешка", "emoji": "🥖"},
    "lochira": {"name": "Лочира", "price": 120, "desc": "Тонкая сдобная", "emoji": "🫓"},
}

# ===== ТАРИФЫ ПОДПИСКИ =====
SUBSCRIPTION_PLANS = {
    "daily": {
        "name": "📅 Ежедневно",
        "description": "Доставка каждый день 🔥",
        "discount": 20,
        "days_between": 1,
        "schedule_text": "каждый день"
    },
    "every_other": {
        "name": "📆 Через день",
        "description": "Доставка через день",
        "discount": 15,
        "days_between": 2,
        "schedule_text": "через день"
    },
    "weekdays": {
        "name": "🏢 Только будни",
        "description": "Доставка с понедельника по пятницу",
        "discount": 10,
        "days_between": 1,
        "schedule_text": "по будням (пн-пт)",
        "weekdays_only": True
    },
    "weekly": {
        "name": "📅 Раз в неделю",
        "description": "Одна доставка в неделю",
        "discount": 5,
        "days_between": 7,
        "schedule_text": "раз в неделю"
    },
    "monthly": {
        "name": "📅 Раз в месяц",
        "description": "Одна доставка в месяц",
        "discount": 0,
        "days_between": 30,
        "schedule_text": "раз в месяц"
    }
}

VOLUME_OPTIONS = [1, 2, 3, 5, 7, 10]

# ===== ХРАНИЛИЩЕ ДАННЫХ =====
# Render не сохраняет файлы между перезапусками
# Используем словарь в памяти (данные сбросятся при перезапуске)
users_data = {}

# ===== КЛАВИАТУРЫ =====
def main_menu():
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🛒 Разовый заказ", callback_data="catalog"))
    builder.row(types.InlineKeyboardButton(text="📋 Подписка", callback_data="subscription_menu"))
    builder.row(types.InlineKeyboardButton(text="📋 Мои подписки", callback_data="my_subscriptions"))
    builder.row(types.InlineKeyboardButton(text="👤 Профиль", callback_data="profile"))
    builder.row(types.InlineKeyboardButton(text="🎁 Пригласить друга", callback_data="referral"))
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

def subscription_plan_menu():
    builder = InlineKeyboardBuilder()
    for key, plan in SUBSCRIPTION_PLANS.items():
        discount_text = f"-{plan['discount']}%" if plan['discount'] > 0 else "без скидки"
        builder.row(types.InlineKeyboardButton(
            text=f"{plan['name']} ({discount_text})",
            callback_data=f"sub_plan_{key}"
        ))
    builder.row(types.InlineKeyboardButton(text="⬅️ Назад", callback_data="main_menu"))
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

def subscription_product_menu(plan_key):
    builder = InlineKeyboardBuilder()
    for key, item in CATALOG.items():
        builder.row(types.InlineKeyboardButton(
            text=f"{item['emoji']} {item['name']}",
            callback_data=f"sub_product_{plan_key}_{key}"
        ))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="subscription_menu"))
    return builder.as_markup()

def my_subscriptions_menu(user_id):
    builder = InlineKeyboardBuilder()
    user_subs = users_data.get(str(user_id), {}).get("subscriptions", [])
    for sub in user_subs:
        status = "⏸" if sub.get("paused") else "✅"
        builder.row(types.InlineKeyboardButton(
            text=f"{status} {sub['plan_name']} - {sub['bread_name']} ({sub['volume']} шт)",
            callback_data=f"sub_detail_{sub['id']}"
        ))
    builder.row(types.InlineKeyboardButton(text="➕ Новая подписка", callback_data="subscription_menu"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Главное меню", callback_data="main_menu"))
    return builder.as_markup()

def subscription_detail_menu(sub_id, is_paused):
    builder = InlineKeyboardBuilder()
    pause_text = "▶️ Возобновить" if is_paused else "⏸ Приостановить"
    builder.row(types.InlineKeyboardButton(text=pause_text, callback_data=f"sub_toggle_{sub_id}"))
    builder.row(types.InlineKeyboardButton(text="📅 Календарь доставок", callback_data=f"sub_calendar_{sub_id}"))
    builder.row(types.InlineKeyboardButton(text="❌ Отменить подписку", callback_data=f"sub_cancel_{sub_id}"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="my_subscriptions"))
    return builder.as_markup()

def quantity_menu(product_key):
    builder = InlineKeyboardBuilder()
    for qty in [1, 2, 3, 5, 7, 10]:
        builder.row(types.InlineKeyboardButton(text=f"{qty} шт", callback_data=f"order_{product_key}_{qty}"))
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data="catalog"))
    return builder.as_markup()

# ===== ФУНКЦИИ =====
def calculate_next_delivery(plan_key, start_date=None):
    if start_date is None:
        start_date = datetime.now()
    plan = SUBSCRIPTION_PLANS[plan_key]
    next_date = start_date + timedelta(days=plan["days_between"])
    if plan.get("weekdays_only"):
        while next_date.weekday() >= 5:
            next_date += timedelta(days=1)
    next_date = next_date.replace(hour=5, minute=0, second=0, microsecond=0)
    return next_date

def calculate_price_with_discount(price, volume, plan_key):
    subtotal = price * volume
    discount = SUBSCRIPTION_PLANS[plan_key]["discount"]
    total = subtotal * (100 - discount) / 100
    return round(total)

def get_delivery_schedule(plan_key, start_date, count=10):
    schedule = []
    current_date = datetime.fromisoformat(start_date) if isinstance(start_date, str) else start_date
    for i in range(count):
        schedule.append(current_date.strftime("%d.%m.%Y"))
        current_date = calculate_next_delivery(plan_key, current_date)
    return schedule

# ===== КОМАНДЫ =====
@dp.message(Command("start"))
async def start(message: types.Message):
    user_id = str(message.from_user.id)
    if user_id not in users_data:
        users_data[user_id] = {
            "id": user_id,
            "name": message.from_user.full_name,
            "orders": [],
            "subscriptions": [],
            "bonus": 0,
            "joined": datetime.now().strftime("%d.%m.%Y %H:%M")
        }
    
    await message.answer(
        "🥖 <b>Добро пожаловать в доставку горячего хлеба Бохтара!</b>\n\n"
        "✅ Свежая выпечка каждый день к 5 утра\n"
        "✅ Бесплатная доставка\n"
        "✅ Оплата при получении\n\n"
        "🔥 <b>Наши тарифы подписки (чем чаще - тем больше скидка):</b>\n"
        "• Ежедневно — скидка 20% 🔥\n"
        "• Через день — скидка 15%\n"
        "• Только будни — скидка 10%\n"
        "• Раз в неделю — скидка 5%\n"
        "• Раз в месяц — без скидки\n\n"
        "Выберите действие:",
        parse_mode="HTML",
        reply_markup=main_menu()
    )

@dp.callback_query(F.data == "catalog")
async def show_catalog(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "🥖 <b>Разовый заказ</b>\n\nВыберите хлеб:",
        parse_mode="HTML",
        reply_markup=catalog_menu()
    )

@dp.callback_query(F.data.startswith("product_"))
async def show_product(callback: types.CallbackQuery):
    product_key = callback.data.split("_")[1]
    product = CATALOG[product_key]
    text = (
        f"{product['emoji']} <b>{product['name']}</b>\n\n"
        f"📝 {product['desc']}\n"
        f"💰 Цена: {product['price']} ₽\n\n"
        f"📦 Выберите количество:"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=quantity_menu(product_key))

@dp.callback_query(F.data.startswith("order_"))
async def make_order(callback: types.CallbackQuery):
    _, product_key, qty = callback.data.split("_")
    qty = int(qty)
    product = CATALOG[product_key]
    total = product["price"] * qty
    
    user_id = str(callback.from_user.id)
    if user_id not in users_data:
        users_data[user_id] = {"orders": [], "subscriptions": []}
    
    order = {
        "id": len(users_data[user_id]["orders"]) + 1,
        "type": "one_time",
        "product": product["name"],
        "quantity": qty,
        "total": total,
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "delivery_date": (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y"),
        "delivery_time": "05:00"
    }
    users_data[user_id]["orders"].append(order)
    
    text = (
        f"✅ <b>Разовый заказ оформлен!</b>\n\n"
        f"📦 {product['name']} — {qty} шт\n"
        f"💰 Сумма: {total} ₽\n\n"
        f"🚚 Доставка: завтра в 05:00\n"
        f"💳 Оплата: при получении\n\n"
        f"🔥 Спасибо за заказ!"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "subscription_menu")
async def subscription_menu(callback: types.CallbackQuery):
    text = (
        "📋 <b>Оформление подписки</b>\n\n"
        "Чем чаще доставка - тем больше скидка!\n\n"
        "Выберите частоту доставки:"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=subscription_plan_menu())

@dp.callback_query(F.data.startswith("sub_plan_"))
async def subscription_select_plan(callback: types.CallbackQuery):
    plan_key = callback.data.split("_")[2]
    user_id = str(callback.from_user.id)
    if "temp" not in users_data.get(user_id, {}):
        users_data.setdefault(user_id, {})["temp"] = {}
    users_data[user_id]["temp"]["plan"] = plan_key
    
    plan = SUBSCRIPTION_PLANS[plan_key]
    text = (
        f"📋 <b>Выбран тариф: {plan['name']}</b>\n\n"
        f"💸 <b>Скидка: {plan['discount']}%</b>\n\n"
        f"Теперь выберите хлеб для подписки:"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=subscription_product_menu(plan_key))

@dp.callback_query(F.data.startswith("sub_product_"))
async def subscription_select_product(callback: types.CallbackQuery):
    _, _, plan_key, product_key = callback.data.split("_")
    user_id = str(callback.from_user.id)
    users_data.setdefault(user_id, {})["temp"] = users_data.get(user_id, {}).get("temp", {})
    users_data[user_id]["temp"]["product"] = product_key
    
    product = CATALOG[product_key]
    plan = SUBSCRIPTION_PLANS[plan_key]
    
    text = (
        f"🥖 <b>Хлеб: {product['name']}</b>\n\n"
        f"💰 Цена: {product['price']} ₽/шт\n"
        f"💸 Ваша скидка: {plan['discount']}%\n\n"
        f"📦 Выберите количество лепешек на каждую доставку:"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=subscription_volume_menu(plan_key, product_key))

@dp.callback_query(F.data.startswith("sub_vol_"))
async def subscription_create(callback: types.CallbackQuery):
    _, _, plan_key, product_key, volume = callback.data.split("_")
    volume = int(volume)
    user_id = str(callback.from_user.id)
    user = users_data[user_id]
    
    product = CATALOG[product_key]
    plan = SUBSCRIPTION_PLANS[plan_key]
    price_per_delivery = calculate_price_with_discount(product["price"], volume, plan_key)
    original_price = product["price"] * volume
    
    subscription_id = len(user.get("subscriptions", [])) + 1
    next_delivery = calculate_next_delivery(plan_key)
    
    subscription = {
        "id": subscription_id,
        "plan_key": plan_key,
        "plan_name": plan["name"],
        "bread_key": product_key,
        "bread_name": product["name"],
        "volume": volume,
        "price_per_delivery": price_per_delivery,
        "original_price": original_price,
        "discount": plan["discount"],
        "start_date": datetime.now().isoformat(),
        "next_delivery": next_delivery.isoformat(),
        "paused": False,
        "deliveries_completed": 0,
        "delivery_history": []
    }
    
    if "subscriptions" not in user:
        user["subscriptions"] = []
    user["subscriptions"].append(subscription)
    
    if "temp" in user:
        del user["temp"]
    
    text = (
        f"✅ <b>Подписка #{subscription_id} оформлена!</b>\n\n"
        f"🥖 {product['name']} — {volume} шт на доставку\n"
        f"📅 {plan['name']}\n"
        f"💸 Скидка: {plan['discount']}%\n\n"
        f"💰 Цена за доставку: {price_per_delivery} ₽\n"
        f"(экономия {original_price - price_per_delivery} ₽ с каждой доставки)\n\n"
        f"🚚 Первая доставка: {next_delivery.strftime('%d.%m.%Y в 05:00')}\n\n"
        f"Вы можете управлять подпиской в разделе «Мои подписки»."
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "my_subscriptions")
async def my_subscriptions(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    user = users_data.get(user_id, {})
    subscriptions = user.get("subscriptions", [])
    
    if not subscriptions:
        text = "📋 <b>У вас нет активных подписок</b>\n\nХотите оформить? Нажмите «Новая подписка»"
    else:
        text = "📋 <b>Ваши подписки</b>\n\n"
        for sub in subscriptions:
            status = "⏸ ПРИОСТАНОВЛЕНА" if sub.get("paused") else "✅ АКТИВНА"
            next_date = datetime.fromisoformat(sub["next_delivery"]).strftime("%d.%m.%Y")
            text += (
                f"<b>Подписка #{sub['id']}</b>\n"
                f"🥖 {sub['bread_name']} - {sub['volume']} шт\n"
                f"📅 {sub['plan_name']} (скидка {sub['discount']}%)\n"
                f"💰 {sub['price_per_delivery']} ₽\n"
                f"📦 Следующая: {next_date}\n"
                f"Статус: {status}\n"
                f"{'─' * 25}\n"
            )
    
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=my_subscriptions_menu(user_id))

@dp.callback_query(F.data.startswith("sub_detail_"))
async def subscription_detail(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    user_id = str(callback.from_user.id)
    
    sub = None
    for s in users_data[user_id].get("subscriptions", []):
        if s["id"] == sub_id:
            sub = s
            break
    
    if not sub:
        await callback.answer("Подписка не найдена")
        return
    
    next_date = datetime.fromisoformat(sub["next_delivery"]).strftime("%d.%m.%Y в 05:00")
    text = (
        f"📋 <b>Подписка #{sub['id']}</b>\n\n"
        f"🥖 {sub['bread_name']} — {sub['volume']} шт\n"
        f"📅 {sub['plan_name']}\n"
        f"💰 {sub['price_per_delivery']} ₽\n"
        f"💸 Скидка: {sub['discount']}%\n"
        f"🚚 Следующая доставка: {next_date}\n"
        f"⏸ Статус: {'Приостановлена' if sub.get('paused') else 'Активна'}"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=subscription_detail_menu(sub_id, sub.get("paused", False)))

@dp.callback_query(F.data.startswith("sub_toggle_"))
async def subscription_toggle(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    user_id = str(callback.from_user.id)
    
    for sub in users_data[user_id].get("subscriptions", []):
        if sub["id"] == sub_id:
            sub["paused"] = not sub.get("paused", False)
            status = "приостановлена" if sub["paused"] else "возобновлена"
            await callback.answer(f"Подписка {status}!")
            break
    
    await subscription_detail(callback)

@dp.callback_query(F.data.startswith("sub_calendar_"))
async def subscription_calendar(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    user_id = str(callback.from_user.id)
    
    sub = None
    for s in users_data[user_id].get("subscriptions", []):
        if s["id"] == sub_id:
            sub = s
            break
    
    if not sub:
        await callback.answer("Подписка не найдена")
        return
    
    schedule = get_delivery_schedule(sub["plan_key"], sub["next_delivery"], 10)
    text = f"📅 <b>График доставок</b>\n\n🥖 {sub['bread_name']} - {sub['volume']} шт\n📅 {sub['plan_name']}\n\n"
    for i, date in enumerate(schedule):
        text += f"{i+1}. {date}\n"
    
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="🔙 Назад", callback_data=f"sub_detail_{sub_id}"))
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("sub_cancel_"))
async def subscription_cancel(callback: types.CallbackQuery):
    sub_id = int(callback.data.split("_")[2])
    user_id = str(callback.from_user.id)
    
    subscriptions = users_data[user_id].get("subscriptions", [])
    users_data[user_id]["subscriptions"] = [s for s in subscriptions if s["id"] != sub_id]
    await callback.answer("Подписка отменена!")
    await my_subscriptions(callback)

@dp.callback_query(F.data == "profile")
async def show_profile(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    user = users_data.get(user_id, {})
    
    total_orders = len(user.get("orders", []))
    total_subs = len(user.get("subscriptions", []))
    active_subs = len([s for s in user.get("subscriptions", []) if not s.get("paused")])
    
    text = (
        f"👤 <b>Личный кабинет</b>\n\n"
        f"👋 {user.get('name', callback.from_user.full_name)}\n"
        f"📅 С нами с: {user.get('joined', 'сегодня')}\n\n"
        f"📦 Разовых заказов: {total_orders}\n"
        f"📋 Подписок: {total_subs} (активных: {active_subs})\n"
        f"🎁 Бонусов: {user.get('bonus', 0)} ₽"
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=main_menu())

@dp.callback_query(F.data == "referral")
async def show_referral(callback: types.CallbackQuery):
    user_id = str(callback.from_user.id)
    bot_info = await bot.get_me()
    
    text = (
        "🎁 <b>Реферальная программа</b>\n\n"
        "Приглашайте друзей и получайте бонусы!\n\n"
        f"🔗 <b>Ваша ссылка:</b>\n"
        f"<code>https://t.me/{bot_info.username}?start=ref{user_id}</code>\n\n"
        f"За каждого друга вы получаете 50 ₽ бонусов!"
    )
    
    builder = InlineKeyboardBuilder()
    builder.row(types.InlineKeyboardButton(text="📤 Поделиться", url=f"https://t.me/share/url?url=https://t.me/{bot_info.username}?start=ref{user_id}&text=🥖 Попробуй свежий хлеб с доставкой!"))
    builder.row(types.InlineKeyboardButton(text="⬅️ Главное меню", callback_data="main_menu"))
    
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=builder.as_markup())

@dp.callback_query(F.data == "main_menu")
async def back_to_main(callback: types.CallbackQuery):
    await callback.message.edit_text(
        "🥖 <b>Главное меню</b>\n\nВыберите действие:",
        parse_mode="HTML",
        reply_markup=main_menu()
    )

# ===== ЗАПУСК =====
async def main():
    print("=" * 50)
    print("🥖 БОТ ЗАПУЩЕН НА RENDER.COM 🥖")
    print("=" * 50)
    print(f"\n✅ Бот работает!")
    print("=" * 50)
    
    # Запускаем polling
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())