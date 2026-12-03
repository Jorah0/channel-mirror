"""Key dialogs: new key, edit key, bulk edit, which key gets something; OBS's recordings."""
import copy
import os
from pathlib import Path
from .core import AUDIO_EXT, VIDEO_EXT, open_path
from .mirror import audio_tracks, clean_name, sound_name, sounds_name, to_wav
from .deck import (
    SD_DEFAULT_OUT,
    SD_FADES,
    SD_FOLDER,
    SD_KINDS,
    SD_MODES,
    SD_PLAY,
    sd_add_sounds,
    sd_bind,
    sd_devices,
    sd_typed,
    sd_groups,
    sd_hear,
    sd_keypad,
    sd_kind,
    sd_name,
    sd_out_name,
    sd_output_choices,
    sd_play,
    sd_plays_like,
    sd_put,
    sd_random_list,
    sd_set_sound,
    sd_sounds,
    sd_title,
    sd_unlike,
)
from .obs import obs_record_dirs, obs_recordings
from .ui import DeckGrid, UI, UI_SWATCH, ui_background, ui_empty, ui_pick_sounds, ui_play_choice, ui_sound_form


def ui_grow_kind(parent):
    """Asked before a single-sound key takes more sounds: "Random Action", "Multi Action", or None (cancelled)."""
    from tkinter import messagebox
    ans = messagebox.askyesnocancel("Add sounds", "This key plays one sound. Turn it into a Random Action (one random "
                                    "sound per press)?\n\nNo = Multi Action (all play together)", parent=parent)
    return None if ans is None else "Random Action" if ans else "Multi Action"


def ui_new_key_dialog(parent, files, kinds=None):
    """Make keys from files: pick what they become and the settings every sound gets. kinds = the choices
    (default: Single sound for one file, Random / Multi Action for several; also "Folder" and "One key per sound").
    Returns (kind, name, [Play Audio actions]), or None when cancelled."""
    import tkinter as tk
    from tkinter import ttk
    win = tk.Toplevel(parent)
    win.title(f"New key - {len(files)} sound(s)")
    win.transient(parent.winfo_toplevel())
    win.configure(bg=UI["bg"])
    body = ttk.Frame(win, padding=16)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="\n".join(Path(f).name for f in files[:8]) + (f"\n... and {len(files) - 8} more"
              if len(files) > 8 else ""), style="Hint.TLabel").pack(anchor="w")
    kinds = kinds or (("Single sound",) if len(files) == 1 else ("Random Action", "Multi Action"))
    hints = {"Single sound": "plays it", "Random Action": "one random sound per press",
             "Multi Action": "all play together", "Folder": "a folder key; inside, one key per sound in this order",
             "One key per sound": "on the free keys, in this order",
             "Folder per subfolder": "named after it; inside, one key per sound in name order"}
    kind = tk.StringVar(value=kinds[0])
    kf = ttk.Frame(body)
    kf.pack(fill="x", pady=(10, 0))
    for k in kinds:
        ttk.Radiobutton(kf, text=f"{k} ({hints[k]})", variable=kind, value=k).pack(anchor="w")
    name = tk.StringVar(value=sounds_name(files) or clean_name(Path(files[0]).parent.name))
    if not {"One key per sound", "Folder per subfolder"} & set(kinds):  # named after their files / folders
        ttk.Label(body, text="NAME", style="Field.TLabel").pack(anchor="w", pady=(10, 0))
        ttk.Entry(body, textvariable=name, width=24).pack(anchor="w")
    v = {"mode": tk.StringVar(value=SD_MODES[0]), "fade": tk.StringVar(value=SD_FADES[0]),
         "fade_len": tk.StringVar(value="1"), "volume": tk.IntVar(value=100),
         "output": tk.StringVar(value=SD_DEFAULT_OUT)}
    ui_play_choice(body, v["mode"]).pack(anchor="w", pady=(12, 0))
    ttk.Label(body, text="EVERY SOUND GETS", style="Field.TLabel").pack(anchor="w", pady=(10, 0))
    ui_sound_form(body, v).pack(fill="x", pady=4)
    result = [None]

    def ok():
        single = kind.get() == "Single sound"
        plays = [sd_play(Path(f), name.get() if single else sound_name(f), v["mode"].get(), v["fade"].get(),
                         v["fade_len"].get(), int(v["volume"].get()), v["output"].get()) for f in files]
        result[0] = (kind.get(), name.get(), plays)
        win.destroy()
    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(14, 0))
    ttk.Button(bar, text="Create", style="Accent.TButton", command=ok).pack(side="right")
    ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right", padx=8)
    win.bind("<Escape>", lambda e: win.destroy())
    win.grab_set()
    win.wait_window()
    return result[0]


def ui_key_dialog(parent, action):
    """Edit one key in its own window: name and look, plus every sound on it (file, playback, fade, volume,
    output). Sounds can be added to a key (a single sound becomes a Random / Multi Action) or removed from one.
    Returns the edited copy, or None when cancelled."""
    import copy
    import tkinter as tk
    from tkinter import colorchooser, filedialog, messagebox, ttk
    kinds = {u for u in SD_KINDS.values() if u}
    work, result = [copy.deepcopy(action)], [None]
    states = action.get("States") or [{}]
    st0 = states[min(int(action.get("State") or 0), len(states) - 1)]
    win = tk.Toplevel(parent)
    win.title(f"Edit key - {sd_title(action).replace(chr(10), ' ') or sd_kind(action)}")
    win.transient(parent.winfo_toplevel())
    win.configure(bg=UI["bg"])
    body = ttk.Frame(win, padding=16)
    body.pack(fill="both", expand=True)
    kind_lbl = ttk.Label(body, style="Hint.TLabel")
    kind_lbl.pack(anchor="w", pady=(0, 8))

    look = ttk.LabelFrame(body, text="Name and look")
    look.pack(fill="x")
    ttk.Label(look, text="NAME (Enter = new line)", style="Field.TLabel").grid(row=0, column=0, sticky="w")
    name = tk.Text(look, height=3, width=24, relief="flat", bd=0, highlightthickness=1, wrap="none", undo=True,
                   highlightbackground=UI["border"], highlightcolor=UI["accent"])
    name.insert("1.0", st0.get("Title") or "")
    name.grid(row=1, column=0, rowspan=3, sticky="nw", padx=(0, 16))
    show = tk.BooleanVar(value=st0.get("ShowTitle", True))
    size = tk.StringVar(value=str(st0.get("FontSize", "")))
    align = tk.StringVar(value=st0.get("TitleAlignment") or "bottom")
    color = tk.StringVar(value=st0.get("TitleColor") or "")
    ttk.Checkbutton(look, text="Show name on the key", variable=show).grid(row=1, column=1, columnspan=3, sticky="w")
    for col, (label, w) in enumerate((
            ("FONT SIZE", ttk.Combobox(look, textvariable=size, values=("", "7", "8", "9", "10", "11", "12", "14",
                                                                        "16", "18", "20", "24"), width=5)),
            ("POSITION", ttk.Combobox(look, textvariable=align, values=("top", "middle", "bottom"), state="readonly",
                                      width=8))), 1):
        ttk.Label(look, text=label, style="Field.TLabel").grid(row=2, column=col, sticky="w", padx=(0, 12))
        w.grid(row=3, column=col, sticky="w", padx=(0, 12))
    ttk.Label(look, text="COLOUR", style="Field.TLabel").grid(row=2, column=3, sticky="w")
    cbox = ttk.Frame(look)
    cbox.grid(row=3, column=3, sticky="w")
    swatch = tk.Label(cbox, width=3, bg=color.get() or UI["panel"], **UI_SWATCH)
    swatch.pack(side="left", padx=(0, 6))

    def pick_color():
        c = colorchooser.askcolor(color.get() or "#ffffff", parent=win, title="Name colour")[1]
        if c:
            color.set(c)
            swatch.config(bg=c)
    ttk.Button(cbox, text="Pick...", style="Tool.TButton", command=pick_color).pack(side="left")

    has_sounds = bool(sd_sounds(action)) or action.get("UUID") in kinds
    if has_sounds:
        sf = ttk.LabelFrame(body, text="Sounds on this key")
        sf.pack(fill="both", expand=True, pady=(12, 0))
        cols = ("file", "mode", "fade", "volume", "output")
        tv = ttk.Treeview(sf, columns=cols, show="headings", height=6, selectmode="browse")
        for c, h, w in zip(cols, ("File", "Action", "Fade", "Volume", "Output"), (240, 110, 130, 60, 200)):
            tv.heading(c, text=h)
            tv.column(c, width=w, stretch=c in ("file", "output"))
        tv.pack(fill="both", expand=True)
        v = {"path": tk.StringVar(), "mode": tk.StringVar(), "fade": tk.StringVar(), "fade_len": tk.StringVar(),
             "volume": tk.IntVar(value=100), "output": tk.StringVar()}
        fr = ttk.Frame(sf)
        fr.pack(fill="x", pady=(10, 4))
        ttk.Label(fr, text="FILE", style="Field.TLabel").pack(anchor="w")
        ttk.Entry(fr, textvariable=v["path"], width=70).pack(side="left", fill="x", expand=True)
        ui_sound_form(sf, v).pack(fill="x", pady=4)
        btns = ttk.Frame(sf)
        btns.pack(fill="x", pady=(6, 0))
        loading, cur = [False], [None]
        pick = lambda t, i: t[i] if isinstance(i, int) and 0 <= i < len(t) else t[0]

        def row_of(s):
            se = s.get("Settings", {})
            ok = Path(se.get("path", "")).is_file()
            return (Path(se.get("path", "")).name + ("" if ok else "  (missing)"), pick(SD_MODES, se.get("actionType")),
                    pick(SD_FADES, se.get("fadeType")) + (f" {se.get('fadeLen', 1)}s" if se.get("fadeType") else ""),
                    se.get("volume", 100), sd_out_name(se.get("outputType")))

        def fill(select=0):
            tv.delete(*tv.get_children())
            for i, s in enumerate(sd_sounds(work[0])):
                tv.insert("", "end", iid=str(i), values=row_of(s))
            kind_lbl.config(text=f"Type: {sd_kind(work[0])}   -   select a sound to change it; changes apply as you "
                                 "make them and are kept when you press OK")
            if tv.get_children():
                tv.selection_set(str(min(select, len(tv.get_children()) - 1)))

        def on_sel(_=None):
            sel = tv.selection()
            if not sel:
                return
            cur[0] = sd_sounds(work[0])[int(sel[0])]
            se = cur[0].setdefault("Settings", {})
            loading[0] = True
            v["path"].set(se.get("path", ""))
            v["mode"].set(pick(SD_MODES, se.get("actionType")))
            v["fade"].set(pick(SD_FADES, se.get("fadeType")))
            v["fade_len"].set(str(se.get("fadeLen", 1)))
            v["volume"].set(int(se.get("volume", 100)))
            v["output"].set(sd_out_name(se["outputType"]) if se.get("outputType") else SD_DEFAULT_OUT)
            loading[0] = False

        def on_var(*_):
            if loading[0] or not cur[0]:
                return
            try:
                vol = int(v["volume"].get())
            except (tk.TclError, ValueError):
                return
            cur[0].setdefault("Settings", {})["path"] = v["path"].get().strip()
            sd_set_sound([cur[0]], v["mode"].get(), v["fade"].get(), v["fade_len"].get(), vol, output=v["output"].get())
            if tv.selection():
                tv.item(tv.selection()[0], values=row_of(cur[0]))
        for var in v.values():
            var.trace_add("write", on_var)
        tv.bind("<<TreeviewSelect>>", on_sel)

        def inner():
            a = work[0]
            if a.get("UUID") in kinds:
                if not a.get("Actions"):
                    a["Actions"] = [{"Actions": []}]
                return a["Actions"][0].setdefault("Actions", [])
            return None

        def add_sounds(folder=False):
            files = ui_pick_sounds(win, "Add every sound in a folder to this key" if folder else
                                   "Add sounds to this key", folder)
            if not files:
                return
            kind = ui_grow_kind(win) if inner() is None else "Random Action"
            if kind:  # new sounds copy the selected sound's playback settings
                work[0] = sd_add_sounds(work[0], sd_plays_like(files, cur[0]), kind)
                fill(len(sd_sounds(work[0])) - 1)

        def reorder(step):
            lst, s = inner(), cur[0]
            i = next((n for n, x in enumerate(lst or []) if x is s), None)
            if i is None:
                return
            if step == 0:
                if len(lst) < 2:
                    return messagebox.showinfo("Remove", "A key needs at least one sound.", parent=win)
                del lst[i]
                return fill(i)
            j = i + step
            if 0 <= j < len(lst):
                lst[i], lst[j] = lst[j], lst[i]
                fill(j)

        def preview():
            if cur[0] and Path(cur[0]["Settings"].get("path", "")).is_file():
                open_path(cur[0]["Settings"]["path"])

        def browse():
            f = filedialog.askopenfilename(parent=win, title="Sound file", filetypes=[
                ("Audio", " ".join(f"*{e}" for e in AUDIO_EXT)), ("All files", "*.*")])
            if f:
                v["path"].set(str(Path(f)))
        ttk.Button(fr, text="Browse...", style="Tool.TButton", command=browse).pack(side="left", padx=(6, 0))
        ttk.Button(fr, text="Preview", style="Tool.TButton", command=preview).pack(side="left", padx=(6, 0))
        def apply_all():
            if not cur[0]:
                return
            sd_set_sound(sd_sounds(work[0]), v["mode"].get(), v["fade"].get(), v["fade_len"].get(),
                         int(v["volume"].get()), output=v["output"].get())
            fill(int(tv.selection()[0]) if tv.selection() else 0)
        for text, cmd in (("Add sounds...", add_sounds), ("Add folder...", lambda: add_sounds(True)),
                          ("Apply to all sounds", apply_all),
                          ("Remove sound", lambda: reorder(0)),
                          ("Move up", lambda: reorder(-1)), ("Move down", lambda: reorder(1))):
            ttk.Button(btns, text=text, style="Tool.TButton", command=cmd).pack(side="left", padx=(0, 6))
        fill()
    else:
        kind_lbl.config(text=f"Type: {sd_kind(action)}   -   this key isn't a sound; its name and look can be edited")

    def ok():
        a = work[0]
        if not a.get("States"):
            a["States"] = [{}]
        for s in a["States"]:
            s["Title"] = name.get("1.0", "end-1c")
            if "ShowTitle" in s or show.get() != st0.get("ShowTitle", True):  # untouched defaults stay unwritten
                s["ShowTitle"] = show.get()
            if "TitleAlignment" in s or align.get() != (st0.get("TitleAlignment") or "bottom"):
                s["TitleAlignment"] = align.get()
            if size.get().strip().isdigit():
                s["FontSize"] = int(size.get())
            if color.get():
                s["TitleColor"] = color.get()
        result[0] = a
        win.destroy()
    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(14, 0))
    ttk.Button(bar, text="OK", style="Accent.TButton", command=ok).pack(side="right")
    ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right", padx=8)
    win.bind("<Escape>", lambda e: win.destroy())
    win.update_idletasks()
    p = parent.winfo_toplevel()
    win.geometry(f"+{p.winfo_rootx() + max(0, (p.winfo_width() - win.winfo_width()) // 2)}"
                 f"+{p.winfo_rooty() + max(0, (p.winfo_height() - win.winfo_height()) // 3)}")
    win.grab_set()
    win.wait_window()
    return result[0]


def ui_bulk_dialog(parent, actions):
    """Edit many keys at once. Each field starts on the value the keys share, or Keep when they differ; only
    fields moved off their starting value are applied. Returns the changes as a dict, or None when cancelled:
    title, mode, fade, fade_len, volume, output (sounds) and style (Stream Deck title fields)."""
    import tkinter as tk
    from tkinter import colorchooser, messagebox, ttk
    keep = "Keep (mixed)"
    sounds = [s for a in actions for s in sd_sounds(a)]
    se = [s.get("Settings", {}) for s in sounds]
    states = [(a.get("States") or [{}])[0] for a in actions]
    pick = lambda t, i: t[i] if isinstance(i, int) and 0 <= i < len(t) else t[0]
    same = lambda vals, other=keep: vals[0] if vals and all(x == vals[0] for x in vals) else other
    start = {"title": same([sd_title(a) for a in actions], ""),
             "show": same(["Show" if x.get("ShowTitle", True) else "Hide" for x in states]),
             "size": same([str(x.get("FontSize", "")) for x in states]) or keep,
             "align": same([x.get("TitleAlignment") or "bottom" for x in states]),
             "mode": same([pick(SD_MODES, x.get("actionType")) for x in se]),
             "fade": same([pick(SD_FADES, x.get("fadeType")) for x in se]),
             "fade_len": same([str(x.get("fadeLen", 1)) for x in se]),
             "volume": same([str(x.get("volume", 100)) for x in se]),
             "output": same([sd_out_name(x["outputType"]) if x.get("outputType") else SD_DEFAULT_OUT for x in se])}
    v = {k: tk.StringVar(value=val) for k, val in start.items()}
    color, result = tk.StringVar(), [None]
    win = tk.Toplevel(parent)
    win.title(f"Edit {len(actions)} keys together")
    win.transient(parent.winfo_toplevel())
    win.configure(bg=UI["bg"])
    body = ttk.Frame(win, padding=16)
    body.pack(fill="both", expand=True)
    ttk.Label(body, style="Hint.TLabel", text=f"{len(actions)} keys, {len(sounds)} sounds. Fields showing "
              f"'{keep}' differ between the keys and are left alone unless you change them.").pack(anchor="w")

    def grid(frame, rows):
        for r, (label, w) in enumerate(rows):
            ttk.Label(frame, text=label, width=16).grid(row=r, column=0, sticky="w", pady=3)
            w.grid(row=r, column=1, sticky="w", pady=3)
    kf = ttk.LabelFrame(body, text="Keys")
    kf.pack(fill="x", pady=(10, 0))
    cf = ttk.Frame(kf)
    sw = tk.Label(cf, width=3, bg=UI["panel"], **UI_SWATCH)
    sw.pack(side="left", padx=(0, 6))

    def pick_color():
        c = colorchooser.askcolor("#ffffff", parent=win, title="Name colour")[1]
        if c:
            color.set(c)
            sw.config(bg=c)
    ttk.Button(cf, text="Pick...", style="Tool.TButton", command=pick_color).pack(side="left")
    combo = lambda frame, key, values, width=18, ro=True: ttk.Combobox(
        frame, textvariable=v[key], values=(keep,) + tuple(values), state="readonly" if ro else "normal", width=width)
    grid(kf, (("Name", ttk.Entry(kf, textvariable=v["title"], width=28)),
              ("Show name", combo(kf, "show", ("Show", "Hide"))),
              ("Font size", combo(kf, "size", ("7", "8", "9", "10", "11", "12", "14", "16", "18", "20", "24"))),
              ("Name position", combo(kf, "align", ("top", "middle", "bottom"))),
              ("Name colour", cf)))
    if start["title"] == "" and len({sd_title(a) for a in actions}) > 1:
        ttk.Label(kf, text="(names differ - leave blank to keep each key's own name)", style="Hint.TLabel").grid(
            row=0, column=2, sticky="w", padx=6)
    sf = ttk.LabelFrame(body, text="Sounds on these keys")
    sf.pack(fill="x", pady=(10, 0))
    if sounds:
        out = combo(sf, "output", (), 44, ro=False)
        out.config(postcommand=lambda: out.config(values=(keep,) + tuple(sd_output_choices())))
        grid(sf, (("Action", combo(sf, "mode", SD_MODES)), ("Fade", combo(sf, "fade", SD_FADES)),
                  ("Fade length (s)", combo(sf, "fade_len", ("1", "2", "3", "4", "5"), 14)),
                  ("Volume (0-100)", combo(sf, "volume", [str(n) for n in range(0, 101, 10)], 14, ro=False)),
                  ("Output device", out)))
    else:
        ttk.Label(sf, text="None of these keys plays a sound.", style="Hint.TLabel").pack(anchor="w")

    def ok():
        ch = {k: x.get().strip() for k, x in v.items()
              if x.get().strip() != start[k] and x.get().strip() != keep and (k != "title" or x.get().strip())}
        if "volume" in ch:
            try:
                ch["volume"] = int(ch["volume"])
                assert 0 <= ch["volume"] <= 100
            except (ValueError, AssertionError):
                return messagebox.showerror("Volume", "Volume is a whole number from 0 to 100.", parent=win)
        style = {}
        if "show" in ch:
            style["ShowTitle"] = ch.pop("show") == "Show"
        if "size" in ch:
            style["FontSize"] = int(ch.pop("size"))
        if "align" in ch:
            style["TitleAlignment"] = ch.pop("align")
        if color.get():
            style["TitleColor"] = color.get()
        if style:
            ch["style"] = style
        result[0] = ch
        win.destroy()
    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(14, 0))
    ttk.Button(bar, text=f"Apply to {len(actions)} keys", style="Accent.TButton", command=ok).pack(side="right")
    ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right", padx=8)
    win.bind("<Escape>", lambda e: win.destroy())
    win.bind("<Return>", lambda e: ok())
    win.update_idletasks()
    p = parent.winfo_toplevel()
    win.geometry(f"+{p.winfo_rootx() + max(0, (p.winfo_width() - win.winfo_width()) // 2)}"
                 f"+{p.winfo_rooty() + max(0, (p.winfo_height() - win.winfo_height()) // 3)}")
    win.grab_set()
    win.wait_window()
    return result[0]


def ui_deck_sub(deck, prof, a):
    """The page file the folder key a opens in that profile (None: it's no folder, or its page isn't there)."""
    pid = str(((a or {}).get("Settings") or {}).get("ProfileUUID", "")).lower()
    return next((p for _, p in deck["pages"](prof) if p.parent.name.lower() == pid), None) if pid else None


def ui_deck_groups(deck, where):
    """The sounds that new ones put there would join (sd_groups)."""
    prof, pf, key, was = where[:4]
    sub = ui_deck_sub(deck, prof, was)
    return sd_groups(deck["keys"](pf), key, deck["keys"](sub) if sub else None)


def ui_deck_put(deck, edit, acts, where, heard=None):
    """Actions onto a key of this PC's Stream Deck (sd_bind), as part of an editor change: how many were added. where =
    (profile, page file, key, what the key was when it was picked, new, title, swap)."""
    prof, pf, key, was, new, name, swap = where
    kp = sd_keypad(edit(pf))
    if (kp.get(key) or None) != was:
        raise ValueError("That key changed since you picked it - pick it again")
    sub = ui_deck_sub(deck, prof, was)
    n, made = sd_bind(kp, key, acts, *deck["grid"](prof), sd_keypad(edit(sub)) if sub else None, new, name, swap, heard)
    for i, pg in made:
        edit(deck["folder"](prof) / "Profiles" / i.upper() / "manifest.json", pg)
    return n


def ui_key_picker(box, deck, prof="", page="", title="Backgrounds", changed=lambda: None, sounds=False):
    """In box: which Stream Deck key gets something - a profile and page, its keys to click: a folder, a randomizer (Random
    Action), an empty key (a new folder / randomizer, or a key each), and for sounds a sound key or Multi Action too.
    {"vars", "state" {"key", "was", "busy"}, "grid", "note", "draw", "ready": f(), "at": f() -> where (fixed while it's
    applied), "put": f(edit, actions, at), "try_put": the same on a copy (ValueError when it can't go there), "groups":
    f(at), "use": f(deck, prof, page) = another Stream Deck's keys instead}. changed() after each click."""
    import tkinter as tk
    from tkinter import ttk
    labels, src = deck["profiles"](), {"deck": deck}
    w = {"prof": tk.StringVar(value=prof if prof in labels else (labels or [""])[0]), "page": tk.StringVar(value=page),
         "new": tk.StringVar(value="key" if sounds else "folder"), "title": tk.StringVar(value=title),
         "swap": tk.StringVar(value="add")}
    st = {"key": None, "was": None, "busy": False}
    cbs = {}
    for text, k, values in (("Profile", "prof", labels), ("Page", "page", [])):
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text=text, width=8).pack(side="left")
        cbs[k] = ttk.Combobox(row, textvariable=w[k], values=values, state="readonly", width=44)
        cbs[k].pack(side="left")
    ttk.Label(box, style="Hint.TLabel", wraplength=640, justify="left", text=(
        "Click the key that gets them: a folder takes them inside, a randomizer (Random Action) gets them added, an empty "
        "key becomes a new one" + (", a sound key gets them added or takes one in its place, a Multi Action plays them with "
                                   "the rest." if sounds else "."))).pack(anchor="w", pady=(8, 0))
    pages = lambda: src["deck"]["pages"](w["prof"].get()) if w["prof"].get() else []
    cur = lambda: dict(pages()).get(w["page"].get())
    keys_of = lambda: src["deck"]["keys"](cur()) if cur() else {}
    usable = lambda a: not a or a.get("UUID") in (SD_FOLDER, SD_KINDS["Random Action"], *((
        SD_PLAY, SD_KINDS["Multi Action"]) if sounds else ()))

    def kind(a):
        u = a.get("UUID")
        return "folder" if u == SD_FOLDER else f"randomizer x{len(sd_random_list(a) or [])}" if (
            u == SD_KINDS["Random Action"]) else sd_kind(a)[:16]

    def spot(k):
        return ",".join(str(int(x) + 1) for x in k.split(","))

    def tile(pos):
        a = keys_of().get(pos)
        text = f"{sd_name(a)[:16]}\n{kind(a)}" if a else spot(pos)
        if pos == st["key"]:
            return text, UI["accent"], UI["on_accent"]
        return (text, UI["sound"], UI["text"]) if a and usable(a) else (
            text, UI["other"] if a else UI["empty"], UI["muted"])

    def click(pos, _e=None):
        a = keys_of().get(pos)
        if st["busy"]:
            return
        if not usable(a):
            return note.config(text="That key does something else - pick a folder, a randomizer or an empty key.")
        st.update(key=pos, was=copy.deepcopy(a or None))
        note.config(text="")
        draw()
    of = ttk.Label(box, style="Field.TLabel")
    of.pack(anchor="w", pady=(6, 0))
    grid = DeckGrid(box, tile, on_click=click, named=(of, lambda: src["deck"].get("called", lambda lb: "")(w["prof"].get())))
    grid.frame.pack(anchor="w", pady=6)
    picked = ttk.Label(box, wraplength=640, justify="left")
    picked.pack(anchor="w")

    def choices(label, var, options):
        row = ttk.Frame(box)
        row.pack(anchor="w", pady=(4, 0))
        ttk.Label(row, text=label).pack(side="left")
        for text, k in options:
            ttk.Radiobutton(row, text=text, value=k, variable=var).pack(side="left", padx=(6, 0))
        return row
    row = choices("On an empty key:", w["new"], (("a key each", "key"), ("a new folder", "folder"),
                                                 ("a new randomizer", "random")))
    ttk.Label(row, text="named").pack(side="left", padx=(10, 4))
    ttk.Entry(row, textvariable=w["title"], width=16).pack(side="left")
    if sounds:
        choices("On a sound key:", w["swap"], (("add them (it becomes a randomizer)", "add"),
                                               ("play the new one instead", "swap")))
    note = ttk.Label(box, style="Status.TLabel", wraplength=640, justify="left")

    def draw():
        cols, rows = src["deck"]["grid"](w["prof"].get()) if w["prof"].get() else (5, 3)
        for k in keys_of():
            x, y = map(int, k.split(","))
            cols, rows = max(cols, x + 1), max(rows, y + 1)
        cbs["page"].config(values=[n for n, _ in pages()])
        grid.draw(cols, rows)
        a, k = st["was"], st["key"]
        picked.config(text="" if k is None else f"Picked: key {spot(k)} - " + (
            "empty" if not a else f"the folder '{sd_name(a)}'" if a.get("UUID") == SD_FOLDER else
            f"the sound key '{sd_name(a)}'" if a.get("UUID") == SD_PLAY else
            f"the Multi Action '{sd_name(a)}'" if a.get("UUID") == SD_KINDS["Multi Action"] else
            f"the randomizer '{sd_name(a)}', {len(sd_random_list(a) or [])} in it now"))
        changed()

    def on_prof(*_):
        st.update(key=None, was=None)
        if w["page"].get() not in dict(pages()):
            w["page"].set(pages()[0][0] if pages() else "")
        draw()

    def at():
        return (w["prof"].get(), cur(), st["key"], st["was"], w["new"].get(),
                w["title"].get().strip()[:20] or title, w["swap"].get() == "swap")

    def put(edit, acts, where, heard=None):
        return ui_deck_put(src["deck"], edit, acts, where, heard)

    def try_put(acts, where):
        look = {}
        return put(lambda p, pg=None: look.setdefault(p, copy.deepcopy(src["deck"]["page"](p)) if pg is None else pg),
                   copy.deepcopy(acts), where)

    def use(new, prof="", page=""):
        src["deck"], labels = new, new["profiles"]()
        cbs["prof"].config(values=labels)
        w["prof"].set(prof if prof in labels else w["prof"].get() if w["prof"].get() in labels else (labels or [""])[0])
        if page in dict(pages()):
            w["page"].set(page)
    w["prof"].trace_add("write", on_prof)
    w["page"].trace_add("write", lambda *_: (st.update(key=None, was=None), draw()))
    return {"vars": w, "state": st, "grid": grid, "note": note, "draw": draw, "start": on_prof, "at": at, "put": put,
            "try_put": try_put, "use": use, "groups": lambda where: ui_deck_groups(src["deck"], where),
            "ready": lambda: bool(st["key"] and cur() and not st["busy"])}


def ui_deck_lay(deck, edit, where, lay, play, size):
    """A soundboard's keys (sd_layout) onto a page of this PC's Stream Deck, where = (profile, page file), as part of an
    editor change: how many sounds were put (sd_put)."""
    def inside(a):
        p = ui_deck_sub(deck, where[0], a)
        return sd_keypad(edit(p)) if p else None
    n, made = sd_put(sd_keypad(edit(where[1])), lay, play, *size, inside)
    for i, pg in made:
        edit(deck["folder"](where[0]) / "Profiles" / i.upper() / "manifest.json", pg)
    return n


def linked_names(hub):
    """The linked computers by the name they're listed with: always said to be one (another computer chose its name)."""
    out = {}
    for p in hub["peers"]():
        t, n = f"{p['name']} (linked computer)", 2
        while t in out:
            t, n = f"{p['name']} (linked computer) #{n}", n + 1
        out[t] = p
    return out


def ui_put_sounds(parent, deck, wavs, say, hub=None, mem=None):
    """Which Stream Deck key gets these sounds, of this PC's Stream Decks or (hub) a linked computer's. Put them there does
    it: here as one undo, sent to Stream Deck; there as a proposal, done there the same way. They get the settings of the
    sounds they join. deck may be None (no Stream Deck here); mem = the last choice, kept in it."""
    import tkinter as tk
    from tkinter import ttk
    from .peers import peer_browse, peer_check_files, peer_deck, peer_proposal
    from .ui_link import deck_again, ui_follow
    mem = {} if mem is None else mem
    none = {"profiles": list, "pages": lambda lb: [], "keys": lambda pf: {}, "grid": lambda lb: (5, 3)}
    root, opts = parent.nametowidget("."), {}  # shown -> (that Stream Deck's keys - None: not asked yet, linked computer)
    st = {"want": mem.get("on") and sd_typed(mem["on"]), "auto": False}
    win = tk.Toplevel(parent)
    win.title("Which key gets these sounds?")
    win.transient(parent.winfo_toplevel())
    win.configure(bg=UI["bg"])
    box = ttk.Frame(win, padding=16)
    box.pack(fill="both", expand=True)
    ttk.Label(box, wraplength=640, justify="left", text=f"{len(wavs)} sound(s): " + ", ".join(f"{sound_name(f)} ({f.name})" for f in wavs[:8]) + (
        " ..." if len(wavs) > 8 else "")).pack(anchor="w")
    row = ttk.Frame(box)
    row.pack(fill="x", pady=(8, 0))
    on = tk.StringVar()
    ttk.Label(row, text="On", width=8).pack(side="left")
    cb = ttk.Combobox(row, textvariable=on, state="readonly", width=60, postcommand=lambda: cb.config(values=list(opts)))
    cb.pack(side="left")
    keys = ui_key_picker(box, none, title=sounds_name(wavs, more=True), sounds=True, changed=lambda: go.state(
        ["!disabled"] if keys["ready"]() else ["disabled"]))
    for k in ("new", "swap"):
        keys["vars"][k].set(mem.get(k) or keys["vars"][k].get())
    ttk.Label(box, style="Hint.TLabel", wraplength=640, justify="left", text=(
        "They get the settings of the sounds they join: the ones those share, else those of similar clips there. Put them "
        "there sends it to Stream Deck (with any editor changes not sent yet): it closes and reopens for a moment, a backup "
        "first. Undo in the Stream Deck editor. On a linked computer that's done there, once it's accepted there (or at "
        "once, if it lets this PC add sounds).")).pack(anchor="w", pady=(8, 0))
    keys["note"].pack(anchor="w", pady=(4, 0))
    bar = ttk.Frame(box)
    bar.pack(fill="x", pady=(8, 0))

    def offer(name, d, peer, devices):
        """In the list: all of a computer's Stream Decks, and each by itself ({as its profiles name it: as it's shown})."""
        opts[f"{name} - all its Stream Decks"] = (d, peer)
        for i, text in devices.items():
            opts[f"{name} - {text}"] = ({**d, "profiles": lambda i=i: [x for x in d["profiles"]() if d["device"](x) == i]}, peer)

    def set_on(text):  # (not a choice made in the window: the last one is still wanted)
        st["auto"] = True
        on.set(text)
        st["auto"] = False

    def pick(*_):
        d, peer = opts.get(on.get(), (None, None))
        if not st["auto"]:
            st["want"] = None
        keys["note"].config(text="")
        was = mem.get("prof", "")  # (kept from when profiles were listed by Elgato's code)
        keys["use"](d or none, was if d and was in d["profiles"]() else sd_typed(was), mem.get("page", ""))
        if peer and not d:
            ask(on.get(), peer)

    def ask(text, peer):
        keys["note"].config(text=f"Asking {peer['name']}...")

        def done(r):
            if not win.winfo_exists() or text not in opts:
                return
            if isinstance(r, Exception):
                if on.get() == text:
                    keys["note"].config(text=f"Couldn't ask {peer['name']}: {r}")
                return
            opts.pop(text)
            offer(text, r, peer, {x: x for x in r["devices"]})
            if on.get() == text:
                set_on(st["want"] if st["want"] in opts else f"{text} - all its Stream Decks")
        hub["run"](lambda: peer_deck(peer_browse(peer, hub["me"]()), text), done)

    def again(over):
        """The linked computer's keys changed there: as they are now. The picked key stays picked if it's as it was."""
        _, peer = opts[on.get()]
        at, v, s = on.get(), keys["vars"], keys["state"]
        base = next(t for t, (_, p) in asks.items() if p["id"] == peer["id"])

        def done(r):
            over()
            if not win.winfo_exists() or on.get() != at or s["busy"] or isinstance(r, Exception):
                return
            prof, page, key, was = v["prof"].get(), v["page"].get(), s["key"], s["was"]
            for t in [t for t, (_, p) in opts.items() if p and p["id"] == peer["id"]]:
                del opts[t]
            offer(base, r, peer, {x: x for x in r["devices"]})
            set_on(deck_again(opts, at) or f"{base} - all its Stream Decks")
            keys["use"](opts[on.get()][0], prof, page)
            if key is None:
                return
            if (v["prof"].get(), v["page"].get()) == (prof, page) and (r["keys"](dict(r["pages"](prof))[page]).get(key) or None) == was:
                s.update(key=key, was=was)
                keys["draw"]()
            else:
                keys["note"].config(text=f"That key changed on {peer['name']} - pick it again.")
        hub["run"](lambda: peer_deck(peer_browse(peer, hub["me"]()), base), done)

    def devices(r):
        if win.winfo_exists() and not isinstance(r, Exception):  # (asking Windows what's plugged in takes a moment)
            offer("This PC", deck, None, {x[1]: text for text, x in r.items()})
            if st["want"] in opts and on.get() != st["want"]:
                set_on(st["want"])

    def there(where, peer):
        prof, page, key, was, new, name, swap = where
        try:
            if len(wavs) > 200:
                raise ValueError("200 sounds at most go to a linked computer's key in one go")
            spec = {"profile": prof, "ops": [{"op": "add", "page": page[1], "page_name": keys["vars"]["page"].get(), "key": key,
                                              "files": list(range(len(wavs))), "title": name, "new": new, "swap": swap and
                                              bool(was) and was["UUID"] == SD_PLAY, "mark": (was or {}).get("mark", "")}]}
            peer_check_files("edit", peer_proposal("edit", spec, len(wavs)), wavs)
        except (ValueError, OSError) as e:  # said here: nothing was sent
            return keys["note"].config(text=f"Not sent: {e}")
        win.destroy()
        hub["send"](peer, "edit", wavs, spec)
        say(f"Sending {len(wavs)} sound(s) to {peer['name']} - how it goes shows in the Linked computers tab.")

    def apply():
        if not keys["ready"]():
            return
        where, v = keys["at"](), keys["vars"]
        mem.update(on=on.get(), prof=where[0], page=v["page"].get(), new=v["new"].get(), swap=v["swap"].get())
        peer = opts[on.get()][1]
        if peer:
            return there(where, peer)
        acts = [sd_play(f, sound_name(f)) for f in wavs]
        need = sd_unlike(acts, keys["groups"](where))
        if not need:
            return here(acts, where, {})
        keys["state"]["busy"] = True
        keys["draw"]()
        keys["note"].config(text="Listening to the sounds there, to match the similar ones...")
        ui_background(root, lambda: sd_hear(need), lambda r: here(acts, where, {} if isinstance(r, Exception) else r))

    def here(acts, where, heard):
        if not win.winfo_exists():  # closed while it listened
            return
        keys["state"]["busy"] = False
        keys["draw"]()
        try:
            got = []
            if keys["try_put"](acts, where):
                deck["change"](lambda edit: got.append(keys["put"](edit, acts, where, heard)), f"{len(wavs)} recording(s) on a key")
            else:  # all of them are there already: nothing to change, so Stream Deck isn't restarted
                got.append(0)
        except Exception as e:  # said here: nothing was changed
            return keys["note"].config(text=f"Not put there: {e}")
        win.destroy()
        if got[0]:
            deck["save"](auto=True)
        say(f"{got[0]} sound(s) put on Stream Deck" + (f" ({len(wavs) - got[0]} already there)" if got[0] < len(wavs) else "")
            + ".")
    go = ttk.Button(bar, text="Put them there", style="Accent.TButton", command=apply)
    go.pack(side="right")
    ttk.Button(bar, text="Cancel", command=win.destroy).pack(side="right", padx=8)
    win.bind("<Escape>", lambda e: win.destroy())
    if deck and deck["profiles"]():
        mem.setdefault("prof", deck["current"]()[0])
        offer("This PC", deck, None, {})
        ui_background(root, sd_devices, devices)
    asks = {t: (None, p) for t, p in linked_names(hub).items()} if hub else {}
    opts.update(asks)

    def shown():  # whose keys are shown: followed while they are (an error once the window is gone)
        d, peer = opts.get(on.get(), (None, None))
        return peer if win.winfo_viewable() and d and not keys["state"]["busy"] else None
    if hub:
        look = ui_follow(hub, shown, lambda: opts[on.get()][0]["stamp"], again)
        win.bind("<Map>", lambda e: e.widget is win and win.after_idle(look), add="+")  # it was out of sight
    on.trace_add("write", pick)
    last = next((t for t in asks if str(st["want"]).startswith(f"{t} - ")), None)
    set_on(st["want"] if st["want"] in opts else last or next(iter(opts), ""))
    return {**keys, "on": on, "opts": opts}


def ui_obs_recordings(page, hub, deck, client, oc, made, private):
    """OBS's recordings on this PC (found in the folders OBS records into, or one picked here), to pick from: their sound
    converted to wav into a folder, then put on a Stream Deck key or sent to a linked computer. client() = the OBS
    connection (or None); oc = the OBS tab's settings; made = the files written this session; private(folders) = what's
    in them may be private (see the OBS tab). The recordings themselves are only ever read."""
    import time
    import tkinter as tk
    from tkinter import filedialog, ttk
    from .peers import peer_check_files
    from .ui_link import ui_library
    win = tk.Toplevel(page)
    win.title("OBS recordings")
    win.transient(page.winfo_toplevel())
    win.configure(bg=UI["bg"])
    box = ttk.Frame(win, padding=16)
    box.pack(fill="both", expand=True)
    st, files = {"busy": False, "asked": None, "keys": None, "dirs": []}, {}
    mixed, only, on_key = "All tracks mixed", "Nothing more", "Put them on a Stream Deck key..."
    v = {"track": tk.StringVar(value="Track 1"), "then": tk.StringVar(value=only), "folder": tk.StringVar(
        value=oc.get("wav_dir") or str(Path.home() / "Music" / "Channel Mirror recordings"))}
    head = ttk.Frame(box)
    head.pack(fill="x")
    where = ttk.Label(head, style="Hint.TLabel", wraplength=560, justify="left")
    where.pack(side="left", fill="x", expand=True)
    tv = ttk.Treeview(box, columns=("when", "size"), show="tree headings", selectmode="extended", height=12)
    ui_empty(tv, "No recordings found yet.")
    for c, h, w_ in (("#0", "Recording", 420), ("when", "When", 210), ("size", "Size", 120)):
        tv.heading(c, text=h)
        tv.column(c, width=w_, stretch=c == "#0", anchor="e" if c == "size" else "w")
    tv.pack(fill="both", expand=True, pady=8)

    def row(text):
        r = ttk.Frame(box)
        r.pack(fill="x", pady=(2, 4))
        ttk.Label(r, text=text, width=16).pack(side="left")
        return r
    r = row("Sound")
    tracks = ttk.Combobox(r, textvariable=v["track"], values=["Track 1", mixed], state="readonly", width=34)
    tracks.pack(side="left")
    ttk.Label(r, text="(OBS can record several audio tracks)", style="Hint.TLabel").pack(side="left", padx=6)
    r = row("Wav files go to")
    ttk.Entry(r, textvariable=v["folder"]).pack(side="left", fill="x", expand=True)
    ttk.Button(r, text="Browse...", style="Tool.TButton", command=lambda: v["folder"].set(
        filedialog.askdirectory(parent=win, title="Where the wav files go") or v["folder"].get())).pack(side="left", padx=(6, 0))
    r = row("Then")
    then = ttk.Combobox(r, textvariable=v["then"], state="readonly", width=44)
    then.pack(side="left")
    routes = lambda: [only] + ([on_key] if hub["peers"]() or (deck and deck["profiles"]()) else []) + [
        f"Send to {p['name']}" for p in hub["peers"]()]
    then.config(values=routes(), postcommand=lambda: then.config(values=routes()))
    note = ttk.Label(box, style="Status.TLabel", wraplength=700, justify="left")
    note.pack(anchor="w", pady=(4, 0))
    bar = ttk.Frame(box)
    bar.pack(fill="x", pady=(8, 0))

    def say(text):
        if win.winfo_exists():
            note.config(text=text)

    def add(found):
        for f, t, n in found:
            if f not in files.values():
                iid = tv.insert("", "end", text=f.name, values=(time.strftime("%d %b %Y %H:%M", time.localtime(t)),
                                                                f"{n / 1e6:,.1f} MB"))
                files[iid] = f

    def look():
        mine = [Path(oc["rec_dir"])] if oc.get("rec_dir") else []
        c = client()

        def work():
            dirs = list(dict.fromkeys(mine + obs_record_dirs(c)))
            return dirs, obs_recordings(dirs)

        def done(got):
            if not win.winfo_exists():
                return
            if isinstance(got, Exception):
                return say(f"Couldn't list the recordings: {got}")
            st["dirs"] = got[0]
            private(got[0])
            tv.delete(*tv.get_children())
            files.clear()
            add(got[1])
            where.config(text="In: " + "; ".join(map(str, got[0])) if got[0] else "")
            say(f"{len(files)} recording(s). Ctrl / Shift + click picks several." if files else
                "No recordings there yet." if got[0] else
                "Couldn't tell where OBS records on this PC - pick the folder with Folder... (or connect to OBS).")
        ui_background(page, work, done)

    def folder():
        d = filedialog.askdirectory(parent=win, title="The folder OBS records into")
        if d:
            oc["rec_dir"] = str(Path(d))
            look()

    def chosen():
        return [files[i] for i in tv.get_children() if i in tv.selection()]

    def on_pick(_e=None):
        f = (chosen() or [None])[0]
        st["asked"] = f

        def named(got):
            if not win.winfo_exists() or st["asked"] != f or isinstance(got, Exception):
                return
            names, t = (got or ["Track 1"]) + [mixed], v["track"].get()
            tracks.config(values=names)
            if t not in names:  # the same track, by this recording's name for it
                v["track"].set(next((n for n in names if n.split(":")[0] == t.split(":")[0]), names[0]))
        if f:
            ui_background(page, lambda: audio_tracks(f), named)
    tv.bind("<<TreeviewSelect>>", on_pick)

    def convert():
        src, out = chosen(), v["folder"].get().strip()
        if st["busy"]:
            return
        if not src or not out:
            return say("Pick the recordings in the list first." if not src else "Pick where the wav files go first.")
        t = v["track"].get()
        track, route = None if t == mixed else int(t.split(":")[0].split()[1]) - 1, v["then"].get()
        out = os.path.abspath(out)
        oc["wav_dir"] = out
        private([out])  # before anything is written there
        st["busy"] = True
        go.state(["disabled"])
        say(f"Converting {len(src)} recording(s)...")

        def work():
            good, bad = [], []
            for f in src:
                try:
                    good.append(to_wav(f, out, track))
                except (ValueError, OSError) as e:  # one that can't be converted never stops the others
                    bad.append(str(e))
            return good, bad

        def done(got):
            st["busy"] = False
            good, bad = got if not isinstance(got, Exception) else ([], [str(got)])
            made.extend(good)  # offered to the soundboard and "From Mirradeck..." too
            if win.winfo_exists():
                go.state(["!disabled"])
            said = f"{len(good)} wav file(s) in {out}." + (" Not converted: " + "; ".join(bad[:5]) + (
                " ..." if len(bad) > 5 else "") if bad else "")
            say(said)
            if not good:
                return
            if route == on_key and win.winfo_exists():  # (closed meanwhile: they're in the folder)
                st["keys"] = ui_put_sounds(win, deck, good, say, hub, oc.setdefault("deck_put", {}))
            elif route.startswith("Send to "):
                p = next((x for x in hub["peers"]() if f"Send to {x['name']}" == route), None)
                if not p:
                    return say(f"{said} {route[8:]} isn't linked any more, so they weren't sent.")
                try:  # (a long recording's wav may be too big for the link)
                    peer_check_files("import", {}, good)
                except (ValueError, OSError) as e:
                    return say(f"{said} Not sent to {p['name']}: {e}")
                hub["send"](p, "import", good, {})
                say(f"{said} Sending to {p['name']} - how it goes shows in the Linked computers tab.")
        ui_background(page, work, done)

    def linked():
        got = ui_library(win, hub, VIDEO_EXT, "Recordings from a linked computer")
        add([(f, f.stat().st_mtime, f.stat().st_size) for f in got if f.is_file()])
    go = ttk.Button(bar, text="Convert to wav", style="Accent.TButton", command=convert)
    go.pack(side="right")
    ttk.Button(bar, text="Close", command=win.destroy).pack(side="right", padx=8)
    for text_, cmd in (("Folder...", folder), ("Refresh", look), ("From a linked computer...", linked)):
        ttk.Button(bar, text=text_, style="Tool.TButton", command=cmd).pack(side="left", padx=(0, 6))
    win.bind("<Escape>", lambda e: win.destroy())
    look()
    return {"win": win, "tree": tv, "vars": v, "state": st, "note": note, "tracks": tracks, "then": then, "look": look}
