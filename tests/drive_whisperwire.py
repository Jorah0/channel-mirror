"""The Transcribe tab with a speech model chosen in Denwright (CM_WHISPER_MODEL), in the main window: each case is the
whole app in its own process (the environment is read as the app starts). Covers: the model it was started with is
shown, said and used; the settings file keeps the user's own (while open, after another setting changed, closed); a
model picked in the tab counts from then on and is kept as always; a name that isn't in the list is ignored. No speech
recognition runs and no model is downloaded (both are stand-ins here).
Usage: python -u drive_whisperwire.py <repo>"""
import json
import os
import subprocess
import sys
from tkinter import ttk

from harness import REPO, App, cm, walk
import cmlib.tab_transcribe as T

case = os.environ.pop("CM_WIRE_CASE", "")


def child():
    """One case, in the app."""
    had, want = json.loads(os.environ.pop("CM_WIRE_HAD")), os.environ.pop("CM_WIRE_WANT")
    app = App({"transcribe": had} if had else {})
    used, cfg, real = [], {}, cm.transcribe_tab

    def keep(page, c):
        cfg.update(all=c)
        app.apis["transcribe"] = real(page, c)
        return app.apis["transcribe"]
    cm.transcribe_tab = keep
    T.whisper_ok = lambda *a: True
    T.model_ready = lambda *a: True
    T.transcribe = lambda src, model, *a, **k: used.append(model.name) or [(0.0, 1.0, "hello")]
    app.start()
    page, api = app.tab("Transcribe"), app.api("transcribe")
    v = api["vars"]
    box = next(w for w in walk(page) if isinstance(w, ttk.Combobox) and tuple(w.cget("values")) == tuple(cm.WHISPER_MODELS))

    def said():
        return any("chosen in Denwright" in str(w.cget("text")) for w in walk(page) if isinstance(w, ttk.Label))

    def kept(model):
        cm.settings_put(**cfg["all"])  # (what the main window writes)
        got = json.loads(cm.SETTINGS.read_text())["transcribe"]
        assert got.get("model") == model, f"kept {got.get('model')!r}, not {model!r}"
        return got

    assert box.get() == want and said() == (case != "ignored"), (box.get(), said())
    v["gpu"].set(False)  # any other setting changed: all of them are written
    assert kept(had.get("model") if case != "ignored" else want)["gpu"] is False
    if case.startswith("picked"):
        want = "tiny" if case == "picked" else want  # (picked same: the one Denwright chose, by hand)
        box.set(want)
        app.pump(0.1)
        assert not said()
        kept(want)
    clip = app.tmp / "clip.wav"
    clip.write_bytes(b"")
    api["add"]([clip])
    app.button("Start", page).invoke()
    assert app.wait(lambda: not api["state"]["busy"], 20) and used == [f"ggml-{want}.bin"], used
    saved = app.close()["transcribe"].get("model")
    assert saved == (had.get("model") if case == "wired" else want), f"saved {saved!r}"
    print("case ok")


def run(name, wire, want, **had):
    env = {k: x for k, x in os.environ.items() if k != "CM_WHISPER_MODEL"} | ({} if wire is None else {
        "CM_WHISPER_MODEL": wire})
    p = subprocess.run([sys.executable, "-u", __file__, REPO], capture_output=True, text=True, timeout=150, env={
        **env, "CM_WIRE_CASE": name, "CM_WIRE_WANT": want, "CM_WIRE_HAD": json.dumps(had)})
    assert p.returncode == 0 and "case ok" in p.stdout, f"{name} {wire!r}: {p.stdout}\n{p.stderr}"


if case:
    child()
else:
    run("wired", "base.en", "base.en", model="medium")
    run("wired", "base.en", "base.en")
    print("wired: shown, said and used; the settings keep the user's own model (or none)")
    run("picked", "base.en", "base.en", model="medium")
    run("picked same", "base.en", "base.en", model="medium")
    print("wired, then a model picked in the tab: that one, kept as always")
    for bad in (None, "", "BASE", "large-v9", "../tiny"):
        run("ignored", bad, "medium", model="medium")
    run("ignored", "large-v9", cm.WHISPER_DEFAULT)
    print("no model, or one that isn't in the list: as always")
    print("drive whisperwire ok")
