#!/usr/bin/env python3
"""
TTS Card Joiner v1.8.9 - by Herdemus

Builds Tabletop Simulator card sheets (Custom Deck) from separate card images.
  - Several card sheets at once, each in its own tab (Photoshop style)
  - Grid from 1 x 1 up to 10 x 7 (columns x rows; sheet images need at least 2 x 2, saved objects may use 1)
  - Drag and drop images (or a folder) from Explorer; cards fill left to right, row by row
    (drop on a tab to add to that sheet)
  - Too many files: extra sheets with the same grid are created automatically
  - Drop images on a slot = they start there (a card in that slot is replaced)
  - Drag a card onto another slot (or click, then click) to swap them
  - Right-click a card = menu: swap, replace, rotate 90 degrees, hidden card, remove
  - Hidden card (TTS: last slot of the sheet, shown for cards hidden from a player)
  - Undo / redo per sheet (Ctrl+Z / Ctrl+Y)
  - Save / open a project (.tcjproj: sheets, card order, settings; images by path)
  - Zoom: mouse wheel (towards the pointer), Ctrl +/-, Ctrl+0 = fit, buttons; middle mouse drag = pan
  - Export the sheet as PNG, JPEG or WebP
  - Create a Tabletop Simulator saved object (.json + thumbnail) straight from a sheet,
    optionally with several copies per card and name / description / tags / GM notes per card
  - Import a sheet image and split it into cards (grid size of your choice)

Requires Python 3 with: pillow, tkinterdnd2   (py -3 -m pip install pillow tkinterdnd2)
Without tkinterdnd2 the program still works through "Add images".
"""

import base64
import io
import json
import random
import os
import re
import sys
import types
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageDraw, ImageOps, ImageTk

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:
    HAS_DND = False

APP_NAME = "TTS Card Joiner"
VERSION = "1.8.9"
AUTHOR = "Herdemus"
APP_ID = "Herdemus.TTSCardJoiner." + VERSION

MIN_COLS, MAX_COLS = 1, 10
MIN_ROWS, MAX_ROWS = 1, 7
IMAGE_MIN = 2          # sheet images need at least 2 columns and 2 rows; saved objects may use 1
TTS_MAX_SHEET_PX = 10000
DEFAULT_CARD_SIZE = (500, 700)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff"}
RESIZE_MODES = ("Stretch", "Fit (letterbox)", "Crop (fill)")
PROJECT_EXT = ".tcjproj"
FORMAT_EXT = {"png": ".png", "jpeg": ".jpg", "webp": ".webp"}
IMAGE_FILETYPES = [("Images", " ".join("*" + e for e in sorted(IMAGE_EXTS))), ("All files", "*.*")]

PREVIEW_H = 136
ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 0.05, 3.0, 1.25
PAD, GAP = 28, 8

FONT = "Segoe UI"
C = {
    "bg": "#15161b",        # canvas / active tab
    "panel": "#1d1f27",     # toolbar, inspector
    "panel2": "#272a36",    # buttons, fields
    "panel3": "#323646",    # button hover
    "border": "#2c303d",
    "tabbar": "#111216",
    "tab": "#1c1e25",
    "text": "#e8eaf0",
    "muted": "#8a90a2",
    "dim": "#5d6274",
    "accent": "#4f8cff",
    "accent_h": "#6d9fff",
    "red": "#ff3b3b",
    "hover": "#ffd54a",
    "slot": "#1f2230",
    "slot_line": "#3a3f52",
    "shadow": "#0b0c10",
    "warn": "#ff9f43",
    "purple": "#8b5cf6",
}


# =========================================================================== helpers

def natural_key(path):
    name = os.path.basename(path).lower()
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", name)]


def is_image_file(path):
    return os.path.isfile(path) and os.path.splitext(path)[1].lower() in IMAGE_EXTS


def load_card_image(path):
    with Image.open(path) as im:
        im.seek(0)
        im = ImageOps.exif_transpose(im)
        return im.convert("RGBA")


def fit_image(img, w, h, mode, resample):
    """Return an RGBA image of exactly w x h according to the resize mode."""
    w, h = max(1, int(w)), max(1, int(h))
    if mode == "Fit (letterbox)":
        tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        scaled = ImageOps.contain(img, (w, h), method=resample)
        tile.paste(scaled, ((w - scaled.width) // 2, (h - scaled.height) // 2))
        return tile
    if mode == "Crop (fill)":
        return ImageOps.fit(img, (w, h), method=resample)
    return img.resize((w, h), resample)


_ICON_MASTER = None


def _icon_master():
    """Icon design 11: 2 x 2 card sheet with a red 'join' plus in the middle (drawn at 1024 px)."""
    global _ICON_MASTER
    if _ICON_MASTER is None:
        S = 1024
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        dark = (30, 33, 44, 255)
        d.rounded_rectangle((24, 24, S - 24, S - 24), radius=200, fill=dark)
        x0, y0, x1, y1, gap = 140, 110, 884, 914, 48
        cw, ch = (x1 - x0 - gap) / 2, (y1 - y0 - gap) / 2
        colors = [(79, 140, 255), (255, 213, 74), (102, 205, 120), (240, 241, 245)]
        for i, col in enumerate(colors):
            r, c = divmod(i, 2)
            x, y = x0 + c * (cw + gap), y0 + r * (ch + gap)
            d.rounded_rectangle((x, y, x + cw, y + ch), radius=40, fill=col + (255,))
        d.ellipse((392, 392, 632, 632), fill=dark)
        d.ellipse((422, 422, 602, 602), fill=(255, 59, 59, 255))
        d.rectangle((495, 452, 529, 572), fill=(255, 255, 255, 255))
        d.rectangle((452, 495, 572, 529), fill=(255, 255, 255, 255))
        _ICON_MASTER = im
    return _ICON_MASTER


_FLAG_MASTER = None
_FLAG_CACHE = {}


def _flag_master():
    """Selection badge: red corner flag with two swap arrows, drawn large once (2048 px)
    and scaled down with LANCZOS so the edges are anti-aliased."""
    global _FLAG_MASTER
    if _FLAG_MASTER is None:
        import math
        S = 2048
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        red, white = (255, 59, 59, 255), (255, 255, 255, 255)
        d.polygon([(0, 0), (S, 0), (0, S)], fill=red)

        def arrow(x0, x1, y, w, hl, hw):
            sgn = 1 if x1 > x0 else -1
            d.line([(x0, y), (x1 - sgn * hl * 0.8, y)], fill=white, width=w)
            d.polygon([(x1, y), (x1 - sgn * hl, y - hw), (x1 - sgn * hl, y + hw)], fill=white)

        arrow(260, 1000, 520, 120, 300, 260)
        arrow(1000, 260, 880, 120, 300, 260)
        _FLAG_MASTER = im
    return _FLAG_MASTER


def flag_photo(size):
    size = max(16, int(size))
    ph = _FLAG_CACHE.get(size)
    if ph is None:
        ph = ImageTk.PhotoImage(_flag_master().resize((size, size), Image.LANCZOS))
        _FLAG_CACHE[size] = ph
    return ph


def make_icon_image(size):
    return _icon_master().resize((size, size), Image.LANCZOS)


class Card:
    """A card image. Rotating returns a new Card, so the old one stays intact for undo."""

    def __init__(self, path, img, rot=0, mem=False):
        self.path = path
        self.name = os.path.basename(path)
        self.img = img
        self.rot = rot % 360
        self.mem = mem          # True: no file on disk (part of an imported sheet), so projects embed the image

    def rotated(self, clockwise=True):
        turn = Image.Transpose.ROTATE_270 if clockwise else Image.Transpose.ROTATE_90
        degrees = self.rot + (90 if clockwise else -90)
        return Card(self.path, self.img.transpose(turn), degrees, self.mem)

    def rotated_to(self, rot):
        card = self
        for _ in range((rot % 360) // 90):
            card = card.rotated(True)
        return card


def card_to_dict(card, base_dir):
    """How a card is written into a project file."""
    if card is None:
        return None
    if card.mem:
        buf = io.BytesIO()
        card.img.save(buf, "PNG")
        return {"mem": base64.b64encode(buf.getvalue()).decode("ascii"), "name": card.name, "rot": card.rot}
    try:
        rel = os.path.relpath(card.path, base_dir)
    except ValueError:                     # other drive: only the absolute path is possible
        rel = None
    return {"path": os.path.abspath(card.path), "rel": rel, "rot": card.rot}


def card_from_dict(data, base_dir, cache, missing):
    """Inverse of card_to_dict. Unreadable cards are reported in `missing` and give None."""
    if not data:
        return None
    if data.get("mem"):
        try:
            with Image.open(io.BytesIO(base64.b64decode(data["mem"]))) as im:
                return Card(data.get("name") or "card.png", im.convert("RGBA"), data.get("rot", 0), True)
        except Exception:
            missing.append(data.get("name") or "embedded card")
            return None
    candidates = [data.get("path")]
    if data.get("rel"):                    # still found when the whole folder was moved
        candidates.append(os.path.join(base_dir, data["rel"]))
    for path in candidates:
        if path and os.path.isfile(path):
            key = (os.path.abspath(path), data.get("rot", 0))
            if key not in cache:
                try:
                    cache[key] = Card(path, load_card_image(path)).rotated_to(data.get("rot", 0))
                except Exception:
                    continue
            return cache[key]
    missing.append(data.get("path") or data.get("rel") or "?")
    return None


def is_blank(tile):
    """Fully transparent or solid black."""
    if tile.mode == "RGBA" and tile.getchannel("A").getextrema()[1] == 0:
        return True
    return tile.convert("RGB").getextrema() == ((0, 0), (0, 0), (0, 0))


def split_sheet(img, cols, rows, stem, skip_blank, last_is_hidden):
    """Cut a sheet image into in-memory cards. Returns (cards, hidden card or None, parts skipped)."""
    width, height = img.size
    total = cols * rows
    digits = max(2, len(str(total)))
    cards, hidden, skipped = [], None, 0
    for n in range(total):
        r, c = divmod(n, cols)
        box = (round(c * width / cols), round(r * height / rows),
               round((c + 1) * width / cols), round((r + 1) * height / rows))
        tile = img.crop(box)
        if skip_blank and is_blank(tile):
            skipped += 1
            continue
        card = Card(f"{stem}_{n + 1:0{digits}d}.png", tile.convert("RGBA"), 0, True)
        if last_is_hidden and n == total - 1 and total >= 2:
            hidden = card
        else:
            cards.append(card)
    return cards, hidden, skipped


# =========================================================================== styles

def setup_styles(root):
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    f = (FONT, 10)
    st.configure(".", background=C["panel"], foreground=C["text"], font=f,
                 bordercolor=C["border"], lightcolor=C["panel"], darkcolor=C["panel"],
                 troughcolor=C["bg"], focuscolor=C["accent"])
    st.configure("TFrame", background=C["panel"])
    st.configure("TLabel", background=C["panel"], foreground=C["text"])
    st.configure("Muted.TLabel", foreground=C["muted"])
    st.configure("Dim.TLabel", foreground=C["dim"], font=(FONT, 9))
    st.configure("Head.TLabel", foreground=C["muted"], font=(FONT, 8, "bold"))
    st.configure("Title.TLabel", font=(FONT, 13, "bold"))
    st.configure("Value.TLabel", font=(FONT, 10, "bold"))
    st.configure("Warn.TLabel", foreground=C["warn"], font=(FONT, 10, "bold"))
    st.configure("Big.TLabel", font=(FONT, 12, "bold"))

    st.configure("TButton", background=C["panel2"], foreground=C["text"], borderwidth=0,
                 padding=(12, 6), relief="flat", lightcolor=C["panel2"], darkcolor=C["panel2"],
                 bordercolor=C["panel2"], focusthickness=0)
    st.map("TButton",
           background=[("pressed", C["border"]), ("active", C["panel3"])],
           lightcolor=[("active", C["panel3"])], darkcolor=[("active", C["panel3"])],
           bordercolor=[("active", C["panel3"])])
    st.configure("Tool.TButton", padding=(8, 5), width=0)
    st.map("Tool.TButton", foreground=[("disabled", C["dim"])])
    st.configure("Zoom.TButton", padding=(6, 3), font=(FONT, 11, "bold"))
    st.configure("Accent.TButton", background=C["accent"], foreground="white", width=0,
                 lightcolor=C["accent"], darkcolor=C["accent"], bordercolor=C["accent"],
                 font=(FONT, 10, "bold"))
    st.map("Accent.TButton",
           background=[("pressed", "#3b74e0"), ("active", C["accent_h"])],
           lightcolor=[("active", C["accent_h"])], darkcolor=[("active", C["accent_h"])],
           bordercolor=[("active", C["accent_h"])])
    st.configure("Red.TButton", background=C["red"], foreground="white", width=0,
                 lightcolor=C["red"], darkcolor=C["red"], bordercolor=C["red"],
                 font=(FONT, 10, "bold"))
    st.map("Red.TButton",
           background=[("pressed", "#d92f2f"), ("active", "#ff5c5c")],
           lightcolor=[("active", "#ff5c5c")], darkcolor=[("active", "#ff5c5c")],
           bordercolor=[("active", "#ff5c5c")])
    for nm, base, hov, prs in (("Green", "#2fb36b", "#46c97f", "#259558"), ("Purple", "#8b5cf6", "#a07bff", "#7547d9")):
        st.configure(f"{nm}.TButton", background=base, foreground="white", width=0,
                     lightcolor=base, darkcolor=base, bordercolor=base, font=(FONT, 10, "bold"))
        st.map(f"{nm}.TButton",
               background=[("pressed", prs), ("active", hov)],
               lightcolor=[("active", hov)], darkcolor=[("active", hov)], bordercolor=[("active", hov)])
    for w in ("TCheckbutton", "TRadiobutton"):
        st.configure(w, background=C["panel"], foreground=C["text"], focuscolor=C["panel"], indicatorcolor=C["panel3"],
                     indicatorbackground=C["panel3"], indicatorforeground=C["text"], upperbordercolor=C["border"],
                     lowerbordercolor=C["border"], bordercolor=C["border"], lightcolor=C["panel"], darkcolor=C["panel"],
                     padding=(2, 2))
        st.map(w, background=[("active", C["panel"])], foreground=[("active", C["text"]), ("disabled", C["dim"])],
               indicatorcolor=[("selected", C["accent"]), ("active", C["panel3"])],
               indicatorbackground=[("selected", C["accent"]), ("active", C["panel3"])],
               indicatorforeground=[("selected", "white")])
    st.configure("Link.TButton", background=C["panel"], foreground=C["accent"], padding=(4, 1),
                 lightcolor=C["panel"], darkcolor=C["panel"], bordercolor=C["panel"])
    st.map("Link.TButton", background=[("active", C["panel"])],
           foreground=[("disabled", C["dim"]), ("active", C["accent_h"])],
           lightcolor=[("active", C["panel"])], darkcolor=[("active", C["panel"])],
           bordercolor=[("active", C["panel"])])

    for w in ("TCombobox", "TSpinbox", "TEntry"):
        st.configure(w, fieldbackground=C["panel2"], background=C["panel2"], foreground=C["text"],
                     arrowcolor=C["text"], bordercolor=C["border"], lightcolor=C["panel2"],
                     darkcolor=C["panel2"], insertcolor=C["text"], selectbackground=C["accent"],
                     selectforeground="white", padding=4)
        st.map(w, fieldbackground=[("readonly", C["panel2"])], foreground=[("readonly", C["text"])],
               background=[("active", C["panel3"])], bordercolor=[("focus", C["accent"])])
    root.option_add("*TCombobox*Listbox.background", C["panel2"])
    root.option_add("*TCombobox*Listbox.foreground", C["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", C["accent"])
    root.option_add("*TCombobox*Listbox.font", f)

    for orient in ("Vertical", "Horizontal"):
        st.configure(f"{orient}.TScrollbar", background=C["panel2"], troughcolor=C["bg"],
                     bordercolor=C["bg"], arrowcolor=C["muted"], lightcolor=C["panel2"],
                     darkcolor=C["panel2"], gripcount=0, arrowsize=12)
        st.map(f"{orient}.TScrollbar", background=[("active", C["panel3"])])

    st.configure("Accent.Horizontal.TProgressbar", background=C["accent"], troughcolor=C["panel2"],
                 bordercolor=C["panel2"], lightcolor=C["accent"], darkcolor=C["accent"], thickness=6)
    st.configure("TSeparator", background=C["border"])


# =========================================================================== settings / TTS helpers

def settings_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "TTSCardJoiner", "settings.json")


def load_settings():
    try:
        with open(settings_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(data):
    try:
        os.makedirs(os.path.dirname(settings_path()), exist_ok=True)
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def tts_default_dirs():
    """(Saved Objects folder, Mods\\Images folder) of the local Tabletop Simulator install."""
    home = os.path.expanduser("~")
    cands = [os.path.join(home, "Documents")]
    for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(k):
            cands.append(os.path.join(os.environ[k], "Documents"))
    for docs in cands:
        root = os.path.join(docs, "My Games", "Tabletop Simulator")
        if os.path.isdir(root):
            return (os.path.join(root, "Saves", "Saved Objects"), os.path.join(root, "Mods", "Images"))
    root = os.path.join(cands[0], "My Games", "Tabletop Simulator")
    return (os.path.join(root, "Saves", "Saved Objects"), os.path.join(root, "Mods", "Images"))


def file_url(path):
    """Local path -> file:/// URL as Tabletop Simulator reads it."""
    return "file:///" + os.path.abspath(path).replace("\\", "/")


def _tts_transform(scale):
    return {"posX": 0.0, "posY": 1.0, "posZ": 0.0, "rotX": 0.0, "rotY": 180.0, "rotZ": 180.0,
            "scaleX": scale, "scaleY": 1.0, "scaleZ": scale}


def _tts_base(name, nickname, transform):
    return {
        "GUID": "%06x" % random.randrange(0x1000000), "Name": name, "Transform": transform,
        "Nickname": nickname, "Description": "", "GMNotes": "",
        "AltLookAngle": {"x": 0.0, "y": 0.0, "z": 0.0},
        "ColorDiffuse": {"r": 0.713235259, "g": 0.713235259, "b": 0.713235259},
        "LayoutGroupSortIndex": 0, "Value": 0, "Locked": False, "Grid": True, "Snap": True,
        "IgnoreFoW": False, "MeasureMovement": False, "DragSelectable": True, "Autoraise": True,
        "Sticky": True, "Tooltip": True, "GridProjection": False, "HideWhenFaceDown": False,
        "Hands": False, "SidewaysCard": False,
    }


def build_tts_object(save_name, cols, rows, entries, face_url, back_url, scale=1.0, deck_name=""):
    """entries = [{"idx", "name", "desc", "tags", "gm", "count"}] for the real cards (hidden card excluded);
    a card with count 3 appears three times in the deck. Returns the Saved Object dict."""
    deck = {"FaceURL": face_url, "BackURL": back_url, "NumWidth": cols, "NumHeight": rows,
            "UniqueBack": False, "Type": 0}
    cards = []
    for e in entries:
        for _ in range(max(0, int(e.get("count", 1)))):
            c = _tts_base("Card", e["name"], _tts_transform(scale))
            c["Hands"] = True
            c["Description"] = e.get("desc", "")
            c["GMNotes"] = e.get("gm", "")
            if e.get("tags"):
                c["Tags"] = list(e["tags"])
            c["CardID"] = 100 + e["idx"]
            c["CustomDeck"] = {"1": dict(deck)}
            c["LuaScript"] = ""
            c["LuaScriptState"] = ""
            c["XmlUI"] = ""
            cards.append(c)
    if len(cards) == 1:
        obj = cards[0]
    else:
        obj = _tts_base("DeckCustom", deck_name, _tts_transform(scale))
        obj["DeckIDs"] = [c["CardID"] for c in cards]
        obj["CustomDeck"] = {"1": dict(deck)}
        obj["LuaScript"] = ""
        obj["LuaScriptState"] = ""
        obj["XmlUI"] = ""
        obj["ContainedObjects"] = cards
    return {"SaveName": save_name, "Date": "", "VersionNumber": "", "GameMode": "", "GameType": "",
            "GameComplexity": "", "Tags": [], "Gravity": 0.5, "PlayArea": 0.5, "Table": "", "Sky": "",
            "Note": "", "TabStates": {}, "LuaScript": "", "LuaScriptState": "", "XmlUI": "",
            "ObjectStates": [obj]}


def make_default_back(w, h):
    im = Image.new("RGB", (w, h), (29, 31, 39))
    d = ImageDraw.Draw(im)
    m = max(4, int(min(w, h) * 0.05))
    d.rectangle([m, m, w - m - 1, h - m - 1], outline=(79, 140, 255), width=max(2, m // 2))
    s = int(min(w, h) * 0.5)
    ic = make_icon_image(s)
    im.paste(ic, ((w - s) // 2, (h - s) // 2), ic)
    return im


def make_thumbnail(cards, size=256):
    """Small stacked-cards picture for the Saved Objects list."""
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    if not cards:
        return out
    ref = cards[0].img
    ch = int(size * 0.80)
    cw = max(1, int(ch * ref.width / ref.height))
    if cw > size * 0.8:
        cw = int(size * 0.8)
        ch = max(1, int(cw * ref.height / ref.width))
    n = min(3, len(cards))
    off = int(size * 0.045)
    total_w, total_h = cw + off * (n - 1), ch + off * (n - 1)
    x0, y0 = (size - total_w) // 2, (size - total_h) // 2
    for k in range(n - 1, -1, -1):
        t = cards[k].img.convert("RGBA").resize((cw, ch), Image.LANCZOS)
        pos = (x0 + off * (n - 1 - k), y0 + off * k)
        bd = Image.new("RGBA", (cw + 4, ch + 4), (20, 20, 24, 255))
        out.paste(bd, (pos[0] - 2, pos[1] - 2))
        out.paste(t, pos, t)
    return out



def grid_candidates(needed, cur_cols, cur_rows, min_dim=1):
    """Smaller grids (within the TTS limits) that still hold `needed` slots: list of (label, cols, rows)."""
    cur = cur_cols * cur_rows
    opts = [(c, r) for c in range(max(MIN_COLS, min_dim), MAX_COLS + 1)
            for r in range(max(MIN_ROWS, min_dim), MAX_ROWS + 1)
            if needed <= c * r < cur]
    if not opts:
        return []
    least = min(opts, key=lambda t: (t[0] * t[1], abs(t[0] - t[1]), -t[0]))
    lim = max(needed * 1.25, least[0] * least[1])
    square = min((t for t in opts if t[0] * t[1] <= lim), key=lambda t: (abs(t[0] - t[1]), t[0] * t[1], -t[0]))
    out = [square]
    if least != square:
        out.append(least)
    return [(f"{c} x {r}   ({c * r} slots, {c * r - needed} empty)", c, r) for c, r in out]



def shorten(text, limit):
    return text if len(text) <= limit else text[:limit - 1] + "…"


def clamp_count(n):
    """Copies of one card: 0 to 99."""
    return max(0, min(99, n))


def strip_forbidden(name):
    """Remove the characters Windows does not allow in file names."""
    return re.sub(r'[\\/:*?"<>|]', "", name).strip()


def file_stem(text, fallback):
    return re.sub(r"[^\w\- ]", "", text).strip().replace(" ", "_") or fallback


class ModalDialog(tk.Toplevel):
    """What every dialog here shares. `result` stays None when the dialog is cancelled."""

    def __init__(self, master, title, resizable=False):
        super().__init__(master)
        self.title(title)
        self.configure(bg=C["panel"])
        if not resizable:
            self.resizable(False, False)
        self.transient(master)
        self.result = None

    def finish(self, result):
        self.result = result
        self.destroy()

    def _cancel(self):
        self.finish(None)

    def bind_close_keys(self, with_enter=True):
        if with_enter:
            self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def add_buttons(self, row, ok_text, ok_style="Accent.TButton", cancel_text="Cancel"):
        ttk.Button(row, text=cancel_text, command=self._cancel).pack(side="right")
        ttk.Button(row, text=ok_text, style=ok_style, command=self._ok).pack(side="right", padx=(0, 8))

    def center_over(self, master, height_divisor, width=None, height=None):
        """Centre horizontally; height_divisor 2 = centred vertically, 3 or 4 = a bit higher."""
        w = width or self.winfo_reqwidth()
        h = height or self.winfo_reqheight()
        x = master.winfo_rootx() + max(0, (master.winfo_width() - w) // 2)
        y = master.winfo_rooty() + max(0, (master.winfo_height() - h) // height_divisor)
        size = f"{width}x{height}" if width else ""
        self.geometry(f"{size}+{x}+{y}")


class PlaceholderEntry(tk.Entry):
    """Dark text field that shows a dim hint while empty."""

    def __init__(self, master, placeholder, text="", **kw):
        super().__init__(master, bg=C["bg"], fg=C["text"], insertbackground=C["text"], relief="flat",
                         highlightthickness=1, highlightbackground=C["border"], highlightcolor=C["accent"],
                         font=(FONT, 9), **kw)
        self.ph = placeholder
        self._empty = True
        self.set(text)
        self.bind("<FocusIn>", self._in)
        self.bind("<FocusOut>", self._out)

    def set(self, text):
        self.delete(0, "end")
        self._empty = not text
        self.insert(0, text or self.ph)
        self.config(fg=C["dim"] if self._empty else C["text"])

    def _in(self, _e):
        if self._empty:
            self.delete(0, "end")
            self.config(fg=C["text"])
            self._empty = False

    def _out(self, _e):
        if not self.get().strip():
            self.set("")

    def value(self):
        return "" if self._empty else self.get().strip()


class CardDetailsDialog(ModalDialog):
    """Name / description / tags / GM notes of one card (opened from the deck overview)."""

    def __init__(self, master, entry, card):
        super().__init__(master, "Card details")
        self.entry = entry
        frm = ttk.Frame(self, padding=18)
        frm.pack(fill="both", expand=True)
        thumb = card.img.copy()
        thumb.thumbnail((150, 210), Image.BILINEAR)
        self._ph = ImageTk.PhotoImage(thumb)
        tk.Label(frm, image=self._ph, bg=C["panel"]).grid(row=0, column=0, sticky="n", padx=(0, 14))

        fields = ttk.Frame(frm)
        fields.grid(row=0, column=1, sticky="n")
        ttk.Label(fields, text=f"Slot {entry['idx'] + 1}", style="Value.TLabel").pack(anchor="w", pady=(0, 6))

        def field(hint, key):
            box = PlaceholderEntry(fields, hint, entry[key], width=40)
            box.pack(fill="x", pady=3, ipady=3)
            return box

        self.e_name = field("Name", "name")
        self.e_desc = field("Description", "desc")
        self.e_tags = field("Tags (comma separated)", "tags")
        self.e_gm = field("GM_Notes", "gm")

        btns = ttk.Frame(frm)
        btns.grid(row=1, column=0, columnspan=2, sticky="we", pady=(14, 0))
        self.add_buttons(btns, "OK")
        self.bind_close_keys()
        self.update_idletasks()
        self.center_over(master, 2)
        self.grab_set()
        self.focus_set()

    def _ok(self):
        self.entry.update(name=self.e_name.value(), desc=self.e_desc.value(), tags=self.e_tags.value(),
                          gm=self.e_gm.value())
        self.destroy()


class CopiesDialog(ModalDialog):
    """Deck overview: a compact grid of the cards with the quantity in the middle of each card,
    - / + in the lower corners and the mouse wheel. Click a card for its details.
    result = list of entry dicts, or None."""

    GAP = 8
    TILE_MAX, TILE_MIN = 96, 64            # tile width in px; height = 1.4 x width

    def __init__(self, master, deck_name, items):
        super().__init__(master, "Deck contents - copies", resizable=True)
        self.entries = [{"idx": i, "name": os.path.splitext(card.name)[0], "desc": "", "tags": "", "gm": "",
                         "count": 1} for i, card in items]
        self.cards = [card for _i, card in items]
        self._photos = []
        self._hover = None
        header = self._build_header(deck_name)
        footer = self._build_footer()
        scroll = self._choose_size(header, footer)
        self._build_canvas(*scroll)
        for k, card in enumerate(self.cards):
            self._make_tile(k, card)
        self._update_total()
        self.cv.bind("<Button-1>", self._click)
        self.cv.bind("<Motion>", self._motion)
        self.cv.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<MouseWheel>", self._wheel)
        self.bind_close_keys(with_enter=False)
        self.grab_set()
        self.focus_set()

    def _build_header(self, deck_name):
        top = ttk.Frame(self, padding=(18, 14, 18, 8))
        top.pack(side="top", fill="x")
        ttk.Label(top, text=f"Deck contents - {deck_name}", style="Title.TLabel").pack(anchor="w")
        ttk.Label(top, text="- / + or mouse wheel: copies (0 = leave out).  Click a card: name, description, tags, "
                            "GM notes.", style="Muted.TLabel").pack(anchor="w", pady=(2, 8))
        bar = ttk.Frame(top)
        bar.pack(fill="x")
        ttk.Label(bar, text="Set every card to").pack(side="left")
        self.v_all = tk.StringVar(value="1")
        ttk.Spinbox(bar, from_=0, to=99, width=4, textvariable=self.v_all).pack(side="left", padx=6)
        ttk.Button(bar, text="Apply to all", style="Tool.TButton", command=self._apply_all).pack(side="left",
                                                                                                 padx=(4, 0))
        self.lbl_total = ttk.Label(bar, text="", style="Value.TLabel")
        self.lbl_total.pack(side="right")
        return top

    def _build_footer(self):
        foot = ttk.Frame(self, padding=(18, 8, 18, 12))
        foot.pack(side="bottom", fill="x")
        self.add_buttons(foot, "Next", ok_style="Purple.TButton")
        return foot

    def _choose_size(self, header, footer):
        """Pick the largest tiles at which the whole deck fits on the screen and size the window to them.
        Returns (grid width, grid height, True when a scrollbar is still needed)."""
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        max_w, max_h = screen_w - 80, screen_h - 130
        self.update_idletasks()
        chrome_h = header.winfo_reqheight() + footer.winfo_reqheight()     # depends on the display scaling
        dpi_factor = max(1.0, self.winfo_fpixels("1i") / 96)
        gap = self.GAP
        min_w = max(header.winfo_reqwidth(), 560)
        n = len(self.cards)
        for tw in range(int(self.TILE_MAX * dpi_factor), int(self.TILE_MIN * dpi_factor) - 1, -4):
            th = int(tw * 1.4)
            cols = max(1, min(n, 10, (max_w - 30) // (tw + gap)))
            if cols * (tw + gap) < min_w:
                cols = min(n, max(cols, min_w // (tw + gap)))
            # too tall: use more than 10 columns while the screen is wide enough
            while ((n + cols - 1) // cols * (th + gap) + gap > max_h - chrome_h
                   and (cols + 1) * (tw + gap) + 30 <= max_w):
                cols += 1
            rows = (n + cols - 1) // cols
            if rows * (th + gap) + gap <= max_h - chrome_h:
                break
        self.tw, self.th, self.cols = tw, th, cols
        grid_w = cols * (tw + gap) + gap
        grid_h = rows * (th + gap) + gap
        win_w = min(max_w, max(min_w, grid_w + 24))
        win_h = min(max_h, grid_h + chrome_h)
        self.geometry(f"{win_w}x{win_h}+{max(0, (screen_w - win_w) // 2)}+{max(0, (screen_h - win_h) // 3)}")
        self.minsize(min(min_w, win_w), min(win_h, 400))
        return grid_w, grid_h, grid_h > win_h - chrome_h

    def _build_canvas(self, grid_w, grid_h, needs_scrollbar):
        mid = tk.Frame(self, bg=C["bg"])
        mid.pack(side="top", fill="both", expand=True)
        self.cv = tk.Canvas(mid, bg=C["bg"], highlightthickness=0, yscrollincrement=30)
        scrollbar = ttk.Scrollbar(mid, orient="vertical", command=self.cv.yview)
        self.cv.configure(yscrollcommand=scrollbar.set, scrollregion=(0, 0, grid_w, grid_h))
        if needs_scrollbar:
            scrollbar.pack(side="right", fill="y")
        self.cv.pack(side="left", fill="both", expand=True)

    # ---------------- tiles
    def _origin(self, k):
        r, c = divmod(k, self.cols)
        return self.GAP + c * (self.tw + self.GAP), self.GAP + r * (self.th + self.GAP)

    def _make_tile(self, k, card):
        tw, th = self.tw, self.th
        im = ImageOps.contain(card.img, (tw, th), method=Image.BILINEAR).convert("RGBA")
        tile = Image.new("RGBA", (tw, th), C["panel"])
        tile.alpha_composite(im, ((tw - im.width) // 2, (th - im.height) // 2))
        shade = Image.new("RGBA", (tw, th), (0, 0, 0, 255))
        lit = ImageTk.PhotoImage(Image.blend(tile, shade, 0.30))
        off = ImageTk.PhotoImage(Image.blend(tile, shade, 0.75))
        self._photos.append((lit, off))
        x, y = self._origin(k)
        cv = self.cv
        cv.create_image(x, y, image=lit, anchor="nw", tags=f"img{k}")
        cx, cy = x + tw / 2, y + th / 2 - 6
        size = -max(26, tw // 3)             # negative = pixels
        for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2)):          # outline keeps the number readable
            cv.create_text(cx + dx, cy + dy, text="1", fill="black", font=(FONT, size, "bold"), tags=f"sh{k}")
        cv.create_text(cx, cy, text="1", fill="white", font=(FONT, size, "bold"), tags=f"num{k}")
        d = self._btn_size()
        for tag, bx, sign in (("minus", x + 4, "−"), ("plus", x + tw - 4 - d, "+")):
            by = y + th - 4 - d
            cv.create_oval(bx, by, bx + d, by + d, fill=C["panel2"], outline=C["muted"], tags=f"{tag}{k}")
            cv.create_text(bx + d / 2, by + d / 2 - 1, text=sign, fill="white", font=(FONT, -int(d * 0.7), "bold"))
        cv.create_oval(x + tw - 13, y + 5, x + tw - 5, y + 13, fill=C["accent"], outline="", state="hidden",
                       tags=f"dot{k}")
        cv.create_rectangle(x, y, x + tw, y + th, outline=C["border"], width=1, tags=f"frame{k}")

    def _btn_size(self):
        return max(22, self.tw // 4)

    def _refresh(self, k):
        e = self.entries[k]
        n = e["count"]
        self.cv.itemconfigure(f"img{k}", image=self._photos[k][0 if n else 1])
        self.cv.itemconfigure(f"num{k}", text=str(n), fill="white" if n else C["muted"])
        self.cv.itemconfigure(f"sh{k}", text=str(n))
        changed = (e["name"] != os.path.splitext(self.cards[k].name)[0]) or e["desc"] or e["tags"] or e["gm"]
        self.cv.itemconfigure(f"dot{k}", state="normal" if changed else "hidden")

    # ---------------- mouse
    def _hit(self, ex, ey):
        """(tile number, 'minus' / 'plus' / 'card') under the pointer, or (None, None)."""
        px, py = self.cv.canvasx(ex), self.cv.canvasy(ey)
        c = int((px - self.GAP) // (self.tw + self.GAP))
        r = int((py - self.GAP) // (self.th + self.GAP))
        if not (0 <= c < self.cols and r >= 0):
            return None, None
        k = r * self.cols + c
        if k >= len(self.entries):
            return None, None
        x, y = self._origin(k)
        if not (x <= px <= x + self.tw and y <= py <= y + self.th):
            return None, None
        d = self._btn_size() + 8
        if py >= y + self.th - d:
            if px <= x + d:
                return k, "minus"
            if px >= x + self.tw - d:
                return k, "plus"
        return k, "card"

    def _bump(self, k, step):
        entry = self.entries[k]
        entry["count"] = clamp_count(entry["count"] + step)
        self._refresh(k)
        self._update_total()

    def _click(self, e):
        k, part = self._hit(e.x, e.y)
        if k is None:
            return
        if part == "card":
            dlg = CardDetailsDialog(self, self.entries[k], self.cards[k])
            self.wait_window(dlg)
            if self.winfo_exists():
                self.grab_set()
                self._refresh(k)
        else:
            self._bump(k, 1 if part == "plus" else -1)

    def _set_hover(self, k):
        if k != self._hover:
            if self._hover is not None:
                self.cv.itemconfigure(f"frame{self._hover}", outline=C["border"], width=1)
            if k is not None:
                self.cv.itemconfigure(f"frame{k}", outline=C["accent"], width=2)
            self._hover = k
            self.cv.config(cursor="" if k is None else "hand2")

    def _motion(self, e):
        self._set_hover(self._hit(e.x, e.y)[0])

    def _wheel(self, e):
        k = self._hit(e.x, e.y)[0] if e.widget is self.cv else None
        if k is not None:
            self._bump(k, 1 if e.delta > 0 else -1)
        elif self.cv.yview() != (0.0, 1.0):
            self.cv.yview_scroll(-2 if e.delta > 0 else 2, "units")

    # ---------------- totals, result
    def _update_total(self):
        total = sum(e["count"] for e in self.entries)
        kinds = sum(1 for e in self.entries if e["count"] > 0)
        txt = f"Deck: {total} cards  ({kinds} different)"
        if total > 400:
            txt += "  - very large deck"
        self.lbl_total.config(text=txt, foreground=C["warn"] if total > 400 else C["text"])

    def _apply_all(self):
        try:
            n = clamp_count(int(self.v_all.get()))
        except ValueError:
            n = 1
        for k, entry in enumerate(self.entries):
            entry["count"] = n
            self._refresh(k)
        self._update_total()

    def _ok(self):
        if not sum(e["count"] for e in self.entries):
            messagebox.showwarning(APP_NAME, "The deck would be empty - give at least one card 1 copy.", parent=self)
            return
        self.finish([{"idx": e["idx"], "name": e["name"] or f"Card {e['idx'] + 1}", "desc": e["desc"],
                      "tags": [t.strip() for t in e["tags"].split(",") if t.strip()], "gm": e["gm"],
                      "count": e["count"]} for e in self.entries])




def guess_grid(w, h):
    """Best guess of the grid of a card sheet image: prefer grids that divide the image exactly
    into card-shaped parts (about 63 x 88 mm); you can always change it in the dialog."""
    cands = []
    for c in range(1, MAX_COLS + 1):
        for r in range(1, MAX_ROWS + 1):
            err = abs(((w / c) / (h / r)) / 0.7159 - 1)
            cands.append((err, c, r, w % c == 0 and h % r == 0))
    for tol, need_exact in ((0.12, True), (0.12, False), (9, False)):
        ok = [x for x in cands if x[0] <= tol and (x[3] or not need_exact)]
        if ok:
            err, c, r, _ = max(ok, key=lambda x: (x[1] * x[2], -x[0]))
            return c, r
    return 1, 1


class ImportDialog(ModalDialog):
    """Import a sheet image: choose the grid (with live preview), then it is split into cards."""

    def __init__(self, master, path, img):
        super().__init__(master, "Import sheet image")
        self.iw, self.ih = img.size
        guess_cols, guess_rows = guess_grid(self.iw, self.ih)
        frm = ttk.Frame(self, padding=22)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Import sheet image", style="Title.TLabel").grid(row=0, column=0, columnspan=4,
                                                                            sticky="w")
        ttk.Label(frm, text=f"{os.path.basename(path)}  -  {self.iw} x {self.ih} px.  Say how many columns and rows "
                            f"it holds; each part becomes a card on a new sheet.",
                  style="Muted.TLabel", wraplength=560, justify="left").grid(row=1, column=0, columnspan=4,
                                                                              sticky="w", pady=(2, 10))
        self._build_preview(frm, img)
        self.v_cols = tk.IntVar(value=guess_cols)
        self.v_rows = tk.IntVar(value=guess_rows)

        def grid_spinbox(label, var, maximum, column, padx):
            ttk.Label(frm, text=label).grid(row=3, column=column, sticky="w")
            ttk.Spinbox(frm, from_=1, to=maximum, width=5, state="readonly", textvariable=var,
                        command=self._draw).grid(row=3, column=column + 1, sticky="w", padx=padx)

        grid_spinbox("Columns", self.v_cols, MAX_COLS, 0, (8, 20))
        grid_spinbox("Rows", self.v_rows, MAX_ROWS, 2, (8, 0))
        self.lbl = ttk.Label(frm, text="", style="Value.TLabel", wraplength=560, justify="left")
        self.lbl.grid(row=4, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.v_skip = tk.BooleanVar(value=True)
        self.v_hid = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Skip empty parts (fully transparent or solid black)",
                        variable=self.v_skip).grid(row=5, column=0, columnspan=4, sticky="w", pady=(10, 0))
        ttk.Checkbutton(frm, text="The last part is the hidden card", variable=self.v_hid).grid(
            row=6, column=0, columnspan=4, sticky="w", pady=(2, 0))
        btns = ttk.Frame(frm)
        btns.grid(row=7, column=0, columnspan=4, sticky="we", pady=(16, 0))
        self.add_buttons(btns, "Import")
        self.bind_close_keys()
        self._draw()
        self.update_idletasks()
        self.center_over(master, 4)
        self.grab_set()

    def _build_preview(self, parent, img):
        small = img.copy()
        small.thumbnail((560, 400), Image.BILINEAR)
        backdrop = Image.new("RGB", small.size, (21, 22, 27))
        backdrop.paste(small.convert("RGBA"), (0, 0), small.convert("RGBA"))
        self._ph = ImageTk.PhotoImage(backdrop)
        self.pw, self.ph = backdrop.size
        self.cv = tk.Canvas(parent, width=self.pw, height=self.ph, bg=C["bg"], highlightthickness=1,
                            highlightbackground=C["border"])
        self.cv.grid(row=2, column=0, columnspan=4, pady=(0, 12))
        self.cv.create_image(0, 0, image=self._ph, anchor="nw")

    def _draw(self):
        """Red cut lines over the preview, and the resulting card size."""
        cols, rows = int(self.v_cols.get()), int(self.v_rows.get())
        self.cv.delete("grid")
        for i in range(1, cols):
            x = self.pw * i / cols
            self.cv.create_line(x, 0, x, self.ph, fill=C["red"], tags="grid")
        for j in range(1, rows):
            y = self.ph * j / rows
            self.cv.create_line(0, y, self.pw, y, fill=C["red"], tags="grid")
        tw, th = self.iw / cols, self.ih / rows
        exact = self.iw % cols == 0 and self.ih % rows == 0
        note = "" if exact else "  (image size is not an exact multiple - parts are cut at rounded positions)"
        self.lbl.config(text=f"{cols} x {rows} = {cols * rows} parts, each {tw:.0f} x {th:.0f} px" + note)

    def _ok(self):
        self.finish({"cols": int(self.v_cols.get()), "rows": int(self.v_rows.get()), "skip": self.v_skip.get(),
                     "hidden": self.v_hid.get()})


class GridDialog(ModalDialog):
    """Asks whether a smaller grid may be used for the output. result = (cols, rows, apply_to_sheet) or None."""

    def __init__(self, master, n_cards, hidden, cols, rows, cands):
        super().__init__(master, "Smaller grid?")
        self.cands, self.cur = cands, (cols, rows)
        frm = ttk.Frame(self, padding=22)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Use a smaller grid?", style="Title.TLabel").pack(anchor="w")
        extra = " + 1 hidden card" if hidden else ""
        ttk.Label(frm, text=f"Only {n_cards} card(s){extra} on a {cols} x {rows} grid ({cols * rows} slots). "
                            f"A smaller sheet loads faster in Tabletop Simulator and has no empty slots.",
                  style="Muted.TLabel", wraplength=430, justify="left").pack(anchor="w", pady=(4, 12))
        self.var = tk.IntVar(value=0)
        for i, (label, _c, _r) in enumerate(cands):
            ttk.Radiobutton(frm, text=label, variable=self.var, value=i).pack(anchor="w", pady=2)
        self.var_apply = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Also change this sheet in the program to that grid",
                        variable=self.var_apply).pack(anchor="w", pady=(12, 0))
        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(18, 0))
        ttk.Button(btns, text="Cancel", command=self._cancel).pack(side="right")
        ttk.Button(btns, text=f"Keep {cols} x {rows}", command=self._keep).pack(side="right", padx=(0, 8))
        ttk.Button(btns, text="Use selected grid", style="Accent.TButton", command=self._ok).pack(side="right",
                                                                                                   padx=(0, 8))
        self.bind_close_keys()
        self.update_idletasks()
        self.center_over(master, 3)
        self.grab_set()

    def _ok(self):
        _label, cols, rows = self.cands[self.var.get()]
        self.finish((cols, rows, self.var_apply.get()))

    def _keep(self):
        self.finish((self.cur[0], self.cur[1], False))


class ObjectDialog(ModalDialog):
    """Name, folders, image format, card back and scale of a TTS saved object."""

    def __init__(self, master, view, settings):
        super().__init__(master, "Create Tabletop Simulator saved object")
        self.dlg_w = max(760, min(master.minsize()[0], master.winfo_screenwidth() - 80))
        objects_dir, images_dir = tts_default_dirs()
        self.v_name = tk.StringVar(value=strip_forbidden(view.name) or "CardSheet")
        self.v_objs = tk.StringVar(value=settings.get("objects_dir") or objects_dir)
        self.v_imgs = tk.StringVar(value=settings.get("images_dir") or images_dir)
        self.v_fmt = tk.StringVar(value=settings.get("object_fmt", "png"))
        self.v_back = tk.StringVar(value="")
        self.v_scale = tk.StringVar(value="1.0")

        frm = ttk.Frame(self, padding=22)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)
        name_box = self._build_form(frm)
        for var in (self.v_name, self.v_objs, self.v_imgs, self.v_fmt):
            var.trace_add("write", lambda *a: self._show_target())

        btns = ttk.Frame(frm)
        btns.grid(row=10, column=0, columnspan=3, sticky="we", pady=(18, 0))
        self.add_buttons(btns, "Create object", ok_style="Purple.TButton")
        self.bind_close_keys()
        self._show_target()
        self.update_idletasks()
        # reserve two lines for the path so the dialog does not need to grow while typing
        self.lbl.config(text="x\nx")
        self.update_idletasks()
        height = self.winfo_reqheight()
        self._show_target()
        self.center_over(master, 3, width=self.dlg_w, height=height)
        self.grab_set()
        name_box.focus_set()
        name_box.select_range(0, "end")

    def _build_form(self, frm):
        wrap = self.dlg_w - 60

        def text(row, content, style, **grid):
            label = ttk.Label(frm, text=content, style=style, wraplength=wrap, justify="left")
            label.grid(row=row, column=0, columnspan=3, sticky="w", **grid)
            return label

        def field(row, label, var, browse=None):
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", pady=4)
            box = ttk.Entry(frm, textvariable=var, width=8)
            box.grid(row=row, column=1, sticky="we", padx=(12, 6), pady=4)
            if browse:
                ttk.Button(frm, text="Browse...", command=browse, style="Tool.TButton").grid(row=row, column=2)
            return box

        ttk.Label(frm, text="Create TTS saved object", style="Title.TLabel").grid(row=0, column=0, columnspan=3,
                                                                                 sticky="w")
        text(1, "Writes the sheet image, a .json and a thumbnail .png. The object then shows up in "
                "Tabletop Simulator under Objects > Saved Objects.", "Muted.TLabel", pady=(2, 14))
        name_box = field(2, "Object name", self.v_name)
        field(3, "Saved Objects folder", self.v_objs, lambda: self._dir(self.v_objs))
        field(4, "Sheet image folder", self.v_imgs, lambda: self._dir(self.v_imgs))

        ttk.Label(frm, text="Sheet image format").grid(row=5, column=0, sticky="w", pady=4)
        formats = ttk.Frame(frm)
        formats.grid(row=5, column=1, sticky="w", padx=(12, 0))
        for i, (label, value) in enumerate((("WebP (smallest)", "webp"), ("PNG (sharp, big)", "png"),
                                            ("JPEG (smaller)", "jpeg"))):
            ttk.Radiobutton(formats, text=label, variable=self.v_fmt, value=value).pack(
                side="left", padx=(14, 0) if i else 0)

        field(6, "Card back (file or URL)", self.v_back, self._back)
        field(7, "Card scale", self.v_scale)
        text(8, "Card back left empty = one plain dark back is generated and used for every card "
                "(you can give single cards their own back later in TTS). The hidden card slot is "
                "left out of the object.", "Dim.TLabel", pady=(4, 0))
        self.lbl = text(9, "", "Value.TLabel", pady=(10, 0))
        return name_box

    def _dir(self, var):
        folder = filedialog.askdirectory(parent=self,
                                         initialdir=var.get() if os.path.isdir(var.get()) else None)
        if folder:
            var.set(os.path.normpath(folder))

    def _back(self):
        chosen = filedialog.askopenfilename(parent=self, title="Card back image",
                                            filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.bmp"),
                                                       ("All", "*.*")])
        if chosen:
            self.v_back.set(os.path.normpath(chosen))

    def _show_target(self):
        name = self.v_name.get().strip() or "?"
        full = os.path.join(self.v_imgs.get(), name + FORMAT_EXT[self.v_fmt.get()])
        if len(full) > 130:
            full = full[:55] + " ... " + full[-70:]
        self.lbl.config(text="Sheet image:  " + full)

    def _ok(self):
        try:
            scale = float(self.v_scale.get().replace(",", "."))
            if not 0.1 <= scale <= 20:
                raise ValueError
        except ValueError:
            messagebox.showwarning(APP_NAME, "Card scale must be a number between 0.1 and 20.", parent=self)
            return
        name = strip_forbidden(self.v_name.get())
        if not name:
            messagebox.showwarning(APP_NAME, "Give the object a name.", parent=self)
            return
        self.finish({"name": name[:100], "objects_dir": self.v_objs.get().strip(),
                     "images_dir": self.v_imgs.get().strip(), "fmt": self.v_fmt.get(),
                     "back": self.v_back.get().strip(), "scale": scale})


# =========================================================================== sheet dialog

class SheetDialog(ModalDialog):
    """Modal dialog: sheet name + columns x rows."""

    def __init__(self, master, title, name, cols, rows, ok_text="Create", cancel_text="Cancel"):
        super().__init__(master, title)
        frm = ttk.Frame(self, padding=22)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text=title, style="Title.TLabel").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(frm, text=f"Grid from {MIN_COLS} x {MIN_ROWS} up to {MAX_COLS} x {MAX_ROWS} "
                            f"(columns x rows). Sheet images need at least {IMAGE_MIN} x {IMAGE_MIN}; "
                            f"1 column or row only works for a saved object.",
                  style="Muted.TLabel", wraplength=380, justify="left").grid(row=1, column=0, columnspan=3,
                                                                    sticky="w", pady=(2, 16))

        self.var_name = tk.StringVar(value=name)
        self.var_cols = tk.IntVar(value=cols)
        self.var_rows = tk.IntVar(value=rows)

        ttk.Label(frm, text="Sheet name").grid(row=2, column=0, sticky="w")
        name_box = ttk.Entry(frm, textvariable=self.var_name, width=26)
        name_box.grid(row=2, column=1, columnspan=2, sticky="we", padx=(12, 0))

        def grid_spinbox(row, label, var, low, high, top_gap):
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", pady=(top_gap, 0))
            ttk.Spinbox(frm, from_=low, to=high, width=5, state="readonly", textvariable=var,
                        command=self._update).grid(row=row, column=1, sticky="w", padx=(12, 0), pady=(top_gap, 0))

        grid_spinbox(3, "Columns (horizontal)", self.var_cols, MIN_COLS, MAX_COLS, 10)
        grid_spinbox(4, "Rows (vertical)", self.var_rows, MIN_ROWS, MAX_ROWS, 8)

        self.preview = tk.Canvas(frm, width=150, height=105, bg=C["bg"], highlightthickness=0)
        self.preview.grid(row=3, column=2, rowspan=3, sticky="e", padx=(16, 0), pady=(10, 0))
        self.lbl_cap = ttk.Label(frm, text="", style="Value.TLabel")
        self.lbl_cap.grid(row=5, column=0, columnspan=2, sticky="w", pady=(14, 0))

        btns = ttk.Frame(frm)
        btns.grid(row=6, column=0, columnspan=3, sticky="we", pady=(20, 0))
        ttk.Button(btns, text="Max 10 x 7", command=self._max).pack(side="left")
        self.add_buttons(btns, ok_text, cancel_text=cancel_text)
        self.bind_close_keys()
        self._update()

        self.update_idletasks()
        self.center_over(master, 3)
        self.grab_set()
        name_box.focus_set()
        name_box.select_range(0, "end")

    def _update(self):
        """Redraw the little grid preview."""
        cols, rows = self.var_cols.get(), self.var_rows.get()
        self.lbl_cap.config(text=f"{cols} x {rows}  =  {cols * rows} cards")
        p = self.preview
        p.delete("all")
        width, height, pad, gap = 150, 105, 6, 2
        cw = min((width - 2 * pad - (cols - 1) * gap) / cols,
                 ((height - 2 * pad - (rows - 1) * gap) / rows) * 0.72)
        ch = cw / 0.72
        x0 = (width - (cols * cw + (cols - 1) * gap)) / 2
        y0 = (height - (rows * ch + (rows - 1) * gap)) / 2
        for i in range(cols * rows):
            r, c = divmod(i, cols)
            x = x0 + c * (cw + gap)
            y = y0 + r * (ch + gap)
            p.create_rectangle(x, y, x + cw, y + ch, fill=C["accent"] if i == 0 else C["panel3"], width=0)

    def _max(self):
        self.var_cols.set(MAX_COLS)
        self.var_rows.set(MAX_ROWS)
        self._update()

    def _ok(self):
        name = self.var_name.get().strip() or "Sheet"
        self.finish((name, self.var_cols.get(), self.var_rows.get()))


# =========================================================================== popup menu

class PopupMenu:
    """Own context menu. The native Windows popup menu runs its own modal loop that swallows the
    click which closes it and needs the window to be active, so right-clicks were randomly lost.
    This one is a plain borderless Toplevel: any click elsewhere just closes it and is processed normally."""
    current = None

    def __init__(self, parent):
        self.parent = parent
        self.items = []
        self.top = None
        self._ids = []

    def add_command(self, label="", command=None, state="normal", foreground=None, activebackground=None):
        self.items.append(("cmd", label, command, state, foreground, activebackground))

    def add_separator(self):
        self.items.append(("sep",))

    def post(self, x, y):
        if PopupMenu.current is not None:
            PopupMenu.current.close()
        root = self._root = self.parent.winfo_toplevel()
        t = self.top = tk.Toplevel(root)
        t.withdraw()
        t.overrideredirect(True)
        try:
            t.attributes("-topmost", True)
        except tk.TclError:
            pass
        self._build_rows(t)
        t.update_idletasks()
        w, h = t.winfo_reqwidth(), t.winfo_reqheight()
        x = max(0, min(x, t.winfo_screenwidth() - w - 2))
        y = max(0, min(y, t.winfo_screenheight() - h - 2))
        t.geometry(f"+{x}+{y}")
        t.deiconify()
        t.lift()
        PopupMenu.current = self
        self._bind_dismiss("<ButtonPress>", self._outside)
        self._bind_dismiss("<Escape>", lambda e: self.close())
        self._bind_dismiss("<MouseWheel>", lambda e: self.close())
        t.bind("<FocusOut>", lambda e: root.after(80, self._focus_check))
        try:
            t.focus_force()
        except tk.TclError:
            pass

    def _bind_dismiss(self, sequence, handler):
        self._ids.append((sequence, self._root.bind_all(sequence, handler, add="+")))

    def _build_rows(self, window):
        border = tk.Frame(window, bg=C["muted"])
        border.pack()
        body = tk.Frame(border, bg=C["panel2"])
        body.pack(padx=1, pady=1)
        for item in self.items:
            if item[0] == "sep":
                tk.Frame(body, height=1, bg=C["muted"]).pack(fill="x", pady=3)
                continue
            _kind, label, command, state, colour, hover_colour = item
            enabled = state != "disabled"
            text_colour = colour or (C["text"] if enabled else C["muted"])
            row = tk.Label(body, text=label, anchor="w", bg=C["panel2"], fg=text_colour,
                           font=(FONT, 10), padx=16, pady=5)
            row.pack(fill="x")
            if enabled:
                self._make_clickable(row, command, text_colour, hover_colour or C["accent"])

    def _make_clickable(self, row, command, text_colour, hover_colour):
        row.bind("<Enter>", lambda e: row.config(bg=hover_colour, fg="white"))
        row.bind("<Leave>", lambda e: row.config(bg=C["panel2"], fg=text_colour))
        row.bind("<ButtonRelease-1>", lambda e: self._run(command))
        row.bind("<ButtonRelease-3>", lambda e: self._run(command))

    def _focus_check(self):
        if self.top is not None and self.top.focus_displayof() is None:
            self.close()

    def _outside(self, e):
        try:
            if self.top is not None and str(e.widget).startswith(str(self.top)):
                return
        except Exception:
            pass
        self.close()

    def _run(self, command):
        self.close()
        if command:
            self._root.after_idle(command)

    def close(self):
        t, self.top = self.top, None
        if t is None:
            return
        if PopupMenu.current is self:
            PopupMenu.current = None
        for seq, fid in self._ids:
            try:
                # remove only our own binding: rebuild the bind_all script without our function id
                cur = self._root.bind_all(seq)
                keep = "\n".join(ln for ln in cur.split("\n") if fid.split()[-1] not in ln) if cur else ""
                self._root.bind_all(seq, keep)
            except Exception:
                pass
        self._ids = []
        try:
            t.destroy()
        except tk.TclError:
            pass


# =========================================================================== tab bar

class TabBar(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=C["tabbar"])
        self.app = app
        self.items = {}
        self.inner = tk.Frame(self, bg=C["tabbar"])
        self.inner.pack(side="left", fill="y")
        self.plus = tk.Label(self, text="＋", bg=C["tabbar"], fg=C["muted"], font=(FONT, 13),
                             padx=12, cursor="hand2")
        self.plus.pack(side="left", fill="y")
        self.right = tk.Frame(self, bg=C["tabbar"], padx=10)
        self.right.pack(side="right", fill="y")
        self.plus.bind("<Button-1>", lambda e: app.new_sheet())
        self.plus.bind("<Enter>", lambda e: self.plus.config(fg=C["text"], bg=C["tab"]))
        self.plus.bind("<Leave>", lambda e: self.plus.config(fg=C["muted"], bg=C["tabbar"]))

    def add(self, view):
        f = tk.Frame(self.inner, bg=C["tab"], cursor="hand2")
        bar = tk.Frame(f, height=2, bg=C["tab"])
        bar.pack(side="top", fill="x")
        row = tk.Frame(f, bg=C["tab"])
        row.pack(side="top", fill="both", expand=True)
        lbl = tk.Label(row, text="", bg=C["tab"], fg=C["muted"], font=(FONT, 10), padx=12, pady=7)
        lbl.pack(side="left")
        x = tk.Label(row, text="✕", bg=C["tab"], fg=C["dim"], font=(FONT, 9), padx=8, cursor="hand2")
        x.pack(side="left", fill="y")
        f.pack(side="left", fill="y", padx=(0, 1))

        for w in (f, row, lbl):
            w.bind("<Button-1>", lambda e, v=view: self.app.activate(v))
            w.bind("<Button-2>", lambda e, v=view: self.app.close_view(v))
            w.bind("<Double-Button-1>", lambda e, v=view: self.app.sheet_settings(v))
        x.bind("<Button-1>", lambda e, v=view: self.app.close_view(v))
        x.bind("<Enter>", lambda e: x.config(fg=C["red"]))
        x.bind("<Leave>", lambda e, v=view: self.refresh(v))
        if HAS_DND:
            for w in (f, lbl):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", lambda e, v=view: self.app.on_drop(e, v))
        self.items[view] = (f, bar, row, lbl, x)
        self.refresh(view)

    def remove(self, view):
        item = self.items.pop(view, None)
        if item:
            item[0].destroy()
        if not self.items:
            self.inner.config(width=1, height=1)

    def refresh(self, view):
        item = self.items.get(view)
        if not item:
            return
        f, bar, row, lbl, x = item
        active = view is self.app.active
        bg = C["bg"] if active else C["tab"]
        lbl.config(text=f"{view.name}  ({view.cols}x{view.rows})" + ("  •" if view.dirty else ""),
                   fg=C["text"] if active else C["muted"], bg=bg,
                   font=(FONT, 10, "bold" if active else "normal"))
        for w in (f, row):
            w.config(bg=bg)
        x.config(bg=bg, fg=C["muted"] if active else C["dim"])
        bar.config(bg=C["accent"] if active else bg)

    def refresh_all(self):
        for v in list(self.items):
            self.refresh(v)


# =========================================================================== one sheet

class SheetView:
    UNDO_LIMIT = 100

    def __init__(self, app, parent, name, cols, rows):
        self.app = app
        self.name = name
        self.cols, self.rows = cols, rows
        self.slots = [None] * (cols * rows)
        self.hidden = None            # hidden card (TTS: last slot of the sheet)
        self.selected = None
        self.hover = None
        self.zoom = None              # None = fit to window
        self.mode = RESIZE_MODES[0]
        self.dirty = False
        self.undo_stack, self.redo_stack = [], []
        # drawing state
        self.layout = None
        self.cell_rects = []
        self._thumbs = {}
        self._thumb_size = None
        self._tk_imgs = []
        self._redraw_job = None
        self._force = True
        self._drawn = None
        # mouse state
        self._press = None
        self._rpress = None
        self._dragging = False
        self._drag_photo = None
        self._drag_pos = None

        self._build_canvas(parent)
        self._bind_mouse()

    def _build_canvas(self, parent):
        self.frame = tk.Frame(parent, bg=C["bg"])
        self.canvas = tk.Canvas(self.frame, bg=C["bg"], highlightthickness=0, cursor="hand2")
        self.vsb = ttk.Scrollbar(self.frame, orient="vertical", command=self.canvas.yview)
        self.hsb = ttk.Scrollbar(self.frame, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self._xs, yscrollcommand=self._ys)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.hsb.grid(row=1, column=0, sticky="ew")
        self.vsb.grid_remove()
        self.hsb.grid_remove()
        self.frame.rowconfigure(0, weight=1)
        self.frame.columnconfigure(0, weight=1)

    def _bind_mouse(self):
        c = self.canvas
        c.bind("<Configure>", lambda e: self.schedule_redraw(force=True))
        c.bind("<Motion>", self.on_motion)
        c.bind("<Leave>", lambda e: self._set_hover(None) if not self._dragging else None)
        c.bind("<ButtonPress-1>", self.on_press)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<ButtonPress-3>", self.on_right_press)
        c.bind("<ButtonRelease-3>", self.on_right_click)      # the menu opens on release
        c.bind("<Button-4>", lambda e: self.on_wheel(e, 120))     # Linux
        c.bind("<Button-5>", lambda e: self.on_wheel(e, -120))
        c.bind("<ButtonPress-2>", self.pan_start)
        c.bind("<B2-Motion>", self.pan_move)
        c.bind("<ButtonRelease-2>", self.pan_end)
        if HAS_DND:
            c.drop_target_register(DND_FILES)
            c.dnd_bind("<<Drop>>", lambda e: self.app.on_drop(e, self, from_canvas=True))

    # ---------------- state
    def is_reserved(self, i):
        return self.hidden is not None and i == len(self.slots) - 1

    def free_indices(self):
        return [i for i, c in enumerate(self.slots) if c is None and not self.is_reserved(i)]

    def capacity(self):
        return len(self.slots) - (1 if self.hidden else 0)

    def count(self):
        return sum(1 for c in self.slots if c)

    def card_at(self, i):
        if i is None:
            return None
        if self.is_reserved(i):
            return self.hidden
        return self.slots[i]

    def first_card(self):
        return next((c for c in self.slots if c is not None), None)

    def card_size(self):
        c = self.first_card() or self.hidden
        return (c.img.width, c.img.height) if c else DEFAULT_CARD_SIZE

    def changed(self, dirty=True, thumbs=False):
        if dirty:
            self.dirty = True
        if thumbs:
            self._thumbs.clear()
        self.app.on_view_changed(self)
        self.schedule_redraw(force=True)

    # ---------------- undo / redo
    def _snapshot(self):
        return (self.cols, self.rows, list(self.slots), self.hidden, self.mode)

    def push_undo(self):
        self.undo_stack.append(self._snapshot())
        del self.undo_stack[:-self.UNDO_LIMIT]
        self.redo_stack.clear()

    def _restore(self, snap):
        self.cols, self.rows, slots, self.hidden, self.mode = snap
        self.slots = list(slots)
        self.selected = self.hover = None
        if self.app.active is self:
            self.app.var_mode.set(self.mode)
        self.changed(thumbs=True)

    def undo(self):
        if not self.undo_stack:
            self.app.set_status("Nothing to undo.")
            return
        self.redo_stack.append(self._snapshot())
        self._restore(self.undo_stack.pop())
        self.app.set_status(f"Undo  ({len(self.undo_stack)} more step(s) available).")

    def redo(self):
        if not self.redo_stack:
            self.app.set_status("Nothing to redo.")
            return
        self.undo_stack.append(self._snapshot())
        self._restore(self.redo_stack.pop())
        self.app.set_status("Redo.")

    # ---------------- card operations (all undoable)
    def place_cards(self, cards, target=None):
        """Place cards; the first one goes to slot `target` (replacing what is there) when given.
        Returns the cards that did not fit."""
        cards = list(cards)
        if not cards or (target is None and not self.free_indices()):
            return cards
        self.push_undo()
        if target is not None:
            if self.is_reserved(target):
                self.hidden = cards.pop(0)
            else:
                self.slots[target] = cards.pop(0)
        left = []
        for card in cards:
            free = self.free_indices()
            if free:
                self.slots[free[0]] = card
            else:
                left.append(card)
        self.changed(thumbs=True)
        return left

    def swap(self, a, b):
        if a == b or self.is_reserved(a) or self.is_reserved(b):
            return
        self.push_undo()
        self.slots[a], self.slots[b] = self.slots[b], self.slots[a]
        self.selected = None
        moved = "Moved" if self.slots[a] is None else "Swapped"
        self.changed()
        self.app.set_status(f"{moved} slot {a + 1} and slot {b + 1}.")

    def remove_slot(self, i):
        if i is None:
            return
        if self.is_reserved(i):
            self.remove_hidden()
            return
        if self.slots[i] is None:
            return
        self.push_undo()
        self.slots[i] = None
        if self.selected == i:
            self.selected = None
        self.changed()
        self.app.set_status("")

    def rotate(self, i, clockwise=True):
        card = self.card_at(i)
        if card is None:
            return
        self.push_undo()
        new = card.rotated(clockwise)
        if self.is_reserved(i):
            self.hidden = new
        else:
            self.slots[i] = new
        self.changed(thumbs=True)
        self.app.set_status(f"Rotated {card.name} 90° {'right' if clockwise else 'left'}.")

    def set_hidden(self, card):
        """Use `card` as the hidden card (last slot). Returns a card pushed out of the last slot
        when the sheet has no room for it (the app moves it to a new sheet)."""
        self.push_undo()
        last = len(self.slots) - 1
        displaced = None
        if self.hidden is None and self.slots[last] is not None:
            displaced, self.slots[last] = self.slots[last], None
        self.hidden = card
        if displaced is not None:
            free = self.free_indices()
            if free:
                self.slots[free[0]] = displaced
                displaced = None
        if self.selected == last:
            self.selected = None
        self.changed(thumbs=True)
        return displaced

    def remove_hidden(self):
        if self.hidden is None:
            return
        self.push_undo()
        self.hidden = None
        self.changed(thumbs=True)
        self.app.set_status("")

    def clear(self):
        if not self.count():
            return
        self.push_undo()
        self.slots = [None] * (self.cols * self.rows)
        self.selected = self.hover = None
        self.changed(thumbs=True)
        self.app.set_status(f"{self.name}: all cards removed (Ctrl+Z to undo).")

    def resize_grid(self, new_cols, new_rows):
        """Change the grid. Returns the cards that no longer fit (moved to a new sheet by the app)."""
        self.push_undo()
        n = new_cols * new_rows
        reserved = n - 1 if self.hidden else None
        new_slots = [None] * n
        leftovers = []
        for i, card in enumerate(self.slots):
            if card is None:
                continue
            if i < n and i != reserved:
                new_slots[i] = card
            else:
                leftovers.append(card)
        rest = []
        for card in leftovers:
            free = [j for j in range(n) if new_slots[j] is None and j != reserved]
            if free:
                new_slots[free[0]] = card
            else:
                rest.append(card)
        self.cols, self.rows, self.slots = new_cols, new_rows, new_slots
        self.selected = self.hover = None
        self.changed()
        return rest

    def set_mode(self, mode):
        if mode != self.mode:
            self.push_undo()
            self.mode = mode
            self.changed(dirty=bool(self.count() or self.hidden), thumbs=True)

    # ---------------- layout & drawing
    def compute_layout(self, W, H):
        card_w, card_h = self.card_size()
        ratio = card_w / card_h
        if self.zoom is None:
            cw_max = (W - 2 * PAD - (self.cols - 1) * GAP) / self.cols
            ch_max = (H - 2 * PAD - (self.rows - 1) * GAP) / self.rows
            cw = max(8.0, min(cw_max, ch_max * ratio))
        else:
            cw = max(4.0, card_w * self.zoom)
        ch = cw / ratio
        z = cw / card_w
        total_w = self.cols * cw + (self.cols - 1) * GAP
        total_h = self.rows * ch + (self.rows - 1) * GAP
        sw = max(W, total_w + 2 * PAD)
        sh = max(H, total_h + 2 * PAD)
        return types.SimpleNamespace(cw=cw, ch=ch, z=z, total_w=total_w, total_h=total_h,
                                     x0=(sw - total_w) / 2, y0=(sh - total_h) / 2, sw=sw, sh=sh)

    def current_zoom(self):
        return self.layout.z if self.layout else 1.0

    def schedule_redraw(self, force=False):
        self._force = self._force or force
        if self._redraw_job is None:
            self._redraw_job = self.canvas.after(15, self.redraw)

    def _xs(self, *a):
        self.hsb.set(*a)
        if self.zoom is not None:
            self.schedule_redraw()

    def _ys(self, *a):
        self.vsb.set(*a)
        if self.zoom is not None:
            self.schedule_redraw()

    def redraw(self):
        if self._redraw_job is not None:
            try:
                self.canvas.after_cancel(self._redraw_job)
            except tk.TclError:
                pass
        self._redraw_job = None
        c = self.canvas
        W, H = c.winfo_width(), c.winfo_height()
        if W < 50 or H < 50:
            return
        L = self.compute_layout(W, H)
        self.layout = L
        need_h = self.zoom is not None and L.total_w + 2 * PAD > W + 1
        need_v = self.zoom is not None and L.total_h + 2 * PAD > H + 1
        (self.hsb.grid if need_h else self.hsb.grid_remove)()
        (self.vsb.grid if need_v else self.vsb.grid_remove)()
        c.configure(scrollregion=(0, 0, L.sw, L.sh))
        vx, vy = c.canvasx(0), c.canvasy(0)
        key = (int(vx), int(vy), W, H, round(L.cw, 2), self.cols, self.rows)
        if not self._force and key == self._drawn:
            return
        self._force = False
        self._drawn = key
        self._draw(L, vx, vy, W, H)
        if self.app.active is self:
            self.app.update_zoom_label()

    def _thumb(self, card, tw, th):
        photo = self._thumbs.get(id(card))
        if photo is None:
            thumb = fit_image(card.img, tw, th, self.mode, Image.BILINEAR)
            if self.mode == "Fit (letterbox)":
                back = Image.new("RGBA", thumb.size, (0, 0, 0, 255))
                back.alpha_composite(thumb)
                thumb = back
            photo = ImageTk.PhotoImage(thumb)
            self._thumbs[id(card)] = photo
        return photo

    def _draw(self, L, vx, vy, W, H):
        c = self.canvas
        c.delete("all")
        self._tk_imgs = []
        tw, th = max(1, int(L.cw)), max(1, int(L.ch))
        if self._thumb_size != (tw, th):
            self._thumbs.clear()
            self._thumb_size = (tw, th)

        c.create_rectangle(L.x0 - 10, L.y0 - 10, L.x0 + L.total_w + 10, L.y0 + L.total_h + 10,
                           fill="#191b22", outline=C["border"])
        self.cell_rects = []
        font_size = max(7, min(28, int(min(L.cw, L.ch) / 6)))
        for i in range(len(self.slots)):
            card = self.card_at(i)
            reserved = self.is_reserved(i)
            r, col = divmod(i, self.cols)
            x0 = L.x0 + col * (L.cw + GAP)
            y0 = L.y0 + r * (L.ch + GAP)
            x1, y1 = x0 + L.cw, y0 + L.ch
            self.cell_rects.append((x0, y0, x1, y1))
            visible = x1 >= vx and x0 <= vx + W and y1 >= vy and y0 <= vy + H
            if card is None:
                c.create_rectangle(x0, y0, x1, y1, fill=C["slot"], outline=C["slot_line"], dash=(4, 3))
                c.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=str(i + 1), fill=C["dim"],
                              font=(FONT, font_size))
                continue
            c.create_rectangle(x0 + 3, y0 + 4, x1 + 3, y1 + 4, fill=C["shadow"], width=0)
            if visible:
                photo = self._thumb(card, tw, th)
                self._tk_imgs.append(photo)
                c.create_image(x0, y0, image=photo, anchor="nw")
            else:
                c.create_rectangle(x0, y0, x1, y1, fill=C["panel2"], width=0)
            if reserved:
                bh = max(14, min(30, L.ch / 7))
                c.create_rectangle(x0, y1 - bh, x1, y1, fill=C["purple"], width=0)
                c.create_text((x0 + x1) / 2, y1 - bh / 2, text="HIDDEN CARD", fill="white",
                              font=(FONT, max(7, int(bh / 2.3)), "bold"))
                c.create_rectangle(x0 + 1, y0 + 1, x1 - 1, y1 - 1, outline=C["purple"], width=3)

        if not self.count() and self.hidden is None:
            cx, cy = vx + W / 2, vy + H / 2
            t1 = c.create_text(cx, cy - 12, text="⬇  Drop card images here", fill=C["text"],
                               font=(FONT, 15, "bold"))
            t2 = c.create_text(cx, cy + 18, text="or press Ctrl+O  ·  cards fill left to right, row by row",
                               fill=C["muted"], font=(FONT, 9))
            b1, b2 = c.bbox(t1), c.bbox(t2)
            hw = max(b1[2] - b1[0], b2[2] - b2[0]) / 2 + 28
            hh = (b2[3] - b1[1]) / 2 + 16
            box = c.create_rectangle(cx - hw, (b1[1] + b2[3]) / 2 - hh, cx + hw, (b1[1] + b2[3]) / 2 + hh,
                                     fill=C["panel"], outline=C["accent"], width=2)
            c.tag_lower(box, t1)

        self.hover_item = c.create_rectangle(0, 0, 0, 0, outline=C["hover"], width=3, state="hidden")
        self.sel_item = c.create_rectangle(0, 0, 0, 0, outline=C["red"], width=5, state="hidden")
        self.sel_flag = c.create_image(0, 0, image=flag_photo(40), anchor="nw", state="hidden")
        self.drag_item = None
        if self._dragging and self._drag_photo is not None and self._drag_pos:
            self.drag_item = c.create_image(*self._drag_pos, image=self._drag_photo)
        self.update_overlays()

    def update_overlays(self):
        c = self.canvas
        if not self.cell_rects or not hasattr(self, "hover_item"):
            return
        if self.hover is not None and self.hover < len(self.cell_rects) and self.hover != self.selected:
            x0, y0, x1, y1 = self.cell_rects[self.hover]
            c.coords(self.hover_item, x0 + 1, y0 + 1, x1 - 1, y1 - 1)
            c.itemconfigure(self.hover_item, state="normal")
            c.tag_raise(self.hover_item)
        else:
            c.itemconfigure(self.hover_item, state="hidden")
        if self.selected is not None and self.selected < len(self.cell_rects):
            x0, y0, x1, y1 = self.cell_rects[self.selected]
            c.coords(self.sel_item, x0 + 2, y0 + 2, x1 - 2, y1 - 2)
            d = max(24, min(70, min(x1 - x0, y1 - y0) / 3.2))
            c.coords(self.sel_flag, x0 + 2, y0 + 2)
            c.itemconfigure(self.sel_flag, image=flag_photo(d))
            for it in (self.sel_item, self.sel_flag):
                c.itemconfigure(it, state="normal")
                c.tag_raise(it)
        else:
            for it in (self.sel_item, self.sel_flag):
                c.itemconfigure(it, state="hidden")
        if self.drag_item is not None:
            c.tag_raise(self.drag_item)

    # ---------------- zoom
    def set_zoom(self, z, anchor=None):
        c = self.canvas
        W, H = c.winfo_width(), c.winfo_height()
        if anchor is None:
            anchor = (W / 2, H / 2)
        ax, ay = anchor
        old = self.layout
        fx = fy = 0.5
        if old:
            fx = (c.canvasx(ax) - old.x0) / old.total_w
            fy = (c.canvasy(ay) - old.y0) / old.total_h
        self.zoom = None if z is None else min(ZOOM_MAX, max(ZOOM_MIN, z))
        self._force = True
        self.redraw()
        L = self.layout
        if L and self.zoom is not None:
            tx = L.x0 + fx * L.total_w - ax
            ty = L.y0 + fy * L.total_h - ay
            c.xview_moveto(max(0.0, tx) / L.sw)
            c.yview_moveto(max(0.0, ty) / L.sh)
        else:
            c.xview_moveto(0)
            c.yview_moveto(0)
        self.schedule_redraw(force=True)
        self.app.update_zoom_label()

    def zoom_in(self, anchor=None):
        self.set_zoom(self.current_zoom() * ZOOM_STEP, anchor)

    def zoom_out(self, anchor=None):
        self.set_zoom(self.current_zoom() / ZOOM_STEP, anchor)

    def zoom_actual(self):
        self.set_zoom(1.0)

    def zoom_fit(self):
        self.set_zoom(None)

    def on_wheel(self, e, delta):
        """Mouse wheel = zoom in / out towards the mouse pointer (panning: middle mouse button)."""
        if delta > 0:
            self.zoom_in(anchor=(e.x, e.y))
        elif delta < 0:
            self.zoom_out(anchor=(e.x, e.y))

    def pan_start(self, e):
        self.canvas.scan_mark(e.x, e.y)
        self.canvas.config(cursor="fleur")

    def pan_move(self, e):
        if self.zoom is not None:
            self.canvas.scan_dragto(e.x, e.y, gain=1)

    def pan_end(self, e):
        self.canvas.config(cursor="hand2")

    # ---------------- mouse: hover, click, drag
    def hit(self, x, y, slack=0):
        cx, cy = self.canvas.canvasx(x), self.canvas.canvasy(y)
        for i, (x0, y0, x1, y1) in enumerate(self.cell_rects):
            if x0 - slack <= cx <= x1 + slack and y0 - slack <= cy <= y1 + slack:
                return i
        return None

    def _set_hover(self, idx):
        if idx != self.hover:
            self.hover = idx
            self.update_overlays()
            self.app.update_preview()

    def on_motion(self, e):
        self._set_hover(self.hit(e.x, e.y))

    def on_press(self, e):
        self._press = (e.x, e.y, self.hit(e.x, e.y))
        self._dragging = False

    def on_drag(self, e):
        if not self._press:
            return
        x, y, src = self._press
        if src is None or self.is_reserved(src) or self.slots[src] is None:
            return
        c = self.canvas
        if not self._dragging:
            if abs(e.x - x) + abs(e.y - y) < 8:
                return
            self._dragging = True
            card = self.slots[src]
            L = self.layout
            g = fit_image(card.img, max(8, int(L.cw * 0.7)), max(8, int(L.ch * 0.7)), self.mode, Image.BILINEAR)
            alpha = g.getchannel("A").point(lambda a: int(a * 0.75))
            g.putalpha(alpha)
            self._drag_photo = ImageTk.PhotoImage(g)
            self.selected = src
            c.config(cursor="fleur")
            self.app.set_status(f"Dragging {card.name} - drop it on another slot to swap.")
        self._drag_pos = (c.canvasx(e.x), c.canvasy(e.y))
        if self.drag_item is None:
            self.drag_item = c.create_image(*self._drag_pos, image=self._drag_photo)
        else:
            c.coords(self.drag_item, *self._drag_pos)
        self._set_hover(self.hit(e.x, e.y))
        self.update_overlays()
        # auto-scroll near the edges when zoomed in
        if self.zoom is not None:
            W, H = c.winfo_width(), c.winfo_height()
            if e.y < 24:
                c.yview_scroll(-1, "units")
            elif e.y > H - 24:
                c.yview_scroll(1, "units")
            if e.x < 24:
                c.xview_scroll(-1, "units")
            elif e.x > W - 24:
                c.xview_scroll(1, "units")

    def on_release(self, e):
        if not self._dragging:
            self._press = None
            self.on_click(e)
            return
        src = self._press[2]
        self._press = None
        self._dragging = False
        self._drag_photo = None
        self._drag_pos = None
        if self.drag_item is not None:
            self.canvas.delete(self.drag_item)
            self.drag_item = None
        self.canvas.config(cursor="hand2")
        self.selected = None
        tgt = self.hit(e.x, e.y)
        if tgt is None or tgt == src:
            self.update_overlays()
            self.app.set_status("")
        elif self.is_reserved(tgt):
            self.update_overlays()
            self.app.set_status("That is the hidden card slot - right-click it to change the hidden card.")
        else:
            self.swap(src, tgt)

    def on_click(self, e):
        i = self.hit(e.x, e.y)
        if i is None:
            self.select(None)
            return
        if self.is_reserved(i):
            self.app.set_status("Hidden card slot - right-click it to change, rotate or remove the hidden card.")
            return
        if self.selected is None:
            if self.slots[i] is None:
                self.app.set_status(f"Slot {i + 1} is empty - click or drag a card first.")
                return
            self.select(i)
            self.app.set_status(f"Selected slot {i + 1} ({self.slots[i].name}). Click another slot to swap - "
                                "click it again or press Esc to cancel.")
        elif self.selected == i:
            self.select(None)
            self.app.set_status("Selection cancelled.")
        else:
            self.swap(self.selected, i)

    def select(self, idx):
        self.selected = idx
        self.update_overlays()
        self.app.update_preview()

    def on_right_press(self, e):
        self.canvas.focus_set()
        self._rpress = self.hit(e.x, e.y, slack=GAP)
        self._set_hover(self._rpress)

    def on_right_click(self, e):
        i = self.hit(e.x, e.y, slack=GAP)
        if i is None:
            i = self._rpress
        self._rpress = None
        if i is None or i >= len(self.slots):
            return
        self.show_menu(i, e.x_root, e.y_root)

    def show_menu(self, i, xr, yr):
        self._set_hover(i)
        card = self.card_at(i)
        menu = PopupMenu(self.canvas)
        if card is None:
            self._add_empty_slot_items(menu, i)
        else:
            self._add_card_items(menu, i, card)
        if self.hidden is None:
            menu.add_separator()
            menu.add_command(label="Set hidden card (last slot)...", command=self.app.choose_hidden_card)
        if card is not None:
            menu.add_separator()
            menu.add_command(label="✕  Remove hidden card" if self.is_reserved(i) else "✕  Remove card",
                             foreground=C["red"], activebackground=C["red"], command=lambda: self.remove_slot(i))
        menu.post(xr, yr)

    def _add_empty_slot_items(self, menu, i):
        menu.add_command(label=f"Slot {i + 1}:  empty", state="disabled")
        menu.add_separator()
        menu.add_command(label="Add images here...", command=lambda: self.app.add_images_dialog(target=i))
        if self.selected is not None:
            menu.add_command(label=f"Move slot {self.selected + 1} here",
                             command=lambda: self.swap(self.selected, i))

    def _add_card_items(self, menu, i, card):
        reserved = self.is_reserved(i)
        where = "Hidden card" if reserved else f"Slot {i + 1}"
        menu.add_command(label=f"{where}:  {shorten(card.name, 40)}", state="disabled")
        menu.add_separator()
        if reserved:
            menu.add_command(label="Change hidden card...", command=self.app.choose_hidden_card)
        elif self.selected == i:
            menu.add_command(label="Cancel selection", command=lambda: self.select(None))
        elif self.selected is None:
            menu.add_command(label="Select for swap", command=lambda: self.select(i))
        else:
            menu.add_command(label=f"Swap with slot {self.selected + 1}",
                             command=lambda: self.swap(self.selected, i))
        if not reserved:
            menu.add_command(label="Replace image...",
                             command=lambda: self.app.add_images_dialog(target=i, single=True))
        menu.add_command(label="↻  Rotate 90° right", command=lambda: self.rotate(i, True))
        menu.add_command(label="↺  Rotate 90° left", command=lambda: self.rotate(i, False))

    # ---------------- export
    def current_layout(self):
        return {"cols": self.cols, "rows": self.rows,
                "cells": {i: self.card_at(i) for i in range(len(self.slots)) if self.card_at(i) is not None}}

    def pick_layout(self, min_dim=1):
        """Layout for an export. When the cards would fit a smaller grid, ask whether to use it.
        Returns a layout dict, or None when cancelled."""
        root = self.app.root
        n = self.count()
        needed = n + (1 if self.hidden else 0)
        cands = grid_candidates(max(needed, 1), self.cols, self.rows, min_dim) if n else []
        if not cands:
            return self.current_layout()
        dlg = GridDialog(root, n, self.hidden is not None, self.cols, self.rows, cands)
        root.wait_window(dlg)
        if not dlg.result:
            return None
        cols, rows, apply_ = dlg.result
        if (cols, rows) == (self.cols, self.rows):
            return self.current_layout()
        if apply_:
            rest = self.resize_grid(cols, rows)
            if rest:
                self.app.overflow(self, rest)
            self.app.set_status(f"'{self.name}' is now {self.cols} x {self.rows}.")
            return self.current_layout()
        cards = [c for c in self.slots if c is not None]
        cells = {i: c for i, c in enumerate(cards)}
        if self.hidden is not None:
            cells[cols * rows - 1] = self.hidden
        return {"cols": cols, "rows": rows, "cells": cells}

    def build_sheet(self, fmt, card_w, card_h, layout=None):
        layout = layout or self.current_layout()
        cols, rows = layout["cols"], layout["rows"]
        size = (card_w * cols, card_h * rows)
        sheet = Image.new("RGBA", size, (0, 0, 0, 0)) if fmt == "png" else Image.new("RGB", size, (0, 0, 0))
        for i, card in layout["cells"].items():
            r, col = divmod(i, cols)
            tile = fit_image(card.img, card_w, card_h, self.mode, Image.LANCZOS)
            pos = (col * card_w, r * card_h)
            if fmt == "png":
                sheet.paste(tile, pos)
            else:
                sheet.paste(tile, pos, tile)
        return sheet

    def ask_card_dims(self, cols=None, rows=None):
        """Card size for the output; asks to scale down when the sheet exceeds the TTS limit.
        Returns (card_w, card_h) or None when cancelled."""
        root = self.app.root
        cols, rows = cols or self.cols, rows or self.rows
        card_w, card_h = self.card_size()
        sheet_w, sheet_h = card_w * cols, card_h * rows
        if max(sheet_w, sheet_h) > TTS_MAX_SHEET_PX:
            scale = TTS_MAX_SHEET_PX / max(sheet_w, sheet_h)
            nw, nh = int(card_w * scale), int(card_h * scale)
            ans = messagebox.askyesnocancel(
                APP_NAME,
                f"The sheet would be {sheet_w} x {sheet_h} px. Tabletop Simulator does not load images "
                f"larger than {TTS_MAX_SHEET_PX} px on a side.\n\n"
                f"Yes = scale cards down to {nw} x {nh} px (sheet {nw * cols} x {nh * rows} px)\n"
                f"No = export at full size anyway", parent=root)
            if ans is None:
                return None
            if ans:
                card_w, card_h = nw, nh
        return card_w, card_h

    def save_sheet(self, sheet, path, fmt):
        if fmt == "png":
            sheet.save(path, "PNG", optimize=True)
        elif fmt == "webp":
            sheet.save(path, "WEBP", quality=95, method=5)
        else:
            sheet.save(path, "JPEG", quality=95, subsampling=0, optimize=True)

    def export(self, fmt):
        root = self.app.root
        count = self.count()
        if not count and self.hidden is None:
            messagebox.showinfo(APP_NAME, f"'{self.name}' has no cards yet.", parent=root)
            return
        if self.cols < IMAGE_MIN or self.rows < IMAGE_MIN:
            messagebox.showwarning(
                APP_NAME,
                f"'{self.name}' is {self.cols} x {self.rows}. A sheet image needs at least {IMAGE_MIN} columns and "
                f"{IMAGE_MIN} rows ({IMAGE_MIN} is the minimum).\n\nMake the grid bigger in the sheet settings, "
                f"or use 'Create TTS saved object' - an object may use a single column or row.", parent=root)
            return
        layout = self.pick_layout(IMAGE_MIN)
        if layout is None:
            return
        cols, rows = layout["cols"], layout["rows"]
        dims = self.ask_card_dims(cols, rows)
        if dims is None:
            return
        card_w, card_h = dims

        ext = FORMAT_EXT[fmt]
        default = f"{file_stem(self.name, 'CardSheet')}_{cols}x{rows}_v{VERSION}{ext}"
        types_ = {"png": [("PNG image", "*.png")], "jpeg": [("JPEG image", "*.jpg *.jpeg")],
                  "webp": [("WebP image", "*.webp")]}[fmt]
        path = filedialog.asksaveasfilename(parent=root, title=f"Export '{self.name}' as {fmt.upper()}",
                                            initialfile=default, defaultextension=ext, filetypes=types_)
        if not path:
            return
        self.app.set_status("Exporting...")
        root.config(cursor="watch")
        root.update_idletasks()
        try:
            sheet = self.build_sheet("jpeg" if fmt == "jpeg" else "png", card_w, card_h, layout)
            self.save_sheet(sheet, path, fmt)
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Export failed:\n{ex}", parent=root)
            self.app.set_status("Export failed.")
            return
        finally:
            root.config(cursor="")
        self.app.set_status(f"Saved {os.path.basename(path)} ({sheet.width} x {sheet.height} px).  "
                            f"TTS Custom Deck: Width {cols}, Height {rows}, Number {count}"
                            + ("  (hidden card in the last slot)." if self.hidden else "."))

    def create_object(self):
        """Write sheet image + Saved Object .json + thumbnail .png for Tabletop Simulator."""
        app, root = self.app, self.app.root
        if not self.count():
            messagebox.showinfo(APP_NAME, f"'{self.name}' has no cards yet (the hidden card alone is not enough).",
                                parent=root)
            return
        layout = self.pick_layout()
        if layout is None:
            return
        cols, rows = layout["cols"], layout["rows"]
        hidden_slot = cols * rows - 1 if self.hidden is not None else None
        real = [(i, c) for i, c in sorted(layout["cells"].items()) if i != hidden_slot]
        entries = self._choose_entries(real)
        if entries is None:
            return
        dlg = ObjectDialog(root, self, app.settings)
        root.wait_window(dlg)
        options = dlg.result
        if not options:
            return
        dims = self.ask_card_dims(cols, rows)
        if dims is None:
            return
        app.settings.update(objects_dir=options["objects_dir"], images_dir=options["images_dir"],
                            object_fmt=options["fmt"])
        save_settings(app.settings)
        json_path = os.path.join(options["objects_dir"], options["name"] + ".json")
        sheet_path = os.path.join(options["images_dir"], options["name"] + FORMAT_EXT[options["fmt"]])
        if os.path.exists(json_path) and not messagebox.askyesno(
                APP_NAME, f"'{options['name']}.json' already exists in the Saved Objects folder.\nOverwrite it?",
                parent=root):
            return
        app.set_status("Creating saved object...")
        root.config(cursor="watch")
        root.update_idletasks()
        try:
            self._write_object(options, layout, dims, real, entries, json_path, sheet_path)
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Creating the saved object failed:\n{ex}", parent=root)
            app.set_status("Creating the saved object failed.")
            return
        finally:
            root.config(cursor="")
        total = sum(e["count"] for e in entries)
        app.set_status(f"Saved object '{options['name'][:40]}' created ({total} cards, {cols} x {rows} sheet). "
                       f"In TTS: Objects > Saved Objects.")
        messagebox.showinfo(APP_NAME, f"Saved object created:\n\n{json_path}\n\nSheet image:\n{sheet_path}\n\n"
                                      f"In Tabletop Simulator open Objects > Saved Objects to spawn it.",
                            parent=root)

    def _choose_entries(self, real):
        """Ask about multiple copies. Returns one entry per card, or None when cancelled."""
        root = self.app.root
        multiple = messagebox.askyesnocancel(
            APP_NAME,
            "Do you want multiple copies of some cards in the deck?\n\n"
            "Yes = choose the quantities (click a card there for its name, description, tags and GM notes)\n"
            "No = one copy of each card, named after its image file", parent=root)
        if multiple is None:
            return None
        if not multiple:
            return [{"idx": i, "name": os.path.splitext(c.name)[0], "desc": "", "tags": [], "gm": "", "count": 1}
                    for i, c in real]
        overview = CopiesDialog(root, self.name, real)
        root.wait_window(overview)
        return overview.result or None

    def _write_object(self, options, layout, dims, real, entries, json_path, sheet_path):
        card_w, card_h = dims
        fmt, name = options["fmt"], options["name"]
        os.makedirs(options["objects_dir"], exist_ok=True)
        os.makedirs(options["images_dir"], exist_ok=True)
        sheet = self.build_sheet("jpeg" if fmt == "jpeg" else "png", card_w, card_h, layout)
        self.save_sheet(sheet, sheet_path, fmt)
        back = options["back"]
        if back:
            back_url = back if re.match(r"^[a-z]+://", back, re.I) else file_url(back)
        else:
            back_path = os.path.join(options["images_dir"], name + "_back.png")
            make_default_back(card_w, card_h).save(back_path, "PNG")
            back_url = file_url(back_path)
        data = build_tts_object(name, layout["cols"], layout["rows"], entries,
                                file_url(sheet_path), back_url, options["scale"], self.name)
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        used = {e["idx"] for e in entries if e["count"] > 0}
        thumbnail = make_thumbnail([c for i, c in real if i in used])
        thumbnail.save(os.path.join(options["objects_dir"], name + ".png"), "PNG")

    # ---------------- project data
    def to_dict(self, base_dir):
        return {"name": self.name, "cols": self.cols, "rows": self.rows, "mode": self.mode,
                "slots": [card_to_dict(c, base_dir) for c in self.slots],
                "hidden": card_to_dict(self.hidden, base_dir)}


# =========================================================================== application

class App:
    def __init__(self, root):
        self.root = root
        self.views = []
        self.active = None
        self.sheet_counter = 0
        self.project_path = None
        self.settings = load_settings()
        self._preview_cache = {}
        self._preview_img = None

        root.geometry("1360x860")
        root.minsize(1260, 640)
        root.configure(bg=C["bg"])
        self._set_icon()
        setup_styles(root)
        self._build_ui()
        self._apply_min_size()
        self._bind_keys()
        self.update_title()
        root.protocol("WM_DELETE_WINDOW", self.on_quit)

    # ---------------- icon: built-in PNGs, largest first, iconphoto called ONCE
    def _set_icon(self):
        try:
            self._icon_imgs = [ImageTk.PhotoImage(make_icon_image(s)) for s in (256, 128, 64, 48, 32, 16)]
            self.root.iconphoto(True, *self._icon_imgs)
        except Exception:
            pass

    # ---------------- UI
    def _build_ui(self):
        root = self.root
        self._build_toolbar()
        tk.Frame(root, bg=C["border"], height=1).pack(side="top", fill="x")
        self.tabbar = TabBar(root, self)
        self.tabbar.pack(side="top", fill="x")
        self._build_zoom_controls(self.tabbar.right)
        self._build_statusbar()

        body = tk.Frame(root, bg=C["bg"])
        body.pack(side="top", fill="both", expand=True)
        self._build_inspector(body)
        tk.Frame(body, bg=C["border"], width=1).pack(side="right", fill="y")
        self.content = tk.Frame(body, bg=C["bg"])
        self.content.pack(side="left", fill="both", expand=True)
        self._build_placeholder()

        if HAS_DND:
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", lambda e: self.on_drop(e, self.active))

    def _on_active(self, method, *args):
        """A button command that does nothing while no sheet is open."""
        def command():
            if self.active:
                getattr(self.active, method)(*args)
        return command

    def _build_toolbar(self):
        bar = tk.Frame(self.root, bg=C["panel"], padx=12, pady=8)
        bar.pack(side="top", fill="x")
        self._bar = bar
        self._logo = ImageTk.PhotoImage(make_icon_image(30))
        tk.Label(bar, image=self._logo, bg=C["panel"]).pack(side="left")
        tk.Frame(bar, bg=C["panel"], width=50, height=1).pack(side="left")

        def tool(text, command):
            button = ttk.Button(bar, text=text, command=command, style="Tool.TButton")
            button.pack(side="left", padx=2)
            return button

        def separator():
            tk.Frame(bar, bg=C["border"], width=1).pack(side="left", fill="y", padx=8)

        tool("Open", self.open_project)
        tool("Save", self.save_project)
        separator()
        tool("＋ New sheet", self.new_sheet)
        tool("⊕ Add images", self.add_images_dialog)
        tool("⬆ Import sheet", self.import_sheet)
        tool("⊞ Settings", lambda: self.sheet_settings(self.active))
        tool("✕ Clear", self._on_active("clear"))
        separator()
        self.btn_undo = tool("↶ Undo", self._on_active("undo"))
        self.btn_redo = tool("↷ Redo", self._on_active("redo"))

        for label, style, fmt in (("JPEG", "Red", "jpeg"), ("PNG", "Accent", "png"), ("WEBP", "Green", "webp")):
            ttk.Button(bar, text="⬇  " + label, style=style + ".TButton",
                       command=self._on_active("export", fmt)).pack(side="right", padx=2)

    def _build_zoom_controls(self, parent):
        def button(text, command, width, style="Tool.TButton", padx=0):
            ttk.Button(parent, text=text, style=style, width=width, command=command).pack(side="right", padx=padx)

        button("?", self.show_help, 2, padx=(10, 0))
        button("Fit", self._on_active("zoom_fit"), 4, padx=(4, 0))
        button("1:1", self._on_active("zoom_actual"), 4, padx=(4, 0))
        button("＋", self._on_active("zoom_in"), 2, style="Zoom.TButton")
        self.lbl_zoom = tk.Label(parent, text="Fit", bg=C["bg"], fg=C["text"], font=(FONT, 9, "bold"),
                                 width=9, pady=4)
        self.lbl_zoom.pack(side="right", padx=3)
        button("−", self._on_active("zoom_out"), 2, style="Zoom.TButton")
        tk.Label(parent, text="Zoom", bg=C["tabbar"], fg=C["muted"], font=(FONT, 9)).pack(side="right",
                                                                                         padx=(0, 6))

    def _build_statusbar(self):
        bar = tk.Frame(self.root, bg=C["tabbar"])
        bar.pack(side="bottom", fill="x")
        self.lbl_status = tk.Label(bar, text="", bg=C["tabbar"], fg=C["muted"], font=(FONT, 9), anchor="w",
                                   padx=12, pady=5)
        self.lbl_status.pack(side="left", fill="x", expand=True)
        tk.Label(bar, text=("Drag & drop ready" if HAS_DND else "Drag & drop off (pip install tkinterdnd2)"),
                 bg=C["tabbar"], fg=C["dim"], font=(FONT, 9), padx=12).pack(side="right")

    def _build_placeholder(self):
        """What the work area shows while no sheet is open."""
        self.placeholder = tk.Frame(self.content, bg=C["bg"])
        inner = tk.Frame(self.placeholder, bg=C["bg"])
        inner.place(relx=0.5, rely=0.45, anchor="center")
        self._logo_big = ImageTk.PhotoImage(make_icon_image(96))
        tk.Label(inner, image=self._logo_big, bg=C["bg"]).pack()
        tk.Label(inner, text="No card sheets open", bg=C["bg"], fg=C["text"],
                 font=(FONT, 16, "bold")).pack(pady=(14, 4))
        tk.Label(inner, text="Create a sheet, or open a saved project.", bg=C["bg"], fg=C["muted"],
                 font=(FONT, 10)).pack(pady=(0, 14))
        row = tk.Frame(inner, bg=C["bg"])
        row.pack()
        ttk.Button(row, text="＋  New sheet", style="Accent.TButton", command=self.new_sheet).pack(side="left",
                                                                                                padx=4)
        ttk.Button(row, text="Open project...", command=self.open_project).pack(side="left", padx=4)

    def _apply_min_size(self):
        """Minimum window size = what the toolbar and the right-hand panel really need
        (depends on the Windows display scaling), so nothing gets cut off."""
        r = self.root
        r.update()
        top = self._bar.winfo_reqheight() + self.tabbar.winfo_reqheight() + 2
        status = self.lbl_status.master.winfo_reqheight()
        need_h = top + max(self._ins_inner.winfo_reqheight() + 4, 420) + status + 6
        need_w = max(self._bar.winfo_reqwidth(), self.tabbar.winfo_reqwidth(), 310 + 1 + 440) + 8
        need_w, need_h = int(need_w), int(need_h)
        r.minsize(need_w, need_h)
        w, h = r.winfo_width(), r.winfo_height()
        if w < need_w or h < need_h:
            r.geometry(f"{max(w, need_w)}x{max(h, need_h)}")

    def _build_inspector(self, parent):
        ins = tk.Frame(parent, bg=C["panel"], width=310)
        ins.pack(side="right", fill="y")
        ins.pack_propagate(False)
        p = ttk.Frame(ins, padding=(18, 14))
        p.pack(fill="both", expand=True)
        self._ins_inner = p

        def head(text, pady=(14, 5)):
            ttk.Label(p, text=text, style="Head.TLabel").pack(anchor="w", pady=pady)

        def kv(label):
            row = ttk.Frame(p)
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=label, style="Muted.TLabel").pack(side="left")
            val = ttk.Label(row, text="-", style="Value.TLabel")
            val.pack(side="right")
            return val

        head("SHEET", pady=(0, 5))
        top = ttk.Frame(p)
        top.pack(fill="x")
        self.ins_name = ttk.Label(top, text="-", style="Big.TLabel")
        self.ins_name.pack(side="left")
        ttk.Button(top, text="Edit", style="Link.TButton",
                   command=lambda: self.sheet_settings(self.active)).pack(side="right")
        self.ins_grid = kv("Grid")
        self.ins_cards = kv("Cards")
        self.ins_prog = ttk.Progressbar(p, style="Accent.Horizontal.TProgressbar", maximum=100)
        self.ins_prog.pack(fill="x", pady=(6, 0))

        head("OUTPUT")
        self.ins_card = kv("Card size")
        self.ins_sheet = kv("Sheet size")
        row = ttk.Frame(p)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="Resize", style="Muted.TLabel").pack(side="left")
        self.var_mode = tk.StringVar(value=RESIZE_MODES[0])
        cb = ttk.Combobox(row, textvariable=self.var_mode, values=RESIZE_MODES, state="readonly", width=15)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self.active and self.active.set_mode(self.var_mode.get()))

        head("HIDDEN CARD")
        hrow = ttk.Frame(p)
        hrow.pack(fill="x")
        self.ins_hidden = ttk.Label(hrow, text="Off", style="Value.TLabel")
        self.ins_hidden.pack(side="left")
        self.btn_hid_rm = ttk.Button(hrow, text="Remove", style="Link.TButton",
                                     command=lambda: self.active and self.active.remove_hidden())
        self.btn_hid_rm.pack(side="right")
        ttk.Button(hrow, text="Set...", style="Link.TButton", command=self.choose_hidden_card).pack(side="right")
        self.wrap_labels = []
        hint = ttk.Label(p, text="Uses the last slot. TTS shows it for cards hidden from a player (e.g. in a hand).",
                         style="Dim.TLabel", justify="left", wraplength=240)
        hint.pack(anchor="w", fill="x", pady=(2, 0))
        self.wrap_labels.append(hint)

        head("TTS CUSTOM DECK")
        tts = tk.Frame(p, bg=C["bg"], padx=10, pady=6)
        tts.pack(fill="x")
        self.ins_tts = {}
        for i, k in enumerate(("Width", "Height", "Number")):
            tts.columnconfigure(i, weight=1)
            tk.Label(tts, text=k, bg=C["bg"], fg=C["muted"], font=(FONT, 8)).grid(row=0, column=i)
            v = tk.Label(tts, text="-", bg=C["bg"], fg=C["text"], font=(FONT, 14, "bold"))
            v.grid(row=1, column=i)
            self.ins_tts[k] = v

        ttk.Button(p, text="Create TTS saved object...", style="Purple.TButton",
                   command=lambda: self.active and self.active.create_object()).pack(fill="x", pady=(8, 0))

        head("CARD")
        pv = tk.Frame(p, bg=C["bg"], height=PREVIEW_H)
        pv.pack(fill="x")
        pv.pack_propagate(False)
        self.prev_box = tk.Label(pv, bg=C["bg"], fg=C["dim"], text="Hover a card to preview", font=(FONT, 9))
        self.prev_box.pack(fill="both", expand=True)
        self.prev_name = ttk.Label(p, text="", style="Muted.TLabel", wraplength=240)
        self.prev_name.pack(anchor="w", fill="x", pady=(4, 0))
        self.wrap_labels.append(self.prev_name)
        p.bind("<Configure>", lambda e: [w.configure(wraplength=max(120, e.width - 40)) for w in self.wrap_labels])

    def _bind_keys(self):
        root = self.root

        def on_app(keys, action):
            def handler(_event):
                action()
                return "break"
            root.bind(keys, handler)

        def on_sheet(keys, action):
            def handler(_event):
                if self.active:
                    action(self.active)
                return "break"
            root.bind(keys, handler)

        on_app("<Control-n>", self.new_sheet)
        on_sheet("<Control-w>", self.close_view)
        on_app("<Control-o>", self.add_images_dialog)
        on_app("<Control-i>", self.import_sheet)
        on_app("<Control-O>", self.open_project)
        on_app("<Control-s>", self.save_project)
        on_app("<Control-S>", lambda: self.save_project(save_as=True))
        on_sheet("<Control-e>", lambda v: v.export("png"))
        on_sheet("<Control-E>", lambda v: v.export("jpeg"))
        on_sheet("<Control-t>", lambda v: v.create_object())
        on_sheet("<Control-z>", lambda v: v.undo())
        on_sheet("<Control-y>", lambda v: v.redo())
        on_sheet("<Control-Z>", lambda v: v.redo())
        for keys in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            on_sheet(keys, lambda v: v.zoom_in())
        for keys in ("<Control-minus>", "<Control-KP_Subtract>"):
            on_sheet(keys, lambda v: v.zoom_out())
        on_sheet("<Control-0>", lambda v: v.zoom_fit())
        on_sheet("<Control-1>", lambda v: v.zoom_actual())
        on_app("<Control-Tab>", lambda: self.cycle(1))
        for keys in ("<Control-Shift-Tab>", "<Control-ISO_Left_Tab>"):
            try:
                on_app(keys, lambda: self.cycle(-1))
            except tk.TclError:             # ISO_Left_Tab only exists on Linux
                pass
        on_sheet("<Delete>", lambda v: v.remove_slot(v.selected))
        on_sheet("<Escape>", lambda v: v.select(None))
        root.bind_all("<MouseWheel>", self.on_wheel)

    # ---------------- sheets
    def unique_name(self, base):
        names = {v.name for v in self.views}
        if base not in names:
            return base
        root_name = re.sub(r" \(\d+\)$", "", base)
        k = 2
        while f"{root_name} ({k})" in names:
            k += 1
        return f"{root_name} ({k})"

    def create_view(self, name, cols, rows, activate=True):
        view = SheetView(self, self.content, name, cols, rows)
        self.views.append(view)
        self.tabbar.add(view)
        if activate:
            self.activate(view)
        return view

    def new_sheet(self, first=False):
        self.sheet_counter += 1
        cols, rows = (self.active.cols, self.active.rows) if self.active else (10, 7)
        dlg = SheetDialog(self.root, "New card sheet", self.unique_name(f"Sheet {self.sheet_counter}"),
                          cols, rows, ok_text="Create", cancel_text="Exit" if first else "Cancel")
        self.root.wait_window(dlg)
        if not dlg.result:
            self.sheet_counter -= 1
            if first:
                self.root.destroy()
            return None
        name, cols, rows = dlg.result
        view = self.create_view(self.unique_name(name), cols, rows)
        self.set_status(f"Created '{view.name}' ({cols} x {rows}). "
                        + ("Drag and drop images onto the sheet." if HAS_DND else "Use 'Add images' (Ctrl+O)."))
        return view

    def overflow(self, source, cards):
        """Put cards that do not fit on `source` onto new sheets with the same grid."""
        created = []
        while cards:
            view = self.create_view(self.unique_name(source.name), source.cols, source.rows, activate=False)
            view.mode = source.mode
            cards = view.place_cards(cards)
            created.append(view)
        return created

    def activate(self, view):
        if view is self.active and view is not None:
            return
        if self.active is not None:
            self.active.frame.pack_forget()
        self.placeholder.pack_forget()
        self.active = view
        if view is None:
            self.placeholder.pack(fill="both", expand=True)
        else:
            view.frame.pack(fill="both", expand=True)
            self.var_mode.set(view.mode)
            view.schedule_redraw(force=True)
        self.tabbar.refresh_all()
        self.refresh_inspector()
        self.update_zoom_label()
        self.update_preview()

    def cycle(self, step):
        if len(self.views) > 1 and self.active in self.views:
            i = (self.views.index(self.active) + step) % len(self.views)
            self.activate(self.views[i])

    def close_view(self, view, ask=True):
        if view is None:
            return
        if ask and view.dirty and (view.count() or view.hidden):
            if not messagebox.askyesno(APP_NAME, f"'{view.name}' has unsaved changes.\nClose it anyway?",
                                       parent=self.root):
                return
        idx = self.views.index(view)
        self.views.remove(view)
        self.tabbar.remove(view)
        if self.active is view:
            view.frame.pack_forget()
            self.active = None
            nxt = self.views[min(idx, len(self.views) - 1)] if self.views else None
            self.activate(nxt)
        view.frame.destroy()

    def sheet_settings(self, view):
        if view is None:
            return
        dlg = SheetDialog(self.root, "Sheet settings", view.name, view.cols, view.rows, ok_text="Apply")
        self.root.wait_window(dlg)
        if not dlg.result:
            return
        name, cols, rows = dlg.result
        if view.hidden is not None and cols * rows < 2:
            messagebox.showwarning(APP_NAME, "A sheet with a hidden card needs at least 2 slots.", parent=self.root)
            return
        msg = ""
        if (cols, rows) != (view.cols, view.rows):
            extra = view.count() - (cols * rows - (1 if view.hidden else 0))
            if extra > 0:
                if not messagebox.askyesno(
                        APP_NAME,
                        f"The new grid {cols} x {rows} has room for {cols * rows - (1 if view.hidden else 0)} cards, "
                        f"but '{view.name}' holds {view.count()}.\n\n"
                        f"{extra} card(s) would be moved to a new sheet (also {cols} x {rows}).\n\n"
                        f"Resize anyway?", icon="warning", parent=self.root):
                    return
            rest = view.resize_grid(cols, rows)
            if rest:
                created = self.overflow(view, rest)
                msg = f"  {len(rest)} card(s) did not fit and moved to " + \
                      ", ".join(f"'{v.name}'" for v in created) + "."
        if name != view.name:
            view.name = self.unique_name(name) if name in {v.name for v in self.views if v is not view} else name
            view.dirty = True
            self.on_view_changed(view)
        self.set_status(f"'{view.name}' is now {view.cols} x {view.rows}.{msg}")

    def on_view_changed(self, view):
        self.tabbar.refresh(view)
        if view is self.active:
            self.refresh_inspector()
            self.update_preview()
        self.update_title()

    # ---------------- adding cards
    def load_cards(self, paths, sort=True):
        """Expand folders, load images. Returns (cards, skipped)."""
        files, skipped = [], []
        for p in paths:
            if os.path.isdir(p):
                inner = [os.path.join(p, f) for f in os.listdir(p)]
                files.extend(sorted((f for f in inner if is_image_file(f)), key=natural_key))
            elif is_image_file(p):
                files.append(p)
            else:
                skipped.append(os.path.basename(p) + "  (not an image)")
        if sort and len(paths) > 1:
            files.sort(key=natural_key)
        cards = []
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            for f in files:
                try:
                    cards.append(Card(f, load_card_image(f)))
                except Exception as ex:
                    skipped.append(f"{os.path.basename(f)}  (cannot open: {ex.__class__.__name__})")
        finally:
            self.root.config(cursor="")
        return cards, skipped

    def add_files(self, view, paths, target=None):
        cards, skipped = self.load_cards(paths)
        total = len(cards)
        created = []
        if cards:
            left = view.place_cards(cards, target)
            if left:
                created = self.overflow(view, left)
        if total:
            on_first = total - sum(v.count() for v in created)
            msg = f"Placed {total} card(s): '{view.name}' {on_first}"
            if created:
                msg += ", " + ", ".join(f"'{v.name}' {v.count()}" for v in created) + \
                       f"  ({len(created)} new sheet(s) created - the grid was full)"
            self.set_status(msg + ".")
        if skipped:
            lines = [f"{len(skipped)} file(s) skipped:"] + [f"  - {n}" for n in skipped[:25]]
            if len(skipped) > 25:
                lines.append(f"  ... and {len(skipped) - 25} more")
            messagebox.showwarning(APP_NAME, "\n".join(lines), parent=self.root)

    def import_sheet(self):
        """Split a sheet image into cards on a new sheet."""
        path = filedialog.askopenfilename(parent=self.root, title="Import a sheet image", filetypes=IMAGE_FILETYPES)
        if not path:
            return
        try:
            img = Image.open(path)
            img.load()
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA")
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Cannot open the image:\n{ex}", parent=self.root)
            return
        stem = file_stem(os.path.splitext(os.path.basename(path))[0], "sheet")
        dlg = ImportDialog(self.root, path, img)
        self.root.wait_window(dlg)
        options = dlg.result
        if not options:
            return
        cols, rows = options["cols"], options["rows"]
        self.root.config(cursor="watch")
        self.set_status("Splitting the image...")
        self.root.update_idletasks()
        try:
            cards, hidden, empty = split_sheet(img, cols, rows, stem, options["skip"], options["hidden"])
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Import failed:\n{ex}", parent=self.root)
            self.set_status("Import failed.")
            return
        finally:
            self.root.config(cursor="")
        if not cards and hidden is None:
            messagebox.showinfo(APP_NAME, "Nothing to import - every part was empty.", parent=self.root)
            return
        view = self.create_view(self.unique_name(stem.replace("_", " ")), cols, rows)
        if hidden is not None:
            view.set_hidden(hidden)
        left = view.place_cards(cards)
        if left:
            self.overflow(view, left)
        self.set_status(f"Imported {len(cards) + (1 if hidden else 0)} card(s) from {os.path.basename(path)} "
                        f"({cols} x {rows})" + (f", {empty} empty part(s) skipped" if empty else "")
                        + ".")

    def _ask_images(self, title, multiple=True):
        if multiple:
            return list(filedialog.askopenfilenames(parent=self.root, title=title, filetypes=IMAGE_FILETYPES))
        path = filedialog.askopenfilename(parent=self.root, title=title, filetypes=IMAGE_FILETYPES)
        return [path] if path else []

    def add_images_dialog(self, target=None, single=False):
        if self.active is None and not self.new_sheet():
            return
        title = f"Add card images to '{self.active.name}'" if not single else "Choose the replacement image"
        paths = self._ask_images(title, multiple=not single)
        if paths:
            self.add_files(self.active, paths, target)

    def choose_hidden_card(self):
        v = self.active
        if v is None:
            return
        paths = self._ask_images("Choose the hidden card image", multiple=False)
        if not paths:
            return
        cards, skipped = self.load_cards(paths)
        if not cards:
            messagebox.showwarning(APP_NAME, "That file cannot be used as an image.", parent=self.root)
            return
        displaced = v.set_hidden(cards[0])
        msg = f"Hidden card set: {cards[0].name} (last slot)."
        if displaced is not None:
            created = self.overflow(v, [displaced])
            msg += f"  {displaced.name} moved to '{created[0].name}' - the sheet was full."
        self.set_status(msg)

    def on_drop(self, event, view, from_canvas=False):
        paths = list(self.root.tk.splitlist(event.data))
        if view is None:
            view = self.new_sheet()
            if view is None:
                return event.action
        if view is not self.active:
            self.activate(view)
        target = None
        if from_canvas:
            try:
                x = int(event.x_root) - view.canvas.winfo_rootx()
                y = int(event.y_root) - view.canvas.winfo_rooty()
                target = view.hit(x, y)
            except Exception:
                target = None
            # only a slot that already holds a card (or the hidden card) is a replace-target;
            # dropping on an empty slot just fills the next free slots in order
            if target is not None and not view.is_reserved(target) and view.slots[target] is None:
                target = None
        self.add_files(view, paths, target)
        return event.action

    # ---------------- project save / open
    def update_title(self):
        name = os.path.basename(self.project_path) if self.project_path else "untitled project"
        star = " *" if any(v.dirty for v in self.views) else ""
        self.root.title(f"{APP_NAME} v{VERSION}  -  {name}{star}")

    def save_project(self, save_as=False):
        if not self.views:
            messagebox.showinfo(APP_NAME, "There are no sheets to save.", parent=self.root)
            return False
        path = self.project_path
        if save_as or not path:
            default = os.path.basename(path) if path else f"CardProject_v{VERSION}{PROJECT_EXT}"
            path = filedialog.asksaveasfilename(parent=self.root, title="Save project", initialfile=default,
                                                defaultextension=PROJECT_EXT,
                                                filetypes=[("TTS Card Joiner project", "*" + PROJECT_EXT)])
            if not path:
                return False
        base = os.path.dirname(os.path.abspath(path))
        data = {"app": APP_NAME, "version": VERSION, "format": 1,
                "active": self.views.index(self.active) if self.active in self.views else 0,
                "sheets": [v.to_dict(base) for v in self.views]}
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Saving failed:\n{ex}", parent=self.root)
            return False
        self.project_path = path
        for v in self.views:
            v.dirty = False
        self.tabbar.refresh_all()
        self.update_title()
        cards = [c for v in self.views for c in [*v.slots, v.hidden] if c is not None]
        embedded = sum(1 for c in cards if c.mem)
        if embedded:
            note = f"{embedded} imported card image(s) are stored in the project, others are referenced by path"
        else:
            note = "card images are referenced by path, not copied"
        self.set_status(f"Project saved: {path}  ({note}).")
        return True

    def open_project(self):
        if any(v.dirty and (v.count() or v.hidden) for v in self.views):
            if not messagebox.askyesno(APP_NAME, "The open sheets have unsaved changes.\n"
                                                 "Open another project anyway?", parent=self.root):
                return
        path = filedialog.askopenfilename(parent=self.root, title="Open project",
                                          filetypes=[("TTS Card Joiner project", "*" + PROJECT_EXT),
                                                     ("All files", "*.*")])
        if not path:
            return
        self.load_project(path)

    def load_project(self, path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            sheets = data["sheets"]
        except Exception as ex:
            messagebox.showerror(APP_NAME, f"Cannot open this project:\n{ex}", parent=self.root)
            return
        for v in list(self.views):
            self.close_view(v, ask=False)
        base_dir = os.path.dirname(os.path.abspath(path))
        missing, cache = [], {}
        self.root.config(cursor="watch")
        self.root.update_idletasks()
        try:
            for sheet in sheets:
                self._load_sheet(sheet, base_dir, cache, missing)
        finally:
            self.root.config(cursor="")
        self.project_path = path
        self.sheet_counter = len(self.views)
        if self.views:
            self.activate(self.views[min(int(data.get("active", 0)), len(self.views) - 1)])
        self.tabbar.refresh_all()
        self.update_title()
        self.set_status(f"Opened {os.path.basename(path)}: {len(self.views)} sheet(s).")
        if missing:
            lines = [f"{len(missing)} card image(s) could not be found (moved or deleted):"]
            lines += [f"  - {m}" for m in missing[:20]]
            if len(missing) > 20:
                lines.append(f"  ... and {len(missing) - 20} more")
            messagebox.showwarning(APP_NAME, "\n".join(lines), parent=self.root)

    def _load_sheet(self, data, base_dir, cache, missing):
        cols = min(MAX_COLS, max(MIN_COLS, int(data.get("cols", 4))))
        rows = min(MAX_ROWS, max(MIN_ROWS, int(data.get("rows", 3))))
        view = self.create_view(self.unique_name(data.get("name", "Sheet")), cols, rows, activate=False)
        view.mode = data["mode"] if data.get("mode") in RESIZE_MODES else RESIZE_MODES[0]
        for i, slot in enumerate(data.get("slots", [])[:len(view.slots)]):
            view.slots[i] = card_from_dict(slot, base_dir, cache, missing)
        view.hidden = card_from_dict(data.get("hidden"), base_dir, cache, missing)
        if view.hidden is not None:
            view.slots[-1] = None
        view.dirty = False

    # ---------------- inspector & status
    def refresh_inspector(self):
        v = self.active
        self.update_undo_buttons()
        if v is None:
            for w in (self.ins_grid, self.ins_cards, self.ins_card, self.ins_sheet):
                w.config(text="-")
            self.ins_name.config(text="-")
            self.ins_hidden.config(text="-")
            self.ins_prog["value"] = 0
            for w in self.ins_tts.values():
                w.config(text="-")
            return
        n, cap = v.count(), v.capacity()
        cw, ch = v.card_size()
        sw, sh = cw * v.cols, ch * v.rows
        self.ins_name.config(text=shorten(v.name, 22))
        self.ins_grid.config(text=f"{v.cols} x {v.rows}")
        self.ins_cards.config(text=f"{n} / {cap}" + ("  + hidden" if v.hidden else ""))
        self.ins_prog["value"] = 100 * n / max(1, cap)
        self.ins_card.config(text=f"{cw} x {ch} px" if (v.first_card() or v.hidden) else "from first card")
        self.ins_sheet.config(text=f"{sw} x {sh} px",
                              style="Warn.TLabel" if max(sw, sh) > TTS_MAX_SHEET_PX else "Value.TLabel")
        if v.hidden:
            self.ins_hidden.config(text=shorten(v.hidden.name, 24))
            self.btn_hid_rm.state(["!disabled"])
        else:
            self.ins_hidden.config(text="Off")
            self.btn_hid_rm.state(["disabled"])
        self.ins_tts["Width"].config(text=str(v.cols))
        self.ins_tts["Height"].config(text=str(v.rows))
        self.ins_tts["Number"].config(text=str(n))

    def update_undo_buttons(self):
        v = self.active
        self.btn_undo.state(["!disabled"] if v and v.undo_stack else ["disabled"])
        self.btn_redo.state(["!disabled"] if v and v.redo_stack else ["disabled"])

    def update_preview(self):
        v = self.active
        card, idx = None, None
        if v is not None:
            for i in (v.hover, v.selected):
                if i is not None and i < len(v.slots) and v.card_at(i) is not None:
                    card, idx = v.card_at(i), i
                    break
        if card is None:
            self.prev_box.config(image="", text="Hover a card to preview")
            self.prev_name.config(text="")
            return
        photo = self._preview_cache.get(id(card))
        if photo is None:
            im = ImageOps.contain(card.img, (250, PREVIEW_H - 6), method=Image.BILINEAR)
            photo = ImageTk.PhotoImage(im)
            if len(self._preview_cache) > 200:
                self._preview_cache.clear()
            self._preview_cache[id(card)] = photo
        self._preview_img = photo
        self.prev_box.config(image=photo, text="")
        where = "Hidden card" if v.is_reserved(idx) else f"Slot {idx + 1}"
        rot = f"  ·  rotated {card.rot}°" if card.rot else ""
        self.prev_name.config(text=f"{where}  ·  {card.name}\n{card.img.width} x {card.img.height} px{rot}")

    def update_zoom_label(self):
        v = self.active
        if v is None:
            self.lbl_zoom.config(text="-")
        elif v.zoom is None:
            self.lbl_zoom.config(text=f"Fit {round(v.current_zoom() * 100)}%" if v.layout else "Fit")
        else:
            self.lbl_zoom.config(text=f"{round(v.zoom * 100)}%")

    def show_help(self):
        messagebox.showinfo(APP_NAME + " - shortcuts",
                            "CARDS\n"
                            "Drag a card onto another slot = swap (empty slot = move)\n"
                            "Or click a card, then click another slot\n"
                            "Drop images on a slot that has a card = they start there (that card is replaced)\nDrop anywhere else = cards fill the next free slots in order\n"
                            "Right-click = menu: swap, replace, rotate 90°, hidden card, remove\n"
                            "Delete = remove the selected card\n"
                            "Ctrl+Z = undo,  Ctrl+Y or Ctrl+Shift+Z = redo  (per sheet)\n\n"
                            "SHEETS\n"
                            "Too many images = extra sheets with the same grid are created\n"
                            "Ctrl+N = new sheet,  Ctrl+W = close sheet\n"
                            "Ctrl+Tab / Ctrl+Shift+Tab = next / previous sheet\n"
                            "Double-click a tab = sheet settings,  middle-click = close\n\n"
                            "VIEW\n"
                            "Mouse wheel = zoom in / out (towards the mouse pointer)\n"
                            "Middle mouse button + drag = move around\n"
                            "Ctrl +/- = zoom,  Ctrl+0 = fit,  Ctrl+1 = 100%\n\n"
                            "FILES\n"
                            "Ctrl+O = add images,  Ctrl+I = import a sheet image (split into cards)\n"
                            "Ctrl+S = save project,  Ctrl+Shift+S = save as,  Ctrl+Shift+O = open project\n"
                            "Ctrl+E = export PNG,  Ctrl+Shift+E = export JPEG,\nCtrl+T = create TTS saved object\n\n"
                            f"{APP_NAME} v{VERSION} by {AUTHOR}", parent=self.root)

    def set_status(self, text, warn=False):
        if warn:
            self.lbl_status.config(text="⚠  " + text, fg=C["red"], font=(FONT, 9, "bold"))
        else:
            self.lbl_status.config(text=text, fg=C["muted"], font=(FONT, 9))

    def on_wheel(self, e):
        v = self.active
        if v is None:
            return
        w = self.root.winfo_containing(e.x_root, e.y_root)
        if w is not v.canvas:
            return
        e.x = e.x_root - v.canvas.winfo_rootx()
        e.y = e.y_root - v.canvas.winfo_rooty()
        v.on_wheel(e, e.delta)

    def on_quit(self):
        dirty = [v.name for v in self.views if v.dirty and (v.count() or v.hidden)]
        if dirty:
            names = "\n".join(f"  - {n}" for n in dirty)
            ans = messagebox.askyesnocancel(APP_NAME, f"These sheets have unsaved changes:\n{names}\n\n"
                                                      "Save the project before quitting?", parent=self.root)
            if ans is None:
                return
            if ans and not self.save_project():
                return
        self.root.destroy()


# =========================================================================== main

def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    global HAS_DND
    root = None
    if HAS_DND:
        try:
            root = TkinterDnD.Tk()
        except Exception:
            HAS_DND = False
    if root is None:
        root = tk.Tk()

    app = App(root)
    app.activate(None)
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith(PROJECT_EXT) and os.path.isfile(sys.argv[1]):
        root.after(80, lambda: app.load_project(sys.argv[1]))
    else:
        root.after(80, lambda: app.new_sheet(first=True))
    root.mainloop()


if __name__ == "__main__":
    main()




