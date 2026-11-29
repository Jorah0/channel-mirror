"""Backgrounds from a linked computer, in the main window: sent over the real signed link (127.0.0.1) to a synthetic
VTube Studio + Stream Deck profile (temp only). Not ticked: Accept first. Ticked (May put backgrounds into VTube
Studio): straight in. Either way a window asks where to bind them: an existing randomizer, a folder, a new one of
either. Nothing closes before Bind; refused with nothing changed (a key that does something else, a full folder, a key
that changed since, VTube Studio that won't close); more arriving joins the window; Not now; the limits; the tick
saved, taken back; a PC without VTube Studio, and (a second run) without a Stream Deck."""
import copy
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from tkinter import ttk

from harness import App, walk

NO_DECK = os.environ.get("CM_ROUTE_NO_DECK") == "1"
ME, PEER, SECRET = "a" * 32, "b" * 32, "c" * 64
results = []
app = App()
cm = app.cm
sender = cm.LinkServer(0, "00000000", app.tmp / "sender", lambda info: None, name="Gaming PC",
                       peers=lambda: {ME: (SECRET, time.time())},
                       ask=lambda kind, info: results.append((kind, info)) or {})
cfg = json.loads(cm.SETTINGS.read_text())
cfg["link"] = {"me": ME, "port": 0, "peers": [{"id": PEER, "name": "Gaming PC", "host": "127.0.0.1",
                                               "port": sender.port, "secret": SECRET, "since": time.time()}]}
cm.SETTINGS.write_text(json.dumps(cfg))
asked, answers = [], []
cm.ui_proposal = lambda parent, title, lines: (asked.append((title, lines)), answers.pop(0) if answers else True)[1]
running, on_close = [False], []  # VTube Studio "running"; on_close: run once while it's being closed


def vts_running():
    if on_close and any("taskkill" in str(x) for x in app.launched):
        on_close.pop(0)()
    return running[0]


cm.vts_running = vts_running
vts = app.tmp / "VTS" / "StreamingAssets"
(vts / "Backgrounds").mkdir(parents=True)
model = {}
for m in ("Wolf", "Fox"):
    model[m] = vts / "Live2DModels" / m / f"{m}.vtube.json"
    model[m].parent.mkdir(parents=True)
    model[m].write_text(json.dumps({"Version": 1, "Name": m, "ModelID": m[0].lower() * 32, "Hotkeys": []}))
(vts / "Config").mkdir()
(vts / "Config" / "model_history.json").write_text(json.dumps({
    "HistoryMainModels": [{"ModelFilePath": str(model["Wolf"])}]}))
cm.VTS_ASSETS = vts
sd = app.tmp / "SD"
prof = sd / "ProfilesV3" / "P.sdProfile"
pg = prof / "Profiles" / "PAGE1" / "manifest.json"
snd = cm.sd_play("C:/x.wav", "Boom")
fold, fid, fpage, _ = cm.sd_folder("Scenes", [cm.sd_stop_key()], 4, 2)
fpg = prof / "Profiles" / fid.upper() / "manifest.json"
rnd = cm.sd_wrap("Random Action", "Bgs", [snd])
rnd["Actions"].append({"Actions": []})  # the way Stream Deck itself often leaves it
KEYS = {"0,0": cm.sd_stop_key(), "1,0": fold, "2,0": rnd}
if not NO_DECK:
    for f, d in ((prof / "manifest.json", {"Device": {"Model": "m", "UUID": "dev"}, "Name": "Deck", "Pages": {
            "Current": "page1", "Default": "x", "Pages": ["page1"]}}),
                 (pg, {"Controllers": [{"Type": "Keypad", "Actions": KEYS}]}), (fpg, fpage)):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d))
    cm.sd_devices = lambda *a, **k: {"x": ("m", "dev", 4, 2)}
else:
    sd.mkdir(parents=True)
cm.SD_DIR = sd
cm.sd_connected = lambda: set()


def push(writes, folders, *a, **k):
    """What Stream Deck would be given, written into the synthetic profile."""
    app.sent.append(dict(writes))
    for f, d in writes.items():
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        Path(f).write_bytes(d if isinstance(d, bytes) else json.dumps(d).encode())
    return "backup.zip"


cm.sd_push = push
app.start()
t, deck, lk = app.api("vts"), app.api("editor"), app.api("link")
assert app.wait(lambda: lk["state"]["server"], 15), lk["status"]()
src = app.tmp / "sent"
src.mkdir()


def pic(name, data=b""):
    f = src / f"{name}.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n" + (data or name.encode()))
    return f


def send(*files, spec=None):
    """What the other computer does: its files and proposal over the link; the answer it got: (ok, note)."""
    box, n = {}, len(results)

    def go():
        try:
            cm.peer_send({"id": ME, "name": "this PC", "host": "127.0.0.1", "secret": SECRET,
                          "port": lk["state"]["server"].port}, PEER, files, "vts", spec or {})
        except Exception as e:
            box["e"] = e
    th = threading.Thread(target=go, daemon=True)
    th.start()
    assert app.wait(lambda: not th.is_alive(), 20) and "e" not in box, box
    assert app.wait(lambda: any(k == "result" for k, _ in results[n:]), 20), (app.errors, lk["status"]())
    r = next(i for k, i in results[n:] if k == "result")
    return r["ok"], r["note"]


def wins():
    return [w for w in app.windows() if "backgrounds be bound" in w.title()]


def there():
    return sorted(q.name for q in (vts / "Backgrounds").iterdir())


def hotkeys(m):
    return [h["File"] for h in json.loads(model[m].read_text(encoding="utf-8"))["Hotkeys"]]


def closed():
    return [x for x in app.launched if "taskkill" in str(x)]


def texts():
    return " | ".join(str(w.cget("text")) for win in wins() for w in walk(win) if isinstance(w, ttk.Label))


def key(pos):
    app.click(t["ask"]["grid"].tiles[pos])


def press(text):
    app.button(text, wins()[0]).invoke()
    app.pump(0.1)


def titles(acts):
    return [cm.sd_title(a) for a in acts]


def in_rnd():
    return titles(deck["keys"](pg)["2,0"]["Actions"][0]["Actions"])


def in_folder(p=fpg):
    k = deck["keys"](p)
    return titles(k[x] for x in sorted(k, key=cm.sd_order) if k[x]["UUID"] != cm.SD_PARENT)


def settled():
    return app.wait(lambda: not deck["saving"](), 10) and app.pump(0.1) is None


def ok(*why):
    assert not app.errors and not app.boxes, (why, app.errors, app.boxes)


def clear_list():
    app.button("Clear", app.tab("VTube Studio backgrounds")).invoke()


peers = app.tab("Linked computers")
lk["tree"].selection_set(PEER)
app.pump(0.1)
tick = next(c for c in walk(peers) if isinstance(c, ttk.Checkbutton)
            and "backgrounds into VTube Studio" in str(c.cget("text")))
assert not tick.instate(["selected"]), "off unless turned on"

if NO_DECK:  # a second run of this file: a PC with no Stream Deck - they still go in, there's nothing to bind them to
    assert deck is None
    tick.invoke()
    assert send(pic("Lone"))[0] and there() == ["Lone.png"] and not wins() and not asked, (there(), asked)
    assert [f.name for f in t["files"]] == ["Lone.png"]
    ok("no deck")
    # accepted with "set them up there": there's no key to ask about, so the hotkeys are made (as the prompt says)
    app.tab("Linked computers")
    tick.invoke()
    clear_list()
    running[0] = True
    on_close.append(lambda: running.__setitem__(0, False))
    good, said = send(pic("Solo"), spec={"model": "Fox", "hotkeys": True})
    lines = " ".join(asked[-1][1])
    assert good and len(asked) == 1 and hotkeys("Fox") == ["Solo"] and not hotkeys("Wolf") and not wins(), said
    assert closed() and "Solo.png" in there() and len(list(cm.vts_backups().glob("Fox *"))) == 1
    assert "no Stream Deck" in lines and "'Fox'" in lines and "reopened" in lines, lines
    ok("no deck, set up")
    sender.stop()
    app.close()
    print("no Stream Deck ok")
    sys.exit(0)

# the other computer can't mark its own proposal as one to take unasked
for bad in ({"direct": True}, {"bg": True}):
    try:
        cm.peer_proposal("vts", bad, 0)
        raise AssertionError(f"accepted {bad}")
    except ValueError:
        pass

# 1. not ticked: Accept first. Declined: nothing in VTube Studio, no window. Accepted: in, then the window
answers.append(False)
assert send(pic("No"))[0] is False and not there() and not wins() and len(asked) == 1
assert any("asks where to bind" in x for x in asked[0][1]), asked[0][1]
assert send(pic("Beach"))[0] and len(asked) == 2 and there() == ["Beach.png"] and len(wins()) == 1, (there(), wins())
assert "Beach" in texts() and "Gaming PC" in texts(), texts()
press("Not now")
assert not wins() and there() == ["Beach.png"] and [f.name for f in t["files"]] == ["Beach.png"]
assert not app.launched and not deck["pending"]() and not hotkeys("Wolf")
clear_list()
ok("not ticked")
print("not ticked: Accept first, then the window; Not now keeps them ok")
# the same with "set them up there": accepted, then asked where to bind - no key picked, nothing closed by itself
running[0], keys0 = True, copy.deepcopy(deck["keys"](pg))
good, said = send(pic("Asked"), spec={"model": "Fox", "apply": True, "hotkeys": True})
lines = " ".join(asked[2][1])
assert good and len(asked) == 3 and len(wins()) == 1 and "Asked" in texts() and "Asked.png" in there(), (said, there())
assert t["ask"]["vars"]["model"].get() == "Fox" and not hotkeys("Fox") and not closed(), app.launched
assert deck["keys"](pg) == keys0 and not deck["pending"]() and not app.sent and not t["picks"]
assert "asks where to bind" in lines and "'Fox'" in lines and "before Bind" in lines and "reopen" not in lines, lines
press("Not now")
assert not wins() and not hotkeys("Fox") and not closed() and [f.name for f in t["files"]] == ["Asked.png"]
# bound from there: only now is it closed (backed up) and the hotkey made; one undo takes the key back
app.pump(1.1)  # (received files are kept by the second: this one comes in under its own name)
good, said = send(src / "Asked.png", spec={"hotkeys": True})  # no model named: the one picked here
assert good and len(asked) == 4 and len(wins()) == 1 and there().count("Asked.png") == 1
on_close.append(lambda: running.__setitem__(0, False))
key("2,0")
press("Bind")
assert settled() and not wins() and closed() and hotkeys("Fox") == ["Asked"] and in_rnd() == ["Boom", "Asked"], in_rnd()
deck["undo"]()
deck["save"](auto=True)
assert settled() and in_rnd() == ["Boom"]
(vts / "Backgrounds" / "Asked.png").unlink()  # (back to how it was, for what follows)
model["Fox"].write_text(json.dumps({"Version": 1, "Name": "Fox", "ModelID": "f" * 32, "Hotkeys": []}))
for q in cm.vts_backups().glob("Fox *"):
    q.unlink()
app.launched.clear()
app.sent.clear()
asked[2:] = []
t["vars"]["model"].set("Wolf")
running[0] = False
clear_list()
ok("set them up there")
print("set them up there: Accept, then the same window; nothing closed or picked before Bind ok")

# 2. ticked (kept at once in the settings): straight in, nothing closed or switched, whatever the sender asked for
app.tab("Linked computers")
tick.invoke()
assert json.loads(cm.SETTINGS.read_text())["link"]["peers"][0]["bg"] is True
running[0] = True
good, said = send(pic("Room"), spec={"model": "Fox", "apply": True, "hotkeys": True})
assert good and "VTube Studio" in said, said
assert len(asked) == 2 and there() == ["Beach.png", "Room.png"] and len(wins()) == 1  # not asked
assert app.nb.tab(app.nb.select(), "text") == "Linked computers" and t["vars"]["model"].get() == "Wolf"
assert t["ask"]["vars"]["model"].get() == "Fox" and not closed() and not hotkeys("Fox")
# a different picture with a name that's taken: kept apart; it joins the window that's open
assert send(pic("Beach", b"another beach"))[0] and len(wins()) == 1
assert there() == ["Beach (2).png", "Beach.png", "Room.png"] and "Room" in texts() and "Beach (2)" in texts()
print("ticked: straight into VTube Studio, one window, nothing closed ok")

# the same background twice before it's bound: one name, one key - and neither copy stays in the list after (below)
app.pump(1.1)  # (received files are kept by the second: this one comes in under its own name)
assert send(pic("Room"))[0] and len(wins()) == 1 and there() == ["Beach (2).png", "Beach.png", "Room.png"], there()
# an empty proposal says nothing went in: it's asked about, as without the tick
n = len(asked)
answers.append(False)
assert send(spec={"model": "Fox"})[0] is False and len(asked) == n + 1
print("sent twice, sent empty ok")

# 3. a key that does something else is refused; the randomizer takes them (VTube Studio closed, backed up, reopened)
key("0,0")
assert t["ask"]["state"]["key"] is None and "something else" in texts(), texts()
key("2,0")
assert "Bgs" in texts(), texts()
late = []
on_close.append(lambda: (running.__setitem__(0, False), t["receive"]([pic("Late")], "Gaming PC"), late.append(1)))
press("Bind")
assert settled()
ok("bind")
assert late and closed() and any("steam://" in str(x) for x in app.launched), app.launched
assert hotkeys("Fox") == ["Room", "Beach (2)"] and not hotkeys("Wolf")
assert len(list(cm.vts_backups().glob("Fox *"))) == 1  # backed up first
assert in_rnd() == ["Boom", "Room", "Beach (2)"], in_rnd()  # what it had stays first
acts = deck["keys"](pg)["2,0"]["Actions"]
assert acts[1] == {"Actions": []} and acts[0]["Actions"][1]["Settings"]["modelId"] == "f" * 32
assert app.sent and list(app.sent[-1]) == [pg] and not deck["pending"](), app.sent  # sent to Stream Deck
assert len(wins()) == 1 and "Late" in texts() and "Room" not in texts()  # what came meanwhile is asked about next
assert [f.name for f in t["files"]] == ["Late.png"]
deck["undo"]()
assert in_rnd() == ["Boom"]  # one undo
deck["save"](auto=True)
assert settled()
print("bound to an existing randomizer, one undo; what arrived meanwhile waits ok")

# 4. a folder takes them on its free keys
app.launched.clear()
key("1,0")
t["ask"]["vars"]["model"].set("Wolf")
press("Bind")
assert settled() and not wins() and in_folder() == ["STOP", "Late"] and hotkeys("Wolf") == ["Late"], in_folder()
assert not closed()  # it wasn't running
ok("folder")
# sent again: VTube Studio open, but nothing new to write - it's left open, and nothing is added twice
running[0] = True
assert send(src / "Late.png")[0] and len(wins()) == 1 and there().count("Late.png") == 1
t["ask"]["vars"]["model"].set("Wolf")
key("1,0")
press("Bind")
assert settled() and not wins() and not closed() and in_folder() == ["STOP", "Late"] and hotkeys("Wolf") == ["Late"]
ok("again")
print("bound to a folder; sent again: nothing twice, VTube Studio left open ok")

# 5. more than fit: refused before anything closes. Then an empty key: new folders, as many as they need
assert send(*[pic(f"M{i}") for i in range(9)])[0]
before = copy.deepcopy(deck["page"](fpg))
t["ask"]["vars"]["model"].set("Wolf")
key("1,0")
press("Bind")
assert len(wins()) == 1 and "free key" in texts() and not closed() and hotkeys("Wolf") == ["Late"], texts()
assert deck["page"](fpg) == before and not deck["pending"]()
# the key changed since it was picked (its randomizer is gone): never quietly something else on it
key("2,0")
deck["change"](lambda edit: cm.sd_keypad(edit(pg)).pop("2,0"), "gone")
press("Bind")
assert len(wins()) == 1 and "changed since" in texts() and "2,0" not in deck["keys"](pg) and not closed(), texts()
deck["undo"]()
# VTube Studio won't close: nothing written, nothing bound, the window stays
key("3,0")
real_sleep, time.sleep = time.sleep, lambda s: None
press("Bind")
time.sleep = real_sleep
assert len(wins()) == 1 and "didn't close" in texts() and hotkeys("Wolf") == ["Late"], texts()
assert "3,0" not in deck["keys"](pg) and t["ask"]["state"]["busy"] is False
running[0] = False
t["ask"]["vars"]["title"].set("Sets")
press("Bind")
assert settled() and not wins(), texts()
k = deck["keys"](pg)
assert titles([k["3,0"], k["0,1"]]) == ["Sets", "Sets 2"], k.keys()
pid = k["3,0"]["Settings"]["ProfileUUID"].upper()
assert in_folder(prof / "Profiles" / pid / "manifest.json") == [f"M{i}" for i in range(7)]
assert hotkeys("Wolf") == ["Late"] + [f"M{i}" for i in range(9)]
ok("new folders")
# and a new randomizer, named
assert send(pic("Sky"), pic("Sea"))[0]
key("1,1")
t["ask"]["vars"]["new"].set("random")
t["ask"]["vars"]["title"].set("Any")
press("Bind")
assert settled() and not wins(), texts()
k = deck["keys"](pg)["1,1"]
assert cm.sd_title(k) == "Any" and titles(cm.sd_random_list(k)) == ["Sky", "Sea"], k
ok("new randomizer")
print("refused with nothing changed (full folder, changed key, won't close); new folders, new randomizer ok")

# 6. limits on what comes unasked: too much still waiting here = asked again; too little disk = refused, said there
room, n = cm.VTS_ROOM, len(asked)
cm.VTS_ROOM = (1, room[1])
assert send(pic("W1"))[0] and len(asked) == n and send(pic("W2"))[0] and len(asked) == n + 1
cm.VTS_ROOM = (room[0], 10)
assert send(pic("W3"))[0] and len(asked) == n + 2
cm.VTS_ROOM = room
real_usage = shutil.disk_usage
shutil.disk_usage = lambda p: type("U", (), {"free": 1024 ** 3})() if Path(p) == vts else real_usage(p)
good, said = send(pic("Big"))
shutil.disk_usage = real_usage
assert good is False and "disk" in said and "Big.png" not in there(), said
assert not list(cm.LINK_INBOX.rglob("Big.png")) and not any(f.name == "Big.png" for f in t["files"])  # not kept either
press("Not now")
clear_list()
# no VTube Studio on this PC: unasked, the sender is told and nothing is kept. Accepted, they wait in the tab's list
t["vars"]["assets"].set("")
good, said = send(pic("Nowhere"))
assert good is False and "VTube Studio" in said and not wins() and not t["files"], said
assert not list(cm.LINK_INBOX.rglob("Nowhere.png"))
app.tab("Linked computers")
tick.invoke()
good, said = send(pic("Listed"))
assert good and not wins() and [f.name for f in t["files"]] == ["Listed.png"], said
good, said = send(pic("Placed"), spec={"apply": True})  # (put them in now: that can't be done, and is said)
assert good is False and "VTube Studio" in said and not wins(), said
good, said = send(pic("Unset"), spec={"hotkeys": True})  # (nor set up)
assert good is False and "VTube Studio" in said and not wins() and "will fail" in " ".join(asked[-1][1]), (said, asked[-1])
app.tab("Linked computers")
tick.invoke()
t["vars"]["assets"].set(str(vts))
clear_list()
ok("limits")
# ticked off again: asked again
app.tab("Linked computers")
n = len(asked)
tick.invoke()
assert send(pic("Off"))[0] and len(asked) == n + 1
press("Not now")
assert json.loads(cm.SETTINGS.read_text())["link"]["peers"][0]["bg"] is False
ok("off")
print("limits, no VTube Studio, taken back ok")

# what this PC sends: an answer that's there before the send itself is done (a ticked computer answers at once) stays
# shown; not answered yet: waiting
hub, real_send, quick = lk["hub"], cm.peer_send, [True]


def peer_send(peer, me, files, target, spec, **k):
    real_send(peer, me, files, target, spec, **k)
    if quick[0]:
        cm.peer_result({"id": ME, "name": "this PC", "host": "127.0.0.1", "secret": SECRET,
                        "port": lk["state"]["server"].port}, PEER, k["batch"], True, "they're in its VTube Studio")
        end = time.time() + 10
        while "accepted" not in hub["activity"].get(PEER, "") and time.time() < end:
            time.sleep(0.02)
    done.set()


cm.peer_send = peer_send
for quick[0], want in ((True, "accepted on Gaming PC"), (False, "waiting for someone to accept it on Gaming PC")):
    done = threading.Event()
    hub["send"](hub["peers"]()[0], "vts", [pic(f"Out{quick[0]}")], {})
    assert app.wait(done.is_set, 20), hub["activity"]
    app.pump(0.5)  # (the send's own callback has run by now)
    assert want in hub["activity"][PEER], hub["activity"]
cm.peer_send = real_send
ok("answer before sent")
print("an answer that comes before the send is done stays shown ok")

sender.stop()
app.yes.append(False)
app.close()
r = subprocess.run([sys.executable, "-u", __file__], env={**os.environ, "CM_ROUTE_NO_DECK": "1"}, capture_output=True,
                   text=True, timeout=120)
assert r.returncode == 0 and "no Stream Deck ok" in r.stdout, r.stdout + r.stderr
print("drive route ok")
