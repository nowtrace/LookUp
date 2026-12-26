"""
LookUp — you showed up, LookUp makes sure you don't miss what matters.

Listens to the class, and when the instructor says something that matters,
shows a small alert on your screen. Everything runs locally.

Usage:
    python lookup.py                     # live: listen to the microphone
    python lookup.py lecture.wav         # test with a recording (real speed)
    python lookup.py lecture.wav 5       # test with a recording, 5x faster

Stop: Ctrl+C.

Design in one line:
    the card shows now, the list shows before,
    Got it clears unread, Catch up brings you back.
"""
import itertools
import json
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
import wave
from pathlib import Path

from vosk import Model, KaldiRecognizer, SetLogLevel

HERE = Path(__file__).parent
MODEL_PATH = HERE / "models" / "vosk-model-small-en-us-0.15"
KEYWORDS_PATH = HERE / "keywords.json"
SETTINGS_PATH = HERE / "settings.json"     # remembers where you put the window

COLORS = {"red": "#D93025", "yellow": "#E8A400", "green": "#1E8E3E"}       # bars & dots
TEXT_COLORS = {"red": "#C5221F", "yellow": "#B06000", "green": "#137333"}  # readable on white
GRAY = "#9AA0A6"
LIGHT_GRAY = "#DADCE0"
DIM_TEXT = "#A0A4A8"
DARK = "#202124"
BODY = "#3C4043"
LINK = "#80868B"
PRIORITY = ["red", "yellow", "green"]   # highest first
NEEDS_GOT_IT = ("red", "yellow")        # green counts as seen once it's shown
AUTO_HIDE_S = 10                        # card folds into the dot after 10 s untouched
FONT = "Helvetica Neue"
TEXT_WIDTH = 44                         # characters per line
DEFAULT_POS = (16, 40)                  # top-left corner


# ================================================================ keywords

_keywords = {}
_keywords_mtime = None


def load_keywords():
    """Read keywords.json, but only again if the file has changed."""
    global _keywords, _keywords_mtime
    try:
        mtime = KEYWORDS_PATH.stat().st_mtime
    except FileNotFoundError:
        return _keywords
    if mtime == _keywords_mtime:
        return _keywords
    _keywords_mtime = mtime

    raw = KEYWORDS_PATH.read_text(encoding="utf-8")
    # TextEdit likes to turn " into “ ”, which breaks JSON — undo that
    raw = raw.replace("\u201c", '"').replace("\u201d", '"')
    try:
        _keywords = json.loads(raw)
        print("🔄keywords loaded")
    except json.JSONDecodeError as e:
        print(f"⚠️keywords.json has a typo, keeping the old list ({e})")
    return _keywords


def find_hits(text):
    """All keyword matches in a sentence, highest priority first.
    Each hit is (color, keyword, start, end)."""
    keywords = load_keywords()
    low = text.lower()
    hits = []
    for color in PRIORITY:
        for w in keywords.get(color, []):
            for m in re.finditer(rf"\b{re.escape(w.lower())}s?\b", low):
                hits.append((color, w, m.start(), m.end()))
    return hits


def open_keywords():
    """Open keywords.json in VS Code if available, otherwise the default text editor."""
    if shutil.which("code"):
        subprocess.Popen(["code", str(KEYWORDS_PATH)])
    else:
        subprocess.Popen(["open", "-t", str(KEYWORDS_PATH)])


# ================================================================ settings

def load_position():
    try:
        s = json.loads(SETTINGS_PATH.read_text())
        return int(s["x"]), int(s["y"])
    except Exception:
        return DEFAULT_POS


def save_position(x, y):
    try:
        SETTINGS_PATH.write_text(json.dumps({"x": x, "y": y}))
    except OSError:
        pass


# ================================================================ listening

_ids = itertools.count(1)


class Listener(threading.Thread):
    """Runs in the background: audio -> text -> keyword check -> alerts queue.
    source=None means the microphone; otherwise a .wav file."""

    def __init__(self, source, speed, alerts, paused):
        super().__init__(daemon=True)
        self.source = source
        self.speed = speed
        self.alerts = alerts
        self.paused = paused      # threading.Event, set = paused

    def handle(self, text):
        if not text:
            return
        stamp = time.strftime("%H:%M")
        print(f"[{stamp}] {text}")
        hits = find_hits(text)
        if hits:
            self.alerts.put({"id": next(_ids), "color": hits[0][0], "word": hits[0][1],
                             "text": text, "stamp": stamp, "hits": hits, "read": False})

    def run(self):
        SetLogLevel(-1)  # keep Vosk quiet
        self.model = Model(str(MODEL_PATH))
        if self.source:
            self.run_file()
        else:
            self.run_mic()

    def run_file(self):
        wf = wave.open(self.source, "rb")
        rate = wf.getframerate()
        rec = KaldiRecognizer(self.model, rate)
        chunk = 4000
        print(f"Listening to {self.source} at {self.speed:g}x ...")
        while True:
            while self.paused.is_set():
                time.sleep(0.1)
            data = wf.readframes(chunk)
            if not data:
                break
            time.sleep(chunk / rate / self.speed)  # pretend it's a live class
            if rec.AcceptWaveform(data):
                self.handle(json.loads(rec.Result())["text"])
        self.handle(json.loads(rec.FinalResult())["text"])
        print("Finished. Close with Ctrl+C.")

    def run_mic(self):
        import sounddevice as sd
        rate = 16000
        rec = KaldiRecognizer(self.model, rate)
        audio = queue.Queue()

        def on_audio(indata, frames, t, status):
            audio.put(bytes(indata))

        try:
            stream = sd.RawInputStream(samplerate=rate, blocksize=8000, dtype="int16",
                                       channels=1, callback=on_audio)
        except Exception as e:
            print(f"⚠️Can't open the microphone: {e}")
            print("   Check System Settings → Privacy & Security → Microphone.")
            return

        print("🎙️  Listening to the microphone ...")
        was_paused = False
        with stream:
            while True:
                data = audio.get()
                if self.paused.is_set():       # paused: hear nothing at all
                    was_paused = True
                    continue
                if was_paused:                 # start fresh after a pause
                    rec.Reset()
                    was_paused = False
                if rec.AcceptWaveform(data):
                    self.handle(json.loads(rec.Result())["text"])


# ================================================================ small helpers

def setup_text_tags(widget):
    widget.tag_configure("dim", foreground=DIM_TEXT)
    widget.tag_configure("hl_dim", foreground=DIM_TEXT, font=(FONT, 13, "bold"))
    for color in PRIORITY:
        widget.tag_configure(f"hl_{color}", foreground=TEXT_COLORS[color],
                             font=(FONT, 13, "bold"))


def write_highlighted(widget, text, hits, dim=False):
    """Insert text at the end of a Text widget and color the keywords in it."""
    start = widget.index("end-1c")
    widget.insert("end", text, ("dim",) if dim else ())
    for color, _word, s, e in hits:
        widget.tag_add("hl_dim" if dim else f"hl_{color}", f"{start}+{s}c", f"{start}+{e}c")


def link(parent, text, command, fg=LINK, size=11, underline=True):
    style = (FONT, size, "underline") if underline else (FONT, size)
    lbl = tk.Label(parent, text=text, bg="white", fg=fg, font=style, cursor="hand2")
    lbl.bind("<Button-1>", lambda e: command())
    return lbl


def button(parent, text, command):
    """A small outlined button."""
    box = tk.Frame(parent, bg="white", highlightthickness=1, highlightbackground=LIGHT_GRAY)
    lbl = tk.Label(box, text=text, bg="white", fg=DARK, font=(FONT, 12),
                   padx=10, pady=2, cursor="hand2")
    lbl.pack()
    lbl.bind("<Button-1>", lambda e: command())
    return box


def color_name(c):
    return {"red": "Red", "yellow": "Yellow", "green": "Green"}[c]


# ================================================================ the window

class LookUp:
    def __init__(self, root, alerts, paused):
        self.root = root
        self.alerts = alerts
        self.paused = paused
        self.history = []          # every alert, oldest first
        self.view = "card"         # "dot", "card" or "list"
        self.list_filter = None    # None = History, or "red" / "yellow" / "green"
        self.list_ids = None       # unread-only list: the ids it shows
        self.hide_at = None        # when the card folds itself away
        self._drag = None

        root.overrideredirect(True)        # no title bar
        root.attributes("-topmost", True)  # always on top
        x, y = load_position()
        root.geometry(f"+{x}+{y}")

        # On a Mac, make the area around the dot transparent
        self.clear_bg = "white"
        try:
            root.attributes("-transparent", True)
            root.configure(bg="systemTransparent")
            self.clear_bg = "systemTransparent"
        except tk.TclError:
            root.configure(bg="white")

        self.build_dot()
        self.build_card()
        self.build_list()
        self.start_time_card()
        self.poll()

    # ------------------------------------------------------------ building

    def build_dot(self):
        self.dot = tk.Canvas(self.root, width=18, height=18, bg=self.clear_bg,
                             highlightthickness=0, cursor="hand2")
        self.make_draggable(self.dot, on_click=lambda: self.show_view("card"))

    def build_card(self):
        self.card = tk.Frame(self.root, bg="white",
                             highlightthickness=1, highlightbackground=LIGHT_GRAY)
        self.bar = tk.Frame(self.card, width=4, bg=GRAY)
        self.bar.pack(side="left", fill="y")
        body = tk.Frame(self.card, bg="white", padx=12, pady=8)
        body.pack(side="left", fill="both")

        top = tk.Frame(body, bg="white")
        top.pack(fill="x")
        self.title = tk.Label(top, bg="white", fg=DARK, font=(FONT, 13, "bold"), anchor="w")
        self.title.pack(side="left")
        link(top, "–", self.collapse, fg="#5F6368", size=16, underline=False).pack(side="right", padx=(12, 0))
        self.pause_link = link(top, "Pause", self.toggle_pause)
        self.pause_link.pack(side="right")

        self.sentence = tk.Text(body, width=TEXT_WIDTH, height=1, wrap="word",
                                bg="white", fg=BODY, font=(FONT, 13),
                                bd=0, highlightthickness=0, cursor="arrow")
        setup_text_tags(self.sentence)
        self.sentence.pack(fill="x", pady=(4, 6))

        self.got_row = tk.Frame(body, bg="white")
        button(self.got_row, "Got it", self.got_it_card).pack(side="left")

        self.footer = tk.Frame(body, bg="white")
        self.footer.pack(fill="x", pady=(2, 0))
        self.counts = {}
        for c in PRIORITY:
            cv = tk.Canvas(self.footer, width=22, height=22, bg="white",
                           highlightthickness=0, cursor="hand2")
            cv.pack(side="left", padx=(0, 4))
            cv.bind("<Button-1>", lambda e, c=c: self.open_list(c))
            self.counts[c] = cv
        link(self.footer, "History", lambda: self.open_list(None)).pack(side="left", padx=(10, 0))
        link(self.footer, "Edit keywords", open_keywords).pack(side="right")

        for w in (self.card, body, top, self.title, self.sentence, self.got_row, self.footer):
            self.make_draggable(w, on_click=self.touch)

    def build_list(self):
        self.listbox = tk.Frame(self.root, bg="white",
                                highlightthickness=1, highlightbackground=LIGHT_GRAY)
        head = tk.Frame(self.listbox, bg="white", padx=12, pady=8)
        head.pack(fill="x")
        link(head, "← Catch up", lambda: self.show_view("card"), fg=DARK, size=12,
             underline=False).pack(side="left")
        link(head, "–", self.collapse, fg="#5F6368", size=16, underline=False).pack(side="right", padx=(12, 0))
        self.read_all_link = link(head, "Read all", self.read_all)
        self.read_all_link.pack(side="right")
        self.list_title = tk.Label(head, bg="white", fg=DARK, font=(FONT, 12, "bold"))
        self.list_title.pack(side="left", padx=(16, 0))
        tk.Frame(self.listbox, height=1, bg=LIGHT_GRAY).pack(fill="x")

        area = tk.Frame(self.listbox, bg="white")
        area.pack(fill="both", expand=True)
        self.list_text = tk.Text(area, width=TEXT_WIDTH, height=14, wrap="word",
                                 bg="white", fg=BODY, font=(FONT, 13), bd=0,
                                 highlightthickness=0, padx=12, pady=8, cursor="arrow")
        scroll = tk.Scrollbar(area, command=self.list_text.yview)
        self.list_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.list_text.pack(side="left", fill="both", expand=True)

        t = self.list_text
        setup_text_tags(t)
        for c in PRIORITY:
            t.tag_configure(f"dot_{c}", foreground=COLORS[c])
        t.tag_configure("dot_dim", foreground=LIGHT_GRAY)
        t.tag_configure("head", font=(FONT, 13, "bold"), foreground=DARK)
        t.tag_configure("head_dim", font=(FONT, 13, "bold"), foreground=DIM_TEXT)
        t.tag_configure("gotit", font=(FONT, 12, "underline"), foreground=DARK)
        t.tag_configure("empty", foreground=GRAY)
        # "Got it" sits on the right edge of each entry's first line
        width_px = tkfont.Font(family=FONT, size=13).measure("0") * TEXT_WIDTH
        t.configure(tabs=(width_px - 4, "right"))

        self.make_draggable(head)

    # ------------------------------------------------------------ dragging

    def make_draggable(self, widget, on_click=None):
        """Press and move = drag the whole window. Press and let go = click."""
        widget.bind("<ButtonPress-1>", self._drag_start)
        widget.bind("<B1-Motion>", self._drag_move)
        widget.bind("<ButtonRelease-1>", lambda e: self._drag_end(on_click))

    def _drag_start(self, e):
        self._drag = (e.x_root, e.y_root, self.root.winfo_x(), self.root.winfo_y(), False)
        return "break"

    def _drag_move(self, e):
        if not self._drag:
            return "break"
        x0, y0, wx, wy, moved = self._drag
        dx, dy = e.x_root - x0, e.y_root - y0
        if abs(dx) > 3 or abs(dy) > 3:
            moved = True
        self._drag = (x0, y0, wx, wy, moved)
        if moved:
            self.root.geometry(f"+{wx + dx}+{wy + dy}")
        return "break"

    def _drag_end(self, on_click):
        moved = self._drag and self._drag[4]
        self._drag = None
        if moved:
            self.keep_on_screen()
            save_position(self.root.winfo_x(), self.root.winfo_y())
            self.touch()
        elif on_click:
            on_click()
        return "break"

    def keep_on_screen(self):
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w, h = self.root.winfo_width(), self.root.winfo_height()
        x = min(max(0, self.root.winfo_x()), max(0, sw - w))
        y = min(max(0, self.root.winfo_y()), max(0, sh - h))
        self.root.geometry(f"+{x}+{y}")

    # ------------------------------------------------------------ views

    def show_view(self, view):
        for w in (self.dot, self.card, self.listbox):
            w.pack_forget()
        self.view = view
        if view == "dot":
            self.dot.pack()
        elif view == "card":
            self.card.pack()
        else:
            self.listbox.pack()
        self.hide_at = None
        self.render()
        self.keep_on_screen()
        self.root.lift()

    def collapse(self):
        self.show_view("dot")

    def touch(self):
        """You clicked the card, so it stays until you fold it."""
        self.hide_at = None

    def start_time_card(self):
        self.show_view("card")
        self.hide_at = time.time() + 5

    # ------------------------------------------------------------ data

    def newest(self):
        return self.history[-1] if self.history else None

    def unread(self, color):
        return [a for a in self.history if a["color"] == color and not a["read"]]

    def list_items(self):
        """What the list shows right now, newest first."""
        if self.list_filter is None:
            items = self.history
        elif self.list_ids is not None:
            items = [a for a in self.history if a["id"] in self.list_ids]
        else:
            items = [a for a in self.history if a["color"] == self.list_filter]
        return list(reversed(items))

    # ------------------------------------------------------------ actions

    def toggle_pause(self):
        if self.paused.is_set():
            self.paused.clear()
            print("▶️  Resumed")
        else:
            self.paused.set()
            print("⏸️  Paused")
        self.touch()
        self.render()

    def got_it(self, alert):
        alert["read"] = True
        self.render()

    def got_it_card(self):
        self.touch()
        if self.newest():
            self.got_it(self.newest())

    def read_all(self):
        for a in self.list_items():
            a["read"] = True
        self.render()

    def open_list(self, color):
        self.list_filter = color
        if color and self.unread(color):
            self.list_ids = {a["id"] for a in self.unread(color)}
            self.list_mode = "unread"
        else:
            self.list_ids = None
            self.list_mode = "all"
        self.show_view("list")
        self.list_text.yview_moveto(0)

    def show(self, alert):
        """A new alert arrived."""
        self.history.append(alert)
        if self.view == "list":
            # you're looking back — don't pull you away, just add it
            if self.list_ids is not None and alert["color"] == self.list_filter:
                self.list_ids.add(alert["id"])
            self.render()
        else:
            self.show_view("card")
            self.hide_at = time.time() + AUTO_HIDE_S

    # ------------------------------------------------------------ drawing

    def render(self):
        if self.view == "card":
            self.render_card()
        elif self.view == "list":
            self.render_list()
        self.render_counts()
        self.render_dot()

    def render_card(self):
        a = self.newest()
        paused = self.paused.is_set()
        self.pause_link.configure(text="Resume" if paused else "Pause")

        s = self.sentence
        s.configure(state="normal")
        s.delete("1.0", "end")
        if a:
            self.bar.configure(bg=COLORS[a["color"]])
            self.title.configure(text=f"{a['word'].capitalize()} · {a['stamp']}")
            write_highlighted(s, a["text"], a["hits"])
            if a["color"] == "green":
                a["read"] = True       # green: seen once it's shown
        else:
            self.bar.configure(bg=GRAY)
            self.title.configure(text="LookUp")
            s.insert("end", "Paused." if paused else "Listening. Alerts will show up here.")
        s.update_idletasks()
        n = s.count("1.0", "end-1c", "displaylines")
        if isinstance(n, tuple):
            n = n[0]
        s.configure(height=(n or 0) + 1, state="disabled")

        if a and a["color"] in NEEDS_GOT_IT and not a["read"]:
            self.got_row.pack(fill="x", pady=(0, 8), before=self.footer)
        else:
            self.got_row.pack_forget()

    def render_list(self):
        t = self.list_text
        keep = t.yview()[0]
        t.configure(state="normal")
        t.delete("1.0", "end")

        if self.list_filter is None:
            self.list_title.configure(text="History")
        else:
            self.list_title.configure(text=f"{color_name(self.list_filter)} · {self.list_mode}")

        items = self.list_items()
        if not items:
            t.insert("end", "Nothing here yet.", "empty")
        for a in items:
            needs = a["color"] in NEEDS_GOT_IT
            dim = needs and a["read"]
            t.insert("end", "● ", "dot_dim" if dim else f"dot_{a['color']}")
            t.insert("end", f"{a['stamp']}  {a['word'].capitalize()}", "head_dim" if dim else "head")
            if needs and not a["read"]:
                tag = f"got{a['id']}"
                t.insert("end", "\t", ())
                t.insert("end", "Got it", ("gotit", tag))
                t.tag_bind(tag, "<Button-1>", lambda e, a=a: self.got_it(a))
                t.tag_bind(tag, "<Enter>", lambda e: t.configure(cursor="hand2"))
                t.tag_bind(tag, "<Leave>", lambda e: t.configure(cursor="arrow"))
            t.insert("end", "\n")
            write_highlighted(t, a["text"], a["hits"], dim=dim)
            t.insert("end", "\n\n")
            if a["color"] == "green":
                a["read"] = True       # green: seen once it's shown

        t.configure(state="disabled", cursor="arrow")
        t.yview_moveto(keep)

        if any(a["color"] in NEEDS_GOT_IT and not a["read"] for a in items):
            self.read_all_link.pack(side="right")
        else:
            self.read_all_link.pack_forget()

    def render_counts(self):
        for c, cv in self.counts.items():
            cv.delete("all")
            n = len(self.unread(c))
            if n:
                cv.create_oval(2, 2, 20, 20, fill=COLORS[c], outline="")
                cv.create_text(11, 11, text="9+" if n > 9 else str(n), fill="white",
                               font=(FONT, 9 if n > 9 else 10, "bold"))
            else:
                cv.create_oval(3, 3, 19, 19, fill="", outline=LIGHT_GRAY, width=1.5)

    def render_dot(self):
        color = GRAY
        for c in PRIORITY:
            if self.unread(c):
                color = COLORS[c]
                break
        self.dot.delete("all")
        if self.paused.is_set():
            self.dot.create_oval(4, 4, 14, 14, fill="", outline=color, width=2)
        else:
            self.dot.create_oval(3, 3, 15, 15, fill=color, outline="")

    # ------------------------------------------------------------ loop

    def pointer_inside(self):
        px, py = self.root.winfo_pointerxy()
        x, y = self.root.winfo_rootx(), self.root.winfo_rooty()
        return x <= px < x + self.root.winfo_width() and y <= py < y + self.root.winfo_height()

    def poll(self):
        """Ten times a second: pick up new alerts, and fold the card when it's time."""
        try:
            while True:
                self.show(self.alerts.get_nowait())
        except queue.Empty:
            pass

        if self.view == "card" and self.hide_at:
            if self.pointer_inside():
                self.hide_at = max(self.hide_at, time.time() + 3)  # you're reading it
            elif time.time() >= self.hide_at:
                self.collapse()

        self.root.after(100, self.poll)


# ================================================================ main

def main():
    source = sys.argv[1] if len(sys.argv) > 1 else None
    speed = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0

    load_keywords()
    alerts = queue.Queue()
    paused = threading.Event()
    Listener(source, speed, alerts, paused).start()

    root = tk.Tk()
    LookUp(root, alerts, paused)
    signal.signal(signal.SIGINT, lambda *a: root.destroy())  # Ctrl+C closes the window
    root.mainloop()


if __name__ == "__main__":
    main()
