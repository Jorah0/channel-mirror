"""What's on a linked computer, in the main window's Linked computers tab: its Stream Decks and profiles, VTube Studio
models and backgrounds, OBS scenes and audio, and files, filtered by kind and by text; opening one opens its tool pointed
at it (the Stream Deck window shows only that deck's profiles). The other computer is a stand-in answering over the real
signed link (127.0.0.1). An older one without the new fields, odd answers, and one that won't show its OBS."""
import json
import time

from tkinter import ttk

from harness import App, walk

ME, PEER, SECRET = "a" * 32, "b" * 32, "c" * 64
KEY = {"title": "Boom", "kind": "Sound", "sounds": ["boom.wav"]}
LISTING = {"name": "Gaming PC", "devices": [
    {"name": "[connected] XL 8x4", "model": "XL", "cols": 8, "rows": 4, "connected": True},
    {"name": "Mini 3x2", "model": "Mini", "cols": 3, "rows": 2, "connected": False}], "deck": [
    {"profile": "Stream (XL)", "device": "[connected] XL 8x4", "grid": [8, 4], "pages": [{"name": "Page 1", "keys": {"0,0": KEY}}]},
    {"profile": "Games (Mini)", "device": "Mini 3x2", "grid": [3, 2], "pages": [{"name": "Page 1", "keys": {}}]}],
    "vts": {"models": ["Wolf", "Fox"], "model": "Wolf", "backgrounds": ["sky.png", "sea.png"]}}
OBS = {"scene": "Main", "scenes": ["Main", "BRB"], "items": [], "media": [], "inputs": [
    {"name": "Mic", "kind": "x", "muted": True, "volume": 80}]}
FILES = {"Screen recordings": [{"name": "clip.mp4", "size": 2_000_000, "token": "t"}], "OBS recordings": []}
answers = {"browse": LISTING, "library": FILES, "obs": {"ok": True, "result": OBS}}
app = App()
cm = app.cm
there = cm.LinkServer(0, "00000000", app.tmp / "there", lambda info: None, name="Gaming PC",
                      peers=lambda: {ME: (SECRET, time.time())}, ask=lambda kind, info: answers.get(kind, {}))
there.READ_CACHE = 0
there.READS = 1000
cfg = json.loads(cm.SETTINGS.read_text())
cfg["link"] = {"me": ME, "port": 0, "peers": [{"id": PEER, "name": "Gaming PC", "host": "127.0.0.1", "port": there.port,
                                               "secret": SECRET, "since": time.time()}]}
cm.SETTINGS.write_text(json.dumps(cfg))
app.start()
lk = app.api("link")
page = app.tab("Linked computers")
info = lk["info"]
tv = info["tree"]


def rows():
    return [tuple(map(str, tv.item(i, "values")[:2])) for i in tv.get_children()]


def names():
    return [n for _, n in rows()]


def look():
    info["look"](True)
    assert app.wait(lambda: not info["state"]["asking"], 15), info["note"].cget("text")
    app.pump(0.05)


def pick(name):
    tv.selection_set(next(i for i in tv.get_children() if str(tv.item(i, "values")[1]) == name))
    app.button("Open", page).invoke()


def win(text):
    return next((w for w in app.windows() if text in w.title()), None)


def ok(*why):
    assert not app.errors and not app.boxes, (why, app.errors, app.boxes)


# picked in the list: looked at by itself, everything it has shown (files only when asked for)
lk["tree"].selection_set(PEER)
assert app.wait(lambda: "Wolf" in names(), 15), (names(), info["note"].cget("text"))
got = rows()
assert ("Stream Decks", "[connected] XL 8x4") in got and ("Stream Decks", "Games (Mini)") in got, got
assert ("VTube Studio", "Fox") in got and ("VTube Studio", "sky.png") in got
assert ("OBS", "BRB") in got and ("OBS", "Mic") in got and not any(g == "Files" for g, _ in got), got
details = {str(tv.item(i, "values")[1]): tv.item(i, "values")[2] for i in tv.get_children()}
assert "Mini 3x2" in details["Games (Mini)"] and "plugged in" in details["[connected] XL 8x4"], details
assert "on air" in details["Main"] and "muted" in details["Mic"] and "picked there" in details["Wolf"], details
print("everything it has is shown:", len(got), "rows")
# filtered by kind, by text (name or details), both
info["kind"].set("VTube Studio")
assert {g for g, _ in rows()} == {"VTube Studio"} and len(rows()) == 4, rows()
info["query"].set("fox")
assert names() == ["Fox"]
info["kind"].set("Everything")
info["query"].set("mini")
assert names() == ["Mini 3x2", "Games (Mini)"], names()
info["query"].set("")
info["kind"].set("Files")
assert app.wait(lambda: names() == ["clip.mp4"], 15), (names(), info["note"].cget("text"))
info["kind"].set("Everything")
ok("filters")
print("filters ok (kind, text, files on request)")
# a Stream Deck: the window opens on that deck, only its profiles to pick from; the other deck can be picked there
pick("Mini 3x2")
assert app.wait(lambda: win("Gaming PC (linked computer)"), 15)
w = win("Gaming PC (linked computer)")
app.pump(0.1)
cbs = [c for c in walk(w) if isinstance(c, ttk.Combobox)]
dev = next(c for c in cbs if "Gaming PC (linked computer) - Mini 3x2" in c.cget("values"))
assert w.title() == "Gaming PC (linked computer) - Mini 3x2", w.title()  # whose, and what type
prof = next(c for c in cbs if "Games (Mini)" in c.cget("values"))
assert dev.get() == "Gaming PC (linked computer) - Mini 3x2" and list(prof.cget("values")) == ["Games (Mini)"] and prof.get() == "Games (Mini)"
dev.set("Gaming PC (linked computer) - [connected] XL 8x4")
app.pump(0.05)
assert list(prof.cget("values")) == ["Stream (XL)"] and prof.get() == "Stream (XL)", prof.cget("values")
dev.set(dev.cget("values")[0])
app.pump(0.05)
assert list(prof.cget("values")) == ["Stream (XL)", "Games (Mini)"], prof.cget("values")
w.destroy()
pick("Stream (XL)")  # a profile: opened on it
assert app.wait(lambda: win("Gaming PC (linked computer)"), 15)
w = win("Gaming PC (linked computer)")
assert any(isinstance(c, ttk.Combobox) and c.get() == "Stream (XL)" for c in walk(w))
w.destroy()
pick("Fox")  # a model: its VTube Studio, that model picked
assert app.wait(lambda: win("VTube Studio (linked computer)"), 15)
w = win("VTube Studio (linked computer)")
assert any(isinstance(c, ttk.Combobox) and c.get() == "Fox" for c in walk(w))
w.destroy()
ok("open")
pick("BRB")  # OBS: the OBS page, controlling that computer's
assert app.wait(lambda: app.nb.tab(app.nb.select(), "text") == "OBS" and app.api("obs")["state"]["peer"], 10)
app.api("obs")["control"](None)
page = app.tab("Linked computers")
print("open: a deck (its profiles only), a profile, a model, OBS ok")

# it won't show its OBS (not ticked there): said, the rest is shown. An older Channel Mirror (no deck per profile), and
# an answer that isn't what it should be: shown as far as it goes, never an error
answers["obs"] = {"ok": False, "error": "That computer may not control OBS here"}
look()
assert "Wolf" in names() and "BRB" not in names() and "may not control OBS" in info["note"].cget("text")
old = json.loads(json.dumps(LISTING))
for p in old["deck"]:
    del p["device"]
answers["browse"] = old
look()
pick("Mini 3x2")
assert app.wait(lambda: win("Gaming PC (linked computer)"), 15)
w = win("Gaming PC (linked computer)")
app.pump(0.1)
assert any(isinstance(c, ttk.Combobox) and list(c.cget("values")) == ["Stream (XL)", "Games (Mini)"] for c in walk(w))
w.destroy()
for odd in ({}, {"devices": "x", "deck": [1, {"profile": 5, "pages": "no"}], "vts": [], "name": None},
            {"devices": [{}, None, {"name": "bad\nname\x00" + "n" * 500}], "deck": None, "vts": {"models": "Wolf"}}):
    answers["browse"] = odd
    look()
    ok("odd", odd)
    assert all(len(n) <= 200 and "\n" not in n for n in names()), names()
there.stop()
look()
assert "Couldn't" in info["note"].cget("text"), info["note"].cget("text")
ok("offline")
print("OBS not allowed, older computer, odd answers, offline ok")
app.close()
print("drive linkinfo ok")
