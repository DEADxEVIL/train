"""
Railway API Client
Uses RapidAPI's Indian Railway API (rail-connect or similar)
Free alternative: api.railwayapi.site (no key needed for basic endpoints)
"""

import aiohttp
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional

logger = logging.getLogger(__name__)

# ── API Options ────────────────────────────────────────────────────────────────
# Option 1: RailwayAPI.site (free, no auth needed for many endpoints)
# Option 2: RapidAPI Indian Railways API (needs key)
# Option 3: erail.in scraping
# We use RailwayAPI.site as primary with RapidAPI fallback

RAILWAY_API_BASE   = "https://indianrailways.api.stdlib.com"  # stdlib
RAPID_API_KEY      = "YOUR_RAPIDAPI_KEY_HERE"                 # optional
RAPID_API_HOST     = "indian-railway-irctc.p.rapidapi.com"

# Free API endpoint (railwayapi.site)
FREE_API_BASE = "https://api.railwayapi.site"


class RailwayAPIClient:
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=15),
                headers={"User-Agent": "TrainTrackerBot/1.0"}
            )
        return self.session

    # ── Train Info ─────────────────────────────────────────────────────────────
    async def get_train_info(self, train_no: str) -> Optional[dict]:
        """Get basic train information and list of stations."""
        try:
            session = await self._get_session()
            # Try free API first
            url = f"{FREE_API_BASE}/v1/trains/{train_no}"
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return self._parse_train_info(data, train_no)
        except Exception as e:
            logger.warning(f"Free API failed: {e}")

        # Fallback: RapidAPI
        return await self._get_train_info_rapidapi(train_no)

    async def _get_train_info_rapidapi(self, train_no: str) -> Optional[dict]:
        try:
            session = await self._get_session()
            url = f"https://{RAPID_API_HOST}/v2/trainSchedule"
            headers = {
                "X-RapidAPI-Key": RAPID_API_KEY,
                "X-RapidAPI-Host": RAPID_API_HOST,
            }
            params = {"trainNo": train_no}
            async with session.get(url, headers=headers, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return self._parse_rapidapi_train_info(data, train_no)
        except Exception as e:
            logger.error(f"RapidAPI also failed: {e}")
        return None

    def _parse_train_info(self, data: dict, train_no: str) -> dict:
        """Normalize free API response."""
        stations = []
        for s in data.get("stations", data.get("route", [])):
            stations.append({
                "code":      s.get("stationCode", s.get("code", "")),
                "name":      s.get("stationName", s.get("name", "")),
                "arrival":   s.get("arrivalTime", s.get("arrival", "--")),
                "departure": s.get("departureTime", s.get("departure", "--")),
                "day":       s.get("dayCount", s.get("day", 1)),
                "distance":  s.get("distance", 0),
            })

        days_map = {"0": "Sun", "1": "Mon", "2": "Tue", "3": "Wed",
                    "4": "Thu", "5": "Fri", "6": "Sat"}
        runs_on_raw = data.get("runDays", data.get("runsOn", []))
        if isinstance(runs_on_raw, list):
            runs_on = " ".join(days_map.get(str(d), str(d)) for d in runs_on_raw)
        else:
            runs_on = str(runs_on_raw)

        return {
            "number":   train_no,
            "name":     data.get("trainName", data.get("name", f"Train {train_no}")),
            "from":     stations[0]["name"] if stations else "",
            "from_code":stations[0]["code"] if stations else "",
            "to":       stations[-1]["name"] if stations else "",
            "to_code":  stations[-1]["code"] if stations else "",
            "runs_on":  runs_on,
            "stations": stations,
            "classes":  data.get("classes", ["SL", "3A", "2A", "1A", "CC", "EC"]),
        }

    def _parse_rapidapi_train_info(self, data: dict, train_no: str) -> dict:
        body = data.get("body", {})
        stations = []
        for s in body.get("stationList", []):
            stations.append({
                "code":      s.get("stationCode", ""),
                "name":      s.get("stationName", ""),
                "arrival":   s.get("arrivalTime", "--"),
                "departure": s.get("departureTime", "--"),
                "day":       s.get("dayCount", 1),
                "distance":  s.get("distance", 0),
            })
        return {
            "number":    train_no,
            "name":      body.get("trainName", f"Train {train_no}"),
            "from":      stations[0]["name"] if stations else "",
            "from_code": stations[0]["code"] if stations else "",
            "to":        stations[-1]["name"] if stations else "",
            "to_code":   stations[-1]["code"] if stations else "",
            "runs_on":   body.get("runDays", "Daily"),
            "stations":  stations,
            "classes":   body.get("availableClasses", ["SL", "3A", "2A", "1A"]),
        }

    # ── Availability ───────────────────────────────────────────────────────────
    async def get_availability(self, train_no: str, from_stn: str, to_stn: str, date: str) -> dict:
        """Get seat availability for all classes."""
        avail = {}
        classes = ["SL", "3A", "2A", "1A", "CC", "EC", "2S"]

        try:
            session = await self._get_session()
            # Try to get all classes in parallel
            tasks = [self._get_class_avail(session, train_no, from_stn, to_stn, date, cls)
                     for cls in classes]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for cls, result in zip(classes, results):
                if not isinstance(result, Exception):
                    avail[cls] = result
        except Exception as e:
            logger.error(f"Availability fetch error: {e}")
            # Return mock data so bot still works during dev
            avail = self._mock_availability()

        return avail

    async def _get_class_avail(self, session, train_no, from_stn, to_stn, date, cls):
        url = f"{FREE_API_BASE}/v1/availability"
        params = {
            "trainNo": train_no,
            "fromStation": from_stn,
            "toStation": to_stn,
            "date": date,
            "class": cls,
        }
        try:
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return {
                        "class": cls,
                        "status": data.get("status", "AVAILABLE"),
                        "available": data.get("availableSeats", data.get("available", 0)),
                        "waitlist": data.get("waitlist", 0),
                        "fare": data.get("fare", 0),
                        "rac": data.get("rac", 0),
                    }
        except:
            pass
        return {"class": cls, "status": "N/A", "available": 0, "waitlist": 0, "fare": 0, "rac": 0}

    def _mock_availability(self):
        """Mock data for dev/testing when API not configured."""
        return {
            "SL":  {"class": "SL",  "status": "AVAILABLE", "available": 42, "waitlist": 0,  "fare": 450,  "rac": 0},
            "3A":  {"class": "3A",  "status": "RAC",       "available": 0,  "waitlist": 0,  "fare": 1150, "rac": 8},
            "2A":  {"class": "2A",  "status": "AVAILABLE", "available": 5,  "waitlist": 0,  "fare": 1850, "rac": 0},
            "1A":  {"class": "1A",  "status": "AVAILABLE", "available": 2,  "waitlist": 0,  "fare": 3100, "rac": 0},
            "CC":  {"class": "CC",  "status": "WL",        "available": 0,  "waitlist": 14, "fare": 820,  "rac": 0},
        }

    # ── Live Status ────────────────────────────────────────────────────────────
    async def get_live_status(self, train_no: str) -> Optional[dict]:
        """Get current running status of a train."""
        try:
            session = await self._get_session()
            url = f"{FREE_API_BASE}/v1/liveStatus/{train_no}"
            async with session.get(url) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return self._parse_live_status(data, train_no)
        except Exception as e:
            logger.warning(f"Live status error: {e}")

        # Fallback RapidAPI
        try:
            session = await self._get_session()
            url = f"https://{RAPID_API_HOST}/v2/liveTrainStatus"
            headers = {"X-RapidAPI-Key": RAPID_API_KEY, "X-RapidAPI-Host": RAPID_API_HOST}
            async with session.get(url, headers=headers, params={"trainNo": train_no}) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return self._parse_rapidapi_live_status(data, train_no)
        except Exception as e:
            logger.error(f"RapidAPI live status failed: {e}")

        return None

    def _parse_live_status(self, data: dict, train_no: str) -> dict:
        return {
            "train_no":      train_no,
            "train_name":    data.get("trainName", f"Train {train_no}"),
            "current_station": data.get("currentStation", {}).get("stationName", "Unknown"),
            "current_code":  data.get("currentStation", {}).get("stationCode", ""),
            "delay_minutes": data.get("delayInMinutes", 0),
            "status":        data.get("status", "Running"),
            "last_updated":  data.get("lastUpdated", datetime.now().strftime("%H:%M")),
            "next_station":  data.get("nextStation", {}).get("stationName", ""),
            "next_arrival":  data.get("nextStation", {}).get("scheduledArrival", ""),
            "platform":      data.get("platform", ""),
            "upcoming_stops": data.get("upcomingStops", []),
        }

    def _parse_rapidapi_live_status(self, data: dict, train_no: str) -> dict:
        body = data.get("body", {})
        return {
            "train_no":       train_no,
            "train_name":     body.get("trainName", f"Train {train_no}"),
            "current_station":body.get("currentStationName", "Unknown"),
            "current_code":   body.get("currentStationCode", ""),
            "delay_minutes":  body.get("delay", 0),
            "status":         "Running" if body.get("trainRunning") else "Not Started",
            "last_updated":   body.get("updatedAt", ""),
            "next_station":   body.get("nextStationName", ""),
            "next_arrival":   body.get("nextStationArrival", ""),
            "platform":       body.get("platform", ""),
            "upcoming_stops": body.get("upcomingStops", []),
        }

    # ── Find Trains ────────────────────────────────────────────────────────────
    async def find_trains(self, from_stn: str, to_stn: str, date: str) -> list:
        """Find all trains between two stations on a given date."""
        try:
            session = await self._get_session()
            url = f"{FREE_API_BASE}/v1/trainsBetweenStations"
            params = {"fromStation": from_stn, "toStation": to_stn, "date": date}
            async with session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    trains = data.get("trains", data.get("data", []))
                    return [self._parse_brief_train(t) for t in trains]
        except Exception as e:
            logger.warning(f"Find trains error: {e}")

        # RapidAPI fallback
        try:
            session = await self._get_session()
            url = f"https://{RAPID_API_HOST}/v2/trainsBetweenStations"
            headers = {"X-RapidAPI-Key": RAPID_API_KEY, "X-RapidAPI-Host": RAPID_API_HOST}
            params = {"fromStation": from_stn, "toStation": to_stn, "date": date}
            async with session.get(url, headers=headers, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return [self._parse_brief_train(t) for t in data.get("body", {}).get("trainsList", [])]
        except Exception as e:
            logger.error(f"Find trains RapidAPI failed: {e}")
        return []

    def _parse_brief_train(self, t: dict) -> dict:
        return {
            "number":    t.get("trainNumber", t.get("number", "")),
            "name":      t.get("trainName",   t.get("name", "")),
            "from_time": t.get("departureTime", t.get("from_time", "")),
            "to_time":   t.get("arrivalTime",   t.get("to_time", "")),
            "duration":  t.get("duration", ""),
            "classes":   t.get("availableClasses", t.get("classes", [])),
            "runs_on":   t.get("runDays", t.get("runs_on", "Daily")),
            "available": t.get("availableSeats", t.get("available", {})),
        }

    # ── Full Route with Availability ───────────────────────────────────────────
    async def get_full_route_with_availability(self, train_no: str, date: str) -> Optional[dict]:
        """Get complete route with availability for every segment."""
        train_info = await self.get_train_info(train_no)
        if not train_info:
            return None

        # Get availability for key segments
        stations = train_info["stations"]
        live_status = await self.get_live_status(train_no)

        # For a full route, we check availability from source to each station
        route_avail = []
        src_code = train_info["from_code"]
        for stn in stations[1:]:  # skip source
            avail = await self.get_availability(train_no, src_code, stn["code"], date)
            route_avail.append({"station": stn, "availability": avail})

        return {
            "train": train_info,
            "route_availability": route_avail,
            "live_status": live_status,
            "date": date,
        }

    # ── Tatkal Info ────────────────────────────────────────────────────────────
    def get_tatkal_info(self, travel_date_str: str) -> dict:
        """Calculate Tatkal opening times for a travel date."""
        travel = datetime.strptime(travel_date_str, "%Y%m%d")
        booking_day = travel - timedelta(days=1)

        ac_open      = booking_day.replace(hour=10, minute=0,  second=0, microsecond=0)
        sleeper_open = booking_day.replace(hour=11, minute=0,  second=0, microsecond=0)
        ac_alert     = booking_day.replace(hour=9,  minute=30, second=0, microsecond=0)
        sl_alert     = booking_day.replace(hour=10, minute=30, second=0, microsecond=0)
        now          = datetime.now()

        def time_until(dt):
            diff = dt - now
            if diff.total_seconds() < 0:
                return "Already opened"
            h = int(diff.total_seconds() // 3600)
            m = int((diff.total_seconds() % 3600) // 60)
            if h > 24:
                return f"Opens {dt.strftime('%d %b')} at {dt.strftime('%I:%M %p')}"
            return f"Opens in {h}h {m}m"

        return {
            "ac_open":       ac_open,
            "sleeper_open":  sleeper_open,
            "ac_alert":      ac_alert,
            "sl_alert":      sl_alert,
            "ac_status":     time_until(ac_open),
            "sleeper_status":time_until(sleeper_open),
            "booking_date":  booking_day.strftime("%d %b %Y"),
        }

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()
