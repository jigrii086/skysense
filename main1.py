"""
SkySense Mobile v2 - weather app (Kivy + Open-Meteo, no API key)

Test on PC first:   pip install kivy certifi   ->   python main.py
Then build the APK with Buildozer (requirements stay the same).
File name MUST stay main.py (Buildozer looks for it).

Pages:  Home | Details | Week | Cities | More(Settings)
"""
import json
import os
import ssl
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from math import cos, pi, radians, sin

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.properties import ListProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.utils import get_color_from_hex as hx
from kivy.utils import platform

if platform not in ("android", "ios"):
    Window.size = (390, 800)  # phone-sized window when testing on PC

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
WX_URL = "https://api.open-meteo.com/v1/forecast"
AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

# --- HTTPS without the "requests" package (fewer dependencies = easier APK build) ---
try:
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:
    SSL_CTX = ssl.create_default_context()


def http_get_json(url, params, timeout=12):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": "SkySense/2.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as resp:
        return json.loads(resp.read().decode("utf-8"))


THEMES = {
    "Dark": dict(bg="#0a0f1e", nav="#0e1424", card="#111a2e", card2="#1b2846",
                 text="#ffffff", muted="#8a94ad", accent="#7c3aed",
                 track="#243357", fill="#f59e0b", water="#38bdf8"),
    "Light": dict(bg="#eef2f9", nav="#ffffff", card="#ffffff", card2="#e3e9f5",
                  text="#111827", muted="#6b7280", accent="#7c3aed",
                  track="#d5dcec", fill="#f59e0b", water="#0ea5e9"),
}

DEFAULT_CITY = {"name": "Islamabad", "country": "Pakistan", "admin": "",
                "lat": 33.69, "lon": 73.05}

DEFAULT_CONFIG = {
    "theme": "Dark",
    "unit": "C",        # C / F
    "wind": "kmh",      # kmh / ms / mph
    "clock": "12",      # 12 / 24
    "default": DEFAULT_CITY,
    "saved": [
        DEFAULT_CITY,
        {"name": "Lahore", "country": "Pakistan", "admin": "", "lat": 31.55, "lon": 74.34},
        {"name": "Karachi", "country": "Pakistan", "admin": "", "lat": 24.86, "lon": 67.01},
        {"name": "Dubai", "country": "UAE", "admin": "", "lat": 25.20, "lon": 55.27},
    ],
}

WIND_UNITS = {"kmh": ("km/h", 1.0), "ms": ("m/s", 1 / 3.6), "mph": ("mph", 0.621371)}

# WMO weather code -> description
DESC = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Cloudy",
    45: "Fog", 48: "Fog", 51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 71: "Light snow", 73: "Snow",
    75: "Heavy snow", 80: "Showers", 81: "Showers", 82: "Heavy showers",
    95: "Thunder storm", 96: "Thunder storm", 99: "Thunder storm",
}

COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
           "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]
BEAUFORT = ["Calm", "Light air", "Light breeze", "Gentle breeze", "Moderate breeze",
            "Fresh breeze", "Strong breeze", "Near gale", "Gale", "Strong gale",
            "Storm", "Violent storm", "Hurricane"]
BEAUFORT_LIMITS = [1, 6, 12, 20, 29, 39, 50, 62, 75, 89, 103, 118]


# ====================== helper functions ======================
def desc_of(code):
    return DESC.get(code, "Unknown")


def kind_of(code):
    """WMO code -> icon kind drawn by WeatherIcon."""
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
        return "Comfortable"
    if h < 80:
        return "Humid"
    return "Very humid"


def uv_label(uv):
    if uv < 3:
        return "Low", "#22c55e"
    if uv < 6:
        return "Moderate", "#eab308"
    if uv < 8:
        return "High", "#f97316"
    if uv < 11:
        return "Very high", "#ef4444"
    return "Extreme", "#a855f7"


def aqi_label(a):
    if a <= 50:
        return "Good", "#22c55e"
    if a <= 100:
        return "Moderate", "#eab308"
    if a <= 150:
        return "Unhealthy for sensitive", "#f97316"
    if a <= 200:
        return "Unhealthy", "#ef4444"
    if a <= 300:
        return "Very unhealthy", "#a855f7"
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


# ====================== network ======================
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


# ====================== custom widgets ======================
class Card(BoxLayout):
    """BoxLayout with a rounded background."""

    def __init__(self, bg, radius=16, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            self._col = Color(*bg)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size


class RBtn(Button):
    """Rounded flat button."""

    def __init__(self, bg, fg=(1, 1, 1, 1), radius=14, **kw):
        kw.setdefault("font_size", sp(14))
        super().__init__(background_normal="", background_down="",
                         background_color=(0, 0, 0, 0), color=fg, **kw)
        self._bg = bg
        with self.canvas.before:
            self._col = Color(*bg)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(radius)])
        self.bind(pos=self._upd, size=self._upd, state=self._state)

    def _upd(self, *a):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def _state(self, inst, val):
        r, g, b, a = self._bg
        self._col.rgba = (r, g, b, a * 0.7) if val == "down" else self._bg

    def set_bg(self, bg):
        self._bg = bg
        self._col.rgba = bg


class WeatherIcon(Widget):
    """Weather icon drawn with canvas shapes (no emoji / font needed)."""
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
        sun = hx("#f5b50a")
        light = hx("#c3cadc")
        dark = hx("#8794ad")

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
                         width=dp(1.4))
            if k == "clear":
                return

            if k == "partly":
                ox, oy, col = 0.08 * s, -0.12 * s, light
            elif k == "cloud":
                ox, oy, col = 0, -0.08 * s, light
            elif k in ("rain", "storm"):
                ox, oy, col = 0, 0.08 * s, dark
            else:  # snow, fog
                ox, oy, col = 0, 0.08 * s, light
            ccx, ccy = cx + ox, cy + oy
            self._cloud(ccx, ccy, s, col)
            yb = ccy - 0.14 * s  # bottom of the cloud

            if k == "rain":
                Color(0.38, 0.65, 0.98, 1)
                for dx in (-0.18, 0, 0.18):
                    x = ccx + dx * s
                    Line(points=[x, yb - 0.04 * s, x - 0.05 * s, yb - 0.2 * s], width=dp(1.6))
            elif k == "snow":
                Color(1, 1, 1, 1)
                for dx, dy in ((-0.18, 0.08), (0, 0.16), (0.18, 0.08), (-0.09, 0.24), (0.09, 0.24)):
                    Ellipse(pos=(ccx + dx * s - 0.03 * s, yb - dy * s), size=(0.07 * s, 0.07 * s))
            elif k == "storm":
                Color(*sun)
                Line(points=[ccx + 0.04 * s, yb, ccx - 0.06 * s, yb - 0.12 * s,
                             ccx + 0.04 * s, yb - 0.12 * s, ccx - 0.04 * s, yb - 0.28 * s],
                     width=dp(1.8))
            elif k == "fog":
                Color(*light)
                for dy in (0.06, 0.14, 0.22):
                    Line(points=[ccx - 0.3 * s, yb - dy * s, ccx + 0.3 * s, yb - dy * s],
                         width=dp(1.6))


class RangeBar(Widget):
    """Horizontal bar. Fills from lo to hi on a mn..mx scale."""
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
    """Simple line chart for the next hours."""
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
            Line(points=pts, width=dp(1.8))
            for i in range(0, len(v), 3):
                Ellipse(pos=(pts[2 * i] - dp(3), pts[2 * i + 1] - dp(3)), size=(dp(6), dp(6)))


class WindDial(Widget):
    """Compass ring with an arrow showing where the wind blows TO."""
    deg = NumericProperty(0)  # direction wind comes FROM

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
        r = s * 0.46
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


# ============================ app ============================
class SkySenseApp(App):
    # ---------- setup ----------
    def build(self):
        self.title = "SkySense"
        self.cfg_path = os.path.join(self.user_data_dir, "skysense_config.json")
        self.cache_path = os.path.join(self.user_data_dir, "skysense_cache.json")
        self.cfg = self.load_config()
        self.unit = self.cfg["unit"]
        self.th = self.make_theme(self.cfg["theme"])
        self.data = None       # forecast json of the current city
        self.aq = None         # air quality json
        self.cur = None        # current city dict
        self.city_label = ""
        self.stamp = ""
        self.offline = False
        self.other_data = {}
        self.w = {}
        Window.softinput_mode = "below_target"
        Window.bind(on_keyboard=self.on_key)

        top_pad = dp(26) if platform == "android" else 0
        self.root_box = BoxLayout(orientation="vertical", padding=[0, top_pad, 0, 0])
        self.build_ui()
        Clock.schedule_once(self.start, 0)
        Clock.schedule_interval(lambda dt: self.refresh(silent=True), 900)  # every 15 min
        return self.root_box

    def on_pause(self):
        return True

    def on_key(self, window, key, *args):
        """Android back button: go to Home first."""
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

    # ---------- storage ----------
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
        return {k: hx(v) for k, v in THEMES.get(mode, THEMES["Dark"]).items()}

    def label_of(self, c):
        return f"{c['name']}, {c['country']}" if c.get("country") else c["name"]

    # ---------- formatting ----------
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

    # ---------- small UI helpers ----------
    def lbl(self, text="", size=14, color=None, h=None, halign="left", **kw):
        l = Label(text=text, font_size=sp(size), color=color or self.th["text"],
                  halign=halign, valign="middle", **kw)
        l.bind(size=lambda inst, v: setattr(inst, "text_size", v))
        if h:
            l.size_hint_y = None
            l.height = dp(h)
        return l

    def tinput(self, hint, text=""):
        th = self.th
        return TextInput(hint_text=hint, text=text, multiline=False, font_size=sp(15),
                         background_normal="", background_active="",
                         background_color=th["card2"], foreground_color=th["text"],
                         hint_text_color=th["muted"], cursor_color=th["accent"],
                         padding=[dp(14), dp(12), dp(14), dp(8)])

    def scroll_page(self):
        sv = ScrollView(do_scroll_x=False, bar_width=0)
        box = BoxLayout(orientation="vertical", size_hint_y=None,
                        padding=dp(14), spacing=dp(12))
        box.bind(minimum_height=box.setter("height"))
        sv.add_widget(box)
        return sv, box

    def v_container(self, spacing=8):
        c = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(spacing))
        c.bind(minimum_height=c.setter("height"))
        return c

    def stat_card(self, title, value_size=22):
        th = self.th
        c = Card(th["card"], orientation="vertical", padding=dp(14))
        c.add_widget(self.lbl(title, 12, th["muted"], h=20))
        v = self.lbl("--", value_size)
        c.add_widget(v)
        s = self.lbl("", 11, th["muted"], h=18)
        c.add_widget(s)
        return c, v, s

    def seg(self, options, current, on_pick):
        """Segmented buttons. options = [(key, text), ...]"""
        th = self.th
        row = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        btns = {}

        def paint(cur):
            for k, b in btns.items():
                b.set_bg(th["accent"] if k == cur else th["card2"])
                b.color = (1, 1, 1, 1) if k == cur else th["text"]

        def pick(k):
            paint(k)
            on_pick(k)

        for k, text in options:
            b = RBtn(th["card2"], fg=th["text"], text=text,
                     on_release=lambda x, k=k: pick(k))
            btns[k] = b
            row.add_widget(b)
        paint(current)
        row.paint = paint
        return row

    def search_box(self, hint, on_pick, btn_text="Go", extras=()):
        """Text box with live city suggestions. on_pick(city_dict) is called on selection."""
        th = self.th
        box = self.v_container(6)
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        inp = self.tinput(hint)
        row.add_widget(inp)
        sugg = self.v_container(4)
        st = {"ev": None, "res": []}

        def clear():
            st["res"] = []
            sugg.clear_widgets()

        def pick(c):
            inp.text = ""
            clear()
            on_pick(c)

        def show(results, q, error=None):
            if inp.text.strip() != q:
                return  # user kept typing, ignore stale answer
            sugg.clear_widgets()
            st["res"] = results or []
            if error or not results:
                sugg.add_widget(self.lbl(error or "No matching city", 12, th["muted"], h=24))
                return
            for c in results:
                sub = ", ".join(x for x in (c.get("admin"), c.get("country")) if x)
                b = RBtn(th["card"], fg=th["text"], radius=10, size_hint_y=None,
                         height=dp(40), text=f"{c['name']}  ({sub})" if sub else c["name"])
                b.halign = "left"
                b.valign = "middle"
                b.bind(size=lambda i, v: setattr(i, "text_size", (v[0] - dp(24), v[1])))
                b.bind(on_release=lambda x, c=c: pick(c))
                sugg.add_widget(b)

        def fetch(q):
            def work():
                try:
                    res = geocode_search(q)
                    Clock.schedule_once(lambda dt: show(res, q))
                except Exception:
                    Clock.schedule_once(lambda dt: show([], q, "Search failed (check internet)"))
            threading.Thread(target=work, daemon=True).start()

        def on_text(inst, value):
            if st["ev"]:
                st["ev"].cancel()
                st["ev"] = None
            q = value.strip()
            if len(q) < 2:
                clear()
                return
            st["ev"] = Clock.schedule_once(lambda dt: fetch(q), 0.4)

        def submit(*a):
            if st["res"]:
                pick(st["res"][0])
                return
            q = inp.text.strip()
            if len(q) >= 2:
                fetch(q)

        inp.bind(text=on_text, on_text_validate=submit)
        row.add_widget(RBtn(th["accent"], text=btn_text, size_hint_x=None, width=dp(56),
                            on_release=submit))
        for e in extras:
            row.add_widget(e)
        box.add_widget(row)
        box.add_widget(sugg)
        return box, inp

    # ---------- layout ----------
    def build_ui(self):
        th = self.th
        self.w = {}
        Window.clearcolor = th["bg"]

        self.sm = ScreenManager(transition=NoTransition())
        for name, builder in (("home", self.screen_home), ("details", self.screen_details),
                              ("week", self.screen_week), ("cities", self.screen_cities),
                              ("settings", self.screen_settings)):
            s = Screen(name=name)
            s.add_widget(builder())
            self.sm.add_widget(s)
        self.root_box.add_widget(self.sm)

        nav = Card(th["nav"], radius=0, size_hint_y=None, height=dp(58),
                   padding=dp(6), spacing=dp(4))
        self.nav_btns = {}
        for name, text in (("home", "Home"), ("details", "Details"), ("week", "Week"),
                           ("cities", "Cities"), ("settings", "More")):
            b = RBtn(th["nav"], fg=th["muted"], text=text, font_size=sp(13),
                     on_release=lambda x, n=name: self.go(n))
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

    # ================= HOME =================
    def screen_home(self):
        th = self.th
        sv, box = self.scroll_page()

        self.w["unit_btn"] = RBtn(th["card2"], fg=th["text"], text=f"°{self.unit}",
                                  size_hint_x=None, width=dp(48),
                                  on_release=lambda b: self.set_unit("F" if self.unit == "C" else "C"))
        self.w["sync"] = RBtn(th["card2"], fg=th["text"], text="Sync", size_hint_x=None,
                              width=dp(52), on_release=lambda b: self.refresh())
        sb, inp = self.search_box("Search city...", self.pick_city, "Go",
                                  extras=[self.w["unit_btn"], self.w["sync"]])
        self.w["search"] = inp
        box.add_widget(sb)

        # quick-switch chips (saved cities)
        csv = ScrollView(do_scroll_y=False, bar_width=0, size_hint_y=None, height=dp(36))
        chips = BoxLayout(size_hint_x=None, spacing=dp(8))
        chips.bind(minimum_width=chips.setter("width"))
        csv.add_widget(chips)
        self.w["chips"] = chips
        box.add_widget(csv)

        # main card
        main = Card(th["card"], radius=24, orientation="vertical", size_hint_y=None,
                    height=dp(290), padding=dp(18), spacing=dp(2))
        self.w["city"] = self.lbl("Loading...", 14, th["muted"], h=22)
        self.w["day"] = self.lbl("", 26, h=34)
        self.w["date"] = self.lbl("", 13, th["muted"], h=20)
        main.add_widget(self.w["city"])
        main.add_widget(self.w["day"])
        main.add_widget(self.w["date"])

        mid = BoxLayout(spacing=dp(6))
        left = BoxLayout(orientation="vertical")
        self.w["temp"] = self.lbl("--°", 56)
        self.w["cond"] = self.lbl("", 18, h=28)
        left.add_widget(self.w["temp"])
        left.add_widget(self.w["cond"])
        mid.add_widget(left)
        self.w["icon"] = WeatherIcon(size_hint_x=0.8)
        mid.add_widget(self.w["icon"])
        main.add_widget(mid)
        self.w["hl"] = self.lbl("", 13, th["muted"], h=24)
        main.add_widget(self.w["hl"])
        self.w["updated"] = self.lbl("", 11, th["muted"], h=18)
        main.add_widget(self.w["updated"])
        box.add_widget(main)

        # smart tips
        tips = Card(th["card"], orientation="vertical", size_hint_y=None,
                    padding=dp(14), spacing=dp(4))
        tips.bind(minimum_height=tips.setter("height"))
        self.w["tips"] = tips
        box.add_widget(tips)

        # hourly
        box.add_widget(self.lbl("Next 24 hours", 15, h=24))
        hsv = ScrollView(do_scroll_y=False, bar_width=0, size_hint_y=None, height=dp(128))
        hours = BoxLayout(size_hint_x=None, spacing=dp(8))
        hours.bind(minimum_width=hours.setter("width"))
        hsv.add_widget(hours)
        self.w["hours"] = hours
        box.add_widget(hsv)

        # highlights
        box.add_widget(self.lbl("Today Highlight", 15, h=24))
        grid = GridLayout(cols=2, spacing=dp(10), size_hint_y=None, height=dp(222))
        self.w["hl_vals"] = {}
        for title in ("Chance of Rain", "UV Index", "Wind", "Humidity"):
            c, v, s = self.stat_card(title, 24)
            self.w["hl_vals"][title] = (v, s)
            grid.add_widget(c)
        box.add_widget(grid)

        # sun
        sun = Card(th["card"], size_hint_y=None, height=dp(84), padding=dp(10))
        self.w["sun_vals"] = {}
        for title in ("Sunrise", "Sunset", "Day length"):
            c = BoxLayout(orientation="vertical")
            c.add_widget(self.lbl(title, 12, th["muted"], h=22, halign="center"))
            v = self.lbl("--", 17, halign="center")
            c.add_widget(v)
            self.w["sun_vals"][title] = v
            sun.add_widget(c)
        box.add_widget(sun)
        return sv

    def render(self):
        d = self.data
        if not d or "temp" not in self.w:
            return
        th = self.th
        cur, daily, hourly = d["current"], d["daily"], d["hourly"]
        now = datetime.fromisoformat(cur["time"])
        code = cur["weather_code"]
        i0 = self.hour_index()

        self.w["city"].text = self.city_label
        self.w["day"].text = now.strftime("%A")
        self.w["date"].text = now.strftime("%d %b, %Y")
        self.w["temp"].text = f"{self.t(cur['temperature_2m'])}°{self.unit}"
        self.w["cond"].text = desc_of(code)
        self.w["icon"].kind = kind_of(code)
        self.w["hl"].text = (f"High {self.t(daily['temperature_2m_max'][0])}°   "
                             f"Low {self.t(daily['temperature_2m_min'][0])}°   "
                             f"Feels like {self.t(cur['apparent_temperature'])}°")
        if self.offline:
            self.w["updated"].text = f"Offline - showing saved data ({self.stamp})"
        else:
            self.w["updated"].text = f"Updated {self.stamp}"

        # hourly strip
        times = hourly["time"]
        hours = self.w["hours"]
        hours.clear_widgets()
        for k in range(24):
            i = i0 + k
            if i >= len(times):
                break
            c = Card(th["card2"], orientation="vertical", size_hint_x=None, width=dp(62),
                     padding=dp(6))
            c.add_widget(self.lbl(self.hour_txt(datetime.fromisoformat(times[i])), 12, h=18,
                                  halign="center"))
            c.add_widget(WeatherIcon(kind=kind_of(hourly["weather_code"][i])))
            c.add_widget(self.lbl(f"{self.t(hourly['temperature_2m'][i])}°", 14, h=20,
                                  halign="center"))
            pr = hourly["precipitation_probability"][i]
            c.add_widget(self.lbl(f"{pr}%" if pr is not None else "", 10, th["water"], h=16,
                                  halign="center"))
            hours.add_widget(c)

        # highlights
        hv = self.w["hl_vals"]
        rain = max([x for x in hourly["precipitation_probability"][i0:i0 + 12]
                    if x is not None] or [0])
        hv["Chance of Rain"][0].text = f"{rain}%"
        hv["Chance of Rain"][1].text = "Next 12 hours"

        uv = num(hourly["uv_index"][i0])
        ulabel, ucolor = uv_label(uv)
        hv["UV Index"][0].text = f"{uv:.1f}"
        hv["UV Index"][1].text = ulabel
        hv["UV Index"][1].color = hx(ucolor)

        deg = num(cur.get("wind_direction_10m"))
        hv["Wind"][0].text = self.wind_text(cur["wind_speed_10m"])
        hv["Wind"][1].text = f"From {compass(deg)}  -  {beaufort(num(cur['wind_speed_10m']))}"

        hum = num(cur["relative_humidity_2m"])
        hv["Humidity"][0].text = f"{round(hum)}%"
        hv["Humidity"][1].text = humidity_label(hum)

        # sun
        sv = self.w["sun_vals"]
        sv["Sunrise"].text = self.clock_txt(datetime.fromisoformat(daily["sunrise"][0]))
        sv["Sunset"].text = self.clock_txt(datetime.fromisoformat(daily["sunset"][0]))
        secs = int(daily["daylight_duration"][0])
        sv["Day length"].text = f"{secs // 3600}h {(secs % 3600) // 60}m"

    def render_chips(self):
        if "chips" not in self.w:
            return
        th = self.th
        chips = self.w["chips"]
        chips.clear_widgets()
        cur_key = ckey(self.cur) if self.cur else None
        for c in self.cfg["saved"]:
            on = ckey(c) == cur_key
            chips.add_widget(RBtn(th["accent"] if on else th["card2"],
                                  fg=(1, 1, 1, 1) if on else th["text"], radius=18,
                                  text=c["name"], size_hint_x=None,
                                  width=dp(28 + 8 * len(c["name"])),
                                  on_release=lambda b, c=c: self.pick_city(c)))

    def make_tips(self):
        d = self.data
        cur, daily, hourly = d["current"], d["daily"], d["hourly"]
        i0 = self.hour_index()
        tips = []
        rain = max([x for x in hourly["precipitation_probability"][i0:i0 + 12]
                    if x is not None] or [0])
        temp = num(cur["temperature_2m"])
        uvmax = num(daily["uv_index_max"][0])
        wind = num(cur["wind_speed_10m"])
        hum = num(cur["relative_humidity_2m"])
        vis = hourly["visibility"][i0]
        aqi = None
        if self.aq:
            aqi = self.aq.get("current", {}).get("us_aqi")

        if rain >= 50:
            tips.append(f"Rain likely ({rain}%) - carry an umbrella.")
        if temp >= 35:
            tips.append("Very hot - drink water and avoid direct sun.")
        elif temp <= 8:
            tips.append("Cold outside - wear warm clothes.")
        if uvmax >= 6:
            tips.append("High UV today - use sunscreen, avoid midday sun.")
        if wind >= 40:
            tips.append("Strong winds - secure loose things outside.")
        if aqi is not None and aqi > 100:
            tips.append("Air quality is poor - consider a mask outdoors.")
        if hum >= 80 and temp >= 28:
            tips.append("Hot and muggy - it will feel sticky.")
        if vis is not None and vis < 2000:
            tips.append("Low visibility - drive carefully.")
        if not tips:
            tips.append("Weather looks calm - good day to go outside.")
        return tips[:3]

    def render_tips(self):
        if not self.data or "tips" not in self.w:
            return
        th = self.th
        box = self.w["tips"]
        box.clear_widgets()
        box.add_widget(self.lbl("Smart tips", 14, th["muted"], h=22))
        for tip in self.make_tips():
            box.add_widget(self.lbl(tip, 13, h=36))

    # ================= DETAILS =================
    def screen_details(self):
        th = self.th
        sv, box = self.scroll_page()
        box.add_widget(self.lbl("Details", 22, h=36))
        wd = {}

        # wind
        wc = Card(th["card"], radius=20, size_hint_y=None, height=dp(170),
                  padding=dp(14), spacing=dp(10))
        wd["dial"] = WindDial(th["track"], th["muted"], th["accent"], hx("#ef4444"),
                              size_hint_x=None, width=dp(130))
        wc.add_widget(wd["dial"])
        col = BoxLayout(orientation="vertical")
        col.add_widget(self.lbl("Wind", 13, th["muted"], h=20))
        wd["speed"] = self.lbl("--", 30)
        col.add_widget(wd["speed"])
        wd["gust"] = self.lbl("", 13, th["muted"], h=22)
        wd["dir"] = self.lbl("", 13, h=22)
        wd["bf"] = self.lbl("", 13, th["muted"], h=22)
        for k in ("gust", "dir", "bf"):
            col.add_widget(wd[k])
        wc.add_widget(col)
        box.add_widget(wc)
        self.w["wind"] = wd

        # humidity
        hd = {}
        hc = Card(th["card"], radius=20, orientation="vertical", size_hint_y=None,
                  height=dp(150), padding=dp(16), spacing=dp(4))
        hc.add_widget(self.lbl("Humidity", 13, th["muted"], h=20))
        row = BoxLayout(size_hint_y=None, height=dp(46))
        hd["val"] = self.lbl("--", 32)
        hd["label"] = self.lbl("", 15, th["muted"], halign="right")
        row.add_widget(hd["val"])
        row.add_widget(hd["label"])
        hc.add_widget(row)
        hd["bar"] = RangeBar(th["track"], th["water"], lo=0, hi=0, mn=0, mx=100,
                             size_hint_y=None, height=dp(14))
        hc.add_widget(hd["bar"])
        hd["dew"] = self.lbl("", 13, th["muted"], h=24)
        hc.add_widget(hd["dew"])
        box.add_widget(hc)
        self.w["hum"] = hd

        # 2x2 stats
        grid = GridLayout(cols=2, spacing=dp(10), size_hint_y=None, height=dp(206))
        self.w["stats"] = {}
        for title in ("Pressure", "Visibility", "Cloud cover", "UV Index"):
            c, v, s = self.stat_card(title, 22)
            self.w["stats"][title] = (v, s)
            grid.add_widget(c)
        box.add_widget(grid)

        # air quality
        ad = {}
        ac = Card(th["card"], radius=20, orientation="vertical", size_hint_y=None,
                  height=dp(170), padding=dp(16), spacing=dp(4))
        ac.add_widget(self.lbl("Air Quality (US AQI)", 13, th["muted"], h=20))
        row = BoxLayout(size_hint_y=None, height=dp(46))
        ad["val"] = self.lbl("--", 32)
        ad["label"] = self.lbl("", 14, halign="right")
        row.add_widget(ad["val"])
        row.add_widget(ad["label"])
        ac.add_widget(row)
        ad["bar"] = RangeBar(th["track"], hx("#22c55e"), lo=0, hi=0, mn=0, mx=300,
                             size_hint_y=None, height=dp(14))
        ac.add_widget(ad["bar"])
        ad["pm"] = self.lbl("", 13, th["muted"], h=24)
        ac.add_widget(ad["pm"])
        ad["note"] = self.lbl("", 12, th["muted"], h=22)
        ac.add_widget(ad["note"])
        box.add_widget(ac)
        self.w["aqi"] = ad

        # moon
        mc = Card(th["card"], radius=20, orientation="vertical", size_hint_y=None,
                  height=dp(86), padding=dp(16))
        mc.add_widget(self.lbl("Moon", 13, th["muted"], h=20))
        self.w["moon"] = self.lbl("--", 18)
        mc.add_widget(self.w["moon"])
        box.add_widget(mc)
        return sv

    def render_details(self):
        if not self.data or "wind" not in self.w:
            return
        d = self.data
        cur, hourly = d["current"], d["hourly"]
        i0 = self.hour_index()

        # wind
        wd = self.w["wind"]
        kmh = num(cur["wind_speed_10m"])
        deg = num(cur.get("wind_direction_10m"))
        wd["dial"].deg = deg
        wd["speed"].text = self.wind_text(kmh)
        wd["gust"].text = f"Gusts up to {self.wind_text(cur.get('wind_gusts_10m'))}"
        wd["dir"].text = f"From {compass(deg)} ({round(deg)}°)"
        wd["bf"].text = beaufort(kmh)

        # humidity
        hd = self.w["hum"]
        hum = num(cur["relative_humidity_2m"])
        hd["val"].text = f"{round(hum)}%"
        hd["label"].text = humidity_label(hum)
        hd["bar"].hi = hum
        dew = hourly["dew_point_2m"][i0]
        hd["dew"].text = f"Dew point {self.t(dew)}°{self.unit}"

        # stats
        st = self.w["stats"]
        p = num(cur.get("pressure_msl"), 1013)
        st["Pressure"][0].text = f"{round(p)} hPa"
        st["Pressure"][1].text = "Low" if p < 1009 else ("High" if p > 1022 else "Normal")

        vis = hourly["visibility"][i0]
        if vis is None:
            st["Visibility"][0].text = "--"
            st["Visibility"][1].text = ""
        else:
            km = vis / 1000
            st["Visibility"][0].text = f"{km:.1f} km"
            st["Visibility"][1].text = ("Excellent" if km >= 10 else "Good" if km >= 5
                                        else "Moderate" if km >= 2 else "Poor")

        cc = num(cur.get("cloud_cover"))
        st["Cloud cover"][0].text = f"{round(cc)}%"
        st["Cloud cover"][1].text = ("Clear" if cc < 20 else "Partly cloudy" if cc < 60
                                     else "Mostly cloudy" if cc < 85 else "Overcast")

        uv = num(hourly["uv_index"][i0])
        ulabel, ucolor = uv_label(uv)
        st["UV Index"][0].text = f"{uv:.1f}"
        st["UV Index"][1].text = ulabel
        st["UV Index"][1].color = hx(ucolor)

        # air quality
        ad = self.w["aqi"]
        aqi = self.aq.get("current", {}).get("us_aqi") if self.aq else None
        if aqi is None:
            ad["val"].text = "--"
            ad["label"].text = ""
            ad["bar"].hi = 0
            ad["pm"].text = ""
            ad["note"].text = "Air quality data not available for this place."
        else:
            alabel, acolor = aqi_label(aqi)
            ad["val"].text = f"{round(aqi)}"
            ad["label"].text = alabel
            ad["label"].color = hx(acolor)
            ad["bar"].fill = hx(acolor)
            ad["bar"].hi = min(aqi, 300)
            ad["bar"].redraw()
            c = self.aq["current"]
            ad["pm"].text = f"PM2.5: {num(c.get('pm2_5')):.0f}   PM10: {num(c.get('pm10')):.0f}  (ug/m3)"
            ad["note"].text = ("Good for outdoor activity." if aqi <= 50 else
                               "Sensitive people should limit time outside." if aqi <= 150
                               else "Avoid long outdoor activity.")

        name, illum = moon_info()
        self.w["moon"].text = f"{name}  -  {illum}% lit"

    # ================= WEEK =================
    def screen_week(self):
        th = self.th
        sv, box = self.scroll_page()
        self.w["week_title"] = self.lbl("7-Day Forecast", 22, h=36)
        box.add_widget(self.w["week_title"])

        cc = Card(th["card"], radius=20, orientation="vertical", size_hint_y=None,
                  height=dp(230), padding=dp(14), spacing=dp(4))
        self.w["chart_cap"] = self.lbl("Next 24 hours", 13, th["muted"], h=22)
        cc.add_widget(self.w["chart_cap"])
        self.w["chart"] = TempChart(th["fill"], th["track"])
        cc.add_widget(self.w["chart"])
        self.w["chart_x"] = BoxLayout(size_hint_y=None, height=dp(20))
        cc.add_widget(self.w["chart_x"])
        box.add_widget(cc)

        self.w["week_rows"] = self.v_container(8)
        box.add_widget(self.w["week_rows"])
        return sv

    def render_week(self):
        if not self.data or "week_rows" not in self.w:
            return
        th = self.th
        d = self.data["daily"]
        hourly = self.data["hourly"]
        i0 = self.hour_index()
        self.w["week_title"].text = f"7-Day Forecast - {self.city_label}"

        # 24h chart
        vals = [self.tv(x) for x in hourly["temperature_2m"][i0:i0 + 24]]
        times = hourly["time"][i0:i0 + 24]
        if vals:
            self.w["chart"].vals = vals
            self.w["chart_cap"].text = f"Next 24 hours   Low {min(vals)}°   High {max(vals)}°"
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
            r = Card(th["card"], size_hint_y=None, height=dp(64), padding=dp(12), spacing=dp(6))
            name = "Today" if i == 0 else dt.strftime("%a")
            r.add_widget(self.lbl(name, 15, size_hint_x=0.2))
            r.add_widget(WeatherIcon(kind=kind_of(d["weather_code"][i]),
                                     size_hint_x=None, width=dp(38)))
            p = d["precipitation_probability_max"][i]
            r.add_widget(self.lbl(f"{p if p is not None else '--'}%", 12, th["water"],
                                  size_hint_x=0.14, halign="center"))
            r.add_widget(self.lbl(f"{los[i]}°", 14, th["muted"], size_hint_x=0.12, halign="right"))
            r.add_widget(RangeBar(th["track"], th["fill"], lo=los[i], hi=his[i], mn=mn, mx=mx,
                                  size_hint_x=0.3))
            r.add_widget(self.lbl(f"{his[i]}°", 15, size_hint_x=0.12))
            rows.add_widget(r)

    # ================= CITIES =================
    def screen_cities(self):
        th = self.th
        sv, box = self.scroll_page()
        box.add_widget(self.lbl("Saved Cities", 22, h=36))
        sb, inp = self.search_box("Search a city to add...", self.add_city, "Add")
        box.add_widget(sb)
        self.w["add_status"] = self.lbl("", 12, th["muted"], h=20)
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

            r = Card(th["card"], size_hint_y=None, height=dp(66), padding=dp(10), spacing=dp(8))
            r.add_widget(WeatherIcon(kind=kind, size_hint_x=None, width=dp(42)))
            info = BoxLayout(orientation="vertical")
            info.add_widget(self.lbl(c["name"], 16))
            info.add_widget(self.lbl(sub, 11, th["muted"]))
            r.add_widget(info)
            r.add_widget(self.lbl(temp, 18, size_hint_x=None, width=dp(64), halign="right"))
            r.add_widget(RBtn(th["accent"], text="View", size_hint_x=None, width=dp(58),
                              on_release=lambda b, c=c: self.pick_city(c)))
            r.add_widget(RBtn(th["card2"], fg=th["muted"], text="X", size_hint_x=None,
                              width=dp(38), on_release=lambda b, c=c: self.remove_city(c)))
            rows.add_widget(r)

    def add_city(self, c):
        if any(ckey(x) == ckey(c) for x in self.cfg["saved"]):
            self.w["add_status"].text = f"{c['name']} is already saved"
            return
        self.cfg["saved"].append(c)
        self.save_config()
        self.w["add_status"].text = f"{c['name']} added"
        self.render_cities()
        self.render_chips()
        self.load_other_cities()

    def remove_city(self, c):
        self.cfg["saved"] = [x for x in self.cfg["saved"] if ckey(x) != ckey(c)]
        self.save_config()
        self.render_cities()
        self.render_chips()

    # ================= SETTINGS =================
    def screen_settings(self):
        th = self.th
        sv, box = self.scroll_page()
        box.add_widget(self.lbl("Settings", 22, h=36))

        card = Card(th["card"], orientation="vertical", size_hint_y=None,
                    padding=dp(16), spacing=dp(8))
        card.bind(minimum_height=card.setter("height"))

        card.add_widget(self.lbl("Appearance", 14, th["muted"], h=24))
        card.add_widget(self.seg([("Dark", "Dark"), ("Light", "Light")], self.cfg["theme"],
                                 lambda k: Clock.schedule_once(lambda dt: self.set_theme(k), 0.05)))

        card.add_widget(self.lbl("Temperature unit", 14, th["muted"], h=24))
        self.w["unit_seg"] = self.seg([("C", "Celsius"), ("F", "Fahrenheit")], self.unit,
                                      lambda k: self.set_unit(k))
        card.add_widget(self.w["unit_seg"])

        card.add_widget(self.lbl("Wind speed unit", 14, th["muted"], h=24))
        card.add_widget(self.seg([("kmh", "km/h"), ("ms", "m/s"), ("mph", "mph")],
                                 self.cfg["wind"], self.set_wind))

        card.add_widget(self.lbl("Time format", 14, th["muted"], h=24))
        card.add_widget(self.seg([("12", "12-hour"), ("24", "24-hour")],
                                 self.cfg["clock"], self.set_clock))

        d = self.cfg["default"]
        self.w["default_lbl"] = self.lbl(f"Default city: {self.label_of(d)}", 14,
                                         th["muted"], h=24)
        card.add_widget(self.w["default_lbl"])
        sb, inp = self.search_box("Search a new default city...", self.set_default, "Set")
        card.add_widget(sb)
        box.add_widget(card)

        about = Card(th["card"], orientation="vertical", size_hint_y=None, height=dp(90),
                     padding=dp(16))
        about.add_widget(self.lbl("SkySense 2.0", 15, h=26))
        about.add_widget(self.lbl("Weather data: Open-Meteo.com (free, no API key)", 12,
                                  th["muted"], h=22))
        about.add_widget(self.lbl("Auto-refreshes every 15 minutes. Works offline with saved data.",
                                  12, th["muted"], h=22))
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
            self.w["default_lbl"].text = f"Default city: {self.label_of(c)}"
        self.pick_city(c)

    # ================= data loading =================
    def pick_city(self, c):
        self.load_city(c)
        self.go("home")

    def refresh(self, silent=False):
        if not self.cur:
            return
        if not silent and "updated" in self.w:
            self.w["updated"].text = "Updating..."
        self.load_city(self.cur)
        self.load_other_cities()

    def load_city(self, c):
        self.cur = c
        if self.data is None and "city" in self.w:
            self.w["city"].text = f"Loading {c['name']}..."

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
            return  # user already picked another city
        self.data, self.aq = wx, aq
        self.city_label = self.label_of(c)
        self.offline = False
        self.stamp = self.clock_txt(datetime.now())
        self.save_cache()
        self.render_all()

    def on_fail(self, c):
        if self.data is None:
            if "city" in self.w:
                self.w["city"].text = "Could not load - check internet"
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

    # ================= render all =================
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
