"""
SkySense Pro v3.0 - Commercial Mobile Weather & Telemetry Dashboard
(Kivy + Open-Meteo, zero external API keys, Buildozer-ready)

Run on PC:      pip install kivy certifi  ->  python main.py
Build Android:  keep file named main.py
"""
import json
import os
import random
import ssl
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from math import cos, pi, radians, sin

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import FadeTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hx
from kivy.utils import platform

if platform not in ("android", "ios"):
    Window.size = (392, 812)  # Modern Android viewport preview

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WX_URL = "https://api.open-meteo.com/v1/forecast"
AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:
    SSL_CTX = ssl.create_default_context()


def http_get_json(url, params, timeout=12):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": "SkySensePro/3.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        return json.loads(resp.read().decode("utf-8"))


THEMES = {
    "Midnight": dict(
        bg="#080d1a", nav="#0d1426", card="#111b33", card2="#192747",
        hero="#13203d", text="#f8fafc", muted="#94a3b8", accent="#3b82f6",
        track="#1e2f54", fill="#f59e0b", water="#38bdf8", ok="#10b981",
        fx_mode="auto",
    ),
    "Rain": dict(
        bg="#07111a", nav="#0b1926", card="#0f2233", card2="#163047",
        hero="#11283d", text="#f0f9ff", muted="#7dd3fc", accent="#0284c7",
        track="#1b3a54", fill="#38bdf8", water="#7dd3fc", ok="#2dd4bf",
        fx_mode="rain",
    ),
    "Wind": dict(
        bg="#0a1414", nav="#0f1f1f", card="#142929", card2="#1d3b3b",
        hero="#163030", text="#f0fdfa", muted="#99f6e4", accent="#0d9488",
        track="#224545", fill="#2dd4bf", water="#5eead4", ok="#34d399",
        fx_mode="wind",
    ),
    "Light": dict(
        bg="#f1f5f9", nav="#ffffff", card="#ffffff", card2="#e2e8f0",
        hero="#ffffff", text="#0f172a", muted="#64748b", accent="#2563eb",
        track="#cbd5e1", fill="#f59e0b", water="#0284c7", ok="#059669",
        fx_mode="auto",
    ),
}

DEFAULT_CITY = {"name": "Islamabad", "country": "Pakistan", "admin": "ICT",
                "lat": 33.69, "lon": 73.05}

DEFAULT_CONFIG = {
    "theme": "Midnight",
    "unit": "C",
    "wind": "kmh",
    "clock": "12",
    "fx": "auto",  # auto | rain | wind | off
    "default": DEFAULT_CITY,
    "saved": [
        DEFAULT_CITY,
        {"name": "Lahore", "country": "Pakistan", "admin": "Punjab", "lat": 31.55, "lon": 74.34},
        {"name": "Karachi", "country": "Pakistan", "admin": "Sindh", "lat": 24.86, "lon": 67.01},
        {"name": "Dubai", "country": "UAE", "admin": "Dubai", "lat": 25.20, "lon": 55.27},
    ],
}

WIND_UNITS = {"kmh": ("km/h", 1.0), "ms": ("m/s", 1 / 3.6), "mph": ("mph", 0.621371)}

DESC = {
    0: "Clear Sky", 1: "Mainly Clear", 2: "Partly Cloudy", 3: "Overcast",
    45: "Foggy", 48: "Rime Fog", 51: "Light Drizzle", 53: "Drizzle", 55: "Dense Drizzle",
    61: "Light Rain", 63: "Moderate Rain", 65: "Heavy Rain", 71: "Light Snow", 73: "Snow",
    75: "Heavy Snow", 80: "Rain Showers", 81: "Moderate Showers", 82: "Violent Showers",
    95: "Thunderstorm", 96: "Storm & Hail", 99: "Severe Storm",
}

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
           "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
BEAUFORT = ["Calm", "Light Air", "Light Breeze", "Gentle Breeze", "Moderate Breeze",
            "Fresh Breeze", "Strong Breeze", "Near Gale", "Gale", "Strong Gale",
            "Storm", "Violent Storm", "Hurricane"]
BEAUFORT_LIMITS = [1, 6, 12, 20, 29, 39, 50, 62, 75, 89, 103, 118]


# ====================== Helper Functions ======================
def desc_of(code):
    return DESC.get(code, "Conditions Normal")


def kind_of(code):
    if code in (0, 1):
        return "clear"
    if code == 2:
        return "partly"
    if code == 3:
        return "cloud"
    if code in (45, 48):
        return "fog"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return "rain"
    return "cloud"


def ckey(c):
    return f"{c['name']}|{c.get('country', '')}|{round(c['lat'], 2)}"


def num(x, default=0):
    return default if x is None else x


def compass(deg):
    return COMPASS[int((deg % 360) / 22.5 + 0.5) % 16]


def beaufort(kmh):
    n = 0
    for lim in BEAUFORT_LIMITS:
        if kmh >= lim:
            n += 1
    return BEAUFORT[n]


def humidity_label(h):
    if h < 30:
        return "Dry"
    if h < 60:
        return "Optimal"
    if h < 80:
        return "Humid"
    return "Very Humid"


def uv_label(uv):
    if uv < 3:
        return "Low", "#10b981"
    if uv < 6:
        return "Moderate", "#eab308"
    if uv < 8:
        return "High", "#f97316"
    if uv < 11:
        return "Very High", "#ef4444"
    return "Extreme", "#a855f7"


def aqi_label(a):
    if a <= 50:
        return "Good", "#10b981"
    if a <= 100:
        return "Moderate", "#eab308"
    if a <= 150:
        return "Sensitive", "#f97316"
    if a <= 200:
        return "Unhealthy", "#ef4444"
    if a <= 300:
        return "Very Unhealthy", "#a855f7"
    return "Hazardous", "#9f1239"


def moon_info():
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    days = (now - datetime(2000, 1, 6, 18, 14)).total_seconds() / 86400
    syn = 29.530588853
    f = (days % syn) / syn
    illum = (1 - cos(2 * pi * f)) / 2
    names = ["New Moon", "Waxing Crescent", "First Quarter", "Waxing Gibbous",
             "Full Moon", "Waning Gibbous", "Last Quarter", "Waning Crescent"]
    return names[int(f * 8 + 0.5) % 8], round(illum * 100)


# ====================== Network ======================
def fetch_weather(lat, lon, days=7):
    params = {
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": days,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,"
                   "wind_speed_10m,wind_direction_10m,wind_gusts_10m,pressure_msl,cloud_cover",
        "hourly": "temperature_2m,weather_code,precipitation_probability,wind_speed_10m,"
                  "dew_point_2m,visibility,uv_index",
        "daily": "temperature_2m_max,temperature_2m_min,sunrise,sunset,uv_index_max,"
                 "weather_code,daylight_duration,precipitation_probability_max",
    }
    return http_get_json(WX_URL, params, 12)


def fetch_air(lat, lon):
    params = {"latitude": lat, "longitude": lon, "timezone": "auto",
              "current": "us_aqi,pm10,pm2_5"}
    return http_get_json(AQ_URL, params, 10)


def geocode_search(query, count=5):
    data = http_get_json(GEO_URL, {"name": query, "count": count, "language": "en"}, 10)
    out = []
    for c in data.get("results") or []:
        out.append({"name": c["name"], "country": c.get("country", ""),
                    "admin": c.get("admin1", ""), "lat": c["latitude"], "lon": c["longitude"]})
    return out


# ====================== High-Responsiveness Widgets ======================
class Card(BoxLayout):
    """Rounded container with optional subtle border."""

    def __init__(self, bg, radius=14, border_color=None, **kw):
        super().__init__(**kw)
        self._bg = bg
        self._border = border_color
        with self.canvas.before:
            self._col = Color(*bg)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
            if border_color:
                self._bcol = Color(*border_color)
                self._bline = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(radius)),
                                   width=dp(1))
            else:
                self._bline = None
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size
        if self._bline:
            r = self._rect.radius[0]
            self._bline.rounded_rectangle = (self.x, self.y, self.width, self.height, r)

    def set_bg(self, bg):
        self._bg = bg
        self._col.rgba = bg


class RBtn(Button):
    """Zero-lag responsive rounded button with instant press feedback."""

    def __init__(self, bg, fg=(1, 1, 1, 1), radius=12, **kw):
        kw.setdefault("font_size", sp(13))
        super().__init__(background_normal="", background_down="",
                         background_color=(0, 0, 0, 0), color=fg, **kw)
        self._bg = bg
        self._anim = None
        with self.canvas.before:
            self._col = Color(*bg)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def on_press(self):
        if self._anim:
            self._anim.cancel(self._col)
        r, g, b, a = self._bg
        # Immediate crisp highlight on finger down (0ms delay)
        self._col.rgba = (min(r + 0.14, 1.0), min(g + 0.14, 1.0), min(b + 0.18, 1.0), max(a, 0.95))

    def on_release(self):
        if self._anim:
            self._anim.cancel(self._col)
        self._anim = Animation(rgba=self._bg, duration=0.14, t="out_quad")
        self._anim.start(self._col)

    def set_bg(self, bg):
        self._bg = bg
        self._col.rgba = bg


class WeatherBackdrop(Widget):
    """Live hardware-accelerated atmospheric animation (Rain, Wind, Storm, Snow, Clear)."""
    mode = StringProperty("wind")  # rain | wind | storm | snow | clear | off
    wind_speed = NumericProperty(15)

    def __init__(self, **kw):
        super().__init__(**kw)
        self.particles = []
        self.flash_alpha = 0.0
        self._init_particles()
        self.bind(size=self._reseed, mode=self._reseed)
        Clock.schedule_interval(self.step, 1 / 30.0)

    def _init_particles(self):
        self.particles = []
        w = max(self.width, dp(360))
        h = max(self.height, dp(220))
        for _ in range(38):
            self.particles.append({
                "x": random.uniform(0, w),
                "y": random.uniform(0, h),
                "spd": random.uniform(0.75, 1.35),
                "len": random.uniform(14, 34),
                "alpha": random.uniform(0.18, 0.55),
                "phase": random.uniform(0, 6.28),
            })

    def _reseed(self, *a):
        if not self.particles:
            self._init_particles()
            return
        w = max(self.width, dp(100))
        h = max(self.height, dp(100))
        for p in self.particles:
            p["x"] = random.uniform(0, w)
            p["y"] = random.uniform(0, h)

    def step(self, dt):
        if self.mode == "off" or self.width <= 0 or self.height <= 0:
            self.canvas.clear()
            return

        w, h = self.width, self.height
        x0, y0 = self.x, self.y
        m = self.mode
        w_factor = max(0.6, min(self.wind_speed / 18.0, 2.8))

        if m == "storm" and random.random() < 0.012:
            self.flash_alpha = 0.28
        if self.flash_alpha > 0:
            self.flash_alpha = max(0.0, self.flash_alpha - dt * 1.4)

        self.canvas.clear()
        with self.canvas:
            # Lightning flash overlay
            if self.flash_alpha > 0:
                Color(0.85, 0.92, 1.0, self.flash_alpha)
                RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(22)])

            if m in ("rain", "storm"):
                slant = dp(6) * w_factor
                for p in self.particles:
                    p["y"] -= dp(260) * p["spd"] * dt
                    p["x"] -= dp(55) * w_factor * p["spd"] * dt
                    if p["y"] < 0:
                        p["y"] = h
                        p["x"] = random.uniform(0, w + dp(30))
                    if p["x"] < 0:
                        p["x"] += w
                    px, py = x0 + p["x"], y0 + p["y"]
                    plen = dp(p["len"] * 0.65)
                    Color(0.45, 0.78, 1.0, p["alpha"])
                    Line(points=[px, py, px + slant * 0.45, py + plen], width=dp(1.2))

            elif m == "wind":
                for p in self.particles[:22]:
                    p["x"] += dp(190) * w_factor * p["spd"] * dt
                    p["phase"] += dt * 3.0
                    if p["x"] > w + dp(40):
                        p["x"] = -dp(40)
                        p["y"] = random.uniform(dp(12), h - dp(12))
                    px = x0 + p["x"]
                    py = y0 + p["y"] + sin(p["phase"]) * dp(4)
                    plen = dp(p["len"] * 1.5)
                    Color(0.42, 0.92, 0.86, p["alpha"] * 0.75)
                    Line(points=[px, py, px + plen * 0.5, py + dp(2), px + plen, py],
                         width=dp(1.25))

            elif m == "snow":
                for p in self.particles[:28]:
                    p["y"] -= dp(55) * p["spd"] * dt
                    p["phase"] += dt * 2.2
                    p["x"] += sin(p["phase"]) * dp(18) * dt
                    if p["y"] < 0:
                        p["y"] = h
                        p["x"] = random.uniform(0, w)
                    Color(0.95, 0.98, 1.0, p["alpha"] * 0.9)
                    Ellipse(pos=(x0 + p["x"], y0 + p["y"]), size=(dp(4), dp(4)))

            elif m == "clear":
                # Subtle ambient sun pulse in top-right corner
                for i, rad in enumerate((dp(70), dp(105), dp(140))):
                    Color(0.98, 0.75, 0.15, 0.05 - i * 0.012)
                    Ellipse(pos=(x0 + w - rad * 0.65, y0 + h - rad * 0.65), size=(rad, rad))


class WeatherIcon(Widget):
    """Crisp vector weather icon drawn directly on canvas."""
    kind = StringProperty("cloud")

    def __init__(self, **kw):
        super().__init__(**kw)
        self.bind(pos=self.redraw, size=self.redraw, kind=self.redraw)

    def _cloud(self, cx, cy, s, col):
        Color(*col)
        Ellipse(pos=(cx - 0.34 * s, cy - 0.14 * s), size=(0.32 * s, 0.32 * s))
        Ellipse(pos=(cx - 0.18 * s, cy - 0.06 * s), size=(0.40 * s, 0.40 * s))
        Ellipse(pos=(cx + 0.02 * s, cy - 0.14 * s), size=(0.32 * s, 0.32 * s))
        RoundedRectangle(pos=(cx - 0.30 * s, cy - 0.14 * s), size=(0.58 * s, 0.18 * s),
                         radius=[0.09 * s])

    def redraw(self, *a):
        self.canvas.clear()
        s = min(self.width, self.height)
        if s <= 0:
            return
        cx, cy = self.center_x, self.center_y
        k = self.kind
        sun = hx("#fbbf24")
        light = hx("#cbd5e1")
        dark = hx("#94a3b8")

        with self.canvas:
            if k in ("clear", "partly"):
                if k == "partly":
                    sx, sy, r = cx - 0.14 * s, cy + 0.14 * s, 0.19 * s
                else:
                    sx, sy, r = cx, cy, 0.24 * s
                Color(*sun)
                Ellipse(pos=(sx - r, sy - r), size=(2 * r, 2 * r))
                for i in range(8):
                    ang = i * pi / 4
                    Line(points=[sx + cos(ang) * r * 1.35, sy + sin(ang) * r * 1.35,
                                 sx + cos(ang) * r * 1.75, sy + sin(ang) * r * 1.75],
                         width=dp(1.5))
            if k == "clear":
                return

            if k == "partly":
                ox, oy, col = 0.08 * s, -0.12 * s, light
            elif k == "cloud":
                ox, oy, col = 0, -0.08 * s, light
            elif k in ("rain", "storm"):
                ox, oy, col = 0, 0.08 * s, dark
            else:
                ox, oy, col = 0, 0.08 * s, light
            ccx, ccy = cx + ox, cy + oy
            self._cloud(ccx, ccy, s, col)
            yb = ccy - 0.14 * s

            if k == "rain":
                Color(0.22, 0.74, 0.97, 1)
                for dx in (-0.18, 0, 0.18):
                    x = ccx + dx * s
                    Line(points=[x, yb - 0.04 * s, x - 0.05 * s, yb - 0.2 * s], width=dp(1.7))
            elif k == "snow":
                Color(1, 1, 1, 1)
                for dx, dy in ((-0.18, 0.08), (0, 0.16), (0.18, 0.08), (-0.09, 0.24), (0.09, 0.24)):
                    Ellipse(pos=(ccx + dx * s - 0.03 * s, yb - dy * s), size=(0.07 * s, 0.07 * s))
            elif k == "storm":
                Color(*sun)
                Line(points=[ccx + 0.04 * s, yb, ccx - 0.06 * s, yb - 0.12 * s,
                             ccx + 0.04 * s, yb - 0.12 * s, ccx - 0.04 * s, yb - 0.28 * s],
                     width=dp(1.9))
            elif k == "fog":
                Color(*light)
                for dy in (0.06, 0.14, 0.22):
                    Line(points=[ccx - 0.3 * s, yb - dy * s, ccx + 0.3 * s, yb - dy * s],
                         width=dp(1.6))


class RangeBar(Widget):
    lo = NumericProperty(0)
    hi = NumericProperty(1)
    mn = NumericProperty(0)
    mx = NumericProperty(1)

    def __init__(self, track, fill, **kw):
        super().__init__(**kw)
        self.track, self.fill = track, fill
        self.bind(pos=self.redraw, size=self.redraw, lo=self.redraw, hi=self.redraw,
                  mn=self.redraw, mx=self.redraw)

    def redraw(self, *a):
        self.canvas.clear()
        h = dp(6)
        y = self.center_y - h / 2
        span = max(self.mx - self.mn, 1)
        x0 = self.x + self.width * (self.lo - self.mn) / span
        x1 = self.x + self.width * (self.hi - self.mn) / span
        with self.canvas:
            Color(*self.track)
            RoundedRectangle(pos=(self.x, y), size=(self.width, h), radius=[h / 2])
            Color(*self.fill)
            RoundedRectangle(pos=(x0, y), size=(max(x1 - x0, h), h), radius=[h / 2])


class TempChart(Widget):
    vals = ListProperty([])

    def __init__(self, line, grid, **kw):
        super().__init__(**kw)
        self.line_c, self.grid_c = line, grid
        self.bind(pos=self.redraw, size=self.redraw, vals=self.redraw)

    def redraw(self, *a):
        self.canvas.clear()
        v = list(self.vals)
        if len(v) < 2 or self.width <= 0 or self.height <= 0:
            return
        pad = dp(10)
        mn, mx = min(v), max(v)
        span = max(mx - mn, 1)
        x0, w = self.x + pad, self.width - 2 * pad
        y0, h = self.y + pad, self.height - 2 * pad
        pts = []
        for i, val in enumerate(v):
            pts += [x0 + w * i / (len(v) - 1), y0 + h * (val - mn) / span]
        with self.canvas:
            Color(*self.grid_c)
            for k in range(4):
                yy = y0 + h * k / 3
                Line(points=[x0, yy, x0 + w, yy], width=dp(0.8))
            Color(*self.line_c)
            Line(points=pts, width=dp(2.0))
            for i in range(0, len(v), 3):
                Ellipse(pos=(pts[2 * i] - dp(3), pts[2 * i + 1] - dp(3)), size=(dp(6), dp(6)))


class WindDial(Widget):
    deg = NumericProperty(0)

    def __init__(self, ring, tick, arrow, north, **kw):
        super().__init__(**kw)
        self.ring, self.tick, self.arrow, self.north = ring, tick, arrow, north
        self.bind(pos=self.redraw, size=self.redraw, deg=self.redraw)

    def redraw(self, *a):
        self.canvas.clear()
        s = min(self.width, self.height)
        if s <= 0:
            return
        cx, cy = self.center_x, self.center_y
        r = s * 0.45
        with self.canvas:
            Color(*self.ring)
            Line(circle=(cx, cy, r), width=dp(1.6))
            for b in (90, 180, 270):
                a = radians(b)
                Color(*self.tick)
                Line(points=[cx + sin(a) * r * 0.82, cy + cos(a) * r * 0.82,
                             cx + sin(a) * r, cy + cos(a) * r], width=dp(1.6))
            Color(*self.north)
            Line(points=[cx, cy + r * 0.8, cx, cy + r], width=dp(2.2))

            b = radians((self.deg + 180) % 360)
            tipx, tipy = cx + sin(b) * r * 0.72, cy + cos(b) * r * 0.72
            tailx, taily = cx - sin(b) * r * 0.55, cy - cos(b) * r * 0.55
            Color(*self.arrow)
            Line(points=[tailx, taily, tipx, tipy], width=dp(2.4))
            for da in (28, -28):
                a = b + pi + radians(da)
                Line(points=[tipx, tipy, tipx + sin(a) * r * 0.3, tipy + cos(a) * r * 0.3],
                     width=dp(2.4))


# ============================ Main Application ============================
class SkySenseApp(App):
    def build(self):
        self.title = "SkySense Pro"
        self.cfg_path = os.path.join(self.user_data_dir, "skysense_v3_config.json")
        self.cache_path = os.path.join(self.user_data_dir, "skysense_v3_cache.json")
        self.cfg = self.load_config()
        self.unit = self.cfg["unit"]
        self.th = self.make_theme(self.cfg["theme"])
        self.data = None
        self.aq = None
        self.cur = None
        self.city_label = ""
        self.stamp = ""
        self.offline = False
        self.other_data = {}
        self.w = {}
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self.on_key)

        top_pad = dp(24) if platform == "android" else 0
        self.root_box = BoxLayout(orientation="vertical", padding=[0, top_pad, 0, 0])
        self.build_ui()
        Clock.schedule_once(self.start, 0)
        Clock.schedule_interval(lambda dt: self.refresh(silent=True), 900)
        return self.root_box

    def on_pause(self):
        return True

    def on_key(self, window, key, *args):
        if key == 27 and self.sm.current != "home":
            self.go("home")
            return True
        return False

    def start(self, dt):
        city = self.cfg["default"]
        cache = self.load_cache()
        if cache and cache.get("city") and ckey(cache["city"]) == ckey(city):
            self.cur, self.data, self.aq = cache["city"], cache["wx"], cache.get("aq")
            self.city_label = self.label_of(self.cur)
            self.stamp = cache.get("stamp", "")
            self.offline = True
            self.render_all()
        self.load_city(city)
        self.load_other_cities()

    # ---------- Storage ----------
    def load_config(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        try:
            with open(self.cfg_path, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
        return cfg

    def save_config(self):
        self.cfg["unit"] = self.unit
        try:
            with open(self.cfg_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=2)
        except Exception:
            pass

    def load_cache(self):
        try:
            with open(self.cache_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def save_cache(self):
        try:
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump({"city": self.cur, "wx": self.data, "aq": self.aq,
                           "stamp": self.stamp}, f)
        except Exception:
            pass

    def make_theme(self, mode):
        raw = THEMES.get(mode, THEMES["Midnight"])
        out = {k: hx(v) for k, v in raw.items() if k != "fx_mode"}
        out["fx_mode"] = raw.get("fx_mode", "auto")
        return out

    def label_of(self, c):
        return f"{c['name']}, {c['country']}" if c.get("country") else c["name"]

    # ---------- Formatting ----------
    def tv(self, c):
        if c is None:
            return 0
        return round(c * 9 / 5 + 32) if self.unit == "F" else round(c)

    def t(self, c):
        return "--" if c is None else str(self.tv(c))

    def wind_text(self, kmh):
        if kmh is None:
            return "--"
        label, factor = WIND_UNITS[self.cfg["wind"]]
        v = kmh * factor
        return f"{v:.1f} {label}" if self.cfg["wind"] == "ms" else f"{v:.0f} {label}"

    def clock_txt(self, dt):
        if self.cfg["clock"] == "24":
            return dt.strftime("%H:%M")
        return dt.strftime("%I:%M %p").lstrip("0")

    def hour_txt(self, dt):
        if self.cfg["clock"] == "24":
            return dt.strftime("%H:00")
        return dt.strftime("%I%p").lstrip("0")

    def hour_index(self):
        d = self.data
        now = datetime.fromisoformat(d["current"]["time"]).replace(minute=0)
        times = d["hourly"]["time"]
        return next((i for i, x in enumerate(times) if datetime.fromisoformat(x) >= now), 0)

    # ---------- UI Helpers ----------
    def lbl(self, text="", size=14, color=None, h=None, halign="left", bold=False, **kw):
        l = Label(text=text, font_size=sp(size), color=color or self.th["text"],
                  halign=halign, valign="middle", bold=bold, **kw)
        l.bind(size=lambda inst, v: setattr(inst, "text_size", v))
        if h:
            l.size_hint_y = None
            l.height = dp(h)
        return l

    def tinput(self, hint, text=""):
        th = self.th
        return TextInput(hint_text=hint, text=text, multiline=False, font_size=sp(14),
                         background_normal="", background_active="",
                         background_color=th["card2"], foreground_color=th["text"],
                         hint_text_color=th["muted"], cursor_color=th["accent"],
                         padding=[dp(12), dp(10), dp(12), dp(8)])

    def scroll_page(self):
        sv = ScrollView(do_scroll_x=False, bar_width=0, scroll_timeout=80, scroll_distance=8)
        box = BoxLayout(orientation="vertical", size_hint_y=None,
                        padding=dp(12), spacing=dp(10))
        box.bind(minimum_height=box.setter("height"))
        sv.add_widget(box)
        return sv, box

    def v_container(self, spacing=6):
        c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(spacing))
        c.bind(minimum_height=c.setter("height"))
        return c

    def stat_card(self, title, value_size=20):
        th = self.th
        c = Card(th["card"], radius=14, orientation="vertical", padding=dp(10), spacing=dp(1))
        c.add_widget(self.lbl(title, 11, th["muted"], h=16, bold=True))
        v = self.lbl("--", value_size, bold=True)
        c.add_widget(v)
        s = self.lbl("", 11, th["muted"], h=16)
        c.add_widget(s)
        return c, v, s

    def seg(self, options, current, on_pick):
        th = self.th
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        btns = {}

        def paint(cur):
            for k, b in btns.items():
                b.set_bg(th["accent"] if k == cur else th["card2"])
                b.color = (1, 1, 1, 1) if k == cur else th["text"]

        def pick(k):
            paint(k)
            on_pick(k)

        for k, text in options:
            b = RBtn(th["card2"], fg=th["text"], text=text, bold=True,
                     on_press=lambda x, k=k: pick(k))
            btns[k] = b
            row.add_widget(b)
        paint(current)
        row.paint = paint
        return row

    def search_box(self, hint, on_pick, btn_text="Go", extras=(), overlay_sugg=None):
        """Instant city search with optional floating overlay dropdown (zero layout shift)."""
        th = self.th
        box = self.v_container(4)
        row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        inp = self.tinput(hint)
        row.add_widget(inp)
        sugg = overlay_sugg if overlay_sugg is not None else self.v_container(4)
        st = {"ev": None, "res": []}

        def clear():
            st["res"] = []
            sugg.clear_widgets()
            if overlay_sugg is not None:
                sugg.opacity = 0
                sugg.disabled = True

        def pick(c):
            inp.text = ""
            inp.focus = False
            clear()
            on_pick(c)

        def show(results, q, error=None):
            if inp.text.strip() != q:
                return
            sugg.clear_widgets()
            st["res"] = results or []
            if overlay_sugg is not None:
                sugg.opacity = 1
                sugg.disabled = False
            if error or not results:
                sugg.add_widget(self.lbl(error or "No matching city", 12, th["muted"], h=26))
                return
            for c in results:
                sub = ", ".join(x for x in (c.get("admin"), c.get("country")) if x)
                b = RBtn(th["card2"], fg=th["text"], radius=10, size_hint_y=None,
                         height=dp(38), text=f"{c['name']}  ({sub})" if sub else c["name"])
                b.halign = "left"
                b.valign = "middle"
                b.bind(size=lambda i, v: setattr(i, "text_size", (v[0] - dp(20), v[1])))
                b.bind(on_press=lambda x, c=c: pick(c))
                sugg.add_widget(b)

        def fetch(q):
            def work():
                try:
                    res = geocode_search(q)
                    Clock.schedule_once(lambda dt: show(res, q))
                except Exception:
                    Clock.schedule_once(lambda dt: show([], q, "Offline or search unavailable"))
            threading.Thread(target=work, daemon=True).start()

        def on_text(inst, value):
            if st["ev"]:
                st["ev"].cancel()
                st["ev"] = None
            q = value.strip()
            if len(q) < 2:
                clear()
                return
            st["ev"] = Clock.schedule_once(lambda dt: fetch(q), 0.28)

        def submit(*a):
            if st["res"]:
                pick(st["res"][0])
                return
            q = inp.text.strip()
            if len(q) >= 2:
                fetch(q)

        inp.bind(text=on_text, on_text_validate=submit)
        row.add_widget(RBtn(th["accent"], text=btn_text, size_hint_x=None, width=dp(50),
                            bold=True, on_press=submit))
        for e in extras:
            row.add_widget(e)
        box.add_widget(row)
        if overlay_sugg is None:
            box.add_widget(sugg)
        return box, inp

    # ---------- Main Shell ----------
    def build_ui(self):
        th = self.th
        self.w = {}
        Window.clearcolor = th["bg"]

        self.sm = ScreenManager(transition=FadeTransition(duration=0.12))
        for name, builder in (("home", self.screen_home), ("details", self.screen_details),
                              ("week", self.screen_week), ("cities", self.screen_cities),
                              ("settings", self.screen_settings)):
            s = Screen(name=name)
            s.add_widget(builder())
            self.sm.add_widget(s)
        self.root_box.add_widget(self.sm)

        nav = Card(th["nav"], radius=0, size_hint_y=None, height=dp(54),
                   padding=[dp(8), dp(6)], spacing=dp(6))
        self.nav_btns = {}
        for name, text in (("home", "Dashboard"), ("details", "Telemetry"), ("week", "7-Day"),
                           ("cities", "Cities"), ("settings", "Theme & More")):
            b = RBtn(th["nav"], fg=th["muted"], text=text, font_size=sp(12), bold=True,
                     on_press=lambda x, n=name: self.go(n))
            self.nav_btns[name] = b
            nav.add_widget(b)
        self.root_box.add_widget(nav)
        self.go("home")

    def go(self, name):
        th = self.th
        self.sm.current = name
        for k, b in self.nav_btns.items():
            if k == name:
                b.set_bg(th["accent"])
                b.color = (1, 1, 1, 1)
            else:
                b.set_bg(th["nav"])
                b.color = th["muted"]
        if name == "cities":
            self.render_cities()

    # ================= SINGLE-PAGE ZERO-SCROLL DASHBOARD =================
    def screen_home(self):
        th = self.th
        root = FloatLayout()

        # Main proportional dashboard container (fits 100% of screen height without scrolling)
        dash = BoxLayout(orientation="vertical", padding=[dp(10), dp(8), dp(10), dp(8)],
                         spacing=dp(7))

        # Floating search dropdown overlay so typing never shifts the dashboard
        sugg_card = Card(th["card"], radius=12, orientation="vertical", size_hint=(0.94, None),
                         pos_hint={"center_x": 0.5, "top": 0.92}, padding=dp(6), spacing=dp(4))
        sugg_card.bind(minimum_height=sugg_card.setter("height"))
        sugg_card.opacity = 0
        sugg_card.disabled = True

        # 1. Top Search & Action Bar
        self.w["unit_btn"] = RBtn(th["card2"], fg=th["text"], text=f"°{self.unit}",
                                  size_hint_x=None, width=dp(42), bold=True,
                                  on_press=lambda b: self.set_unit("F" if self.unit == "C" else "C"))
        self.w["sync"] = RBtn(th["card2"], fg=th["text"], text="Sync", size_hint_x=None,
                              width=dp(48), bold=True, on_press=lambda b: self.refresh())
        sb, inp = self.search_box("Search city...", self.pick_city, "Go",
                                  extras=[self.w["unit_btn"], self.w["sync"]],
                                  overlay_sugg=sugg_card)
        self.w["search"] = inp
        dash.add_widget(sb)

        # 2. Quick Saved Cities Row (Direct non-laggy horizontal row)
        chips = BoxLayout(size_hint_y=None, height=dp(30), spacing=dp(6))
        self.w["chips"] = chips
        dash.add_widget(chips)

        # 3. Hero Weather Card with Live Rain/Wind Particle Backdrop
        hero_wrap = FloatLayout(size_hint_y=0.33)
        hero_bg = Card(th["hero"], radius=20)
        hero_wrap.add_widget(hero_bg)

        self.w["fx"] = WeatherBackdrop()
        hero_wrap.add_widget(self.w["fx"])

        hero_fg = BoxLayout(orientation="vertical", padding=[dp(14), dp(10)], spacing=dp(2))

        # Top row of hero: City + Live Status Pill
        top_row = BoxLayout(size_hint_y=None, height=dp(22))
        self.w["city"] = self.lbl("Loading...", 15, th["text"], bold=True)
        self.w["status_badge"] = self.lbl("LIVE", 10, th["ok"], halign="right", bold=True,
                                          size_hint_x=0.35)
        top_row.add_widget(self.w["city"])
        top_row.add_widget(self.w["status_badge"])
        hero_fg.add_widget(top_row)

        self.w["date"] = self.lbl("", 11, th["muted"], h=16)
        hero_fg.add_widget(self.w["date"])

        # Center row: Big Temperature + Vector Icon
        mid = BoxLayout(spacing=dp(4))
        left = BoxLayout(orientation="vertical")
        self.w["temp"] = self.lbl("--°", 48, bold=True)
        self.w["cond"] = self.lbl("", 15, th["water"], h=22, bold=True)
        left.add_widget(self.w["temp"])
        left.add_widget(self.w["cond"])
        mid.add_widget(left)
        self.w["icon"] = WeatherIcon(size_hint_x=0.65)
        mid.add_widget(self.w["icon"])
        hero_fg.add_widget(mid)

        # Bottom row: High / Low / Feels Like / Sunrise-Sunset
        self.w["hl"] = self.lbl("", 11, th["muted"], h=18)
        hero_fg.add_widget(self.w["hl"])
        hero_wrap.add_widget(hero_fg)
        dash.add_widget(hero_wrap)

        # 4. Operational Advisory Banner (Commercial Value Feature)
        adv_card = Card(th["card2"], radius=12, size_hint_y=None, height=dp(36),
                        padding=[dp(12), dp(4)], spacing=dp(8))
        adv_card.add_widget(self.lbl("ADVISORY", 10, th["accent"], size_hint_x=None,
                                     width=dp(62), bold=True))
        self.w["advisory"] = self.lbl("Analyzing live atmospheric conditions...", 12, th["text"])
        adv_card.add_widget(self.w["advisory"])
        dash.add_widget(adv_card)

        # 5. Next 12 Hours Forecast Strip (Compact 6-column grid, zero scroll needed)
        hour_hdr = BoxLayout(size_hint_y=None, height=dp(18))
        hour_hdr.add_widget(self.lbl("HOURLY OUTLOOK", 11, th["muted"], bold=True))
        self.w["sun_inline"] = self.lbl("", 11, th["muted"], halign="right")
        hour_hdr.add_widget(self.w["sun_inline"])
        dash.add_widget(hour_hdr)

        hours_grid = GridLayout(cols=6, spacing=dp(5), size_hint_y=0.21)
        self.w["hours_grid"] = hours_grid
        dash.add_widget(hours_grid)

        # 6. 2x2 Key Telemetry Grid (Fits remaining space cleanly)
        grid = GridLayout(cols=2, spacing=dp(7), size_hint_y=0.31)
        self.w["hl_vals"] = {}
        for title in ("PRECIPITATION", "WIND & GUSTS", "UV & AIR QUALITY", "HUMIDITY & PRESSURE"):
            c, v, s = self.stat_card(title, 19)
            self.w["hl_vals"][title] = (v, s)
            grid.add_widget(c)
        dash.add_widget(grid)

        root.add_widget(dash)
        root.add_widget(sugg_card)
        return root

    def update_fx_mode(self, code=None, wind_kmh=15):
        if "fx" not in self.w:
            return
        fx = self.w["fx"]
        fx.wind_speed = wind_kmh
        pref = self.cfg.get("fx", "auto")
        theme_fx = self.th.get("fx_mode", "auto")

        # Theme-forced effects (e.g., Rain theme or Wind theme) take priority when fx is auto
        if pref != "auto":
            fx.mode = pref
            return
        if theme_fx in ("rain", "wind"):
            fx.mode = theme_fx
            return
        if code is None:
            fx.mode = "wind"
            return
        k = kind_of(code)
        if k in ("rain", "storm", "snow", "clear"):
            fx.mode = k
        elif wind_kmh >= 18:
            fx.mode = "wind"
        else:
            fx.mode = "wind"

    def render(self):
        d = self.data
        if not d or "temp" not in self.w:
            return
        th = self.th
        cur, daily, hourly = d["current"], d["daily"], d["hourly"]
        now = datetime.fromisoformat(cur["time"])
        code = cur["weather_code"]
        i0 = self.hour_index()
        wind_kmh = num(cur["wind_speed_10m"])

        self.update_fx_mode(code, wind_kmh)

        self.w["city"].text = self.city_label
        self.w["date"].text = f"{now.strftime('%A, %d %b %Y')}  •  Updated {self.stamp}"
        self.w["status_badge"].text = "CACHED" if self.offline else "● LIVE"
        self.w["status_badge"].color = hx("#f59e0b") if self.offline else th["ok"]

        self.w["temp"].text = f"{self.t(cur['temperature_2m'])}°{self.unit}"
        self.w["cond"].text = desc_of(code)
        self.w["icon"].kind = kind_of(code)
        self.w["hl"].text = (f"H: {self.t(daily['temperature_2m_max'][0])}°   "
                             f"L: {self.t(daily['temperature_2m_min'][0])}°   "
                             f"Feels {self.t(cur['apparent_temperature'])}°   "
                             f"Dew {self.t(hourly['dew_point_2m'][i0])}°")

        # Sunrise / Sunset inline
        sr = self.clock_txt(datetime.fromisoformat(daily["sunrise"][0]))
        ss = self.clock_txt(datetime.fromisoformat(daily["sunset"][0]))
        self.w["sun_inline"].text = f"Rise {sr}  •  Set {ss}"

        # 6-slot Hourly Outlook (every 2 hours = next 12 hours on one screen)
        times = hourly["time"]
        hg = self.w["hours_grid"]
        hg.clear_widgets()
        for step in range(6):
            i = i0 + step * 2
            if i >= len(times):
                break
            c = Card(th["card"], radius=12, orientation="vertical", padding=[dp(3), dp(5)])
            c.add_widget(self.lbl(self.hour_txt(datetime.fromisoformat(times[i])), 10,
                                  th["muted"], h=14, halign="center"))
            c.add_widget(WeatherIcon(kind=kind_of(hourly["weather_code"][i])))
            c.add_widget(self.lbl(f"{self.t(hourly['temperature_2m'][i])}°", 13, h=16,
                                  halign="center", bold=True))
            pr = hourly["precipitation_probability"][i]
            c.add_widget(self.lbl(f"{pr}%" if pr is not None else "0%", 10, th["water"],
                                  h=14, halign="center"))
            hg.add_widget(c)

        # 4 Telemetry Cards
        hv = self.w["hl_vals"]
        rain = max([x for x in hourly["precipitation_probability"][i0:i0 + 12]
                    if x is not None] or [0])
        hv["PRECIPITATION"][0].text = f"{rain}%"
        hv["PRECIPITATION"][1].text = "Peak chance (12h)"

        deg = num(cur.get("wind_direction_10m"))
        gust = self.wind_text(cur.get("wind_gusts_10m"))
        hv["WIND & GUSTS"][0].text = self.wind_text(wind_kmh)
        hv["WIND & GUSTS"][1].text = f"{compass(deg)} • Gusts {gust}"

        uv = num(hourly["uv_index"][i0])
        ulabel, ucolor = uv_label(uv)
        aqi = self.aq.get("current", {}).get("us_aqi") if self.aq else None
        if aqi is not None:
            alabel, _ = aqi_label(aqi)
            hv["UV & AIR QUALITY"][0].text = f"UV {uv:.1f}  |  AQI {round(aqi)}"
            hv["UV & AIR QUALITY"][1].text = f"{ulabel} UV • {alabel} Air"
        else:
            hv["UV & AIR QUALITY"][0].text = f"UV {uv:.1f}"
            hv["UV & AIR QUALITY"][1].text = f"{ulabel} exposure"
        hv["UV & AIR QUALITY"][1].color = hx(ucolor)

        hum = num(cur["relative_humidity_2m"])
        press = round(num(cur.get("pressure_msl"), 1013))
        hv["HUMIDITY & PRESSURE"][0].text = f"{round(hum)}%  •  {press} hPa"
        hv["HUMIDITY & PRESSURE"][1].text = f"{humidity_label(hum)} • {beaufort(wind_kmh)}"

    def render_chips(self):
        if "chips" not in self.w:
            return
        th = self.th
        chips = self.w["chips"]
        chips.clear_widgets()
        cur_key = ckey(self.cur) if self.cur else None
        for c in self.cfg["saved"][:4]:
            on = ckey(c) == cur_key
            chips.add_widget(RBtn(th["accent"] if on else th["card2"],
                                  fg=(1, 1, 1, 1) if on else th["text"], radius=14,
                                  text=c["name"], font_size=sp(12), bold=on,
                                  on_press=lambda b, c=c: self.pick_city(c)))

    def make_tips(self):
        d = self.data
        cur, daily, hourly = d["current"], d["daily"], d["hourly"]
        i0 = self.hour_index()
        rain = max([x for x in hourly["precipitation_probability"][i0:i0 + 12]
                    if x is not None] or [0])
        temp = num(cur["temperature_2m"])
        uvmax = num(daily["uv_index_max"][0])
        wind = num(cur["wind_speed_10m"])
        vis = hourly["visibility"][i0]
        aqi = self.aq.get("current", {}).get("us_aqi") if self.aq else None

        if rain >= 60:
            return f"High rain risk ({rain}%) — plan indoor logistics & carry rain gear."
        if wind >= 40:
            return f"High wind alert ({self.wind_text(wind)}) — secure outdoor equipment."
        if aqi is not None and aqi > 150:
            return f"Unhealthy air (AQI {round(aqi)}) — limit prolonged outdoor shifts."
        if temp >= 36:
            return "Extreme heat advisory — schedule hydration breaks & avoid midday sun."
        if temp <= 6:
            return "Cold weather alert — thermal gear recommended for outdoor staff."
        if uvmax >= 7:
            return f"High UV peak ({uvmax:.0f}) — UV protection advised between 11 AM–3 PM."
        if vis is not None and vis < 2500:
            return "Reduced visibility — exercise caution for transit & fleet operations."
        return "Optimal conditions — clear operations window for travel and field work."

    def render_tips(self):
        if not self.data or "advisory" not in self.w:
            return
        self.w["advisory"].text = self.make_tips()

    # ================= TELEMETRY (DETAILS) =================
    def screen_details(self):
        th = self.th
        sv, box = self.scroll_page()
        box.add_widget(self.lbl("Atmospheric Telemetry", 20, h=32, bold=True))
        wd = {}

        wc = Card(th["card"], radius=18, size_hint_y=None, height=dp(156),
                  padding=dp(14), spacing=dp(10))
        wd["dial"] = WindDial(th["track"], th["muted"], th["accent"], hx("#ef4444"),
                              size_hint_x=None, width=dp(120))
        wc.add_widget(wd["dial"])
        col = BoxLayout(orientation="vertical")
        col.add_widget(self.lbl("WIND VECTOR", 11, th["muted"], h=18, bold=True))
        wd["speed"] = self.lbl("--", 28, bold=True)
        col.add_widget(wd["speed"])
        wd["gust"] = self.lbl("", 12, th["muted"], h=20)
        wd["dir"] = self.lbl("", 12, h=20)
        wd["bf"] = self.lbl("", 12, th["water"], h=20)
        for k in ("gust", "dir", "bf"):
            col.add_widget(wd[k])
        wc.add_widget(col)
        box.add_widget(wc)
        self.w["wind"] = wd

        hd = {}
        hc = Card(th["card"], radius=18, orientation="vertical", size_hint_y=None,
                  height=dp(136), padding=dp(14), spacing=dp(4))
        hc.add_widget(self.lbl("RELATIVE HUMIDITY", 11, th["muted"], h=18, bold=True))
        row = BoxLayout(size_hint_y=None, height=dp(40))
        hd["val"] = self.lbl("--", 28, bold=True)
        hd["label"] = self.lbl("", 14, th["muted"], halign="right")
        row.add_widget(hd["val"])
        row.add_widget(hd["label"])
        hc.add_widget(row)
        hd["bar"] = RangeBar(th["track"], th["water"], lo=0, hi=0, mn=0, mx=100,
                             size_hint_y=None, height=dp(12))
        hc.add_widget(hd["bar"])
        hd["dew"] = self.lbl("", 12, th["muted"], h=22)
        hc.add_widget(hd["dew"])
        box.add_widget(hc)
        self.w["hum"] = hd

        grid = GridLayout(cols=2, spacing=dp(10), size_hint_y=None, height=dp(190))
        self.w["stats"] = {}
        for title in ("PRESSURE", "VISIBILITY", "CLOUD COVER", "UV INDEX"):
            c, v, s = self.stat_card(title, 20)
            self.w["stats"][title] = (v, s)
            grid.add_widget(c)
        box.add_widget(grid)

        ad = {}
        ac = Card(th["card"], radius=18, orientation="vertical", size_hint_y=None,
                  height=dp(156), padding=dp(14), spacing=dp(4))
        ac.add_widget(self.lbl("AIR QUALITY (US AQI)", 11, th["muted"], h=18, bold=True))
        row = BoxLayout(size_hint_y=None, height=dp(40))
        ad["val"] = self.lbl("--", 28, bold=True)
        ad["label"] = self.lbl("", 14, halign="right", bold=True)
        row.add_widget(ad["val"])
        row.add_widget(ad["label"])
        ac.add_widget(row)
        ad["bar"] = RangeBar(th["track"], hx("#10b981"), lo=0, hi=0, mn=0, mx=300,
                             size_hint_y=None, height=dp(12))
        ac.add_widget(ad["bar"])
        ad["pm"] = self.lbl("", 12, th["muted"], h=22)
        ac.add_widget(ad["pm"])
        ad["note"] = self.lbl("", 11, th["muted"], h=20)
        ac.add_widget(ad["note"])
        box.add_widget(ac)
        self.w["aqi"] = ad

        mc = Card(th["card"], radius=18, orientation="vertical", size_hint_y=None,
                  height=dp(78), padding=dp(14))
        mc.add_widget(self.lbl("LUNAR PHASE", 11, th["muted"], h=18, bold=True))
        self.w["moon"] = self.lbl("--", 16, bold=True)
        mc.add_widget(self.w["moon"])
        box.add_widget(mc)
        return sv

    def render_details(self):
        if not self.data or "wind" not in self.w:
            return
        d = self.data
        cur, hourly = d["current"], d["hourly"]
        i0 = self.hour_index()

        wd = self.w["wind"]
        kmh = num(cur["wind_speed_10m"])
        deg = num(cur.get("wind_direction_10m"))
        wd["dial"].deg = deg
        wd["speed"].text = self.wind_text(kmh)
        wd["gust"].text = f"Gusts up to {self.wind_text(cur.get('wind_gusts_10m'))}"
        wd["dir"].text = f"From {compass(deg)} ({round(deg)}°)"
        wd["bf"].text = beaufort(kmh)

        hd = self.w["hum"]
        hum = num(cur["relative_humidity_2m"])
        hd["val"].text = f"{round(hum)}%"
        hd["label"].text = humidity_label(hum)
        hd["bar"].hi = hum
        dew = hourly["dew_point_2m"][i0]
        hd["dew"].text = f"Dew point {self.t(dew)}°{self.unit}"

        st = self.w["stats"]
        p = num(cur.get("pressure_msl"), 1013)
        st["PRESSURE"][0].text = f"{round(p)} hPa"
        st["PRESSURE"][1].text = "Low" if p < 1009 else ("High" if p > 1022 else "Normal")

        vis = hourly["visibility"][i0]
        if vis is None:
            st["VISIBILITY"][0].text = "--"
            st["VISIBILITY"][1].text = ""
        else:
            km = vis / 1000
            st["VISIBILITY"][0].text = f"{km:.1f} km"
            st["VISIBILITY"][1].text = ("Excellent" if km >= 10 else "Good" if km >= 5
                                        else "Moderate" if km >= 2 else "Poor")

        cc = num(cur.get("cloud_cover"))
        st["CLOUD COVER"][0].text = f"{round(cc)}%"
        st["CLOUD COVER"][1].text = ("Clear" if cc < 20 else "Partly Cloudy" if cc < 60
                                     else "Mostly Cloudy" if cc < 85 else "Overcast")

        uv = num(hourly["uv_index"][i0])
        ulabel, ucolor = uv_label(uv)
        st["UV INDEX"][0].text = f"{uv:.1f}"
        st["UV INDEX"][1].text = ulabel
        st["UV INDEX"][1].color = hx(ucolor)

        ad = self.w["aqi"]
        aqi = self.aq.get("current", {}).get("us_aqi") if self.aq else None
        if aqi is None:
            ad["val"].text = "--"
            ad["label"].text = ""
            ad["bar"].hi = 0
            ad["pm"].text = ""
            ad["note"].text = "Air quality telemetry unavailable for this station."
        else:
            alabel, acolor = aqi_label(aqi)
            ad["val"].text = f"{round(aqi)}"
            ad["label"].text = alabel
            ad["label"].color = hx(acolor)
            ad["bar"].fill = hx(acolor)
            ad["bar"].hi = min(aqi, 300)
            ad["bar"].redraw()
            c = self.aq["current"]
            ad["pm"].text = f"PM2.5: {num(c.get('pm2_5')):.0f}   PM10: {num(c.get('pm10')):.0f}  (µg/m³)"
            ad["note"].text = ("Clean air for outdoor operations." if aqi <= 50 else
                               "Sensitive groups should limit exposure." if aqi <= 150
                               else "Limit prolonged outdoor activity.")

        name, illum = moon_info()
        self.w["moon"].text = f"{name}  •  {illum}% Illuminated"

    # ================= 7-DAY FORECAST =================
    def screen_week(self):
        th = self.th
        sv, box = self.scroll_page()
        self.w["week_title"] = self.lbl("7-Day Outlook", 20, h=32, bold=True)
        box.add_widget(self.w["week_title"])

        cc = Card(th["card"], radius=18, orientation="vertical", size_hint_y=None,
                  height=dp(210), padding=dp(14), spacing=dp(4))
        self.w["chart_cap"] = self.lbl("24-Hour Temperature Curve", 12, th["muted"], h=20)
        cc.add_widget(self.w["chart_cap"])
        self.w["chart"] = TempChart(th["fill"], th["track"])
        cc.add_widget(self.w["chart"])
        self.w["chart_x"] = BoxLayout(size_hint_y=None, height=dp(18))
        cc.add_widget(self.w["chart_x"])
        box.add_widget(cc)

        self.w["week_rows"] = self.v_container(7)
        box.add_widget(self.w["week_rows"])
        return sv

    def render_week(self):
        if not self.data or "week_rows" not in self.w:
            return
        th = self.th
        d = self.data["daily"]
        hourly = self.data["hourly"]
        i0 = self.hour_index()
        self.w["week_title"].text = f"7-Day Outlook • {self.city_label}"

        vals = [self.tv(x) for x in hourly["temperature_2m"][i0:i0 + 24]]
        times = hourly["time"][i0:i0 + 24]
        if vals:
            self.w["chart"].vals = vals
            self.w["chart_cap"].text = f"Next 24h Curve   Low {min(vals)}°   High {max(vals)}°"
            cx = self.w["chart_x"]
            cx.clear_widgets()
            for idx in (0, 6, 12, 18, 23):
                if idx < len(times):
                    cx.add_widget(self.lbl(self.hour_txt(datetime.fromisoformat(times[idx])),
                                           10, th["muted"], halign="center"))

        rows = self.w["week_rows"]
        rows.clear_widgets()
        his = [self.tv(x) for x in d["temperature_2m_max"]]
        los = [self.tv(x) for x in d["temperature_2m_min"]]
        mn, mx = min(los), max(his)
        for i, day in enumerate(d["time"]):
            dt = datetime.fromisoformat(day)
            r = Card(th["card"], radius=14, size_hint_y=None, height=dp(58),
                     padding=dp(10), spacing=dp(6))
            name = "Today" if i == 0 else dt.strftime("%a")
            r.add_widget(self.lbl(name, 14, size_hint_x=0.2, bold=(i == 0)))
            r.add_widget(WeatherIcon(kind=kind_of(d["weather_code"][i]),
                                     size_hint_x=None, width=dp(36)))
            p = d["precipitation_probability_max"][i]
            r.add_widget(self.lbl(f"{p if p is not None else 0}%", 12, th["water"],
                                  size_hint_x=0.14, halign="center"))
            r.add_widget(self.lbl(f"{los[i]}°", 13, th["muted"], size_hint_x=0.12, halign="right"))
            r.add_widget(RangeBar(th["track"], th["fill"], lo=los[i], hi=his[i], mn=mn, mx=mx,
                                  size_hint_x=0.3))
            r.add_widget(self.lbl(f"{his[i]}°", 14, size_hint_x=0.12, bold=True))
            rows.add_widget(r)

    # ================= SAVED CITIES =================
    def screen_cities(self):
        th = self.th
        sv, box = self.scroll_page()
        box.add_widget(self.lbl("Monitored Locations", 20, h=32, bold=True))
        sb, inp = self.search_box("Add city to watchlist...", self.add_city, "Add")
        box.add_widget(sb)
        self.w["add_status"] = self.lbl("", 12, th["muted"], h=18)
        box.add_widget(self.w["add_status"])
        self.w["city_rows"] = self.v_container(8)
        box.add_widget(self.w["city_rows"])
        return sv

    def render_cities(self):
        if "city_rows" not in self.w:
            return
        th = self.th
        rows = self.w["city_rows"]
        rows.clear_widgets()
        for c in self.cfg["saved"]:
            d = self.other_data.get(ckey(c))
            kind = kind_of(d["current"]["weather_code"]) if d else "cloud"
            temp = f"{self.t(d['current']['temperature_2m'])}°{self.unit}" if d else "--"
            sub = ", ".join(x for x in (c.get("admin"), c.get("country")) if x)

            r = Card(th["card"], radius=14, size_hint_y=None, height=dp(62),
                     padding=dp(10), spacing=dp(8))
            r.add_widget(WeatherIcon(kind=kind, size_hint_x=None, width=dp(40)))
            info = BoxLayout(orientation="vertical")
            info.add_widget(self.lbl(c["name"], 15, bold=True))
            info.add_widget(self.lbl(sub, 11, th["muted"]))
            r.add_widget(info)
            r.add_widget(self.lbl(temp, 17, size_hint_x=None, width=dp(60), halign="right", bold=True))
            r.add_widget(RBtn(th["accent"], text="Open", size_hint_x=None, width=dp(56), bold=True,
                              on_press=lambda b, c=c: self.pick_city(c)))
            r.add_widget(RBtn(th["card2"], fg=th["muted"], text="✕", size_hint_x=None,
                              width=dp(36), on_press=lambda b, c=c: self.remove_city(c)))
            rows.add_widget(r)

    def add_city(self, c):
        if any(ckey(x) == ckey(c) for x in self.cfg["saved"]):
            self.w["add_status"].text = f"{c['name']} is already in your list"
            return
        self.cfg["saved"].append(c)
        self.save_config()
        self.w["add_status"].text = f"Added {c['name']}"
        self.render_cities()
        self.render_chips()
        self.load_other_cities()

    def remove_city(self, c):
        self.cfg["saved"] = [x for x in self.cfg["saved"] if ckey(x) != ckey(c)]
        self.save_config()
        self.render_cities()
        self.render_chips()

    # ================= SETTINGS & THEMES =================
    def screen_settings(self):
        th = self.th
        sv, box = self.scroll_page()
        box.add_widget(self.lbl("Themes & Preferences", 20, h=32, bold=True))

        card = Card(th["card"], radius=18, orientation="vertical", size_hint_y=None,
                    padding=dp(14), spacing=dp(8))
        card.bind(minimum_height=card.setter("height"))

        card.add_widget(self.lbl("Visual Theme", 13, th["muted"], h=20, bold=True))
        card.add_widget(self.seg([("Midnight", "Midnight"), ("Rain", "Rain"),
                                  ("Wind", "Wind"), ("Light", "Light")],
                                 self.cfg["theme"],
                                 lambda k: Clock.schedule_once(lambda dt: self.set_theme(k), 0.02)))

        card.add_widget(self.lbl("Live Atmospheric Effect", 13, th["muted"], h=20, bold=True))
        card.add_widget(self.seg([("auto", "Auto"), ("rain", "Rain"),
                                  ("wind", "Wind"), ("off", "Off")],
                                 self.cfg.get("fx", "auto"), self.set_fx))

        card.add_widget(self.lbl("Temperature Unit", 13, th["muted"], h=20, bold=True))
        self.w["unit_seg"] = self.seg([("C", "Celsius (°C)"), ("F", "Fahrenheit (°F)")],
                                      self.unit, lambda k: self.set_unit(k))
        card.add_widget(self.w["unit_seg"])

        card.add_widget(self.lbl("Wind Speed Unit", 13, th["muted"], h=20, bold=True))
        card.add_widget(self.seg([("kmh", "km/h"), ("ms", "m/s"), ("mph", "mph")],
                                 self.cfg["wind"], self.set_wind))

        card.add_widget(self.lbl("Clock Format", 13, th["muted"], h=20, bold=True))
        card.add_widget(self.seg([("12", "12-Hour"), ("24", "24-Hour")],
                                 self.cfg["clock"], self.set_clock))

        d = self.cfg["default"]
        self.w["default_lbl"] = self.lbl(f"Primary Station: {self.label_of(d)}", 13,
                                         th["muted"], h=22)
        card.add_widget(self.w["default_lbl"])
        sb, inp = self.search_box("Change primary station...", self.set_default, "Set")
        card.add_widget(sb)
        box.add_widget(card)

        about = Card(th["card"], radius=16, orientation="vertical", size_hint_y=None,
                     height=dp(76), padding=dp(14))
        about.add_widget(self.lbl("SkySense Pro v3.0 • Enterprise Weather Suite", 14, h=22, bold=True))
        about.add_widget(self.lbl("High-precision telemetry with offline caching & live particle engine.",
                                  11, th["muted"], h=20))
        box.add_widget(about)
        return sv

    def set_theme(self, mode):
        self.cfg["theme"] = mode
        self.th = self.make_theme(mode)
        self.save_config()
        current = self.sm.current
        self.root_box.clear_widgets()
        self.build_ui()
        self.go(current)
        self.render_all()

    def set_fx(self, fx_mode):
        self.cfg["fx"] = fx_mode
        self.save_config()
        code = self.data["current"]["weather_code"] if self.data else None
        wind = num(self.data["current"]["wind_speed_10m"], 18) if self.data else 18
        self.update_fx_mode(code, wind)

    def set_unit(self, u):
        self.unit = u
        self.save_config()
        if "unit_btn" in self.w:
            self.w["unit_btn"].text = f"°{u}"
        if "unit_seg" in self.w:
            self.w["unit_seg"].paint(u)
        self.render_all()

    def set_wind(self, k):
        self.cfg["wind"] = k
        self.save_config()
        self.render_all()

    def set_clock(self, k):
        self.cfg["clock"] = k
        self.save_config()
        self.render_all()

    def set_default(self, c):
        self.cfg["default"] = c
        self.save_config()
        if "default_lbl" in self.w:
            self.w["default_lbl"].text = f"Primary Station: {self.label_of(c)}"
        self.pick_city(c)

    # ================= Data Loading =================
    def pick_city(self, c):
        self.load_city(c)
        self.go("home")

    def refresh(self, silent=False):
        if not self.cur:
            return
        if not silent and "status_badge" in self.w:
            self.w["status_badge"].text = "SYNCING..."
        self.load_city(self.cur)
        self.load_other_cities()

    def load_city(self, c):
        self.cur = c
        if self.data is None and "city" in self.w:
            self.w["city"].text = f"Connecting to {c['name']}..."

        def work():
            try:
                wx = fetch_weather(c["lat"], c["lon"])
            except Exception:
                Clock.schedule_once(lambda dt: self.on_fail(c))
                return
            try:
                aq = fetch_air(c["lat"], c["lon"])
            except Exception:
                aq = None
            Clock.schedule_once(lambda dt: self.on_loaded(c, wx, aq))
        threading.Thread(target=work, daemon=True).start()

    def on_loaded(self, c, wx, aq):
        if not self.cur or ckey(c) != ckey(self.cur):
            return
        self.data, self.aq = wx, aq
        self.city_label = self.label_of(c)
        self.offline = False
        self.stamp = self.clock_txt(datetime.now())
        self.save_cache()
        self.render_all()

    def on_fail(self, c):
        if self.data is None:
            if "city" in self.w:
                self.w["city"].text = "Offline — Check Connection"
            return
        self.offline = True
        self.render_all()

    def load_other_cities(self):
        def work(c):
            try:
                self.other_data[ckey(c)] = fetch_weather(c["lat"], c["lon"], 1)
                Clock.schedule_once(lambda dt: self.render_cities())
            except Exception:
                pass
        for c in self.cfg["saved"]:
            threading.Thread(target=work, args=(c,), daemon=True).start()

    def render_all(self):
        self.render_chips()
        if not self.data:
            return
        self.render()
        self.render_tips()
        self.render_details()
        self.render_week()
        self.render_cities()


if __name__ == "__main__":
    SkySenseApp().run()