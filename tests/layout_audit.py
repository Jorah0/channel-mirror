"""Layout audit: launch the whole app at a given window size and list every control (button, checkbox, radio,
dropdown, box, spinbox, slider) that the layout has squeezed off screen, per tab (and per editor tool).
Settings go to a temp copy; Stream Deck / VTube Studio are only read."""
import ctypes, json, os, shutil, sys, tempfile
import faulthandler  # never stuck: still running after CM_TEST_TIMEOUT s (default 300) -> where it is, exit
faulthandler.dump_traceback_later(int(__import__("os").environ.get("CM_TEST_TIMEOUT", "300")), exit=True)
from pathlib import Path
sys.path.insert(0, sys.argv[1])
if hasattr(ctypes, "windll"):  # Windows: real pixels
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
import tkinter as tk
from tkinter import ttk
import channel_mirror as cm
cm.OBS_DIR = __import__("pathlib").Path(__file__).parent / "no obs"  # never the real OBS's settings

W, H = int(sys.argv[2]), int(sys.argv[3])
SCALE = sys.argv[4] if len(sys.argv) > 4 else None
sys.argv = sys.argv[:1]  # the app reads extra words as dropped files: keep its command line clean
if SCALE:  # pretend the display scaling is different (1.3333 = 100%)
    _theme = cm.ui_theme
    cm.ui_theme = lambda r: (r.tk.call("tk", "scaling", float(SCALE)), _theme(r))[1]
tmp = Path(tempfile.mkdtemp())
cm.SETTINGS = tmp / "settings.json"
cm.SECRETS = cm.SETTINGS.with_suffix(".secrets")  # Linux: secrets in a temp file too
if os.environ.get("CM_THEME"):  # light / dark / system
    cm.SETTINGS.write_text(json.dumps({"theme": os.environ["CM_THEME"]}))
cm.sd_push = lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not send"))
CONTROLS = (ttk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Combobox, ttk.Entry, ttk.Spinbox, ttk.Scale,
            tk.Button)
found = {}


def walk(w):
    yield w
    for c in w.winfo_children():
        yield from walk(c)


def squeezed(w, top):
    """Is this control, or a row it's in, pushed off screen, or cut so that less than half of it shows?"""
    up = [w]
    while up[-1] is not top:
        up.append(up[-1].master)
    if any(x.winfo_class() == "Toplevel" for x in up[:-1]):  # on a window of its own
        return False
    off = [x for x in up[:-1] if not x.winfo_ismapped()]
    if off:  # left out on purpose: not placed at all, or on another tab (or a hidden pane) of its own
        return not any(x.winfo_manager() in ("", "notebook") for x in off)
    x0, y0 = w.winfo_rootx(), w.winfo_rooty()
    x1, y1 = x0 + w.winfo_width(), y0 + w.winfo_height()
    for a in up[1:]:
        if a.winfo_class() == "Canvas":  # what scrolls is reached by scrolling
            return False
        x0, y0 = max(x0, a.winfo_rootx()), max(y0, a.winfo_rooty())
        x1, y1 = min(x1, a.winfo_rootx() + a.winfo_width()), min(y1, a.winfo_rooty() + a.winfo_height())
    return x1 - x0 < w.winfo_width() / 2 or y1 - y0 < w.winfo_height() / 2


def lost(top):
    return [((str(w.cget("text")) if "text" in w.keys() else "") or type(w).__name__)[:28]
            for w in walk(top) if isinstance(w, CONTROLS) and squeezed(w, top)]


def cut(top):
    """Keys of the soundboard's grid that are cut off: each must be whole."""
    grid, out = cm.held["soundboard"].view["grid"], []
    for p, t in grid.tiles.items():
        f = grid.frame.master
        if (squeezed(t, top) or t.winfo_rootx() + t.winfo_width() > f.winfo_rootx() + f.winfo_width()
                or t.winfo_rooty() + t.winfo_height() > f.winfo_rooty() + f.winfo_height()):
            out.append(f"key {p}")
    return out


def tour():
    r = tk._default_root
    r.geometry(f"{W}x{H}+0+0")
    r.update()
    nb = next(w for w in walk(r) if isinstance(w, ttk.Notebook))
    nb_names = [nb.tab(t, "text") for t in nb.tabs()]
    for t in nb.tabs():
        nb.select(t)
        r.update()
        name = nb.tab(t, "text")
        tab = r.nametowidget(t)
        if name == "Stream Deck editor" and (cm.SD_DIR / "ProfilesV3").is_dir():  # Linux: no Stream Deck app, a note
            for g in cm.GOAL_HELP:
                next(b for b in walk(tab) if isinstance(b, ttk.Radiobutton) and b.cget("text") == g).invoke()
                r.update()
                if lost(tab):
                    found[f"{name} / {g}"] = lost(tab)
        elif name == "Stream Deck soundboard":  # every deck (a tall one needs the most room), its page and a new profile
            V = cm.held["soundboard"].view
            for d in [x for x in V["devices"]() if "linked computer" not in x]:
                V["device"].set(d)
                for p in dict.fromkeys((V["onto"].get(), V["new"])):
                    V["onto"].set(p)
                    r.update()
                    if lost(tab) or cut(tab):
                        found[f"{name} / {d[:24]} / {p[:20]}"] = lost(tab) + cut(tab)
            # and a linked computer's keys
            listing = {"sets": True, "devices": [{"name": "Their Stream Deck XL 8x4"}], "deck": [{
                "profile": "Their profile", "device": "Their Stream Deck XL 8x4", "grid": [8, 4], "pages": [{"name": "Page 1", "keys": {}}]}]}
            cm.held["soundboard"].link({"peers": lambda: [{"id": "x", "name": "A computer with a long name"}], "listeners": [], "me": lambda: "y",
                                        "send": None, "run": lambda work, done: r.after(1, lambda: done(cm.peer_deck(listing)))})
            V["device"].set("A computer with a long name (linked computer)")
            r.after(50, lambda: r.setvar("asked", 1))
            r.wait_variable("asked")
            r.update()
            if lost(tab) or cut(tab) or V["onto"].get() != "Their profile":
                found[f"{name} / linked"] = lost(tab) + cut(tab) or V["onto"].get()
        elif lost(tab):
            found[name] = lost(tab)
    # the sidebar: every page's item shown whole inside it (above the status bar), its own controls on screen, and
    # page names shown on a wide window / icons only on a narrow one
    side = r.nametowidget("sidebar")
    bottom = side.winfo_rooty() + side.winfo_height()
    items = [w for w in walk(side) if w.winfo_class() == "NavItem"]
    names = [str(c.cget("text")) for w in items for c in w.winfo_children() if c.winfo_ismapped()
             and "text" in c.keys() and str(c.cget("text")) in nb_names]
    bad = [str(w) for w in items if not w.winfo_ismapped() or w.winfo_rooty() + w.winfo_height() > bottom]
    wide = r.winfo_width() >= cm.px(1280)
    if len(items) != len(nb_names) or bad or lost(side) or (sorted(names) == sorted(nb_names)) != wide:
        found["sidebar"] = {"items": len(items), "off screen": bad, "lost": lost(side), "names shown": names}
    print(cm.UI["mode"], json.dumps(found, indent=1) if found else
          f"{W}x{H}: every control is on screen (sidebar: {'names' if wide else 'icons only'})")
    LOST.extend(found)
    r.destroy()


cm.held = {}
real_devices, real_board = cm.sd_devices, cm.streamdeck_tab
cm.sd_devices = lambda *a, **k: {**real_devices(*a, **k), "Test 3x4": ("m", "t1", 3, 4), "Test 8x4": ("m", "t2", 8, 4)}
cm.streamdeck_tab = lambda *a, **k: cm.held.setdefault("soundboard", real_board(*a, **k))
LOST = []
real_mainloop = tk.Tk.mainloop
tk.Tk.mainloop = lambda self, n=0: (self.after(800, tour), real_mainloop(self, n))[1]
cm.gui()
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if LOST else 0)  # a control off screen fails
