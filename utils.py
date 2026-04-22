"""
Message formatting utilities for the Train Tracker Bot.
"""

from datetime import datetime


CLASS_FULL_NAME = {
    "SL": "Sleeper",
    "3A": "AC 3-Tier",
    "2A": "AC 2-Tier",
    "1A": "AC 1st Class",
    "CC": "Chair Car",
    "EC": "Exec Chair Car",
    "2S": "2nd Sitting",
}

STATUS_EMOJI = {
    "AVAILABLE": "🟢",
    "RAC":       "🟡",
    "WL":        "🔴",
    "N/A":       "⚫",
    "REGRET":    "❌",
}


def format_availability(train_info: dict, avail: dict, boarding: str,
                        display_date: str, tatkal_info: dict) -> str:
    """Format ticket availability message."""
    name   = train_info.get("name", "Unknown")
    number = train_info.get("number", "")
    src    = train_info.get("from", "")
    dest   = train_info.get("to", "")

    lines = [
        f"🚆 *{name}* ({number})",
        f"📍 {src} → {dest}",
        f"🚉 Boarding: *{boarding}*",
        f"📅 Date: {display_date}",
        f"🕐 Updated: {datetime.now().strftime('%H:%M')}",
        "",
        "━━━ 🎫 SEAT AVAILABILITY ━━━",
    ]

    for cls, info in avail.items():
        status  = info.get("status", "N/A")
        emoji   = STATUS_EMOJI.get(status.upper(), "⚫")
        cls_name = CLASS_FULL_NAME.get(cls, cls)
        fare    = info.get("fare", 0)
        fare_str = f"₹{fare}" if fare else ""

        if status.upper() == "AVAILABLE":
            seats = info.get("available", 0)
            detail = f"{seats} seats available"
        elif status.upper() == "RAC":
            rac = info.get("rac", 0)
            detail = f"RAC {rac}"
        elif status.upper() == "WL":
            wl = info.get("waitlist", 0)
            detail = f"WL#{wl}"
        else:
            detail = status

        fare_part = f" | {fare_str}" if fare_str else ""
        lines.append(f"{emoji} *{cls}* ({cls_name}): {detail}{fare_part}")

    lines += [
        "",
        "━━━ ⏰ TATKAL INFO ━━━",
        f"📅 Tatkal booking date: *{tatkal_info['booking_date']}*",
        f"🏃 AC Tatkal: 10:00 AM — _{tatkal_info['ac_status']}_",
        f"🛏️ Sleeper Tatkal: 11:00 AM — _{tatkal_info['sleeper_status']}_",
        "",
        "💡 _Set an alert to be notified 30 min before!_",
    ]

    return "\n".join(lines)


def format_live_status(status: dict) -> str:
    """Format live train running status."""
    delay   = status.get("delay_minutes", 0)
    delay_str = f"⏱️ *Delay: {delay} min*" if delay > 0 else "✅ *On Time*"

    platform = status.get("platform", "")
    pf_str = f" (PF {platform})" if platform else ""

    lines = [
        f"📍 *LIVE STATUS — {status['train_name']}* ({status['train_no']})",
        f"🕐 Updated: {status.get('last_updated', 'N/A')}",
        "",
        delay_str,
        "",
        f"🚉 *Currently at:* {status['current_station']}{pf_str}",
    ]

    if status.get("next_station"):
        lines += [
            f"⏩ *Next stop:* {status['next_station']}",
            f"🕐 *Scheduled arrival:* {status.get('next_arrival', 'N/A')}",
        ]

    upcoming = status.get("upcoming_stops", [])
    if upcoming:
        lines += ["", "━━━ 🗺️ UPCOMING STOPS ━━━"]
        for stop in upcoming[:6]:
            stn   = stop.get("stationName", stop.get("name", ""))
            arr   = stop.get("arrival", stop.get("arrivalTime", ""))
            dep   = stop.get("departure", stop.get("departureTime", ""))
            d_num = stop.get("day", 1)
            d_str = f" (Day {d_num})" if d_num > 1 else ""
            lines.append(f"• *{stn}*{d_str} — Arr: {arr} | Dep: {dep}")

    return "\n".join(lines)


def format_route(route: dict, date_str: str) -> str:
    """Format full route with availability."""
    train    = route["train"]
    live     = route.get("live_status")
    avail_by_stn = route.get("route_availability", [])
    display_date = datetime.strptime(date_str, "%Y%m%d").strftime("%d %b %Y")

    lines = [
        f"🗺️ *FULL ROUTE — {train['name']}* ({train['number']})",
        f"📅 {display_date}",
        "",
    ]

    if live:
        delay = live.get("delay_minutes", 0)
        delay_str = f"⏱️ {delay} min late" if delay > 0 else "✅ On time"
        lines += [
            f"📍 *Live:* At {live['current_station']} | {delay_str}",
            "",
        ]

    lines.append("━━━ STATIONS & AVAILABILITY ━━━")
    lines.append(f"{'#':<3} {'Station':<20} {'Arr':<6} {'Dep':<6} {'SL':>4} {'3A':>4} {'2A':>4}")
    lines.append("─" * 50)

    for i, entry in enumerate(avail_by_stn[:20]):
        stn  = entry["station"]
        avl  = entry["availability"]
        sl   = _avail_short(avl.get("SL"))
        a3   = _avail_short(avl.get("3A"))
        a2   = _avail_short(avl.get("2A"))
        arr  = stn.get("arrival", "--")[:5]
        dep  = stn.get("departure", "--")[:5]
        name = stn.get("name", "")[:18]
        lines.append(f"{i+1:<3} {name:<20} {arr:<6} {dep:<6} {sl:>4} {a3:>4} {a2:>4}")

    lines += [
        "",
        "🟢 Available  🟡 RAC  🔴 WL  ⚫ N/A",
    ]
    return "\n".join(lines)


def _avail_short(info: dict) -> str:
    if not info:
        return "N/A"
    status = info.get("status", "N/A").upper()
    if status == "AVAILABLE":
        n = info.get("available", 0)
        return f"🟢{n}" if n < 100 else "🟢99+"
    elif status == "RAC":
        return f"🟡R{info.get('rac',0)}"
    elif status == "WL":
        return f"🔴{info.get('waitlist',0)}"
    return "⚫"


def format_train_list(trains: list, src: str, dest: str, display_date: str) -> str:
    """Format list of trains between two stations."""
    lines = [
        f"🚆 *Trains: {src} → {dest}*",
        f"📅 {display_date}",
        f"🔢 Found {len(trains)} trains",
        "",
        "━━━━━━━━━━━━━━━━━━━━",
    ]

    for t in trains[:10]:
        classes = ", ".join(t.get("classes", [])[:5])
        avail_summary = _summarize_avail(t.get("available", {}))
        lines += [
            f"",
            f"🚆 *{t['number']}* — {t['name']}",
            f"   🕐 {t.get('from_time','?')} → {t.get('to_time','?')} ({t.get('duration','')})",
            f"   📋 Classes: {classes}",
            f"   🎫 {avail_summary}",
            f"   📅 Runs: {t.get('runs_on','Daily')}",
        ]

    lines += ["", "👇 Tap a train below to see full details & availability"]
    return "\n".join(lines)


def _summarize_avail(avail: dict) -> str:
    if not avail:
        return "Tap for availability"
    parts = []
    for cls, info in avail.items():
        if isinstance(info, dict):
            status = info.get("status", "").upper()
            if status == "AVAILABLE":
                parts.append(f"{cls}:🟢")
            elif status == "RAC":
                parts.append(f"{cls}:🟡")
            elif status == "WL":
                parts.append(f"{cls}:🔴")
    return " ".join(parts) if parts else "Tap for availability"
