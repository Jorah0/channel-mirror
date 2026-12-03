"""OBS recordings, in the main window: found in the folders OBS records into (from its settings - a temp copy, never the
real ones), listed newest first in every format OBS writes, picked, converted to wav (the audio track asked for), kept in
a folder, and put on a Stream Deck key (a randomizer, a folder, a sound key, an empty one) or sent to a linked computer.
A recording that can't be converted is said and stops nothing. A linked computer sees them only when it may control OBS."""
import json
import os
import subprocess
import threading
import time
import wave
from pathlib import Path

if os.name == "nt":
    from _winapi import CreateJunction as junction
else:  # Linux: a symlink is the other name for a folder
    junction = os.symlink


from harness import App

app = App()
cm = app.cm
ME, PEER, SECRET = "a" * 32, "b" * 32, "c" * 64
cfg = json.loads(cm.SETTINGS.read_text())
cfg["link"] = {"me": ME, "port": 0, "peers": [{"id": PEER, "name": "Gaming PC", "host": "127.0.0.1", "port": 9,
                                               "secret": SECRET, "since": time.time()}]}
cfg["out_dir"] = str(app.tmp / "outs")
cm.SETTINGS.write_text(json.dumps(cfg))
vid = app.tmp / "My recordings"
vid.mkdir()
ini = Path(cm.OBS_DIR) / "basic" / "profiles" / "Untitled" / "basic.ini"
ini.parent.mkdir(parents=True)
ini.write_text(f"[Output]\nMode=Advanced\n[SimpleOutput]\nFilePath={app.tmp / 'unplugged'}\n[AdvOut]\nRecFilePath={vid}\n"
               .replace("\\", "\\\\"), encoding="utf-8-sig")


def rec(name, age, tracks=1):
    f, args = vid / name, []
    for i in range(tracks):
        args += ["-f", "lavfi", "-i", f"sine={440 * (i + 1)}:d=1"]
    maps = [x for i in range(tracks) for x in ("-map", str(i + 1))]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=s=32x32:d=1", *args, "-map", "0", *maps, "-c:a",
                    "aac", str(f)], check=True, creationflags=cm.NO_WINDOW)
    os.utime(f, (time.time() - age, time.time() - age))
    return f


two, one, broken = rec("2026-11-28 20-00-00.mkv", 100, 2), rec("2026-11-27 20-00-00.mp4", 200), vid / "broken.mp4"
broken.write_bytes(b"still being written")
os.utime(broken, (1, 1))
prof = app.tmp / "SD" / "ProfilesV3" / "P.sdProfile"
pg = prof / "Profiles" / "PAGE1" / "manifest.json"
fold, fid, fpage, _ = cm.sd_folder("Clips", [], 4, 2)
fpg = prof / "Profiles" / fid.upper() / "manifest.json"
for f, d in ((prof / "manifest.json", {"Device": {"Model": "m", "UUID": "dev"}, "Name": "Deck", "Pages": {
        "Current": "page1", "Default": "x", "Pages": ["page1"]}}), (fpg, fpage),
             (pg, {"Controllers": [{"Type": "Keypad", "Actions": {
                 "0,0": cm.sd_stop_key(), "1,0": fold, "2,0": cm.sd_wrap("Random Action", "Hype", [cm.sd_play("C:/a.wav", "A")]),
                 "3,0": cm.sd_play("C:/preset.wav", "Preset", volume=30)}}]})):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d))
cm.SD_DIR = app.tmp / "SD"
cm.sd_devices = lambda *a, **k: {"x": ("m", "dev", 4, 2)}
cm.sd_connected = lambda: set()


def push(writes, folders, *a, **k):
    app.sent.append(dict(writes))
    for f, d in writes.items():
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        Path(f).write_bytes(d if isinstance(d, bytes) else json.dumps(d).encode())
    return "backup.zip"


cm.sd_push = push
app.start()
deck, O, lk = app.api("editor"), app.api("obs"), app.api("link")
# where OBS records is looked up by itself, and kept: every folder its settings name, there now or not
assert app.wait(lambda: O["state"].get("rec_dirs") is not None, 10)
assert O["state"]["rec_dirs"] == [vid] and {os.path.normcase(x) for x in (vid, app.tmp / "unplugged")} <= set(
    json.loads(cm.SETTINGS.read_text())["obs"]["private"])
page = app.tab("OBS")
app.button("Recordings...", page).invoke()
assert app.wait(lambda: any("OBS recordings" in w.title() for w in app.windows()), 10)
win = next(w for w in app.windows() if "OBS recordings" in w.title())
R = O["recordings"]()
tv, v = R["tree"], R["vars"]


def listed():
    return [tv.item(i, "text") for i in tv.get_children()]


def choose(*files):
    tv.selection_set([i for i in tv.get_children() if tv.item(i, "text") in [f.name for f in files]])
    app.pump(0.3)


def convert(then="Nothing more"):
    v["then"].set(then)
    app.button("Convert to wav", win).invoke()
    assert app.wait(lambda: not R["state"]["busy"], 60), R["note"].cget("text")
    app.pump(0.1)
    return R["note"].cget("text")


def picker():
    return next((w for w in app.windows() if "Which key" in w.title()), None)


def bind(pos, **setv):
    assert app.wait(picker, 10)
    for k, x in setv.items():
        R["state"]["keys"]["vars"][k].set(x)
    app.click(R["state"]["keys"]["grid"].tiles[pos])
    app.button("Put them there", picker()).invoke()
    assert app.wait(lambda: not picker() and not deck["saving"](), 15)  # (it may listen to the sounds there first)
    app.pump(0.1)


def titles(acts):
    return [cm.sd_title(a) for a in acts]


def ok(*why):
    assert not app.errors and not app.boxes, (why, app.errors, app.boxes)


# found by itself, newest first, whatever OBS recorded in
assert app.wait(lambda: listed() == [two.name, one.name, broken.name], 15), (listed(), R["note"].cget("text"))
wavs = app.tmp / "wav here"
v["folder"].set(str(wavs))
app.button("Convert to wav", win).invoke()
assert "Pick" in R["note"].cget("text") and not wavs.exists()  # nothing picked: said, nothing made
choose(two)
assert app.wait(lambda: len(R["tracks"].cget("values")) == 3, 10), R["tracks"].cget("values")  # its two tracks, or all
print("OBS's recordings listed:", listed())
# to a folder only; the second track; a broken one is said and doesn't stop the rest
said = convert()
assert [f.name for f in wavs.iterdir()] == [f"{two.stem}.wav"] and "1 wav" in said, said
v["track"].set("Track 2")
choose(two, one, broken)
said = convert()
assert sorted(f.name for f in wavs.iterdir()) == [f"{two.stem} (2).wav", f"{two.stem}.wav"], list(wavs.iterdir())
assert broken.name in said and one.name in said, said  # (the mp4 has one track: said, not swapped for another)
with wave.open(str(wavs / f"{two.stem} (2).wav")) as w:
    assert w.getsampwidth() == 2 and w.getnframes() > 40000
assert not list(wavs.glob("*.part")) and two.exists() and one.exists()  # the recordings themselves are never touched
v["track"].set("Track 1")
ok("folder")
print("to a folder ok (the track asked for; a broken one said)")

# onto a Stream Deck key: refused where it can't go; a randomizer, a folder, a sound key (swapped / added), an empty one
KEY = next(x for x in R["then"].cget("values") if "Stream Deck" in x)
choose(one)
convert(KEY)
assert app.wait(picker, 10)
app.click(R["state"]["keys"]["grid"].tiles["0,0"])
assert "something else" in R["state"]["keys"]["note"].cget("text") and R["state"]["keys"]["state"]["key"] is None
bind("2,0")
k = deck["keys"](pg)
assert not picker() and titles(cm.sd_random_list(k["2,0"]))[0] == "A" and len(cm.sd_random_list(k["2,0"])) == 2
new = cm.sd_random_list(k["2,0"])[1]["Settings"]["path"]
assert Path(new).parent == wavs and Path(new).is_file() and app.sent and not deck["pending"](), new  # sent to Stream Deck
deck["undo"]()
assert len(cm.sd_random_list(deck["keys"](pg)["2,0"])) == 1  # one undo
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10)
choose(one)
convert(KEY)
bind("3,0", swap="swap")
a = deck["keys"](pg)["3,0"]
assert a["UUID"] == cm.SD_PLAY and cm.sd_title(a) == "Preset" and a["Settings"]["volume"] == 30, a  # the preset button
assert Path(a["Settings"]["path"]).parent == wavs
choose(two, one)
convert(KEY)
bind("3,0", swap="add")
assert len(cm.sd_random_list(deck["keys"](pg)["3,0"])) == 3 and cm.sd_title(deck["keys"](pg)["3,0"]) == "Preset"
choose(two, one)
convert(KEY)
bind("1,0")
assert len([x for x in deck["keys"](fpg).values() if x["UUID"] == cm.SD_PLAY]) == 2
choose(two, one)
convert(KEY)
bind("0,1", new="key")
k = deck["keys"](pg)
assert k["0,1"]["UUID"] == k["1,1"]["UUID"] == cm.SD_PLAY and not picker(), k.keys()
ok("keys")
print("onto a randomizer, a folder, a preset button (swapped, added), empty keys ok")

# to a linked computer; and it sees the recordings only when it may control OBS here
sent = []
lk["hub"]["send"] = lambda p, target, files, spec, then=None: sent.append((p["name"], target, [Path(f).suffix for f in files]))
choose(one)
convert("Send to Gaming PC")
assert sent == [("Gaming PC", "import", [".wav"])], sent
assert "OBS recordings" in lk["hub"]["library"]() and two in lk["hub"]["library"]()["OBS recordings"]
assert app.wait(lambda: lk["state"]["server"], 15)
lk["state"]["server"].READ_CACHE, lk["state"]["server"].READS = 0, 1000
me = {"id": ME, "name": "this PC", "host": "127.0.0.1", "secret": SECRET, "port": lk["state"]["server"].port}


def as_it(fn, *args):
    """What that computer gets when it asks this one, over the real signed link (its answer, or the exception)."""
    box = []

    def go():
        try:
            box.append(fn(me, PEER, *args))
        except Exception as e:
            box.append(e)
    threading.Thread(target=go, daemon=True).start()
    assert app.wait(lambda: box, 20)
    return box[0]


def offered():
    return {x["name"]: x["token"] for xs in as_it(cm.peer_library).values() for x in xs}


# not ticked: no recording, and no wav made from one, by any list (this session's outputs, sounds on keys, a folder the
# recorder / outputs share with OBS) and not by copying the keys that play them; everything else is still offered
app.api("recorder")["vars"]["folder"].set(str(app.tmp))  # (a parent of the folder OBS records into)
mine = app.tmp / "clips"
mine.mkdir()
(mine / "own clip.mp4").write_bytes(one.read_bytes())
wav_names = {f.name for f in wavs.iterdir()}
got = offered()
assert not set(got) & ({two.name, one.name, broken.name} | wav_names) and "own clip.mp4" in got, sorted(got)
label = deck["profiles"]()[0]
pkg = as_it(cm.peer_fetch, label, 0, "Page 1", ["0,0", "2,0", "3,0", "0,1"])
assert set(pkg["actions"]) == {"0,0"} and "OBS recording" in pkg["refused"]["0,1"], pkg["refused"]


def seen():
    """This PC's Stream Deck as the linked computer sees it: {key: its name, kind and sounds}."""
    return as_it(cm.peer_browse)["deck"][0]["pages"][0]["keys"]


# nor by name: the keys that play them are there (nothing may be put over them unseen) but say nothing about them
got = seen()
assert set(got) == set(deck["keys"](pg)) and got["2,0"]["title"] == "Hype", got  # (a key of its own: as it was)
for k in ("3,0", "0,1", "1,1"):
    assert got[k]["title"] == "(private)" and got[k]["sounds"] == [] and got[k]["kind"], got[k]
assert not any(n in json.dumps(got) for f in (two, one) for n in (f.stem, cm.clean_name(f.stem))), got
# OBS can record into a folder inside its folder (a date): the same. The recorder's own folder inside it isn't OBS's
rec_dir = app.api("recorder")["vars"]["folder"]
for sub in ("2026-11", "Channel Mirror recordings"):
    (vid / sub).mkdir()
    (vid / sub / f"in {sub}.mp4").write_bytes(one.read_bytes())
got = offered()
assert "in 2026-11.mp4" not in got and not set(got) & {two.name, one.name}, sorted(got)
rec_dir.set(str(vid / "Channel Mirror recordings"))
got = offered()
assert "in Channel Mirror recordings.mp4" in got and not set(got) & {two.name, one.name, "in 2026-11.mp4"}, sorted(got)
# the recorder's folder is OBS's: the same files under another name of the folder (a junction) - and so are they
rec_dir.set(str(vid))
assert not set(offered()) & {two.name, one.name, "in 2026-11.mp4"}, sorted(offered())
junction(str(vid), str(app.tmp / "other way in"))
rec_dir.set(str(app.tmp / "other way in"))
assert (app.tmp / "other way in" / one.name).is_file() and not set(offered()) & {two.name, one.name, "in 2026-11.mp4"}
junction(str(vid / "Channel Mirror recordings"), str(app.tmp / "mine by another name"))
rec_dir.set(str(app.tmp / "mine by another name"))
assert "in Channel Mirror recordings.mp4" in offered()
rec_dir.set(str(app.tmp))
(app.tmp / "real place").mkdir()  # and OBS's own folder given by its other name: the files there by their real one
junction(str(app.tmp / "real place"), str(app.tmp / "OBS by another name"))
assert not O["private"](app.tmp / "real place" / "x.mp4")
O["mark"]([app.tmp / "OBS by another name"])
assert O["private"](app.tmp / "real place" / "x.mp4")
# what the Channel Mirror tab makes from a recording is one made from it; from anything else it's offered as ever
tab = app.tab("Channel Mirror")
app.picks.append([one, mine / "own clip.mp4"])
app.button("Add files...", tab).invoke()
app.button("Run", tab).invoke()
assert app.wait(lambda: len([f for f in (app.tmp / "outs").rglob("*") if f.is_file()]) >= 2, 60), app.boxes
app.pump(0.2)
app.boxes.clear()
outs = {f.name for f in (app.tmp / "outs").rglob("*") if f.is_file()}
got = set(offered()) & outs
assert got and all("own clip" in n for n in got) and any(one.stem in n for n in outs), (outs, got)
saved_private = json.loads(cm.SETTINGS.read_text())["obs"]["private"]  # kept, so it's still so after a restart
assert any(one.stem in x for x in saved_private), saved_private
print("not ticked: no names, no folder inside, no other way in, nothing made from one ok")
# ticked (its real box): offered, only real video files. Taken back: what was already handed out stops working at once
peers_page = app.tab("Linked computers")
lk["tree"].selection_set(PEER)
app.pump(0.2)
lk["obs_allow"].invoke()
got = offered()
assert {two.name, one.name} <= set(got) and broken.name not in got, sorted(got)
assert seen()["3,0"]["title"] == "Preset" and seen()["3,0"]["sounds"], seen()["3,0"]
first = app.tmp / "fetched.mkv"
assert as_it(cm.peer_download, got[two.name], first) == first and first.read_bytes() == two.read_bytes()
lk["obs_allow"].invoke()
assert isinstance(as_it(cm.peer_download, got[one.name], app.tmp / "no.mp4"), OSError) and not (app.tmp / "no.mp4").exists()
assert two.name not in offered()
# until it's known where OBS records here, everything counts as private (nothing is offered by mistake)
keep = O["state"].pop("rec_dirs")
assert not offered()
O["state"]["rec_dirs"] = keep
# a folder that doesn't answer (a network drive that's gone) never holds the window
real_dirs = cm.obs_record_dirs
cm.obs_record_dirs = lambda *a, **k: time.sleep(2) or []
O["state"]["scanned"] = -99.0
t0 = time.time()
assert lk["hub"]["library"]()["OBS recordings"] and O["recorded"]() and time.time() - t0 < 1.0, time.time() - t0
assert app.wait(lambda: not O["state"].get("scanning"), 10)
cm.obs_record_dirs = real_dirs
# nor does asking Windows where a folder really is: not answered yet = private
slow, real_path = [], os.path.realpath
os.path.realpath = lambda p, **k: (slow.append(p), time.sleep(3))[0] or str(p) if "gone" in str(p).lower() else real_path(p, **k)
t0 = time.time()
assert O["private"](str(app.tmp / "gone" / "x.wav"), False) and O["private"](str(app.tmp / "gone" / "y.wav"), False)
assert not O["private"](mine / "own clip.mp4") and slow and time.time() - t0 < 1.0, time.time() - t0
O["mark"]([app.tmp / "gone too", *(app.tmp / "gone too" / f"{i}.wav" for i in range(20))])  # (an OBS folder on it)
t0 = time.time()
assert O["private"](mine / "own clip.mp4") and time.time() - t0 < 1.0, time.time() - t0
os.path.realpath = real_path
# a file that is a link to a recording is the recording (a key's path is only looked at by name: its drive may be gone)
real_link = os.path.islink
assert app.wait(lambda: not O["private"](mine / "own clip.mp4"), 90)
os.path.islink = lambda p: Path(p).name == "a link.mp4" or real_link(p)
os.path.realpath = lambda p, **k: str(one) if Path(p).name.lower() == "a link.mp4" else real_path(p, **k)
assert O["private"](mine / "a link.mp4") and not O["private"](mine / "a link.mp4", False)
os.path.islink, os.path.realpath = real_link, real_path
O["state"]["scanned"] = -99.0
O["recorded"]()
assert app.wait(lambda: not O["state"].get("scanning") and two in O["recorded"](), 10)
# too big for the link: said before anything is sent, never "sent"
cap, sent[:] = dict(cm.LINK_CAP), []
cm.LINK_CAP["audio"] = 1000
choose(one)
said = convert("Send to Gaming PC")
cm.LINK_CAP.update(cap)
assert not sent and "too big" in said, said
# putting the same file there again changes nothing and doesn't restart Stream Deck
app.tab("OBS")
n_sent = len(app.sent)
K = cm.ui_put_sounds
wav = next(Path(x["Settings"]["path"]) for x in cm.sd_random_list(deck["keys"](pg)["3,0"]) if cm.sd_title(x) != "Preset")
R["state"]["keys"] = K(app.root, deck, [wav], lambda text: None)
bind("3,0")
assert len(app.sent) == n_sent and not deck["pending"]() and not picker()
ok("linked")
# that computer unlinks: what it was offered stops working at once (it may link again, not ticked)
srv = lk["state"]["server"]
assert offered() and any(o[2] == PEER for o in srv.offers.values())
as_it(cm.peer_unlink)
assert app.wait(lambda: not lk["hub"]["peers"](), 10)
assert not any(o[2] == PEER for o in srv.offers.values()) and not any(k[0] == PEER for k in srv.reads)
# a new recording shows when looked again; an empty list of folders says what to do
three = rec("2026-11-29 20-00-00.mkv", 0)
app.button("Refresh", win).invoke()
assert app.wait(lambda: listed()[:1] == [three.name], 15), listed()
win.destroy()
app.pump(0.1)
ini.unlink()
app.button("Recordings...", page).invoke()
assert app.wait(lambda: any("OBS recordings" in w.title() for w in app.windows()), 10)
R = O["recordings"]()
assert app.wait(lambda: "Folder..." in R["note"].cget("text"), 15) and not R["tree"].get_children(), R["note"].cget("text")
win = next(w for w in app.windows() if "OBS recordings" in w.title())
app.picks.append(vid)
app.button("Folder...", win).invoke()
assert app.wait(lambda: len(R["tree"].get_children()) == 4, 15)
ok("folder picked")
print("linked computer, refresh, a folder of your own ok")
saved = app.close()
assert saved["obs"]["rec_dir"] == str(vid) and saved["obs"]["wav_dir"] == str(wavs), saved["obs"]
print("drive obsrec ok")
