# 🚂 Indian Train Tracker Telegram Bot

A feature-rich Telegram bot for tracking Indian Railways — ticket availability, live train status, Tatkal alerts, and route planning.

---

## ✨ Features

| Feature | Description |
|---|---|
| 🎫 **Live Ticket Availability** | Check seats across all classes (SL, 3A, 2A, 1A, CC, EC) for any train |
| 📍 **Live Train Status** | Real-time location, delay info, upcoming stops |
| ⏰ **Tatkal Alerts** | Auto-notify 30 min before Tatkal booking opens |
| 🗺️ **Full Route View** | Complete route with per-station availability |
| 🔍 **Find Trains** | Discover all trains between any two stations with availability summary |

---

## 🚀 Quick Setup

### Step 1 — Create your Telegram Bot

1. Open Telegram, search for **@BotFather**
2. Send `/newbot`
3. Follow prompts — choose a name and username
4. Copy the **bot token** you receive

### Step 2 — Get API Access

**Option A — Free (recommended to start):**
- [api.railwayapi.site](https://api.railwayapi.site) — No key needed for basic endpoints

**Option B — RapidAPI (more reliable, has free tier):**
1. Go to [rapidapi.com](https://rapidapi.com)
2. Search **"Indian Railway IRCTC"**
3. Subscribe to a free plan
4. Copy your API key from the dashboard

### Step 3 — Configure

```bash
git clone <your-repo>
cd train_bot
cp .env.example .env
```

Edit `.env`:
```
TELEGRAM_BOT_TOKEN=1234567890:AABBccDDeeFFggHHiiJJkkLLmmNNoopp
RAPIDAPI_KEY=your_rapidapi_key_here   # optional
```

### Step 4 — Install & Run

```bash
pip install -r requirements.txt
python bot.py
```

---

## 📱 Bot Commands

```
/start        — Main menu with buttons
/train        — Check train availability (interactive)
/status 12301 — Live running status of train 12301
/route        — Find trains between two stations
/tatkal 12301 — Get Tatkal opening time
/alert 12301  — Set 30-min Tatkal notification
/myalerts     — View your active alerts
/cancelalert  — Cancel an alert
/help         — Full help text
```

---

## 💬 How to Use

### Check Ticket Availability
1. Tap **🚆 Check Train Availability**
2. Enter a 5-digit train number (e.g., `12301`)
3. Select your **boarding station** from the list
4. Pick a **travel date**
5. See live availability for all classes with fares

### Live Train Status
1. Tap **📍 Live Train Status**
2. Enter train number
3. View current location, delay, next stops

### Find Trains to Destination
1. Tap **🗺️ Find Trains to Destination**
2. Enter source station code (e.g., `HWH`)
3. Enter destination code (e.g., `NDLS`)
4. Pick date → see all trains with availability summary
5. Tap any train for full details

### Set Tatkal Alert
- After checking availability, tap **⏰ Set Tatkal Alert**
- Choose AC (10 AM), Sleeper (11 AM), or Both
- You'll get a Telegram message 30 minutes before Tatkal opens!

---

## 🛤️ Common Station Codes

| Station | Code | Station | Code |
|---|---|---|---|
| Howrah | HWH | New Delhi | NDLS |
| Mumbai CST | CSMT | Chennai Central | MAS |
| Bangalore | SBC | Hyderabad | HYB |
| Pune | PUNE | Ahmedabad | ADI |
| Kolkata | KOAA | Patna | PNBE |
| Lucknow | LKO | Jaipur | JP |

---

## ⚙️ Architecture

```
bot.py          — Main Telegram bot logic, conversation handlers
api_client.py   — Indian Railways API wrapper (free + RapidAPI fallback)
scheduler.py    — Async Tatkal alert scheduler
utils.py        — Message formatters
.env            — Your secrets (never commit this!)
```

---

## 🔌 API Sources Used

1. **api.railwayapi.site** — Free, no auth, primary source
2. **RapidAPI Indian Railways** — Paid/free tier, fallback
3. Tatkal times are hardcoded IRCTC rules (no API needed):
   - AC: 10:00 AM, 1 day before travel
   - Sleeper: 11:00 AM, 1 day before travel

---

## 📦 Deploy on a Server (Optional)

For 24/7 alerts, deploy on a free server:

**Railway.app (free):**
```bash
# Add Procfile
echo "web: python bot.py" > Procfile
# Push to GitHub → connect to Railway → add env vars
```

**Render.com (free):**
```bash
# Same — connect GitHub repo, set env vars, deploy
```

**VPS / always-on machine:**
```bash
nohup python bot.py &
# or use systemd / screen / tmux
```

---

## ⚠️ Notes

- Tatkal alerts require the bot to be running at alert time
- For production use, store alert state in a database (Redis/SQLite) so alerts survive restarts
- This bot uses IRCTC's public data via third-party APIs — not an official IRCTC product
- For booking, use the official **IRCTC Rail Connect** app or [irctc.co.in](https://irctc.co.in)

---

## 📜 License

MIT — Use freely, modify as needed.
