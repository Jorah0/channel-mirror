"""Channel Mirror outputs onto Stream Deck keys, in the main window: Run with the tick on asks which key gets the files it
wrote - on this PC's Stream Decks or a linked computer's (a stand-in, over the real signed link on 127.0.0.1) - and adds
them to a randomizer, Multi Action, folder, sound key or empty key with the settings of the sounds there. A video's sound
goes on as a wav. The other way round: what a linked computer adds here is asked about (Accept), or goes straight on when
it's ticked for it; only adding, never over a key that changed. And a second run: a PC without a Stream Deck of its own."""
import copy
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from tkinter import ttk

from harness import App, REPO, walk

NO_DECK = os.environ.get("CM_KEYS_NO_DECK") == "1"
ME, PEER, SECRET = "a" * 32, "b" * 32, "c" * 64
app = App()
cm = app.cm
batches, results, browse = [], [], {}


def stand_in(name):
    """The other computer: answers what it's asked, keeps what it's sent."""
    s = cm.LinkServer(0, "00000000", app.tmp / name, batches.append, name="Gaming PC",
                      peers=lambda: {ME: (SECRET, time.time())},
                      ask=lambda kind, info: results.append((kind, info)) or (browse if kind == "browse" else {}))
    s.READ_CACHE, s.READS = 0, 1000
    return s


there = stand_in("there")
cfg = json.loads(cm.SETTINGS.read_text())
cfg["link"] = {"me": ME, "port": 0, "peers": [{"id": PEER, "name": "Gaming PC", "host": "127.0.0.1", "port": there.port,
                                               "secret": SECRET, "since": time.time()}]}
cfg["out_dir"] = str(app.tmp / "outs")
cfg["sources"], cfg["targets"] = ["Auto (loudest)"], ["both"]
cm.SETTINGS.write_text(json.dumps(cfg))
asked, answers, held = [], [], []
cm.ui_proposal = lambda parent, title, lines: (asked.append((title, lines)), answers.pop(0) if answers else True)[1]
real_put = cm.ui_put_sounds
cm.ui_put_sounds = lambda *a, **k: held.append(real_put(*a, **k)) or held[-1]
listened, slow = [], [0.0]


def listen(path, most=None):  # what a clip is, by its name here (the real one is checked by the selftest)
    listened.append(Path(path).name)
    time.sleep(slow[0])
    if not Path(path).is_file():
        raise OSError("not there")
    return {"kind": "voice" if "voice" in Path(path).name else "effect", "level": -20.0, "secs": 1.0}


cm.sd_listen, cm.PEER_GAP = listen, 0
snd = app.tmp / "sounds"
snd.mkdir()


def clip(name, *extra):
    f = snd / name
    subprocess.run(["ffmpeg", "-v", "error", "-y", *extra, "-f", "lavfi", "-i", "sine=440:d=0.5", "-ac", "2", str(f)],
                   check=True, creationflags=cm.NO_WINDOW)
    return f


def key(name, mode=0, vol=100):
    f = snd / name
    f.write_bytes(b"RIFF")
    return cm.sd_play(f, name, cm.SD_MODES[mode], volume=vol)


sd = app.tmp / "SD"
prof, two = sd / "ProfilesV3" / "P.sdProfile", sd / "ProfilesV3" / "Q.sdProfile"
pg, pg2 = prof / "Profiles" / "PAGE1" / "manifest.json", two / "Profiles" / "PAGE2" / "manifest.json"
fold, fid, fpage, _ = cm.sd_folder("Clips", [key("a voice.wav", 3, 40), key("b voice.wav", 3, 40), key("c fx.wav", 1, 90)], 4, 2)
fpg = prof / "Profiles" / fid.upper() / "manifest.json"
KEYS = {"0,0": cm.sd_stop_key(), "1,0": fold, "2,0": cm.sd_wrap("Random Action", "Hype", [key("h1.wav", 1, 25), key("h2.wav", 1, 25)]),
        "3,0": cm.sd_wrap("Multi Action", "All", [key("m.wav", 2, 60)]), "0,1": key("preset.wav", 0, 30)}
if NO_DECK:
    sd.mkdir(parents=True)
else:
    for f, d in ((prof / "manifest.json", {"Device": {"Model": "m", "UUID": "dev"}, "Name": "Deck", "Pages": {
            "Current": "page1", "Default": "x", "Pages": ["page1"]}}),
                 (two / "manifest.json", {"Device": {"Model": "m", "UUID": "dev2"}, "Name": "Mini", "Pages": {
                     "Current": "page2", "Default": "x", "Pages": ["page2"]}}),
                 (pg, {"Controllers": [{"Type": "Keypad", "Actions": KEYS}]}), (fpg, fpage),
                 (pg2, {"Controllers": [{"Type": "Keypad", "Actions": {"0,0": key("mini.wav", 0, 77)}}]})):
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d))
    cm.sd_devices = lambda *a, **k: {"[connected] XL 4x2": ("m", "dev", 4, 2), "Mini 3x2": ("m", "dev2", 3, 2)}
cm.SD_DIR = sd
cm.sd_connected = lambda: set()


def push(writes, folders, *a, **k):
    app.sent.append(dict(writes))
    for f, d in writes.items():
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        Path(f).write_bytes(d if isinstance(d, bytes) else json.dumps(d).encode())
    return "backup.zip"


cm.sd_push = push
app.start()
deck, lk, O = app.api("editor"), app.api("link"), app.api("obs")
hub = lk["hub"]
assert app.wait(lambda: lk["state"]["server"], 15), lk["status"]()
srv = lk["state"]["server"]
srv.READ_CACHE, srv.READS = 0, 1000
me = {"id": ME, "name": "this PC", "host": "127.0.0.1", "secret": SECRET, "port": srv.port}
main = app.tab("Channel Mirror")
tick = next(c for c in walk(main) if isinstance(c, ttk.Checkbutton) and "Stream Deck" in str(c.cget("text")))
status = next(x for x in tick.master.winfo_children() if isinstance(x, ttk.Label))


def as_it(fn, *args):
    """What the other computer gets when it asks this one, over the real signed link (its answer, or the exception)."""
    box = []

    def go():
        try:
            box.append(fn(me, PEER, *args))
        except Exception as e:
            box.append(e)
    threading.Thread(target=go, daemon=True).start()
    assert app.wait(lambda: box, 20)
    return box[0]


def win():
    return next((w for w in app.windows() if "Which key" in w.title()), None)


def run(*files):
    """The Channel Mirror tab on these files: Add files, Run (over what's there) -> the files it wrote."""
    app.tab("Channel Mirror")
    app.button("Clear all", main).invoke()
    app.picks.append(list(files))
    app.button("Add files...", main).invoke()
    was = {x: x.stat().st_mtime_ns for x in (app.tmp / "outs").rglob("*.*")}
    app.button("Run", main).invoke()
    app.pump(0.2)
    return sorted(x for x in (app.tmp / "outs").rglob("*.*") if x.stat().st_mtime_ns != was.get(x))


def texts(w):
    return " | ".join(str(x.cget("text")) for x in walk(w) if isinstance(x, ttk.Label))


def on(text):
    """Pick a Stream Deck in the window's list (a linked computer is asked for its own first)."""
    assert app.wait(lambda: text in held[-1]["opts"], 15), list(held[-1]["opts"])
    held[-1]["on"].set(text)
    app.pump(0.1)


def prof_is(text, secs=15):
    return app.wait(lambda: text in held[-1]["vars"]["prof"].get(), secs)


def put(pos, **setv):
    k = held[-1]
    for n, x in setv.items():
        k["vars"][n].set(x)
    app.click(k["grid"].tiles[pos])
    app.button("Put them there", win()).invoke()


def cancel():
    app.button("Cancel", win()).invoke()
    app.pump(0.05)


def settled():
    return app.wait(lambda: not win() and not deck["saving"](), 15) and app.pump(0.1) is None


def ok(*why):
    assert not app.errors and not app.boxes, (why, app.errors, app.boxes)


def at(pos, page=pg):
    return [(Path(s["Settings"]["path"]).name, s["Settings"]["actionType"], s["Settings"]["volume"])
            for s in cm.sd_sounds(deck["keys"](page).get(pos) or {})]


FOLDER = {"title": "Their clips", "kind": "Create Folder", "sounds": [], "uuid": cm.SD_FOLDER}
RND = {"title": "Their hype", "kind": "Random x3", "sounds": ["x.wav"], "uuid": cm.SD_KINDS["Random Action"]}
HID = {"title": "(private)", "kind": "Sound", "sounds": [], "uuid": cm.SD_PLAY}
OPEN = {"title": "Open", "kind": "Open", "sounds": [], "uuid": "com.elgato.streamdeck.system.open"}
LIST = {"name": "Gaming PC", "devices": [{"name": "[connected] Their XL 8x4"}, {"name": "Their Mini 3x2"}], "deck": [
    {"profile": "Stream", "device": "[connected] Their XL 8x4", "grid": [4, 2], "pages": [
        {"name": "Page 1", "keys": {"0,0": OPEN, "1,0": FOLDER, "2,0": RND, "3,0": HID,
            "2,1": {"title": "", "kind": "Sound", "sounds": ["their_laugh_both.wav"], "uuid": cm.SD_PLAY}}}, {"name": "Page 2", "keys": {}}]},
    {"profile": "Games", "device": "Their Mini 3x2", "grid": [3, 2], "pages": [{"name": "Page 1", "keys": {}}]}], "vts": {}}
browse.update(copy.deepcopy(LIST))
voice, fx = clip("new voice.wav"), clip("new fx.wav")
LINKED, HERE, THERE = "Gaming PC (linked computer)", "This PC - all its Stream Decks", "Gaming PC (linked computer) - all its Stream Decks"

if NO_DECK:  # this PC has no Stream Deck: the linked computer's is still offered
    assert deck is None
    tick.invoke()
    run(voice)
    assert win() and prof_is("Stream"), held and texts(win())
    assert not any(x.startswith("This PC") for x in held[-1]["opts"]), list(held[-1]["opts"])
    put("2,0")
    assert app.wait(lambda: batches, 20) and batches[0]["spec"]["ops"][0]["op"] == "add" and not win(), batches
    ok("no deck")
    as_it(cm.peer_unlink)  # nor a linked computer: said, and Run is as it always was
    assert app.wait(lambda: not hub["peers"](), 10)
    run(voice)
    assert not win() and app.boxes and app.boxes.pop()[1] == "Done" and "No Stream Deck" in status.cget("text"), status.cget("text")
    ok("nothing to put them on")
    there.stop()
    app.close()
    print("no Stream Deck here ok")
    sys.exit(0)

# 1. not ticked: as it always was
wrote = run(voice)
assert [f.name for f in wrote] == ["new voice_both.wav"] and not win() and app.boxes.pop()[1] == "Done"
ok("not ticked")
# ticked: the window opens with what was written; Cancel puts nothing anywhere
tick.invoke()
wrote = run(voice)
assert win() and "New Voice (new voice_both.wav)" in texts(win()) and not app.boxes, (win() and texts(win()), app.boxes)
assert held[-1]["vars"]["title"].get() == "New Voice"  # what a new folder / randomizer would be called: after the sound
app.click(held[-1]["grid"].tiles["0,0"])
assert "something else" in held[-1]["note"].cget("text") and held[-1]["state"]["key"] is None
cancel()
assert not win() and wrote[0].is_file() and not deck["pending"]() and not app.sent
ok("cancel")
print("not ticked as before; ticked: asks; Cancel changes nothing ok")

# 2. on this PC: a randomizer whose sounds all have the same settings gives them; nothing needed to be listened to
run(voice)
listened.clear()
put("2,0")
assert settled() and at("2,0") == [("h1.wav", 1, 25), ("h2.wav", 1, 25), ("new voice_both.wav", 1, 25)], at("2,0")
assert app.sent and not deck["pending"]() and not listened and "1 sound" in status.cget("text"), status.cget("text")
# the same file again: not added twice, and Stream Deck isn't restarted for nothing
n = len(app.sent)
run(voice)
put("2,0")
assert settled() and len(at("2,0")) == 3 and len(app.sent) == n and not deck["pending"]()
deck["undo"]()
assert at("2,0") == [("h1.wav", 1, 25), ("h2.wav", 1, 25)]  # one undo
deck["save"](auto=True)
assert settled()
# a folder whose sounds differ: as the similar ones in it. The window keeps answering while it listens
run(voice)
slow[0] = 0.5
t0 = time.time()
put("1,0")
assert time.time() - t0 < 0.45 and win() and held[-1]["state"]["busy"], time.time() - t0
app.button("Put them there", win()).invoke()  # (pressed again meanwhile: once)
assert settled() and at("0,1", fpg) == [("new voice_both.wav", 3, 40)], deck["keys"](fpg)
assert cm.sd_title(deck["keys"](fpg)["0,1"]) == "New Voice"  # the key: after its sound, without "_both"
slow[0] = 0.0
run(fx)
put("1,0")
assert settled() and at("1,1", fpg) == [("new fx_both.wav", 1, 90)], deck["keys"](fpg)
assert at("1,0", fpg) == [("a voice.wav", 3, 40)] and at("3,0", fpg) == [("c fx.wav", 1, 90)]  # those there: untouched
ok("folder")
# closed while it listens: nothing is put anywhere. A key that changes while it listens: said, nothing changed
other = clip("other voice.wav")
run(other)
slow[0], before = 0.4, copy.deepcopy(deck["keys"](fpg))
put("1,0")
win().destroy()
app.pump(1.5)
assert deck["keys"](fpg) == before and not deck["pending"]()
run(other)
put("1,0")
deck["change"](lambda edit: cm.sd_label(cm.sd_keypad(edit(pg))["1,0"], prefix="New "), "renamed meanwhile")
assert app.wait(lambda: "changed" in held[-1]["note"].cget("text"), 10) and win() and deck["keys"](fpg) == before
cancel()
deck["undo"]()
slow[0] = 0.0
assert not deck["pending"]()
ok("closed / changed while listening")
# a Multi Action, a sound key (becomes a randomizer), an empty key (as its page's sounds)
run(voice)
put("3,0")
assert settled() and at("3,0") == [("m.wav", 2, 60), ("new voice_both.wav", 2, 60)], at("3,0")
assert deck["keys"](pg)["3,0"]["UUID"] == cm.SD_KINDS["Multi Action"]
run(voice)
put("0,1", swap="add")
assert settled() and at("0,1") == [("preset.wav", 0, 30), ("new voice_both.wav", 0, 30)], at("0,1")
run(fx)
put("1,1", new="random")
assert settled() and cm.sd_title(deck["keys"](pg)["1,1"]) == "New Fx" and at("1,1")[0][0] == "new fx_both.wav"
run(voice)
assert held[-1]["vars"]["title"].get() == "New Voice"  # (each time after what's put there now; another name can be typed)
put("2,1", new="folder", title="My lines")
assert settled() and cm.sd_title(deck["keys"](pg)["2,1"]) == "My lines"
deck["undo"]()
deck["save"](auto=True)
assert settled()
ok("keys")
print("randomizer, folder (as the similar ones), Multi Action, sound key, empty key; once; one undo ok")

# 3. a video: its sound goes on the key as a wav beside it; from a private recording that wav is private
run(clip("laugh 1.wav"), clip("laugh 2.wav"))
assert held[-1]["vars"]["title"].get() == "Laugh" and "Laugh 1 (laugh 1_both.wav)" in texts(win()), texts(win())
cancel()
run(clip("boom.wav"), clip("laugh 1.wav"))
assert held[-1]["vars"]["title"].get() == "Boom + 1 more", held[-1]["vars"]["title"].get()
cancel()
film = clip("film.mp4", "-f", "lavfi", "-i", "color=s=32x32:d=0.5")
wrote = run(film)
assert sorted(f.name for f in wrote) == ["film_both.mp4", "film_both.wav"] and win(), wrote
put("2,0")
assert settled() and at("2,0")[-1] == ("film_both.wav", 1, 25), at("2,0")
assert app.wait(lambda: O["state"].get("rec_dirs") is not None, 10)
(snd / "secret").mkdir()
O["mark"]([snd / "secret"])
real_wav, early = cm.to_wav, []
cm.to_wav = lambda f, d: early.append(O["private"](f.with_suffix(".wav"))) or real_wav(f, d)
wrote = run(film.replace(snd / "secret" / "hidden.mp4"))
cm.to_wav = real_wav
assert early == [True], early  # private before it's even there
cancel()
wav = next(f for f in wrote if f.suffix == ".wav")
assert app.wait(lambda: O["private"](wav) and O["private"](wav.with_suffix(".mp4")), 5)
assert not O["private"](app.tmp / "outs" / "sounds" / "new voice_both.wav")
ok("video")
print("a video's sound as a wav; a private recording's wav stays private ok")

# 4. several Stream Decks: each has its profiles; the last choice is there again next time
run(voice)
assert app.wait(lambda: "This PC - Mini 3x2" in held[-1]["opts"], 10), list(held[-1]["opts"])
assert LINKED in held[-1]["opts"]
on("This PC - Mini 3x2")
assert "Mini" in held[-1]["vars"]["prof"].get()
put("1,0", new="key")
assert settled() and at("1,0", pg2) == [("new voice_both.wav", 0, 77)], deck["keys"](pg2)
run(voice)
assert app.wait(lambda: held[-1]["on"].get() == "This PC - Mini 3x2", 10) and prof_is("Mini")
assert held[-1]["vars"]["new"].get() == "key"
on(HERE)
cancel()
ok("decks")
print("each Stream Deck of this PC, the last choice kept ok")

# 5. a linked computer's Stream Deck: asked for it, its decks listed, its keys clicked; sent as one addition
here0 = copy.deepcopy(deck["keys"](pg))
run(voice)
on(LINKED)
assert prof_is("Stream"), texts(win())
assert {THERE, LINKED + " - Their Mini 3x2"} <= set(held[-1]["opts"]) and LINKED not in held[-1]["opts"]
on(LINKED + " - Their Mini 3x2")
assert held[-1]["vars"]["prof"].get() == "Games"
on(THERE)
held[-1]["vars"]["prof"].set("Stream")
app.pump(0.2)
assert "Their Laugh" in str(held[-1]["grid"].tiles["2,1"].cget("text")), held[-1]["grid"].tiles["2,1"].cget("text")  # by its sound
app.click(held[-1]["grid"].tiles["0,0"])  # a key that opens a program: never
assert "something else" in held[-1]["note"].cget("text")
put("2,0")
assert app.wait(lambda: batches, 20) and not win(), texts(win())
b = batches.pop()
op = b["spec"]["ops"][0]
assert b["target"] == "edit" and b["spec"]["profile"] == "Stream" and len(b["spec"]["ops"]) == 1
assert (op["op"], op["key"], op["page_name"], op["mark"], op["swap"]) == ("add", "2,0", "Page 1", cm.peer_mark(RND), False)
assert [Path(f).read_bytes() for f in b["files"]] == [(app.tmp / "outs" / "sounds" / "new voice_both.wav").read_bytes()]
assert app.wait(lambda: "waiting for someone to accept" in hub["activity"].get(PEER, ""), 10), hub["activity"]
as_it(cm.peer_result, b["batch"], True, "1 sound(s) added")
assert app.wait(lambda: "1 sound(s) added" in hub["activity"][PEER], 10) and deck["keys"](pg) == here0 and not deck["pending"]()
# the same place is offered next time; a key with a hidden name, a folder, an empty key
for pos, mark_, more in (("3,0", cm.peer_mark(HID), {}), ("1,0", cm.peer_mark(FOLDER), {}), ("0,1", "", {"new": "random", "title": "Mine"})):
    run(voice)
    assert prof_is("Stream"), (held[-1]["on"].get(), texts(win()))
    put(pos, **more)
    assert app.wait(lambda: batches, 20) and not win(), (pos, texts(win()))
    o = batches.pop()["spec"]["ops"][0]
    assert (o["key"], o["mark"]) == (pos, mark_) and (pos != "0,1" or (o["new"], o["title"]) == ("random", "Mine")), o
    assert pos == "0,1" or o["title"] == "New Voice", o
# too big for the link, or two in one's place: said before anything is sent, and the window stays
run(voice)
assert prof_is("Stream")
cap = dict(cm.LINK_CAP)
cm.LINK_CAP["audio"] = 10
put("2,0")
cm.LINK_CAP.update(cap)
assert win() and "too big" in held[-1]["note"].cget("text") and not batches, held[-1]["note"].cget("text")
cancel()
# an older Channel Mirror there: said
for k in browse["deck"][0]["pages"][0]["keys"].values():
    k.pop("uuid")
run(voice)
assert app.wait(lambda: "update" in held[-1]["note"].cget("text"), 15), held[-1]["note"].cget("text")
cancel()
browse.update(copy.deepcopy(LIST))
# the window closed while the other computer is being asked: nothing happens
real_browse = cm.peer_browse
cm.peer_browse = lambda *a, **k: (time.sleep(0.6), real_browse(*a, **k))[1]
run(voice)
assert "Asking" in held[-1]["note"].cget("text"), held[-1]["note"].cget("text")
win().destroy()
app.pump(1.5)
cm.peer_browse = real_browse
ok("closed while asking")
# one that calls itself "This PC": its entries can't be taken for this PC's own
pr = next(p for p in hub["peers"]() if p["id"] == PEER)
pr["name"] = "This PC"
run(voice)
assert held[-1]["opts"][HERE][1] is None, held[-1]["opts"]
on("This PC (linked computer)")
assert app.wait(lambda: "This PC (linked computer) - all its Stream Decks" in held[-1]["opts"], 15), list(held[-1]["opts"])
assert held[-1]["opts"][HERE][1] is None and all(v[1] is None for k, v in held[-1]["opts"].items() if "(linked computer)" not in k)
cancel()
pr["name"] = "Gaming PC"
# one that's off: said, nothing can be put there, and this PC's own can still be picked
there.stop()
run(voice)
assert app.wait(lambda: "Gaming PC" in held[-1]["note"].cget("text") and "Asking" not in held[-1]["note"].cget("text"), 40)
assert app.button("Put them there", win()).instate(["disabled"])
on(HERE)
put("2,0")
assert settled() and not batches and at("2,0")[-1] == ("new voice_both.wav", 1, 25)
ok("linked")
print("a linked computer's Stream Deck: listed, filtered, clicked, sent; too big / older / off said ok")

# 6. what a linked computer adds here. Not ticked: Accept first (declined: nothing)
there = stand_in("there2")
next(p for p in hub["peers"]() if p["id"] == PEER)["port"] = there.port
src = app.tmp / "theirs"
src.mkdir()
label = next(x for x in deck["profiles"]() if "Deck" in x)


def shown(pos):
    """That key as the other computer sees it (None: empty)."""
    d = next(p for p in as_it(cm.peer_browse)["deck"] if p["profile"] == label)
    return d["pages"][0]["keys"].get(pos)


def send(name, pos, mark=None, ops=None, **more):
    """The other computer adds a sound to a key here (or sends other changes): the answer it gets (ok, note)."""
    f, n = src / name, len(results)
    f.write_bytes(voice.read_bytes())
    op = {"op": "add", "page": 0, "page_name": "Page 1", "key": pos, "files": [0], "title": "Theirs", "new": "key", "swap": False,
          "mark": cm.peer_mark(shown(pos)) if mark is None else mark, **more}
    r = as_it(cm.peer_send, [f] if not ops else [], "edit", {"profile": label, "ops": ops or [op]})
    assert not isinstance(r, Exception), r
    assert app.wait(lambda: any(k == "result" for k, _ in results[n:]), 20), (app.errors, lk["status"]())
    r = next(i for k, i in results[n:] if k == "result")
    assert app.wait(lambda: not deck["saving"](), 10)
    app.pump(0.05)
    return r["ok"], r["note"]


def free():
    return [p for p in ("0,0", "1,0", "2,0", "3,0", "0,1", "1,1", "2,1", "3,1") if p not in deck["keys"](fpg)]


start = copy.deepcopy(deck["keys"](pg))
answers.append(False)
assert send("no voice.wav", "2,0")[0] is False and deck["keys"](pg) == start and len(asked) == 1
assert any("no voice.wav" in x and "added" in x for x in asked[0][1]), asked[0][1]
answers.append(False)
assert not send("no.wav", "0,1", mark=cm.peer_mark(cm.peer_key(key("solo.wav"))))[0] and asked.pop()
deck["change"](lambda edit: cm.sd_keypad(edit(pg2)).update({"2,1": key("solo.wav")}), "a sound key")
deck["undo"]()
n = len(at("2,0"))
good, said = send("yes voice.wav", "2,0")
assert good and len(asked) == 2 and at("2,0")[n:] == [("yes voice.wav", 1, 25)] and not deck["pending"](), (said, at("2,0"))
assert Path(cm.sd_sounds(deck["keys"](pg)["2,0"])[-1]["Settings"]["path"]).is_relative_to(cm.LINK_INBOX / "Received")
# a folder: as the similar ones in it, heard here
spot = free()[0]
listened.clear()
good, said = send("folder voice.wav", "1,0")
assert good and at(spot, fpg) == [("folder voice.wav", 3, 40)] and listened, (said, deck["keys"](fpg))
asked.clear()
ok("accepted")
print("added here by a linked computer: Accept first; settings as here ok")

# ticked (kept at once): straight on, no question, this window left where it is; the answer says so, with no names in it
links = app.tab("Linked computers")
lk["tree"].selection_set(PEER)
app.pump(0.2)
may = next(c for c in walk(links) if isinstance(c, ttk.Checkbutton) and "add sounds" in str(c.cget("text")))
assert not may.instate(["selected"]), "off unless turned on"
may.invoke()
assert json.loads(cm.SETTINGS.read_text())["link"]["peers"][0]["sd"] is True
n = len(at("2,0"))
good, said = send("ticked voice.wav", "2,0")
assert good and not asked and at("2,0")[n:] == [("ticked voice.wav", 1, 25)], (said, asked)
assert cm.sd_title(cm.sd_sounds(deck["keys"](pg)["2,0"])[-1]) == "Ticked Voice"
assert "1 sound" in said and "Hype" not in said and app.nb.tab(app.nb.select(), "text") == "Linked computers", said
good, said = send("onto preset.wav", "0,1")
assert good and not asked and at("0,1")[-1] == ("onto preset.wav", 0, 30)
# its key changed since it looked: refused, nothing changed (also one that was empty, or is gone)
for pos, m in (("2,0", "0" * 16), ("2,0", ""), ("2,1", "0" * 16), ("0,0", "")):
    start = copy.deepcopy(deck["keys"](pg))
    good, said = send("late voice.wav", pos, mark=m)
    assert not good and "changed" in said and deck["keys"](pg) == start and not deck["pending"](), (pos, said)
good, said = send("stop.wav", "0,0")  # a key that does something else, as it is now
assert not good and "something else" in said and not asked
for off in ("9,0", "0,9", "15,15"):  # not a key of that deck
    start = copy.deepcopy(deck["keys"](pg))
    good, said = send("off.wav", off, mark="")
    assert not good and "isn't on that Stream Deck" in said and deck["keys"](pg) == start and not deck["pending"](), (off, said)
# a folder that's full: refused, nothing changed
for i in range(len(free())):
    assert send(f"fill {i}.wav", "1,0")[0]
was = copy.deepcopy(deck["keys"](fpg))
good, said = send("full.wav", "1,0")
assert not good and "free key" in said and deck["keys"](fpg) == was and not deck["pending"](), said
assert not asked
# only adding: swapped, renamed, cleared are asked about as ever; so is adding while changes here aren't sent yet
answers[:] = [False] * 4
assert not send("swap.wav", "0,1", swap=True)[0] and len(asked) == 1
assert not send("x.wav", "0,1", ops=[{"op": "title", "page": 0, "page_name": "Page 1", "key": "0,1", "title": "Mine now"}])[0]
assert not send("x.wav", "0,1", ops=[{"op": "clear", "page": 0, "page_name": "Page 1", "key": "0,1"}])[0] and len(asked) == 3
deck["change"](lambda edit: cm.sd_keypad(edit(pg)).pop("0,0", None), "a change not sent yet")
assert deck["pending"]() and not send("pending.wav", "2,0")[0] and len(asked) == 4
deck["undo"]()
assert not deck["pending"]()
# too many unasked since the app started: asked again (nobody may be watching)
answers[:], asked[:] = [False], []
room, cm.PEER_ADDS = cm.PEER_ADDS, 0
assert not send("flood.wav", "2,0")[0] and len(asked) == 1
cm.PEER_ADDS = room
# bytes too; and one at a time, not many in a row (its Stream Deck restarts for each)
answers[:], asked[:] = [False, False], []
room, cm.PEER_BYTES = cm.PEER_BYTES, 10
assert not send("big.wav", "2,0")[0] and len(asked) == 1
cm.PEER_BYTES, cm.PEER_GAP = room, 60
assert not send("again.wav", "2,0")[0] and len(asked) == 2
cm.PEER_GAP = 0
# what it couldn't put there isn't kept here (nobody asked for it)
got = {f for f in (cm.LINK_INBOX / "Received").rglob("*") if f.is_file()}
assert not send("not kept.wav", "2,0", mark="0" * 16)[0] and {f for f in (cm.LINK_INBOX / "Received").rglob("*") if f.is_file()} == got
# while it's listened to: changes begun here, the tick taken back -> asked after all (declined: nothing, and nothing kept)
for spoil in (lambda: deck["change"](lambda edit: cm.sd_keypad(edit(pg)).pop("0,0", None), "begun meanwhile"), lambda: may.invoke()):
    answers[:], asked[:] = [False], []
    for k in [k for k in deck["keys"](fpg) if k not in ("0,0", "1,0", "2,0", "3,0")][:1]:
        deck["change"](lambda edit: cm.sd_keypad(edit(fpg)).pop(k), "room")
        deck["save"](auto=True)
        assert app.wait(lambda: not deck["saving"](), 10)
    was, slow[0] = copy.deepcopy(deck["keys"](fpg)), 0.4
    app.tab("Linked computers")
    app.root.after(700, spoil)
    good, said = send("meanwhile voice.wav", "1,0")
    slow[0] = 0.0
    assert not good and len(asked) == 1 and deck["keys"](fpg) == was, (good, said, asked)
    if not may.instate(["selected"]):
        may.invoke()
    while deck["pending"]():
        deck["undo"]()
assert {f for f in (cm.LINK_INBOX / "Received").rglob("*") if f.is_file()} == got
# accepted after all, but it can't be done: accepted files are kept
answers[:], asked[:] = [True], []
for k in [k for k in deck["keys"](fpg) if k not in ("0,0", "1,0", "2,0", "3,0")][:1]:
    deck["change"](lambda edit: cm.sd_keypad(edit(fpg)).pop(k), "room")
    deck["save"](auto=True)
    assert app.wait(lambda: not deck["saving"](), 10)
slow[0] = 0.4
app.root.after(700, lambda: deck["change"](lambda edit: cm.sd_label(cm.sd_keypad(edit(pg))["1,0"], prefix="Now "), "renamed meanwhile"))
good, said = send("accepted voice.wav", "1,0")
slow[0] = 0.0
assert not good and len(asked) == 1 and any(f.name == "accepted voice.wav" for f in (cm.LINK_INBOX / "Received").rglob("*")), (good, said, asked)
while deck["pending"]():
    deck["undo"]()
answers[:], asked[:] = [], []
# what it may not know stays unknown: a key that plays an OBS recording shows as private there, and still takes sounds
O["mark"]([snd / "preset.wav"])
assert app.wait(lambda: O["private"](snd / "preset.wav", False), 5)
hid = shown("0,1")
assert hid["title"] == "(private)" and hid["sounds"] == [] and set(hid) == {"title", "kind", "sounds", "uuid"}, hid
answers[:], asked[:] = [], []
assert send("hidden key.wav", "0,1")[0] and at("0,1")[-1][0] == "hidden key.wav" and not asked
# taken back: asked again
app.tab("Linked computers")
may.invoke()
answers[:] = [False]
assert not send("off.wav", "2,0")[0] and len(asked) == 1
assert json.loads(cm.SETTINGS.read_text())["link"]["peers"][0]["sd"] is False
ok("ticked")
print("ticked: straight on, only adding; changed / full / pending / too many / taken back ok")
there.stop()
saved = app.close()
assert saved["to_keys"] is True and saved["deck_put"]["on"], saved.get("deck_put")
r = subprocess.run([sys.executable, "-u", __file__, REPO], env={**os.environ, "CM_KEYS_NO_DECK": "1"}, capture_output=True,
                   text=True, timeout=200)
assert r.returncode == 0 and "no Stream Deck here ok" in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]
print(r.stdout.strip().splitlines()[-1])
print("drive keys ok")
