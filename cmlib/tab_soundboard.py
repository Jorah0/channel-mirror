"""The soundboard tab."""
import copy
from pathlib import Path
from .core import open_path
from .mirror import clean_name, sound_name, sounds_name
from .link import link_safe_folder
from .deck import (
    SD_AUTO,
    SD_DEFAULT_OUT,
    SD_EXE,
    SD_FADES,
    SD_FOLDER,
    SD_MODES,
    SD_OUT,
    SD_PARENT,
    SD_STORE,
    SD_TUNE,
    sd_devices,
    sd_free,
    sd_install,
    sd_convert,
    sd_key,
    sd_keypad,
    sd_kind,
    sd_layout,
    sd_level_rows,
    sd_listen,
    sd_missing,
    sd_typed,
    sd_move,
    sd_name,
    sd_new_key,
    sd_order,
    sd_out,
    sd_out_name,
    sd_output_choices,
    sd_play,
    sd_profile,
    sd_push,
    sd_running,
    sd_sounds,
    sd_stored,
    sd_title,
    sd_tune,
)
from .peers import PEER_GAP, PEER_NEW, deck_called, peer_browse, peer_check_files, peer_deck, peer_name, peer_proposal
from .dialogs import linked_names, ui_deck_lay, ui_deck_sub, ui_key_dialog
from .ui import (
    DeckGrid,
    Tip,
    UI,
    sd_levels_text,
    ui_background,
    ui_cell_edit,
    ui_hold,
    ui_keys,
    ui_level_report,
    ui_menu,
    ui_multi_rows,
    ui_obs_levels,
    ui_pick_sounds,
    ui_sound_form,
    ui_empty,
    px,
)
from .ui_link import deck_again, peer_batches, ui_follow

FAR_WAIT = 15 * 60  # s a linked computer has to answer, until what was sent it counts as not put there


def streamdeck_tab(page, cfg, made, deck=None):
    """The Stream Deck sub-app: sounds onto the keys of a page that's in Stream Deck (deck = the editor's shared API: one set
    of changes, one undo), onto a linked computer's keys (sent as a proposal), or onto a new profile's. made = files the Channel
    Mirror tab wrote this session. Returns a save() for cfg; save.link(hub) gives it the linked computers."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    sc = cfg.setdefault("streamdeck", {})
    sounds, keys = [], {}  # keys: 'col,row' (from 1) -> {"kind", "title"}
    cur = tk.StringVar(value="1,1")  # the deck key being edited
    # lay: what's to be put on the keys; live, real: the page in Stream Deck it goes on, and its keys (None: a new profile)
    st = {"lay": {}, "live": None, "real": {}, "loading": False, "auto": [], "hub": None, "local": "", "away": None, "owed": []}
    far = {}  # linked computers as Device lists them -> {"peer", "base", "deck" (peer_deck; None: not asked yet), "dev"}
    one = lambda p0: "{},{}".format(*(int(x) + 1 for x in p0.split(",")))  # grid pos (from 0) -> key (from 1)
    zero = lambda pos: "{},{}".format(*(int(x) - 1 for x in pos.split(",")))
    NEW = "A new profile"

    # toolbar
    bar = ttk.Frame(page, padding=(10, 10, 10, 4))
    bar.pack(fill="x")
    ours = lambda found: {f"This PC - {n}": d for n, d in (found or {"Stream Deck 5x3": ("20GBA9901", "", 5, 3)}).items()}
    devices = ours(sd_devices())
    by_id = lambda i: next((x for x, d in devices.items() if i and d[1] == i), None)  # (its label changes when it's unplugged)
    kept = str(sc.get("device") or "")  # (without whose and by Elgato's code, kept from before they were named by type)
    was_dev = by_id(sc.get("device_id")) or next((x for x in (kept, f"This PC - {sd_typed(kept)}") if x in devices), None)
    k = {"profile": tk.StringVar(value=sc.get("profile", "Soundboard")),
         "device": tk.StringVar(value=was_dev or next(iter(devices))),
         "cols": tk.IntVar(value=sc.get("cols", 5)), "rows": tk.IntVar(value=sc.get("rows", 3))}
    st["local"] = k["device"].get()
    adders = ttk.Frame(bar)
    adders.pack(side="left")
    for text, cmd in (("Undo", lambda: deck and mine() and deck["undo"]()), ("Refresh", lambda: look(True))):
        ttk.Button(bar, text=text, style="Tool.TButton", command=cmd).pack(side="right", padx=(6, 0))
    bar2 = ttk.Frame(page, padding=(10, 0, 10, 4))  # the deck on its own row, so it stays on screen
    bar2.pack(fill="x")
    ttk.Label(bar2, text="Device").pack(side="left")
    ttk.Style().configure("Wide.TCombobox", postoffset=(0, 0, px(300), 0))  # its list is wider than it: whole names
    dev_cb = ttk.Combobox(bar2, textvariable=k["device"], values=tuple(devices), state="readonly", width=30, style="Wide.TCombobox")
    dev_cb.pack(side="left", padx=6)
    onto, on_page = tk.StringVar(value=NEW), tk.StringVar()
    ttk.Label(bar2, text="Put them on").pack(side="left", padx=(6, 0))
    onto_cb = ttk.Combobox(bar2, textvariable=onto, state="readonly", width=34, postcommand=lambda: onto_cb.config(values=profiles()))
    onto_cb.pack(side="left", padx=6)
    # for a page that's there: which one; for a new profile: its size and name
    on_there, for_new = ttk.Frame(bar2), ttk.Frame(page, padding=(10, 0, 10, 4))
    ttk.Label(on_there, text="Page").pack(side="left", padx=(6, 0))
    page_cb = ttk.Combobox(on_there, textvariable=on_page, state="readonly", width=18, postcommand=lambda: page_cb.config(values=names()))
    page_cb.pack(side="left", padx=6)
    for text, w in (("Columns", ttk.Spinbox(for_new, textvariable=k["cols"], from_=1, to=16, width=3)),
                    ("Rows", ttk.Spinbox(for_new, textvariable=k["rows"], from_=1, to=16, width=3)),
                    ("Profile name", ttk.Entry(for_new, textvariable=k["profile"], width=18))):
        ttk.Label(for_new, text=text).pack(side="left")
        w.pack(side="left", padx=(4, 12))
    Tip(dev_cb, "A Stream Deck of this PC, or of a linked computer: its pages show here, and Send puts the sounds on its keys "
                "there (accepted there first, unless it lets this PC add sounds).")
    Tip(onto_cb, "A profile that's in Stream Deck: its keys show here, and the sounds go on them (what's there stays). Or a "
                 "new profile with only these sounds.")

    # the foot first: what's above it gives way in a low window, never Send or the settings
    runbar = ttk.Frame(page, padding=(10, 2, 10, 10))
    runbar.pack(side="bottom", fill="x")
    ed = ttk.LabelFrame(page, text="Sound settings  (for the selected sounds; new sounds start with these)")
    ed.pack(side="bottom", fill="x", padx=10, pady=(0, 6))
    panes = ttk.PanedWindow(page, orient="horizontal")
    panes.pack(fill="both", expand=True, padx=10, pady=6)
    box = ttk.LabelFrame(panes, text="Sounds")
    deckf = ttk.LabelFrame(panes, text="Stream Deck keys")
    panes.add(box, weight=3)
    panes.add(deckf, weight=2)

    # sounds list
    cols = ("title", "key", "mode", "fade", "volume", "output", "file")
    tl = ttk.Frame(box)
    tl.pack(fill="both", expand=True)
    tree = ttk.Treeview(tl, columns=cols, show="headings", height=6)
    ui_empty(tree, "No sounds yet. Add files, a folder, or the Channel Mirror tab's outputs.")
    for c, h, w in zip(cols, ("Name", "Key", "Action", "Fade", "Vol", "Output", "File"), (130, 50, 105, 120, 45, 110, 240)):
        tree.heading(c, text=h)
        tree.column(c, width=w, stretch=c in ("file", "title"))
    ys = ttk.Scrollbar(tl, command=tree.yview)
    tree.config(yscrollcommand=ys.set)
    ys.pack(side="right", fill="y")
    tree.pack(side="left", fill="both", expand=True)
    tools = ttk.Frame(box)
    tools.pack(fill="x", pady=(8, 0))
    lvl = ttk.Frame(box)  # levels: listen to the files and set their volumes for my OBS levels
    lvl.pack(fill="x", pady=(6, 0))
    tune_v = tk.StringVar(value=sc.get("tune") if sc.get("tune") in SD_TUNE else SD_AUTO)
    auto_tune = tk.BooleanVar(value=sc.get("auto_tune", False))
    ttk.Label(box, text="Drag sounds onto a key to map them  -  Ctrl/Shift+click several rows, then double-click a "
                        "cell to change them all  -  right-click for more", style="Hint.TLabel").pack(anchor="w",
                                                                                         pady=(6, 0))

    # deck
    gridf = ttk.Frame(deckf)  # as tall as there's room for: the keys get smaller in a low window, the rest stays
    gridf.pack_propagate(False)
    kgrid = DeckGrid(gridf, lambda p: tile(p), on_click=lambda p, e: pick_key(one(p)),
                     on_double=lambda p, e: open_key(one(p)),
                     on_menu=lambda p, e: key_menu(one(p), e), on_drop=lambda a, b: swap_keys(one(a), one(b)),
                     tip=lambda p: tip_for(one(p)), named=(deckf, lambda: f"Keys: {called()}"))
    kgrid.frame.pack()
    gridf.bind("<Configure>", lambda e: kgrid.fit(*deck_size(), e.width, e.height) and draw())
    ttk.Label(deckf, text="Click a key to select it  -  drag keys to swap them  -  right-click for more",
              style="Hint.TLabel").pack(side="bottom", anchor="w", pady=(6, 0))
    ke = ttk.LabelFrame(deckf, text="Selected key")
    ke.pack(side="bottom", fill="x")
    gridf.pack(fill="both", expand=True, pady=(4, 8))
    kind_v, title_v = tk.StringVar(value="Single sound"), tk.StringVar()
    r = ttk.Frame(ke)
    r.pack(fill="x")
    ttk.Label(r, textvariable=cur, font=("Segoe UI", 12, "bold"), width=5).pack(side="left")
    ttk.Label(r, text="Action").pack(side="left")
    ttk.Combobox(r, textvariable=kind_v, values=SD_STORE, state="readonly", width=14).pack(side="left", padx=6)
    ttk.Label(r, text="Key name").pack(side="left", padx=(8, 0))
    title_entry = ttk.Entry(r, textvariable=title_v, width=16)
    title_entry.pack(side="left", padx=6)
    kbtns = ttk.Frame(ke)
    kbtns.pack(fill="x", pady=(8, 0))
    many = ttk.Frame(ke)  # many sounds at once: so many to a key, from the selected key on
    many.pack(fill="x", pady=(4, 0))
    per, set_kind_v = tk.IntVar(value=sc.get("per", 3)), tk.StringVar(value=sc.get("set_kind") if sc.get("set_kind") in SD_STORE
                                                                     else "Random Action")
    ttk.Label(many, text="In sets of").pack(side="left")
    ttk.Spinbox(many, textvariable=per, from_=1, to=500, width=4).pack(side="left", padx=4)
    ttk.Label(many, text="as").pack(side="left")
    ttk.Combobox(many, textvariable=set_kind_v, values=SD_STORE, state="readonly", width=14).pack(side="left", padx=4)
    b = ttk.Button(many, text="Assign in sets", style="Tool.TButton", command=lambda: assign_sets())
    b.pack(side="left")
    Tip(b, "The selected sounds (or all that have no key yet), in list order: so many to each key, on the free keys from the "
           "selected key on. What doesn't fit stays in the list for another page.")

    # per-sound settings
    v = {"title": tk.StringVar(), "mode": tk.StringVar(value=sc.get("mode", SD_MODES[0])),
         "fade": tk.StringVar(value=sc.get("fade", SD_FADES[0])), "fade_len": tk.StringVar(value=sc.get("fade_len", "1")),
         "volume": tk.IntVar(value=sc.get("volume", 100)), "output": tk.StringVar(value=sc.get("output", ""))}
    er = ttk.Frame(ed)
    er.pack(fill="x")
    nf = ttk.Frame(er)
    nf.pack(side="left", padx=(0, 14))
    ttk.Label(nf, text="NAME", style="Field.TLabel").pack(anchor="w")
    ttk.Entry(nf, textvariable=v["title"], width=20).pack()
    ui_sound_form(er, v).pack(side="left")
    apply_btn = ttk.Button(er, text="Apply to selected")
    apply_btn.pack(side="right", anchor="s")

    status = ttk.Label(runbar, style="Status.TLabel", anchor="w",
                       text="Add sounds, map them to keys, then Send to Stream Deck.")

    def other():
        """The linked computer whose Stream Deck is picked (as in far), or None: this PC's."""
        return far.get(k["device"].get())

    def local():
        """This PC's Stream Deck that's picked (or was, before a linked computer's): (model, id, columns, rows)."""
        return devices.get(st["local"]) or next(iter(devices.values()))

    def board():
        """The Stream Decks the keys are of, as the editor or peer_deck reads them (None: there's none, or not asked yet)."""
        return other()["deck"] if other() else deck

    def called():
        """Whose Stream Deck the keys shown are on, and what type it is."""
        if st["live"]:
            return board()["called"](st["live"][0])
        return deck_called(other()["base"], other()["dev"] or "") if other() else deck_called(
            "This PC", st["local"].removeprefix("This PC - "))

    def there():
        """The profiles there are on the picked Stream Deck."""
        f, d = other(), board()
        return [x for x in d["profiles"]() if (not f["dev"] or d["device"](x) == f["dev"] if f else d["device"](x) == local()[1])] if d else []

    def profiles():
        return there() if other() else [NEW] + there()

    def names():
        return [n for n, _ in board()["pages"](onto.get())] if onto.get() in there() else []

    def live():
        """(profile, page file) the sounds go on; None = a new profile (or, on a linked computer, nowhere yet)."""
        pf = dict(board()["pages"](onto.get())).get(on_page.get()) if onto.get() in there() else None
        return (onto.get(), pf) if pf else None

    def mine():
        """Are the keys shown this PC's, to be changed here? A linked computer's aren't: said."""
        if other():
            status.config(text=f"That's {other()['peer']['name']}'s: from here sounds are only added to its keys. Changing its keys: Open its "
                               "Stream Deck... in the Stream Deck editor tab. Undo is there too, on its side.")
        return not other()

    def kinds():
        """How each key is to be made (one that's there takes several sounds, whatever it is)."""
        return {**keys, **{one(p): {"kind": "Random Action"} for p in st["real"]}}

    def deck_size():
        w = st["live"]
        if w:
            c, r_ = board()["grid"](w[0])
            for p0 in st["real"]:
                x, y = map(int, p0.split(","))
                c, r_ = max(c, x + 1), max(r_, y + 1)
            return c, r_
        try:
            return max(1, int(k["cols"].get())), max(1, int(k["rows"].get()))
        except (tk.TclError, ValueError):
            return 5, 3

    def show(keep=None):
        sel = keep if keep is not None else tree.selection()
        tree.delete(*tree.get_children())
        for i, s in enumerate(sounds):
            tree.insert("", "end", iid=str(i), values=(s["title"], s["key"] or ("-" if live() or other() else "auto"), s["mode"],
                        s["fade"] + (f" {s['fade_len']}s" if s["fade"] != SD_FADES[0] else ""),
                        s["volume"], sd_out_name(sd_out(s["output"])), s["path"]))
        tree.selection_set([i for i in sel if tree.exists(i)])
        draw()

    def folders_opt():
        """{"title", "per"} when 'one key per sound, in folders' is on (else None)."""
        if not fold_on.get():
            return None
        try:
            n = max(1, int(fper.get()))
        except (tk.TclError, ValueError):
            n = 1
        return {"title": ftitle.get().strip()[:20] or "Sounds", "per": n}

    def draw():
        w = st["live"] = live()
        st["real"] = {p: a for p, a in board()["keys"](w[1]).items() if a} if w else {}
        c_n, r_n = deck_size()
        old = bool(w or other())
        if st.get("shown") != (old, bool(other())):  # a new profile's own rows only when there's one
            st["shown"] = (old, bool(other()))
            (for_new.pack_forget if old else on_there.pack_forget)()
            fold.pack_forget() if old else fold.pack(fill="x", pady=(6, 0), before=lvl)
            on_there.pack(side="left") if old else for_new.pack(fill="x", after=bar2)
            direct_cb.pack_forget() if old else direct_cb.pack(side="left", padx=12, before=status)
            kept_in.pack(side="left", padx=12, before=status) if other() else kept_in.pack_forget()
        deckf.config(text=f"Stream Deck keys on {other()['peer']['name'][:24]}" if other() else "Stream Deck keys")
        send_btn.config(text=f"Send to {other()['peer']['name'][:24]}" if other() else "Send to Stream Deck")
        status_note = ""
        f = None if old else folders_opt()
        if f:  # preview: the folder keys, filled in order
            per_ = max(1, min(f["per"], c_n * r_n - 1))
            sizes = [min(per_, len(sounds) - i) for i in range(0, len(sounds), per_)]
            st["lay"] = {"{},{}".format(*(int(x) + 1 for x in key.split(","))): (
                "Folder", f["title"] if i == 0 else f"{f['title']} {i + 1}", [None] * n_)
                for i, (key, n_) in enumerate(zip(sd_free({}, c_n, r_n), sizes))}
            if len(sizes) > c_n * r_n:
                status_note = (f"{len(sounds)} sounds need {len(sizes)} folders but the page has {c_n * r_n} keys - "
                               "put more sounds in each folder")
        else:
            notes = []  # mid-edit conflicts: shown (the rest is drawn all the same), and Send reports them too
            st["lay"] = {f"{c + 1},{r + 1}": x for (c, r), x in sd_layout(
                [s for s in sounds if s["key"]] if old else sounds, kinds(), c_n, r_n, notes).items()}
            status_note = "; ".join(notes[:2])
        kgrid.fit(c_n, r_n, *((max(gridf.winfo_width(), 1), max(gridf.winfo_height(), 1)) if gridf.winfo_ismapped() else (9999, 9999)))
        gridf.config(width=kgrid.whole)
        kgrid.draw(c_n, r_n)
        if status_note:
            status.config(text=status_note)

    def tile(p0):
        pos = one(p0)
        kind, title, group = st["lay"].get(pos, ("", "", []))
        a = st["real"].get(p0)
        if a:  # a key that's there, and what will be added to it
            return (f"{sd_name(a)[:22 if kgrid.lines > 2 else 12]}\n" + (f"+{len(group)} to add" if group else sd_kind(a)[:16]),
                    *((UI["accent"], UI["on_accent"]) if pos == cur.get() else
                      (UI["auto"] if group else UI["missing"] if not other() and sd_missing(a) else UI["sound"] if sd_stored(a) else
                       UI["other"], UI["text"])))
        if kind == "Folder" and None in group:  # (one key per sound, in folders: they fill the page)
            return f"{title[:22]}\nFolder x{len(group)}", UI["sound"], UI["text"]
        auto = bool(group) and not group[0]["key"]
        if pos == cur.get():
            bg, fg = UI["accent"], UI["on_accent"]
        else:
            bg, fg = (UI["auto"] if auto else UI["sound"] if group else UI["empty"]), (UI["text"] if group else UI["muted"])
        if not group:
            return pos, bg, fg
        label = "auto" if auto else kind.split()[0]
        return f"{title[:22]}\n{label}" + (f" x{len(group)}" if len(group) > 1 else ""), bg, fg

    def tip_for(pos):
        kind, title, group = st["lay"].get(pos, ("", "", []))
        a = st["real"].get(zero(pos))
        if a:
            return "\n".join([f"Key {pos}: {sd_name(a) or '(no name)'} - {sd_kind(a)}"] + [
                f"  - {Path((s.get('Settings') or {}).get('path', '')).name}" for s in sd_sounds(a)[:10]] + [
                f"  + {Path(s['path']).name} (to add)" for s in group[:10]] + [
                f"(on {other()['peer']['name']})" if other() else "Double-click to open it" if a.get("UUID") in (
                    SD_FOLDER, SD_PARENT) else "Double-click to edit it"])
        if kind == "Folder" and None in group:
            return f"Key {pos}: folder '{title}' with {len(group)} sound(s), one key each, in list order."
        if not group:
            return f"Key {pos} is free.\nDrag sounds here, or right-click to add a folder or files."
        auto = "  (placed automatically - drag it to pin it)" if not group[0]["key"] else ""
        return "\n".join([f"Key {pos}: {title} - {kind}{auto}"] + [f"  - {Path(s['path']).name}" for s in group[:10]]
                         + ([f"  ...and {len(group) - 10} more"] if len(group) > 10 else []))

    def pick_key(pos):
        cur.set(pos)
        a, kc = st["real"].get(zero(pos)), keys.get(pos, {})
        st["loading"] = True
        kind_v.set((sd_stored(a) or sd_kind(a)) if a else kc.get("kind", "Single sound"))
        title_v.set(sd_title(a) if a else kc.get("title", ""))
        st["loading"] = False
        sel = list(tree.selection())
        if not sel or sel == st["auto"]:  # the key's own sounds - unless others were picked, to go on this key
            st["auto"] = [str(i) for i, s in enumerate(sounds) if s["key"] == pos]
            tree.selection_set(st["auto"])
        draw()

    def key_changed(*_):
        if st["loading"] or st["real"].get(zero(cur.get())):  # (a key that's there: Change key does it)
            return
        n = sum(s["key"] == cur.get() for s in sounds)
        if kind_v.get() == "Single sound" and n > 1:
            st["loading"] = True
            kind_v.set(keys.get(cur.get(), {}).get("kind", "Random Action"))
            st["loading"] = False
            return status.config(text=f"Key {cur.get()} has {n} sounds: a Multi Action, Random Action or Folder holds several.")
        keys[cur.get()] = {"kind": kind_v.get(), "title": title_v.get().strip()}
        draw()

    def change(fn, msg):
        """A change to the page in Stream Deck, right away (one undo): fn(its keys, edit). Said when it can't be."""
        w = live()
        if not mine():
            return pick_key(cur.get())
        try:
            deck["change"](lambda edit: fn(sd_keypad(edit(w[1])), edit), msg)
        except ValueError as e:
            pick_key(cur.get())
            return status.config(text=f"Not changed: {e}")
        pick_key(cur.get())
        status.config(text=f"{msg}. Undo is above; it goes to Stream Deck with the next Send (or by itself, if the editor "
                           "sends changes automatically).")

    def new_pages(edit, lb, made):
        for pid, pg in made:
            edit(deck["folder"](lb) / "Profiles" / pid.upper() / "manifest.json", pg)

    def inside(edit, lb, a):
        p = ui_deck_sub(deck, lb, a)
        return sd_keypad(edit(p)) if p else None

    def change_key():
        pos, w = cur.get(), live()
        a = st["real"].get(zero(pos))
        if not a:
            return status.config(text="That changes a key that's in Stream Deck: pick one first (its Action and Key name).")
        kind, title = kind_v.get(), title_v.get()

        def fn(kp, edit):
            if kind != (sd_stored(a) or sd_kind(a)):
                new_pages(edit, w[0], sd_convert(kp, zero(pos), kind, *deck_size(), inside(edit, w[0], a)))
            if title != sd_title(a):
                for x in kp[zero(pos)].get("States") or [kp[zero(pos)].setdefault("States", [{}])[0]]:
                    x["Title"] = title
        change(fn, f"Key {pos} changed")

    def edit_key():
        a = st["real"].get(zero(cur.get()))
        new = ui_key_dialog(page, a) if a and mine() else None
        if new is not None and new != a:
            change(lambda kp, edit: kp.update({zero(cur.get()): new}), f"Key {cur.get()} edited")

    def open_key(pos):
        """Double-click: a folder is opened (or left), a key that's there edited, else its name typed."""
        pick_key(pos)
        a, w = st["real"].get(zero(pos)), st["live"]
        if a and a.get("UUID") in (SD_FOLDER, SD_PARENT) and other():
            status.config(text="That opens a folder there: pick its page above to see inside it.")
        elif a and a.get("UUID") in (SD_FOLDER, SD_PARENT):
            at = deck["pages"](w[0])
            to = ui_deck_sub(deck, w[0], a) if a["UUID"] == SD_FOLDER else next(
                (p for _, p in at if any(ui_deck_sub(deck, w[0], x) == w[1] for x in deck["keys"](p).values()
                                         if x and x.get("UUID") == SD_FOLDER)), None)
            if to:
                on_page.set(next(n for n, p in at if p == to))
        elif a:
            edit_key()
        else:
            title_entry.focus_set()

    def takes(pos):
        a = st["real"].get(zero(pos))
        return not a or sd_stored(a) is not None

    def assign_sets():
        """The selected sounds (or all with no key yet): so many to each of the free keys from the selected key on."""
        idx = picked() or [i for i, s in enumerate(sounds) if not s["key"]]
        kind = set_kind_v.get()
        try:
            n = 1 if kind == "Single sound" else max(1, int(per.get()))
        except (tk.TclError, ValueError):
            n = 1
        c_n, r_n = deck_size()
        if not idx:
            return status.config(text="Add sounds first, or pick the ones to assign.")
        if kind == "Folder" and n > c_n * r_n - 1:
            return status.config(text=f"A folder on this deck holds up to {c_n * r_n - 1} sounds.")
        used = {s["key"] for i, s in enumerate(sounds) if s["key"] and i not in idx} | {one(p) for p in st["real"]}
        spots = [one(p) for p in sd_free({}, c_n, r_n) if one(p) not in used and sd_order(p) >= sd_order(zero(cur.get()))]
        sets = [idx[i:i + n] for i in range(0, len(idx), n)]
        if not spots:
            return status.config(text="There's no free key from there on. Pick another key or page - or click a folder, randomizer "
                                      "or sound key and press Picked sounds here.")
        for i in idx:
            sounds[i]["key"] = ""
        for group, pos in zip(sets, spots):
            for i in group:
                sounds[i]["key"] = pos
            keys[pos] = {"kind": kind, "title": ""}  # (named after its sounds)
        rest = [str(i) for g in sets[len(spots):] for i in g]
        st["auto"] = []
        show(rest or [str(i) for i in idx])
        status.config(text=f"{len(idx) - len(rest)} sound(s) on {min(len(sets), len(spots))} key(s)." + (
            f" {len(rest)} sound(s) didn't fit from there and are still picked: Send, then pick another key or page and "
            "Assign in sets again." if rest else ""))

    def assign(idx, pos):
        """Put sounds (list indexes) on a key; several on one key make it a Random Action unless set otherwise."""
        if not takes(pos):
            return status.config(text="That key does something else - pick a folder, a randomizer, a Multi Action, a sound key "
                                      "or an empty key.")
        for i in idx:
            sounds[i]["key"] = pos
        st["auto"] = [str(i) for i in idx]
        if not st["real"].get(zero(pos)) and sum(s["key"] == pos for s in sounds) > 1 and keys.get(pos, {}).get("kind", "Single sound") == "Single sound":
            keys[pos] = {"kind": "Random Action", "title": keys.get(pos, {}).get("title", "")}
        pick_key(pos)
        show([str(i) for i in idx])
        status.config(text=f"{len(idx)} sound(s) mapped to key {pos}.")

    def swap_keys(a, b):
        if st["real"].get(zero(a)) and other():  # only what was to be added to it
            idx = [i for i, s in enumerate(sounds) if s["key"] == a]
            return assign(idx, b) if idx else mine() and None
        if st["live"] and st["real"].get(zero(a)):  # a key that's there: moved right away, with what's to be added to it
            for s in sounds:
                s["key"] = b if s["key"] == a else a if s["key"] == b else s["key"]
            keys[a], keys[b] = keys.get(b, {}), keys.get(a, {})
            change(lambda kp, edit: sd_move(kp, zero(a), zero(b)), f"Key {a} moved to {b} (anything there swapped places)")
            return
        if st["live"] or other():  # sounds still to be put there: to the other key, as they're to be stored
            if a in keys and not st["real"].get(zero(b)) and not any(s["key"] == b for s in sounds):
                keys[b] = keys.pop(a)
            return assign([i for i, s in enumerate(sounds) if s["key"] == a], b)
        if folders_opt():
            return status.config(text="With 'one key per sound, in folders' on, the folders fill the page in order; "
                                      "reorder the sounds in the list instead.")
        for s in st["lay"].get(a, ("", "", []))[2]:  # pin auto-placed sounds before swapping
            s["key"] = s["key"] or a
        for s in st["lay"].get(b, ("", "", []))[2]:
            s["key"] = s["key"] or b
        for s in sounds:
            s["key"] = b if s["key"] == a else a if s["key"] == b else s["key"]
        ka, kb = keys.pop(a, None), keys.pop(b, None)
        if ka:
            keys[b] = ka
        if kb:
            keys[a] = kb
        pick_key(b)
        show()
        status.config(text=f"Keys {a} and {b} swapped.")

    def level_rows(ss):
        """Listen to these sounds and work out their volumes for my OBS levels (sd_level_rows on stand-ins)."""
        heard, paths = {}, sorted({str(s["path"]) for s in ss if Path(s["path"]).is_file()})
        with ui_hold(status):
            for i, p in enumerate(paths, 1):
                status.config(text=f"Listening {i}/{len(paths)}: {Path(p).name}...")
                page.update()
                try:
                    heard[p] = sd_listen(p)
                except Exception:
                    pass
        stand = [{"Settings": {"path": str(s["path"]), "volume": int(s["volume"])}} for s in ss]
        return sd_level_rows(stand, heard, tune_v.get()), stand

    def tune(ss, rows):
        _, bad = sd_tune(rows, lambda text: (status.config(text=text), page.update()))
        for s, r in zip(ss, rows):
            if r["new"] is not None:
                s.update(volume=r["new"], path=Path(r["s"]["Settings"]["path"]))
        n = lambda test: sum(1 for r in rows if test(r))
        return (f"tuned {n(lambda r: r['new'] is not None)} to {tune_v.get()} ({sd_levels_text()}); "
                f"{n(lambda r: r['verdict'] == 'in range')} already in range"
                + (f"; {k} louder cop{'y' if k == 1 else 'ies'} made" if (k := n(lambda r: r['up'] > 0) - len(bad)) else "")
                + (f"; couldn't make louder: {'; '.join(bad[:3])}" if bad else "")
                + (f"; {k} still too quiet" if (k := n(lambda r: "dB under" in r['verdict'])) else "") + (f"; {k} silent or unreadable" if (k := n(lambda r: r['now'] is None)) else ""))

    def check_levels():
        ss = [sounds[i] for i in picked()] or sounds
        if not ss:
            return messagebox.showinfo("Check levels", "Add sounds first (Add files / Add folder).")
        rows, stand = level_rows(ss)
        status.config(text=f"Listened to {len(ss)} sound(s).")
        if ui_level_report(page, rows, {id(x): s["title"] for x, s in zip(stand, ss)}, tune_v.get()):
            status.config(text=f"{len(ss)} sound(s): {tune(ss, rows)}.")
            show()

    def add(paths, key=""):
        have = {str(s["path"]): s for s in sounds}
        new, mine = [], []
        for p in map(Path, paths):
            if str(p) in have:
                have[str(p)]["key"] = key or have[str(p)]["key"]
                mine.append(have[str(p)])
            elif p.is_file():
                new.append({"path": p, "title": sound_name(p), "key": key, **{n: v[n].get() for n in
                            ("mode", "fade", "fade_len", "volume", "output")}})  # new sounds take the editor's settings
                mine.append(new[-1])
        if key:  # a key holds its sounds in the order given (a folder's name order), also ones already in the list
            ids = {id(s) for s in mine}
            sounds[:] = [s for s in sounds if id(s) not in ids] + mine
        else:
            sounds.extend(new)
        show()
        msg = f"Added {len(new)} sound(s)" + (f" to key {key}" if key else "")
        if new and auto_tune.get():  # shown, verified and playable first, like Check levels
            rows, stand = level_rows(new)
            if any(r["new"] is not None for r in rows):
                msg += "; " + (tune(new, rows) if ui_level_report(page, rows, {
                    id(x): s["title"] for x, s in zip(stand, new)}, tune_v.get()) else "their levels weren't changed")
                show()
        status.config(text=msg + ".")
        return len(new)

    def folder_sounds(title):
        return ui_pick_sounds(page, title, folder=True)

    def folder_to_key(pos=None):
        """Every sound in a folder onto a key as one action (Random unless already Multi)."""
        pos = pos or cur.get()
        files = folder_sounds(f"Sounds for key {pos}")
        if not files:
            return
        pick_key(pos)
        if not takes(pos):
            return assign([], pos)
        add(files, pos)
        if st["real"].get(zero(pos)):
            return pick_key(pos)
        if len(files) > 1 and kind_v.get() == "Single sound":
            kind_v.set("Random Action")
        if not title_v.get().strip():
            title_v.set(sounds_name(files) or clean_name(Path(files[0]).parent.name))
        status.config(text=f"Key {pos}: {len(files)} sound(s) from {Path(files[0]).parent}")

    def files_to_key(pos=None):
        pos = pos or cur.get()
        pick_key(pos)
        files = ui_pick_sounds(page, f"Sounds for key {pos}")
        if files and not takes(pos):
            return assign([], pos)
        if files:
            add(files, pos)
            if not st["real"].get(zero(pos)) and len(files) > 1 and kind_v.get() == "Single sound":
                kind_v.set("Random Action")

    def clear_key(pos=None):
        pos = pos or cur.get()
        a = st["real"].get(zero(pos))
        if a and not any(s["key"] == pos for s in sounds):  # (else only what was to be added to it)
            if mine() and messagebox.askyesno("Delete key", f"Delete key {pos} ('{sd_name(a) or sd_kind(a)}') from this page?"):
                change(lambda kp, edit: kp.pop(zero(pos), None), f"Key {pos} deleted")
            return
        for s in sounds:
            if s["key"] == pos:
                s["key"] = ""
        keys.pop(pos, None)
        pick_key(pos)
        show()

    def set_kind(pos, kind):
        pick_key(pos)
        kind_v.set(kind)
        if st["real"].get(zero(pos)):
            change_key()

    def key_menu(pos, e):
        pick_key(pos)
        sel = picked()
        ui_menu(kgrid.frame, e, [("Add folder to this key...", lambda: folder_to_key(pos)),
                                 ("Add files to this key...", lambda: files_to_key(pos)),
                                 (f"Put the {len(sel)} selected sound(s) here", (lambda: assign(sel, pos)) if sel
                                  else None), None,
                                 *[(f"Make it: {kd}", lambda kd=kd: set_kind(pos, kd)) for kd in SD_STORE], None,
                                 *([("Edit key...", edit_key)] if st["real"].get(zero(pos)) else []),
                                 ("Clear this key", lambda: clear_key(pos))])

    def picked():
        return [int(i) for i in tree.selection()]

    def on_pick(_=None):
        sel = picked()
        if sel:
            s = sounds[sel[0]]
            for n in v:
                v[n].set(s[n] if len(sel) == 1 or n != "title" else "")

    def apply():
        sel = picked()
        if not sel:
            return messagebox.showinfo("Apply", "Select one or more sounds first.")
        for i in sel:
            for n in v:
                if len(sel) == 1 or n != "title":  # the name is per sound
                    val = v[n].get()
                    sounds[i][n] = val.strip() if isinstance(val, str) else val
        show()
        status.config(text=f"Settings applied to {len(sel)} sound(s).")

    def move(step):
        sel = picked()
        if len(sel) == 1 and 0 <= sel[0] + step < len(sounds):
            i = sel[0]
            sounds[i], sounds[i + step] = sounds[i + step], sounds[i]
            show([str(i + step)])

    def remove():
        for i in sorted(picked(), reverse=True):
            del sounds[i]
        show([])

    def unassign():
        for i in picked():
            sounds[i]["key"] = ""
        show()

    def preview():
        sel = picked()
        if sel:
            open_path(sounds[sel[0]]["path"])  # ponytail: plays in the default player, not through Stream Deck

    # tree: in-place editing, menu, drag onto keys
    def edit_cell(e):
        item, col = tree.identify_row(e.y), tree.identify_column(e.x)
        if not item or not col:
            return
        name, s = cols[int(col[1:]) - 1], sounds[int(item)]
        if name == "file":
            return preview()

        def done(val):
            rows = picked() if item in tree.selection() else [int(item)]  # every selected row
            if name == "key":
                val = val.strip()
                if val.lower() == "auto":
                    val = ""
                try:
                    sd_key(val, *deck_size())
                except ValueError as err:
                    return messagebox.showerror("Key", str(err))
                if val:
                    return assign(rows, val)
                for i in rows:
                    sounds[i]["key"] = ""
                return show()
            if name == "volume":
                try:
                    val = int(val)
                    assert 0 <= val <= 100
                except (ValueError, AssertionError):
                    return messagebox.showerror("Volume", "Volume is a whole number from 0 to 100.")
            for i in rows:
                sounds[i][name] = val
            show()
            status.config(text=f"Changed {name} on {len(rows)} sound(s).")
        if name == "mode":
            ui_cell_edit(tree, item, col, s["mode"], done, SD_MODES)
        elif name == "fade":
            ui_cell_edit(tree, item, col, s["fade"], done, SD_FADES)
        elif name == "output":
            ui_cell_edit(tree, item, col, s["output"] or SD_DEFAULT_OUT, done, sd_output_choices(), True)
        else:
            ui_cell_edit(tree, item, col, str(s[name] or ("auto" if name == "key" else "")), done)

    def tree_menu(e):
        item = tree.identify_row(e.y)
        if item and item not in tree.selection():
            tree.selection_set(item)
        sel = picked()
        if not sel:
            return
        ui_menu(tree, e, [("Preview", preview), (f"Put on key {cur.get()}", lambda: assign(sel, cur.get())),
                          ("Unassign (place automatically)", unassign), None,
                          ("Move up", lambda: move(-1)), ("Move down", lambda: move(1)), None,
                          (f"Remove {len(sel)} sound(s)   Del", remove), None, *save.more()])
    tree.bind("<Button-3>", tree_menu)

    def drop_on_key(e):  # selected sounds dragged from the list onto a key
        pos = kgrid.key_at(e.x_root, e.y_root)
        if pos and picked():
            assign(picked(), one(pos))
    ui_multi_rows(tree, edit_cell, drop_on_key)

    def on_device(*_):
        if other():
            st["away"] = st["away"] or (onto.get(), on_page.get())
        else:
            st["local"] = k["device"].get()
            _, _, c, r_ = local()
            k["cols"].set(c), k["rows"].set(r_)
            (was, at), st["away"] = st["away"] or ("", ""), None
            if was in profiles():  # back from a linked computer's: where it was
                on_page.set(at)
                onto.set(was)
        if onto.get() not in profiles():  # another deck: its own profiles
            onto.set((there() or profiles() or [""])[0])
        else:  # (one that's called the same is another computer's all the same)
            on_onto()
        if other() and not other()["deck"]:
            ask(other())

    def on_onto(*_):
        if on_page.get() not in names():
            on_page.set((names() or [""])[0])
        show_page()

    def on_it(f, w):
        """Is it that linked computer's page (as live() gave it) that's shown?"""
        return bool(other()) and other()["peer"]["id"] == f["peer"]["id"] and live() == w

    def peer_now(f):
        """That linked computer as it's linked now (its link can be renewed meanwhile), or None."""
        return next((p for p in st["hub"]["peers"]() if p["id"] == f["peer"]["id"]), None)

    def show_page(*_):
        st["live"] = live()
        st["real"] = {p: a for p, a in board()["keys"](st["live"][1]).items() if a} if st["live"] else {}
        for x in [x for x in st["owed"] if on_it(x[0], x[1])]:  # not put on these keys there: back on them here
            st["owed"].remove(x)
            for s, pos in x[2]:
                if not s["key"] and any(s is y for y in sounds):
                    s["key"] = pos
            keys.update({pos: c for pos, c in x[3].items() if c and pos not in keys})
        show()
        pick_key(cur.get())

    def look(fresh=False):
        """What's in Stream Deck now (and plugged in): its profiles, pages and keys. fresh: also on the linked computer."""
        if fresh and other():
            ask(other())
        if not deck:
            return

        def got(found):
            i, at = local()[1], deck["folder"](onto.get()) if not other() and onto.get() != NEW else None
            devices.clear()
            devices.update(ours(found))
            list_devices()
            if st["local"] not in devices:
                st["local"] = by_id(i) or next(iter(devices))
            if other():
                return
            if k["device"].get() not in devices:
                k["device"].set(st["local"])
            if at and not any(deck["folder"](x) == at for x in there()):
                onto.set((there() or [NEW])[0])
            if on_page.get() not in names():
                on_page.set((names() or [""])[0])
            show_page()
        deck["reload"](got, fresh)

    def list_devices():
        dev_cb.config(values=(*devices, *far))

    def linked():
        """The linked computers into the Device list: one entry each, until it's asked for its Stream Decks."""
        now = linked_names(st["hub"])
        for t in [t for t, f in far.items() if f["base"] not in now or now[f["base"]]["id"] != f["peer"]["id"]]:
            del far[t]
        for t, p in now.items():
            if not any(f["base"] == t for f in far.values()):
                far[t] = {"peer": p, "base": t, "deck": None, "dev": None}
        list_devices()
        if k["device"].get() not in devices and not other():  # not linked any more
            k["device"].set(st["local"])

    def ask(f, say="", over=lambda: None):
        """A linked computer's Stream Decks, as they are now: each in the Device list by itself, and all of them. say = told
        in place of how that went; over() = called after it."""
        base, peer, hub = f["base"], peer_now(f), st["hub"]
        if not peer:
            return over()
        status.config(text=say or f"Asking {peer['name']} for its Stream Decks...")

        def done(r):
            over()
            if not any(x["base"] == base and x["peer"]["id"] == peer["id"] for x in far.values()):  # unlinked meanwhile
                return
            if not isinstance(r, Exception) and not r["sets"]:
                r = ValueError("Mirradeck is older there - update it first")
            if isinstance(r, Exception):
                return status.config(text=say or f"Couldn't ask {peer['name']}: {r}")
            was, on = k["device"].get(), other() and other()["base"] == base
            for t in [t for t, x in far.items() if x["base"] == base]:
                del far[t]
            for dev in (None, *r["devices"]):
                far.setdefault(f"{base} - {dev or 'all its Stream Decks'}", {"peer": peer, "base": base, "deck": r, "dev": dev})
            list_devices()
            if on:
                k["device"].set(deck_again(far, was) or f"{base} - all its Stream Decks")
                status.config(text=say or f"These are {peer['name']}'s keys: put sounds on them, then Send. Nothing here is changed.")
        hub["run"](lambda: peer_deck(peer_browse(peer, hub["me"]()), base), done)

    def save():
        sc.update({n: x.get() for n, x in k.items()}, device=st["local"], set_kind=set_kind_v.get())
        at, pg = st["away"] or (onto.get(), on_page.get())  # (a linked computer's isn't remembered: this PC's own)
        sc.update(device_id=local()[1], onto=deck["folder"](at).name if deck and at in deck["profiles"]() else "", page=pg)
        try:
            sc["per"] = int(per.get())
        except (tk.TclError, ValueError):
            pass
        sc.update({n: v[n].get() for n in ("mode", "fade", "fade_len", "volume", "output")}, direct=direct.get(),
                  tune=tune_v.get(), auto_tune=auto_tune.get(), folders=fold_on.get(), folder_title=ftitle.get(),
                  folder_play=fplay.get())
        try:
            sc["folder_per"] = int(fper.get())
        except (tk.TclError, ValueError):
            pass

    def to_send():
        """The sounds as they go out: with the folder option's Play once / Loop, every sound plays that way."""
        if fold_on.get() and fplay.get() in ("Play / Stop", "Loop / Stop"):
            return [dict(s, mode=fplay.get()) for s in sounds]
        return sounds

    def push(writes, name, n):
        """A new profile into Stream Deck: backup, Stream Deck closed, written and checked, reopened."""
        status.config(text="Installing the profile - Stream Deck closes and reopens for a few seconds...")
        send_btn.state(["disabled"])

        def finish(res):
            send_btn.state(["!disabled"])
            if isinstance(res, Exception):
                status.config(text=f"Installing failed: {res}")
                return messagebox.showerror("Send to Stream Deck", str(res))
            status.config(text=f"Installed profile '{name}' with {n} sound(s) and checked it was "
                               "written; Stream Deck reopened. Pick it in Stream Deck's profile list.")
        ui_background(page, lambda: sd_push(writes, []), finish)

    def install(name, items):
        """Sounds accepted from a linked computer, installed into Stream Deck here as a new profile the way Send to
        Stream Deck with Install directly does (this PC's deck and folder choices; no question: accepted already).
        ValueError when it can't be done here."""
        if not SD_EXE.exists():
            raise ValueError("there's no Stream Deck app on this PC to install it into")
        model, dev_id, *size = local()
        push(sd_install(name, (model, dev_id, *(size if other() else deck_size())), items, {}, folders=folders_opt()), name, len(items))

    def play(s):
        return sd_play(Path(s["path"]).resolve(), s["title"], s["mode"], s["fade"], s["fade_len"], s["volume"], s["output"])

    def to_put():
        """The sounds that have a key; none, or some of them gone: said, and []."""
        todo = [s for s in sounds if s["key"]]
        if not todo:
            messagebox.showinfo("Nothing to send", "Put sounds on keys first: pick them in the list and drag them onto a "
                                "key (or Picked sounds here), or Assign in sets.")
        missing = [str(s["path"]) for s in todo if not Path(s["path"]).is_file()]
        if missing:
            messagebox.showerror("Missing files", "These sounds no longer exist:\n" + "\n".join(missing[:20]))
        return [] if missing else todo

    def send_far(f, w):
        """The sounds that have a key, onto those keys of the linked computer: one proposal (more than 200 sounds: several, one
        after the other). What isn't put there (declined, changed meanwhile, off) is back on its keys here."""
        if not w:
            return status.config(text=f"Pick one of {f['peer']['name']}'s pages first (Refresh asks it again).")
        todo, size, ops, files = to_put(), deck_size(), [], []
        if not todo:
            return
        stored = {v: n for n, v in PEER_NEW.items()}
        try:
            for (c, r_), (kind, title, group) in sd_layout(todo, kinds(), *size).items():
                pos = f"{c},{r_}"
                if pos not in st["real"]:
                    sd_new_key(kind, title, [play(s) for s in group], *size)  # (can it be one?)
                ops.append({"op": "add", "page": w[1][1], "page_name": on_page.get(), "key": pos, "title": peer_name(title),
                            "files": list(range(len(files), len(files) + len(group))), "new": stored[kind], "swap": False,
                            "mark": (st["real"].get(pos) or {}).get("mark", ""), "play": [{
                                "title": peer_name(s["title"]), "mode": s["mode"], "fade": s["fade"], "fade_len": int(s["fade_len"]),
                                "volume": int(s["volume"])} for s in group]})
                files += [Path(s["path"]) for s in group]
            into = kept_v.get().strip() or sounds_name(files, 40) or f"{sound_name(files[0], 40)} and {len(files) - 1} more"
            parts = peer_batches("edit", {"profile": w[0], "ops": ops, "folder": link_safe_folder(into)}, files)
            for fs, sp in parts:
                peer_check_files("edit", peer_proposal("edit", sp, len(fs)), fs)
        except (ValueError, OSError) as e:  # nothing was sent
            return messagebox.showerror("Not sent", str(e))
        peer, seen = f["peer"], set()
        went, as_ = [(s, s["key"]) for s in todo], {pos: keys.pop(pos, None) for pos in {s["key"] for s in todo}}

        def batch(i):
            now = peer_now(f)
            if not now:
                return answered(i, False, f"{peer['name']} isn't linked any more")
            page.after(int(FAR_WAIT * 1000), lambda: i in seen or answered(i, False, f"{peer['name']} hasn't answered yet"))
            st["hub"]["send"](now, "edit", *parts[i], then=lambda ok: answered(i, ok))

        def answered(i, ok, why=""):
            if i in seen:  # (late: what it is there now)
                return ask(f)
            seen.add(i)
            if ok and i + 1 < len(parts):  # (that computer takes one at a time)
                return page.after(int(PEER_GAP * 1000) + 1000, lambda: batch(i + 1))
            why = why or st["hub"]["activity"].get(peer["id"], "")
            if not ok:
                left = {one(o["key"]) for _, sp in parts[i:] for o in sp["ops"]}
                st["owed"].append((f, w, [x for x in went if x[1] in left], {pos: c for pos, c in as_.items() if pos in left}))
                why += " - what wasn't put there is back on its keys here" + ("" if on_it(f, w) else ", once you look at that page again")
                show_page()
            status.config(text=why)
            ask(f, why)
        for s in todo:
            s["key"] = ""
        st["auto"] = []
        show()
        pick_key(cur.get())
        status.config(text=f"Sending {len(files)} sound(s) to {peer['name']} - how it goes shows here and in the Linked computers tab.")
        batch(0)

    def send_live(w):
        """The sounds that have a key, onto the page that's in Stream Deck: one change (one undo), sent at once."""
        todo = to_put()
        if not todo:
            return
        lb, size, got = w[0], deck_size(), []
        try:
            lay = sd_layout(todo, kinds(), *size)
        except ValueError as e:
            return messagebox.showerror("Mapping", str(e))
        look = {}

        def try_edit(p, pg=None):
            return look.setdefault(p, copy.deepcopy(deck["page"](p)) if pg is None else pg)
        try:
            if not ui_deck_lay(deck, try_edit, w, lay, play, size):
                return status.config(text="They're all on those keys already, so nothing was sent.")
        except ValueError as e:
            return messagebox.showerror("Mapping", str(e))
        if sd_running() and not messagebox.askyesno(
                "Close Stream Deck", "Stream Deck must close for a moment to take the keys (it rewrites its profiles when it "
                "exits).\nClose it now and reopen it after?"):
            return

        try:
            deck["change"](lambda edit: got.append(ui_deck_lay(deck, edit, w, lay, play, size)), f"{len(todo)} sound(s) put on {on_page.get()}")
        except ValueError as e:
            return messagebox.showerror("Mapping", str(e))
        for s in todo:
            keys.pop(s["key"], None)
            s["key"] = ""
        st["auto"] = []
        show()
        pick_key(cur.get())
        deck["save"](auto=True)
        status.config(text=f"{got[0]} sound(s) put on {on_page.get()} of {lb}. Stream Deck closes and reopens for a few seconds.")

    def send():
        if other():
            return send_far(other(), live())
        if live():
            return send_live(live())
        if not sounds:
            return messagebox.showinfo("Nothing to send", "Add some sounds first.")
        missing = [str(s["path"]) for s in sounds if not Path(s["path"]).is_file()]
        if missing:
            return messagebox.showerror("Missing files", "These sounds no longer exist:\n" + "\n".join(missing[:20]))
        save()
        model, dev_id, _, _ = local()
        name = k["profile"].get().strip() or "Soundboard"
        safe = "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in name)
        if direct.get() and SD_EXE.exists():
            try:
                writes = sd_install(name, (model, dev_id, *deck_size()), to_send(), keys, folders=folders_opt())
            except ValueError as e:
                return messagebox.showerror("Mapping", str(e))
            if sd_running() and not messagebox.askyesno(
                    "Close Stream Deck", "Stream Deck must close for a moment to add the profile "
                    "(it rewrites its profiles when it exits).\nClose it now and reopen it after?"):
                return
            return push(writes, name, len(sounds))
        try:
            out = sd_profile(SD_OUT / f"{safe}.streamDeckProfile", name, (model, dev_id, *deck_size()), to_send(), keys,
                             folders_opt())
        except ValueError as e:
            return messagebox.showerror("Mapping", str(e))
        except OSError as e:
            return messagebox.showerror("Profile", f"Couldn't write the profile:\n{e}")
        try:
            open_path(out)  # Stream Deck owns .streamDeckProfile: it opens its import prompt
            status.config(text=f"Sent {len(sounds)} sound(s) to Stream Deck - confirm the import there. File: {out}")
        except OSError:
            status.config(text=f"Stream Deck app not found. Profile saved: {out} (double-click it once installed)")

    for text, cmd, tip in (("Add files...", lambda: add(ui_pick_sounds(page, "Select sounds")), "Pick sound files"),
                           ("Add folder...", lambda: add(folder_sounds("Add every sound in folder")),
                            "Every sound file in a folder"),
                           ("Add Channel Mirror outputs", lambda: add(made) if made else messagebox.showinfo(
                               "No outputs yet", "Run the Channel Mirror tab first; the files it writes show up here."),
                            "The files the Channel Mirror tab wrote this session")):
        b = ttk.Button(adders, text=text, command=cmd)
        b.pack(side="left", padx=(0, 6))
        Tip(b, tip)
    for text, cmd in (("Preview", preview), ("Up", lambda: move(-1)), ("Down", lambda: move(1)),
                      ("Unassign", unassign), ("Remove", remove),
                      ("Clear all", lambda: (sounds.clear(), keys.clear(), show([])))):
        ttk.Button(tools, text=text, style="Tool.TButton", command=cmd).pack(side="left", padx=(0, 4))
    b = ttk.Button(lvl, text="Check levels...", style="Tool.TButton", command=check_levels)
    b.pack(side="left", padx=(0, 4))
    Tip(b, "Listen to the selected sounds (or all) and list how loud each one plays against your OBS levels; "
           "Tune in the list sets their volumes.")
    ttk.Combobox(lvl, textvariable=tune_v, values=list(SD_TUNE), state="readonly", width=34).pack(side="left", padx=4)
    ttk.Button(lvl, text="My OBS levels...", style="Tool.TButton",
               command=lambda: ui_obs_levels(page, cfg)).pack(side="left", padx=4)
    lvl2 = ttk.Frame(box)  # a second row, so these stay on screen in a narrow window
    lvl2.pack(fill="x", pady=(4, 0), after=lvl)
    ttk.Checkbutton(lvl2, text="Tune new sounds as they're added", variable=auto_tune).pack(side="left")
    b = ttk.Button(lvl2, text="Scale volume...", style="Tool.TButton", command=lambda: scale_volume())
    b.pack(side="left", padx=4)
    Tip(b, "Multiply the volume of the selected sounds (or all) by a percentage, keeping them in proportion.")

    def scale_volume():
        ss = [sounds[i] for i in picked()] or sounds
        if not ss:
            return messagebox.showinfo("Scale volume", "Add sounds first.")
        from tkinter import simpledialog
        pct = simpledialog.askinteger("Scale volume", f"Scale the volume of {len(ss)} sound(s) by what % ?\n"
                                      "(50 = half each volume setting, 150 = half as much again; 100 at most)",
                                      initialvalue=80, minvalue=1, maxvalue=400, parent=page)
        if pct:
            for s in ss:
                s["volume"] = max(0, min(100, round(int(s["volume"]) * pct / 100)))
            show()
            status.config(text=f"Scaled the volume of {len(ss)} sound(s) by {pct}%.")
    # one key per sound, in folders (instead of the key mapping)
    fold = ttk.Frame(box)
    fold_on = tk.BooleanVar(value=sc.get("folders", False))
    fper = tk.IntVar(value=sc.get("folder_per", 11))
    ftitle = tk.StringVar(value=sc.get("folder_title", "Sounds"))
    fplay = tk.StringVar(value=sc.get("folder_play", "Play / Stop"))
    ttk.Checkbutton(fold, text="One key per sound, in folders of", variable=fold_on).pack(side="left")
    ttk.Spinbox(fold, textvariable=fper, from_=1, to=99, width=4).pack(side="left", padx=4)
    ttk.Label(fold, text="named").pack(side="left")
    ttk.Entry(fold, textvariable=ftitle, width=10).pack(side="left", padx=4)
    for text, m in (("Play once", "Play / Stop"), ("Loop", "Loop / Stop"), ("As set", "as set")):
        ttk.Radiobutton(fold, text=text, variable=fplay, value=m).pack(side="left", padx=(6, 0))
    Tip(fold, "Every sound gets its own key inside a folder, in list order; when a folder is full the next one is "
              "made (name, name 2...). The folder keys fill the page. Off = keys as mapped on the grid.")
    for x in (fold_on, fper, ftitle):
        x.trace_add("write", lambda *_: draw())
    for text, cmd in (("Add folder...", folder_to_key), ("Add files...", files_to_key),
                      ("Picked sounds here", lambda: assign(picked(), cur.get()) if picked() else
                       messagebox.showinfo("Assign", "Select sounds in the list first.")),
                      ("Clear key", clear_key), ("Change key", change_key), ("Edit key...", edit_key)):
        n_ = len(kbtns.grid_slaves())  # three to a row: all six stay on screen in a small window
        b = ttk.Button(kbtns, text=text, style="Tool.TButton", command=cmd)
        b.grid(row=n_ // 3, column=n_ % 3, sticky="ew", padx=(0, 4), pady=(0, 4))
        if cmd == change_key:
            Tip(b, "The selected key that's in Stream Deck: stored as this Action, with this name. Its sounds, their settings "
                   "and its look stay.")
    kbtns.columnconfigure((0, 1, 2), weight=1)
    apply_btn.config(command=apply)
    send_btn = ttk.Button(runbar, text="Send to Stream Deck", style="Accent.TButton", command=send)
    send_btn.pack(side="left")
    direct = tk.BooleanVar(value=sc.get("direct", SD_EXE.exists()))
    direct_cb = ttk.Checkbutton(runbar, text="Install directly (no import prompt; restarts Stream Deck)", variable=direct,
                                state="normal" if SD_EXE.exists() else "disabled")
    kept_in, kept_v = ttk.Frame(runbar), tk.StringVar()
    ttk.Label(kept_in, text="Kept there in folder").pack(side="left")
    ttk.Entry(kept_in, textvariable=kept_v, width=16).pack(side="left", padx=(6, 0))
    Tip(kept_in, "The folder the files are kept in there (Incoming / Received). Empty: named after the sounds. They play on its "
                 "own output.")
    status.pack(side="left", fill="x", expand=True, padx=6)
    tree.bind("<<TreeviewSelect>>", on_pick)
    for ev in ("<ButtonRelease-1>", "<KeyRelease>"):  # picked by hand: they stay picked when a key is clicked
        tree.bind(ev, lambda e: st.update(auto=None), add="+")
    ui_keys(page, {"<Delete>": remove, "<Control-a>": lambda: tree.selection_set(tree.get_children()),
                   "<space>": preview})
    k["device"].trace_add("write", on_device)
    for x in (k["cols"], k["rows"]):
        x.trace_add("write", lambda *_: draw())
    kind_v.trace_add("write", key_changed)
    title_v.trace_add("write", key_changed)
    if "cols" not in sc or not was_dev:
        on_device()
    onto.trace_add("write", on_onto)
    on_page.trace_add("write", show_page)
    if deck:  # the page it was on; the first time, the connected deck's own
        on_page.set(sc.get("page", ""))
        was_on = next((x for x in there() if deck["folder"](x).name == sc.get("onto")), None)
        onto.set(was_on or (there() or [NEW])[0] if "onto" in sc and sc["onto"] or "onto" not in sc and
                 k["device"].get().startswith("This PC - [connected]") else NEW)
        deck["listeners"].append(lambda: show_page())
        page.bind("<Map>", lambda e: look())  # what Stream Deck changed while another page was looked at
    draw()
    save.add = add  # accepted files from the Link tab

    def put(items):
        """Sounds with their keys and playback settings (accepted from a linked computer) -> the sounds added."""
        new = [{"output": "", **x, "path": Path(x["path"])} for x in items]
        sounds.extend(new)
        show()
        return new
    save.put, save.sounds, save.install, save.picked = put, sounds, install, picked
    def link(hub):
        st["hub"] = hub
        hub["listeners"].append(linked)
        linked()
        shown = lambda: peer_now(other()) if page.winfo_viewable() and other() and other()["deck"] else None
        look_ = ui_follow(hub, shown, lambda: other()["deck"]["stamp"], lambda over: ask(other(), str(status.cget("text")), over))
        page.bind("<Map>", lambda e: page.after_idle(look_), add="+")  # what changed there while another page was looked at
    save.link = link
    save.view = {"grid": kgrid, "device": k["device"], "devices": lambda: [*devices, *far], "folder": kept_v, "saved": sc, "onto": onto, "page": on_page, "kind": kind_v, "title": title_v, "per": per,
                 "set_kind": set_kind_v, "settings": v, "profiles": profiles, "pages": names, "new": NEW,
                 "swap": lambda a, b: swap_keys(one(a), one(b))}
    save.name = lambda: k["profile"].get().strip()  # the profile name Send to Stream Deck would use
    save.device = lambda: st["local"]
    save.more = lambda: []  # more right-click entries for the sound list (Send to <linked PC>)
    return save
