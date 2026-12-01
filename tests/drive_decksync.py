"""Stream Decks across linked computers: every view of one says whose it is and what type, every tab that shows one can open
the linked computer's, and what's open follows the keys there by itself (the linked computer's window, the soundboard, What's
on it). The other way: this PC's own stamp changes with its keys (changed here, or by Stream Deck itself), not without. The
other computer is a stand-in answering over the real signed link (127.0.0.1)."""
import copy
import json
import os
import time
from tkinter import ttk

from harness import App, walk

ME, PEER, SECRET = "a" * 32, "b" * 32, "c" * 64
XL, MINI = "[connected] Stream Deck XL 8x4 (e.g. profile 'Stream')", "Stream Deck Mini 3x2 (e.g. profile 'Games for the weekend with everyone')"
app = App()
cm = app.cm
cm.PEER_WATCH = 0.3
KEY = lambda t: {"title": t, "kind": "Sound", "sounds": [f"{t}.wav"], "uuid": cm.SD_PLAY}
LISTING = {"name": "whatever it says", "stamp": "s1", "sets": True, "devices": [{"name": XL, "cols": 8, "rows": 4}, {
    "name": MINI.replace("Stream Deck Mini", "20GAI9901"), "cols": 3, "rows": 2}], "deck": [  # (an older one: Elgato's code)
        {"profile": "Stream", "device": XL, "grid": [8, 4], "pages": [{"name": "Page 1", "keys": {"0,0": KEY("Boom")}}]},
        {"profile": "Games", "device": MINI.replace("Stream Deck Mini", "20GAI9901"), "grid": [3, 2], "pages": [
            {"name": "Page 1", "keys": {}}]}], "vts": {}}
answers = {"browse": copy.deepcopy(LISTING)}
asked = []
there = cm.LinkServer(0, "00000000", app.tmp / "there", lambda info: None, name="Gaming PC", peers=lambda: {
    ME: (SECRET, time.time())}, ask=lambda kind, info: asked.append(kind) or copy.deepcopy(answers.get(kind, {})))
there.READ_CACHE, there.READS = 0, 1000
there.stamp = lambda pid: answers["browse"].get("stamp", "")
prof = app.tmp / "StreamDeck" / "ProfilesV3" / "Mine.sdProfile"
pg = prof / "Profiles" / "PAGE1" / "manifest.json"
pg.parent.mkdir(parents=True)
(prof / "manifest.json").write_text(json.dumps({"Name": "Mine", "Device": {"Model": "20GBA9901", "UUID": "@(1)[4057/128/AB]"}, "Pages": {
    "Current": "page1", "Default": "x", "Pages": ["page1"]}}))
snd = app.tmp / "mine.wav"
snd.write_bytes(b"RIFF")
pg.write_text(json.dumps({"Controllers": [{"Type": "Keypad", "Actions": {"0,0": cm.sd_play(snd, "Mine"), "4,2": cm.sd_stop_key()}}]}))
cm.sd_connected = lambda: set()
cfg = json.loads(cm.SETTINGS.read_text())
cfg["link"] = {"me": ME, "port": 0, "peers": [{"id": PEER, "name": "Gaming PC", "host": "127.0.0.1", "port": there.port,
                                               "secret": SECRET, "since": time.time()}]}
cfg["remote"] = {"deck": "Mine  (20GBA9901): Page 1"}  # the phone's Deck, kept from before types were named
cm.SETTINGS.write_text(json.dumps(cfg))
app.start()
deck, hub, HERE = app.api("editor"), app.api("link")["hub"], "This PC - Stream Deck MK.2 5x3"


def ok(*why):
    assert not app.errors and not app.boxes, (why, app.errors, app.boxes)


def texts(w, kind=ttk.LabelFrame):
    return [str(x.cget("text")) for x in walk(w) if isinstance(x, kind)]


def win(text):
    return next((w for w in app.windows() if text in w.title()), None)


def change(title, stamp, pos="1,0"):
    """Someone changes a key on the linked computer."""
    got = copy.deepcopy(answers["browse"])
    got["deck"][0]["pages"][0]["keys"][pos] = KEY(title)
    answers["browse"] = dict(got, stamp=stamp)


# 1. whose Stream Deck, of what type: on every tab that shows one, and in every list of them
assert deck["profiles"]() == ["Mine  (Stream Deck MK.2)"] and deck["called"](deck["profiles"]()[0]) == HERE, deck["profiles"]()
for tab in ("Stream Deck editor", "Key mover", "Import to folders", "VTube Studio backgrounds", "Stream Deck soundboard"):
    page = app.tab(tab)
    app.pump(0.1)
    assert any(HERE in t for t in texts(page)), (tab, texts(page))
    assert app.button("Open its Stream Deck...", page), tab
assert sum(HERE in t for t in texts(app.tab("Key mover"))) == 2  # each side says its own
V = app.api("soundboard").view
assert all(d.startswith("This PC - ") or "(linked computer)" in d for d in V["devices"]()), V["devices"]()
assert any("Stream Deck MK.2 5x3" in d for d in V["devices"]())
assert app.api("remote")["vars"]["deck"].get() == "Mine  (Stream Deck MK.2): Page 1"  # the choice kept from before
ok("names here")
print("each viewer says This PC and the type; each has Open its Stream Deck...; the phone's saved choice is kept")

# 2. the linked computer's window: named, and following what changes there (what's waiting to be sent stays, and is said)
app.button("Open its Stream Deck...", app.tab("Import to folders")).invoke()
assert app.wait(lambda: win("Gaming PC"), 15)
w = win("Gaming PC")
assert "All Stream Decks" in w.title() and "linked computer" in w.title(), w.title()
dev = next(c for c in walk(w) if isinstance(c, ttk.Combobox) and any("Stream Deck XL" in x for x in c.cget("values")))
assert list(dev.cget("values"))[1:] == [f"Gaming PC (linked computer) - {XL}", f"Gaming PC (linked computer) - {MINI}"], dev.cget("values")
assert any("Gaming PC (linked computer) - Stream Deck XL 8x4" in t for t in texts(w)) and any(HERE in t for t in texts(w)), texts(w)
dev.set(f"Gaming PC (linked computer) - {MINI}")
app.pump(0.1)
assert "Gaming PC (linked computer) - Stream Deck Mini 3x2" in w.title() and any("Gaming PC (linked computer) - Stream Deck Mini 3x2" in t for t in texts(w)), w.title()
dev.set(f"Gaming PC (linked computer) - {XL}")
app.pump(0.1)
key = lambda text: next((x for x in walk(w) if str(x.winfo_class()) == "Label" and str(x.cget("text")).startswith(text)), None)
assert key("Boom") and not key("Fresh")
change("Fresh", "s2")
assert app.wait(lambda: key("Fresh"), 15), (hub.get("deck"), asked)
assert dev.get() == f"Gaming PC (linked computer) - {XL}" and w.winfo_exists()
n = asked.count("browse")
app.pump(2)
assert asked.count("browse") == n, "asked again though nothing changed"
app.click(key("Boom"))
app.texts.append("Mine now")
app.button("Rename key...", w).invoke()
change("Louder", "s3", "0,0")
said = lambda: " ".join(texts(w, ttk.Label))
assert app.wait(lambda: "1,1" in said() and "changed there" in said(), 15), said()
assert any(str(b.cget("text")).startswith("Send 1 change") for b in walk(w) if isinstance(b, ttk.Button))
change("Other", "s4", "2,0")  # its Stream Deck unplugged there: the same one is still the one that's shown
answers["browse"] = json.loads(json.dumps(answers["browse"]).replace("[connected] ", ""))
assert app.wait(lambda: key("Other"), 15)
assert app.wait(lambda: dev.get() == f"Gaming PC (linked computer) - {XL.replace('[connected] ', '')}", 5), dev.get()
w.withdraw()  # out of sight: not asked; back: caught up
app.pump(0.6)
n = asked.count("browse")
change("Behind", "s4b", "2,1")
app.pump(1.5)
assert asked.count("browse") == n and not key("Behind")
w.deiconify()
assert app.wait(lambda: key("Behind"), 15)
w.destroy()
pr = next(p for p in hub["peers"]() if p["id"] == PEER)  # one that calls itself "This PC": never taken for this one
pr["name"] = "This PC"
hub["act"](pr, "named otherwise")
app.pump(0.5)
app.button("Open its Stream Deck...", app.tab("Key mover")).invoke()
assert app.wait(lambda: win("All Stream Decks"), 15)
w = win("All Stream Decks")
says = [w.title(), *texts(w), *(x for c in walk(w) if isinstance(c, ttk.Combobox) for x in c.cget("values"))]
assert HERE in says and [x for x in says if x.startswith("This PC - ")] == [HERE], says
assert any(x.startswith("This PC (linked computer) - Stream Deck XL") for x in says), says
w.destroy()
pr["name"], real_peers = "Gaming PC", hub["peers"]  # two that are called the same: told apart, as in every other list
hub["peers"] = lambda: [dict(pr, id="d" * 32), pr]
app.api("link")["tree"].selection_set(PEER)
app.button("Key mover with it", app.tab("Linked computers")).invoke()
assert app.wait(lambda: win("All Stream Decks"), 15)
assert "Gaming PC (linked computer) #2" in win("All Stream Decks").title(), win("All Stream Decks").title()
win("All Stream Decks").destroy()
hub["peers"] = real_peers
hub["act"](pr, "named again")
app.pump(0.5)
ok("window")
print("the linked computer's window: named by its PC and type, follows its keys, waiting changes kept and said")

# 3. the soundboard, on that computer's Stream Deck: follows it too, and stays on it; not when it isn't shown
page = app.tab("Stream Deck soundboard")
V["device"].set("Gaming PC (linked computer)")
assert app.wait(lambda: V["onto"].get() == "Stream", 15), V["device"].get()
assert f"Gaming PC (linked computer) - {MINI}" in V["devices"](), V["devices"]()
assert any("Gaming PC (linked computer) - Stream Deck XL 8x4" in t for t in texts(page)), texts(page)
V["device"].set(f"Gaming PC (linked computer) - {MINI}")  # (a long name)
app.pump(0.2)
assert V["profiles"]() == ["Games"], V["profiles"]()
one = next(d for d in V["devices"]() if "XL" in d)
V["device"].set(one)
app.pump(0.2)
change("Board", "s5", "3,0")
assert app.wait(lambda: str(V["grid"].tiles["3,0"].cget("text")).startswith("Board"), 15)
assert V["device"].get() == one and V["onto"].get() == "Stream" and V["page"].get() == "Page 1"
app.tab("Music player")
app.pump(0.5)
n = asked.count("browse")
change("Unseen", "s6", "4,0")
app.pump(2)
assert asked.count("browse") == n, "asked though nothing of it is shown"
app.tab("Stream Deck soundboard")
assert app.wait(lambda: str(V["grid"].tiles["4,0"].cget("text")).startswith("Unseen"), 15)
V["device"].set(next(d for d in V["devices"]() if "linked" not in d))
ok("soundboard")
print("the soundboard follows it while it's shown, and catches up when it's shown again")

# 4. What's on it: says whose, and follows
page, info = app.tab("Linked computers"), app.api("link")["info"]
app.api("link")["tree"].selection_set(PEER)
assert app.wait(lambda: any("Stream Deck Mini" in str(info["tree"].item(i, "values")[1]) for i in info["tree"].get_children()), 15)
assert "What's on Gaming PC (linked computer)" in texts(page), texts(page)
got = copy.deepcopy(answers["browse"])
got["deck"].append({"profile": "New one", "device": MINI, "grid": [3, 2], "pages": []})
answers["browse"] = dict(got, stamp="s7")
assert app.wait(lambda: any(str(info["tree"].item(i, "values")[1]) == "New one" for i in info["tree"].get_children()), 15)
ok("what's on it")
print("What's on it follows too")

# 5. an older one (no stamp), then one that went away: shown as it was read, nothing asked over and over, no error
answers["browse"].pop("stamp")
app.pump(1)
n = asked.count("browse")
app.pump(2)
assert asked.count("browse") <= n + 1, "an older one is asked over and over"
there.stop()
app.pump(1.5)
ok("older, gone")
print("an older one and one that went away ok")

# 6. the other way: this PC's stamp, for who looks at it. Changed here, undone, and changed by Stream Deck itself
stamp, O = lambda: hub["stamp"].get(PEER, ""), app.api("obs")
assert app.wait(stamp, 15)
a = stamp()
deck["change"](lambda edit: cm.sd_label(cm.sd_keypad(edit(pg))["0,0"], prefix="New "), "renamed")
assert app.wait(lambda: stamp() != a, 15)
b = stamp()
app.pump(1)
assert stamp() == b
deck["undo"]()
assert app.wait(lambda: stamp() == a, 15)  # the same keys: the same stamp
real = O["private"], O["may_see"]  # a key that plays what it may not see: what's changed about it isn't told by the stamp
O.update(private=lambda p, *x: True, may_see=lambda pid: False)
deck["change"](lambda edit: cm.sd_label(cm.sd_keypad(edit(pg))["0,0"], prefix="Hid "), "renamed, hidden")
assert app.wait(lambda: stamp() not in (a, b), 15)
hid = stamp()
deck["change"](lambda edit: cm.sd_label(cm.sd_keypad(edit(pg))["0,0"], prefix="Den "), "again, hidden")
app.pump(1.5)
assert stamp() == hid, "it can tell that a hidden key changed"
O.update(private=real[0], may_see=real[1])
deck["undo"](), deck["undo"]()
assert app.wait(lambda: stamp() == a, 15)
# what it may see changed, no key did: another stamp too (its open views read again). The real box, then what's private here
lk, st = app.api("link"), O["state"]
lk["tree"].selection_set(PEER)
app.pump(0.3)
O["private"] = lambda p, *x: True
lk["obs_allow"].invoke()
app.pump(1.5)
all_ = stamp()
lk["obs_allow"].invoke()
assert app.wait(lambda: stamp() != all_, 5), "not allowed any more: it goes on showing what it may not see"
lk["obs_allow"].invoke()
assert app.wait(lambda: stamp() == all_, 5), "allowed: it goes on showing (private)"
lk["obs_allow"].invoke()
O["private"], dirs = real[0], st.pop("rec_dirs", None)
app.pump(1.5)  # (each from where nothing is waiting to be looked at)
st["rec_dirs"] = []  # known where OBS records here (not the key's sound): its name is shown
assert app.wait(lambda: stamp() == all_, 5), "known what's private: it goes on showing (private)"
app.pump(1.5)
O["mark"]([snd])  # it's made from an OBS recording now
assert app.wait(lambda: stamp() != all_, 5), "it's private now: its name goes on being shown"
st["rec_dirs"] = dirs
d = json.loads(pg.read_text())
d["Controllers"][0]["Actions"]["1,0"] = cm.sd_play(snd, "By Stream Deck")
pg.write_text(json.dumps(d))
os.utime(pg, (time.time() + 5, time.time() + 5))
saving = deck["saving"]  # changed by Stream Deck while something is being sent to it: read once that's over
deck["saving"] = lambda: True
app.pump(1.5)
assert not deck["keys"](pg).get("1,0")
deck["saving"] = saving
assert app.wait(lambda: stamp() not in (a, b) and deck["keys"](pg).get("1,0"), 20), hub["stamp"]
assert not deck["pending"]() and len(a) == 16 and "Mine" not in a
new, peers, wrote = "e" * 32, hub["peers"], next(c.cell_contents for f in deck["listeners"] if f.__name__ == "keys_changed"
                                                 for c in f.__closure__ if isinstance(c.cell_contents, dict) and "soon" in c.cell_contents)
app.pump(1.5)
wrote["by"] = None  # one linked when none was: its stamp is there without a key changing
hub["peers"] = lambda: [*peers(), {"id": new, "name": "Laptop"}]
assert app.wait(lambda: hub["stamp"].get(new), 5), "linked after the start: not followed until a key changes"
hub["peers"] = peers
ok("this PC's stamp")
print("this PC's stamp: another for other keys, the same for the same ones, also when Stream Deck itself changed them")
app.close()
print("drive decksync ok")
