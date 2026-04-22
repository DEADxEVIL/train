"""
Indian Train Tracker Telegram Bot
Features:
- Live ticket availability by train number + boarding station
- Tatkal opening time + 30-min advance notification
- Live train running status
- Full route with ticket availability
- Multiple trains/routes to a destination
"""

import os
import asyncio
import logging
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, ConversationHandler, filters
)
from api_client import RailwayAPIClient
from scheduler import TatkalNotifier
from utils import format_availability, format_route, format_live_status, format_train_list
from dotenv import load_dotenv
load_dotenv()
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

# Conversation states
TRAIN_NUMBER, BOARDING_STATION, DATE_SELECT = range(3)
DEST_FROM, DEST_TO, DEST_DATE = range(3, 6)

api = RailwayAPIClient()
notifier = TatkalNotifier()


# ─── /start ───────────────────────────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🚆 Check Train Availability", callback_data="check_train")],
        [InlineKeyboardButton("📍 Live Train Status",        callback_data="live_status")],
        [InlineKeyboardButton("🗺️ Find Trains to Destination", callback_data="find_destination")],
        [InlineKeyboardButton("⏰ Tatkal Alerts",             callback_data="tatkal_alerts")],
        [InlineKeyboardButton("❓ Help",                      callback_data="help")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "🚂 *Indian Train Tracker Bot*\n\n"
        "Your smart assistant for IRCTC train tracking.\n"
        "What would you like to do?",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )


# ─── /help ────────────────────────────────────────────────────────────────────
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "🚂 *Train Tracker Bot - Commands*\n\n"
        "/start - Main menu\n"
        "/train <number> - Quick train lookup\n"
        "/status <train_no> - Live running status\n"
        "/route <from> <to> - Find trains between stations\n"
        "/tatkal <train_no> - Tatkal opening time\n"
        "/alert <train_no> <class> - Set 30-min Tatkal alert\n"
        "/myalerts - View your active alerts\n"
        "/cancelalert <alert_id> - Cancel an alert\n\n"
        "📌 *How to use:*\n"
        "1. Enter a train number to check availability\n"
        "2. Select your boarding station\n"
        "3. Choose travel date\n"
        "4. View seat availability across all classes\n\n"
        "💡 *Tatkal opens at 10:00 AM (AC) and 11:00 AM (Sleeper) "
        "one day before departure.*"
    )
    msg = update.message or update.callback_query.message
    await msg.reply_text(text, parse_mode="Markdown")


# ─── CHECK TRAIN AVAILABILITY ─────────────────────────────────────────────────
async def check_train_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
        await query.message.reply_text(
            "🔍 *Enter Train Number:*\n\n"
            "Example: `12301` (Howrah Rajdhani)\n\n"
            "Type /cancel to stop.",
            parse_mode="Markdown"
        )
    return TRAIN_NUMBER


async def receive_train_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    train_no = update.message.text.strip()
    if not train_no.isdigit() or len(train_no) != 5:
        await update.message.reply_text("❌ Please enter a valid 5-digit train number.")
        return TRAIN_NUMBER

    context.user_data["train_no"] = train_no
    msg = await update.message.reply_text(f"🔄 Fetching details for train *{train_no}*...", parse_mode="Markdown")

    train_info = await api.get_train_info(train_no)
    if not train_info:
        await msg.edit_text("❌ Train not found. Please check the number and try again.")
        return ConversationHandler.END

    context.user_data["train_info"] = train_info
    stations = train_info.get("stations", [])

    keyboard = []
    for i in range(0, len(stations), 2):
        row = []
        for s in stations[i:i+2]:
            row.append(InlineKeyboardButton(
                f"{s['code']} - {s['name'][:15]}",
                callback_data=f"board_{s['code']}"
            ))
        keyboard.append(row)

    await msg.edit_text(
        f"🚆 *{train_info['name']}* ({train_no})\n"
        f"🛤️ {train_info['from']} → {train_info['to']}\n"
        f"📅 Runs: {train_info['runs_on']}\n\n"
        "📍 *Select your boarding station:*",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return BOARDING_STATION


async def receive_boarding_station(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    station_code = query.data.replace("board_", "")
    context.user_data["boarding"] = station_code

    # Date buttons: today + next 4 days
    keyboard = []
    row = []
    for i in range(5):
        d = datetime.now() + timedelta(days=i)
        label = d.strftime("%d %b")
        val   = d.strftime("%Y%m%d")
        row.append(InlineKeyboardButton(label, callback_data=f"date_{val}"))
        if len(row) == 3:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    await query.message.reply_text(
        f"✅ Boarding: *{station_code}*\n\n📅 *Select travel date:*",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return DATE_SELECT


async def receive_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    date_str = query.data.replace("date_", "")
    context.user_data["date"] = date_str

    train_no = context.user_data["train_no"]
    boarding = context.user_data["boarding"]
    train_info = context.user_data["train_info"]

    msg = await query.message.reply_text("🔄 Fetching live availability...", parse_mode="Markdown")

    avail = await api.get_availability(train_no, boarding, train_info["to_code"], date_str)
    tatkal_info = api.get_tatkal_info(date_str)

    display_date = datetime.strptime(date_str, "%Y%m%d").strftime("%d %b %Y")
    text = format_availability(train_info, avail, boarding, display_date, tatkal_info)

    keyboard = [
        [InlineKeyboardButton("🔄 Refresh", callback_data=f"refresh_{train_no}_{boarding}_{date_str}")],
        [InlineKeyboardButton("⏰ Set Tatkal Alert", callback_data=f"setalert_{train_no}_{date_str}")],
        [InlineKeyboardButton("📍 Live Status", callback_data=f"livestatus_{train_no}")],
        [InlineKeyboardButton("🗺️ Full Route", callback_data=f"fullroute_{train_no}_{date_str}")],
        [InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")],
    ]

    await msg.edit_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationHandler.END


# ─── LIVE STATUS ──────────────────────────────────────────────────────────────
async def live_status_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
        await query.message.reply_text(
            "📍 *Enter Train Number for Live Status:*\n\n"
            "Example: `12301`",
            parse_mode="Markdown"
        )
    return TRAIN_NUMBER


async def show_live_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    train_no = update.message.text.strip()
    msg = await update.message.reply_text(f"🔄 Fetching live status for *{train_no}*...", parse_mode="Markdown")
    status = await api.get_live_status(train_no)
    if not status:
        await msg.edit_text("❌ Could not fetch live status. Train may not be running today.")
        return ConversationHandler.END
    text = format_live_status(status)
    keyboard = [[InlineKeyboardButton("🔄 Refresh", callback_data=f"livestatus_{train_no}")]]
    await msg.edit_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationHandler.END


# ─── FIND TRAINS TO DESTINATION ───────────────────────────────────────────────
async def find_destination_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
        await query.message.reply_text(
            "🗺️ *Find Trains to Destination*\n\n"
            "Enter *source station code*:\n"
            "Example: `HWH` (Howrah) or `NDLS` (New Delhi)",
            parse_mode="Markdown"
        )
    return DEST_FROM


async def receive_dest_from(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["dest_from"] = update.message.text.strip().upper()
    await update.message.reply_text(
        "Enter *destination station code*:\n"
        "Example: `CSMT` (Mumbai) or `MAS` (Chennai)",
        parse_mode="Markdown"
    )
    return DEST_TO


async def receive_dest_to(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["dest_to"] = update.message.text.strip().upper()

    keyboard = []
    row = []
    for i in range(5):
        d = datetime.now() + timedelta(days=i)
        keyboard_row = InlineKeyboardButton(d.strftime("%d %b"), callback_data=f"destdate_{d.strftime('%Y%m%d')}")
        row.append(keyboard_row)
        if len(row) == 3:
            keyboard.append(row); row = []
    if row: keyboard.append(row)

    await update.message.reply_text(
        f"📅 *{context.user_data['dest_from']} → {context.user_data['dest_to']}*\n\nSelect date:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return DEST_DATE


async def receive_dest_date(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    date_str = query.data.replace("destdate_", "")
    src  = context.user_data["dest_from"]
    dest = context.user_data["dest_to"]

    msg = await query.message.reply_text(
        f"🔄 Searching all trains from *{src}* to *{dest}*...", parse_mode="Markdown"
    )

    trains = await api.find_trains(src, dest, date_str)
    if not trains:
        await msg.edit_text("❌ No trains found for this route/date.")
        return ConversationHandler.END

    display_date = datetime.strptime(date_str, "%Y%m%d").strftime("%d %b %Y")
    text = format_train_list(trains, src, dest, display_date)
    keyboard = []
    for t in trains[:5]:
        keyboard.append([InlineKeyboardButton(
            f"🚆 {t['number']} - {t['name'][:20]}",
            callback_data=f"fullroute_{t['number']}_{date_str}"
        )])
    keyboard.append([InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")])

    await msg.edit_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
    return ConversationHandler.END


# ─── TATKAL ALERTS ────────────────────────────────────────────────────────────
async def set_tatkal_alert(update: Update, context: ContextTypes.DEFAULT_TYPE, train_no=None, date_str=None):
    query = update.callback_query
    if query:
        await query.answer()
        parts = query.data.replace("setalert_", "").split("_")
        train_no = parts[0]
        date_str = parts[1] if len(parts) > 1 else datetime.now().strftime("%Y%m%d")

    user_id = query.from_user.id if query else update.message.from_user.id

    keyboard = [
        [InlineKeyboardButton("AC Classes (10:00 AM)", callback_data=f"alert_ac_{train_no}_{date_str}")],
        [InlineKeyboardButton("Sleeper (11:00 AM)",    callback_data=f"alert_sl_{train_no}_{date_str}")],
        [InlineKeyboardButton("Both",                  callback_data=f"alert_both_{train_no}_{date_str}")],
    ]
    msg = query.message if query else update.message
    await msg.reply_text(
        f"⏰ *Set Tatkal Alert for Train {train_no}*\n\n"
        f"📅 Travel Date: {datetime.strptime(date_str,'%Y%m%d').strftime('%d %b %Y')}\n\n"
        "Tatkal booking opens:\n"
        "• AC classes: 10:00 AM (1 day before)\n"
        "• Sleeper: 11:00 AM (1 day before)\n\n"
        "You'll be notified 30 minutes before opening!\n\n"
        "Select class for alert:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def confirm_tatkal_alert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    cls        = parts[1]          # ac / sl / both
    train_no   = parts[2]
    date_str   = parts[3]
    user_id    = query.from_user.id
    chat_id    = query.message.chat_id

    travel_date = datetime.strptime(date_str, "%Y%m%d")
    tatkal_date = travel_date - timedelta(days=1)

    alerts_scheduled = []
    if cls in ("ac", "both"):
        alert_time = tatkal_date.replace(hour=9, minute=30, second=0)
        alert_id = notifier.schedule_alert(context.application, chat_id, train_no, "AC", alert_time, travel_date)
        alerts_scheduled.append(f"AC Classes → {alert_time.strftime('%d %b %I:%M %p')}")
    if cls in ("sl", "both"):
        alert_time = tatkal_date.replace(hour=10, minute=30, second=0)
        alert_id = notifier.schedule_alert(context.application, chat_id, train_no, "Sleeper", alert_time, travel_date)
        alerts_scheduled.append(f"Sleeper → {alert_time.strftime('%d %b %I:%M %p')}")

    alert_list = "\n".join(f"✅ {a}" for a in alerts_scheduled)
    await query.message.reply_text(
        f"🔔 *Tatkal Alert Set!*\n\n"
        f"🚆 Train: {train_no}\n"
        f"📅 Travel: {travel_date.strftime('%d %b %Y')}\n\n"
        f"You'll be notified at:\n{alert_list}\n\n"
        "Use /myalerts to manage your alerts.",
        parse_mode="Markdown"
    )


async def my_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    chat_id = update.message.chat_id
    alerts  = notifier.get_user_alerts(chat_id)

    if not alerts:
        await update.message.reply_text("📭 You have no active Tatkal alerts.\n\nUse /train to set one!")
        return

    text = "🔔 *Your Active Tatkal Alerts:*\n\n"
    keyboard = []
    for a in alerts:
        text += (
            f"ID: `{a['id']}`\n"
            f"🚆 {a['train_no']} | {a['cls']}\n"
            f"⏰ Alert at: {a['alert_time'].strftime('%d %b %I:%M %p')}\n"
            f"📅 Travel: {a['travel_date'].strftime('%d %b %Y')}\n\n"
        )
        keyboard.append([InlineKeyboardButton(
            f"❌ Cancel {a['id']}", callback_data=f"cancelalert_{a['id']}"
        )])

    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))


async def cancel_alert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        await query.answer()
        alert_id = query.data.replace("cancelalert_", "")
        chat_id  = query.message.chat_id
    else:
        parts    = context.args
        alert_id = parts[0] if parts else None
        chat_id  = update.message.chat_id

    if alert_id and notifier.cancel_alert(chat_id, alert_id):
        msg = f"✅ Alert `{alert_id}` cancelled successfully."
    else:
        msg = f"❌ Could not find alert `{alert_id}`."

    target = query.message if query else update.message
    await target.reply_text(msg, parse_mode="Markdown")


# ─── INLINE CALLBACKS ─────────────────────────────────────────────────────────
async def callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "main_menu":
        await start_from_callback(update, context)

    elif data == "help":
        await help_command(update, context)

    elif data == "check_train":
        await check_train_start(update, context)

    elif data == "live_status":
        await query.message.reply_text(
            "📍 Enter train number for live status:\nExample: `12301`",
            parse_mode="Markdown"
        )

    elif data == "find_destination":
        await find_destination_start(update, context)

    elif data == "tatkal_alerts":
        await query.message.reply_text(
            "⏰ Enter train number to set Tatkal alert:\nExample: `12301`",
            parse_mode="Markdown"
        )

    elif data.startswith("livestatus_"):
        train_no = data.replace("livestatus_", "")
        msg = await query.message.reply_text(f"🔄 Fetching live status for *{train_no}*...", parse_mode="Markdown")
        status = await api.get_live_status(train_no)
        if status:
            text = format_live_status(status)
            keyboard = [[InlineKeyboardButton("🔄 Refresh", callback_data=f"livestatus_{train_no}")]]
            await msg.edit_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
        else:
            await msg.edit_text("❌ Train not running today or status unavailable.")

    elif data.startswith("fullroute_"):
        parts    = data.replace("fullroute_", "").split("_")
        train_no = parts[0]
        date_str = parts[1] if len(parts) > 1 else datetime.now().strftime("%Y%m%d")
        msg = await query.message.reply_text(f"🔄 Loading full route for *{train_no}*...", parse_mode="Markdown")
        route = await api.get_full_route_with_availability(train_no, date_str)
        if route:
            text = format_route(route, date_str)
            await msg.edit_text(text, parse_mode="Markdown",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📍 Live Status", callback_data=f"livestatus_{train_no}")],
                    [InlineKeyboardButton("🏠 Main Menu",   callback_data="main_menu")]
                ])
            )
        else:
            await msg.edit_text("❌ Could not fetch route information.")

    elif data.startswith("refresh_"):
        parts    = data.replace("refresh_", "").split("_")
        train_no, boarding, date_str = parts[0], parts[1], parts[2]
        msg = await query.message.reply_text("🔄 Refreshing...", parse_mode="Markdown")
        train_info = await api.get_train_info(train_no)
        avail      = await api.get_availability(train_no, boarding, train_info["to_code"], date_str)
        tatkal_info = api.get_tatkal_info(date_str)
        display_date = datetime.strptime(date_str, "%Y%m%d").strftime("%d %b %Y")
        text = format_availability(train_info, avail, boarding, display_date, tatkal_info)
        keyboard = [
            [InlineKeyboardButton("🔄 Refresh", callback_data=data)],
            [InlineKeyboardButton("⏰ Set Tatkal Alert", callback_data=f"setalert_{train_no}_{date_str}")],
            [InlineKeyboardButton("📍 Live Status", callback_data=f"livestatus_{train_no}")],
            [InlineKeyboardButton("🏠 Main Menu", callback_data="main_menu")],
        ]
        await msg.edit_text(text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    elif data.startswith("setalert_"):
        await set_tatkal_alert(update, context)

    elif data.startswith("alert_"):
        await confirm_tatkal_alert(update, context)

    elif data.startswith("cancelalert_"):
        await cancel_alert(update, context)


async def start_from_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🚆 Check Train Availability", callback_data="check_train")],
        [InlineKeyboardButton("📍 Live Train Status",        callback_data="live_status")],
        [InlineKeyboardButton("🗺️ Find Trains to Destination", callback_data="find_destination")],
        [InlineKeyboardButton("⏰ Tatkal Alerts",             callback_data="tatkal_alerts")],
    ]
    await update.callback_query.message.reply_text(
        "🚂 *Indian Train Tracker Bot* — Main Menu",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def cancel_conv(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Cancelled. Use /start to begin again.")
    return ConversationHandler.END


# ─── MAIN ─────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # Train availability conversation
    train_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(check_train_start, pattern="^check_train$"),
            CommandHandler("train", check_train_start),
        ],
        states={
            TRAIN_NUMBER:     [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_train_number)],
            BOARDING_STATION: [CallbackQueryHandler(receive_boarding_station, pattern="^board_")],
            DATE_SELECT:      [CallbackQueryHandler(receive_date, pattern="^date_")],
        },
        fallbacks=[CommandHandler("cancel", cancel_conv)],
        allow_reentry=True,
    )

    # Live status conversation
    status_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(live_status_prompt, pattern="^live_status$"),
            CommandHandler("status", live_status_prompt),
        ],
        states={
            TRAIN_NUMBER: [MessageHandler(filters.TEXT & ~filters.COMMAND, show_live_status)],
        },
        fallbacks=[CommandHandler("cancel", cancel_conv)],
        allow_reentry=True,
    )

    # Destination search conversation
    dest_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(find_destination_start, pattern="^find_destination$"),
            CommandHandler("route", find_destination_start),
        ],
        states={
            DEST_FROM: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_dest_from)],
            DEST_TO:   [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_dest_to)],
            DEST_DATE: [CallbackQueryHandler(receive_dest_date, pattern="^destdate_")],
        },
        fallbacks=[CommandHandler("cancel", cancel_conv)],
        allow_reentry=True,
    )

    app.add_handler(CommandHandler("start",       start))
    app.add_handler(CommandHandler("help",        help_command))
    app.add_handler(CommandHandler("myalerts",    my_alerts))
    app.add_handler(CommandHandler("cancelalert", cancel_alert))
    app.add_handler(train_conv)
    app.add_handler(status_conv)
    app.add_handler(dest_conv)
    app.add_handler(CallbackQueryHandler(callback_handler))

    logger.info("🚂 Train Tracker Bot started!")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
