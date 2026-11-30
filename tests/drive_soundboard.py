"""The Stream Deck soundboard tab on real pages, in the main window (synthetic profiles, temp only): it shows the decks,
profiles, pages and what's on their keys; sounds go onto a key (picked in the list, the key clicked) as a Single sound,
Multi Action, Random Action or Folder, also onto keys in use; in sets of N from a key on; keys there are changed (action,
name), edited, moved, cleared, folders opened. Sent as one change (one undo); what Stream Deck changed meanwhile is seen and
never overwritten. And the new-profile mode, the deck remembered by its id, and one key's mistake never blanking the rest."""
import copy
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from tkinter import ttk

import harness
from harness import App, REPO, walk

REAL_PUSH = harness.cm.sd_push

AGAIN = os.environ.get("CM_SB_AGAIN")  # a second run: the same deck under another label (it was unplugged meanwhile)
app = App({"streamdeck": json.loads(AGAIN)} if AGAIN else {})
cm = app.cm
snd = app.tmp / "sounds"
snd.mkdir()


def wav(name):
    f = snd / f"{name}.wav"
    f.write_bytes(b"RIFF" + name.encode())
    return f


sd = app.tmp / "SD"
A, B, M = (sd / "ProfilesV3" / f"{x}.sdProfile" for x in "ABM")
pg, pg2 = A / "Profiles" / "PAGE1" / "manifest.json", A / "Profiles" / "PAGE2" / "manifest.json"
pgb, pgm = B / "Profiles" / "PAGEB" / "manifest.json", M / "Profiles" / "PAGEM" / "manifest.json"
fold, fid, fpage, _ = cm.sd_folder("Clips", [cm.sd_play(wav("in folder"), "In folder", volume=40)], 4, 3)
fpg = A / "Profiles" / fid.upper() / "manifest.json"
web = {"UUID": "com.elgato.streamdeck.system.website", "Name": "Website", "Settings": {"path": "https://x"}, "States": [{"Title": "Site"}]}
KEYS = {"0,0": cm.sd_stop_key(), "1,0": fold, "2,0": cm.sd_wrap("Random Action", "Hype", [cm.sd_play(wav("h1"), "H1", volume=25),
                                                                                        cm.sd_play(wav("h2"), "H2", volume=25)]),
        "3,0": cm.sd_play(wav("preset"), "Preset", volume=30), "0,1": web, "1,1": cm.sd_play(wav("big_laugh_both"))}
board = lambda acts: {"Controllers": [{"Type": "Keypad", "Actions": acts}]}


def man(uuid, name, *pages):
    return {"Device": {"Model": "m", "UUID": uuid}, "Name": name, "Pages": {"Current": pages[0], "Default": "x", "Pages": list(pages)}}


for f, d in ((A / "manifest.json", man("dev", "Live", "page1", "page2")), (pg, board(KEYS)), (fpg, fpage), (pg2, board({})),
             (B / "manifest.json", man("dev", "Other", "pageb")), (pgb, board({"0,0": cm.sd_stop_key()})),
             (M / "manifest.json", man("dev2", "Mini deck", "pagem")), (pgm, board({"0,0": cm.sd_stop_key()}))):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d))
cm.SD_DIR = sd
cm.sd_connected = lambda: set()
XL_ = "XL 4x3" if AGAIN else "[connected] XL 4x3"
XL = f"This PC - {XL_}"  # as it's listed here
cm.sd_devices = lambda *a, **k: ({"Aaa first 5x3": ("m", "dev9", 5, 3), XL_: ("m", "dev", 4, 3)} if AGAIN else
                                 {XL_: ("m", "dev", 4, 3), "Mini 3x2": ("m", "dev2", 3, 2)})


def push(writes, folders, *a, **k):
    app.sent.append(dict(writes))
    for f, d in writes.items():
        Path(f).parent.mkdir(parents=True, exist_ok=True)
        Path(f).write_bytes(d if isinstance(d, bytes) else json.dumps(d).encode())
    return "backup.zip"


cm.sd_push = push
app.start()
deck, save = app.api("editor"), app.api("soundboard")
V = save.view
page = app.tab("Stream Deck soundboard")
app.pump(0.3)
grid, sounds = V["grid"], save.sounds
tree = next(w for w in walk(page) if isinstance(w, ttk.Treeview))
status = next(x for x in walk(page) if isinstance(x, ttk.Label) and "Status" in str(x.cget("style")))
NEW = V["new"]
if AGAIN:  # plugged out: its label is another one, and another deck comes first - still this deck, its grid and its page
    assert save.device() == XL and grid.size == (4, 3) and "Live" in V["onto"].get() and V["page"].get() == "Page 2", (
        save.device(), grid.size, V["onto"].get(), V["page"].get())
    app.close()
    print("remembered deck ok")
    sys.exit(0)


def O_private(f):
    return app.api("obs")["private"](f)


def text(pos):
    return str(grid.tiles[pos].cget("text"))


def click(pos, double=False):
    app.click(grid.tiles[pos], double=double)


def pick(*names):
    tree.selection_set([str(i) for i, s in enumerate(sounds) if s["title"] in names])
    tree.event_generate("<ButtonRelease-1>", x=1, y=1)  # (by hand)
    app.pump(0.05)


def mapped():
    return {s["title"]: s["key"] for s in sounds if s["key"]}


def add(*names):
    app.picks.append([wav(n) for n in names])
    app.button("Add files...", page).invoke()
    app.pump(0.05)


def keys(p=pg):
    return deck["keys"](p)


def files(a):
    return [Path(s["Settings"]["path"]).stem for s in cm.sd_sounds(a)]


def inside(a):
    """The sounds in the folder a key opens, in order."""
    p = next(q for _, q in deck["pages"](V["onto"].get()) if q.parent.name.lower() == a["Settings"]["ProfileUUID"].lower())
    k = keys(p)
    return [Path(k[x]["Settings"]["path"]).stem for x in sorted(k, key=cm.sd_order) if k[x]["UUID"] == cm.SD_PLAY]


def send():
    app.button("Send to Stream Deck", page).invoke()
    assert app.wait(lambda: not deck["saving"](), 10)
    app.pump(0.1)


def kind(name):
    V["kind"].set(name)
    app.pump(0.05)


def ok(*why):
    assert not app.errors and not app.boxes, (why, app.errors, app.boxes)


def clear():
    app.button("Clear all", page).invoke()
    app.pump(0.05)


# 1. it sees the Stream Deck: the connected one first, its profiles and pages, and what's on the keys
assert save.device() == XL and grid.size == (4, 3)
assert [x for x in V["profiles"]()] == [NEW, *[x for x in deck["profiles"]() if "Mini" not in x]], V["profiles"]()
assert "Live" in V["onto"].get() and V["page"].get() == "Page 1" and V["pages"]() == ["Page 1", "Page 2", "Folder: Clips"]
assert text("2,0") == "Hype\nRandom x2" and text("0,0") == "STOP\nStop audio" and text("3,0") == "Preset\nSound"
assert text("1,0").startswith("Clips\n") and text("1,1") == "Big Laugh\nSound" and text("2,1") == "3,2", text("1,1")  # by its sound
V["page"].set("Page 2")
app.pump(0.05)
assert text("2,0") == "3,1"
V["page"].set("Page 1")
app.pump(0.05)
ok("seen")
print("sees the decks, profiles, pages and their keys ok")

# 2. sounds picked in the list stay picked when a key is clicked, and go there
add("laugh 1", "laugh 2", "boom", "airhorn")
assert not mapped() and text("2,1") == "3,2"  # nothing is put anywhere by itself on a page that's in use
pick("Laugh 1", "Laugh 2")
click("2,1")
assert [sounds[int(i)]["title"] for i in tree.selection()] == ["Laugh 1", "Laugh 2"], tree.selection()
app.button("Picked sounds here", page).invoke()
app.pump(0.05)
assert mapped() == {"Laugh 1": "3,2", "Laugh 2": "3,2"} and text("2,1") == "Laugh\nRandom x2", text("2,1")  # named after them
# a key's sounds show selected when it's clicked; a kind that can't hold them is refused and changes nothing else
tree.selection_set([])
click("3,1")
click("2,1")
assert [sounds[int(i)]["title"] for i in tree.selection()] == ["Laugh 1", "Laugh 2"]
kind("Single sound")
assert V["kind"].get() == "Random Action" and "2 sounds" in status.cget("text") and text("2,1") == "Laugh\nRandom x2", status.cget("text")
assert text("2,0") == "Hype\nRandom x2"
for k, shown in (("Multi Action", "Laugh\nMulti x2"), ("Folder", "Laugh\nFolder x2")):
    kind(k)
    assert text("2,1") == shown, text("2,1")
V["title"].set("My laughs")
app.pump(0.05)
assert text("2,1") == "My laughs\nFolder x2"
pick("Boom")
click("3,1")
app.button("Picked sounds here", page).invoke()
send()
k = keys()
assert k["2,1"]["UUID"] == cm.SD_FOLDER and cm.sd_title(k["2,1"]) == "My laughs" and inside(k["2,1"]) == ["laugh 1", "laugh 2"]
assert k["3,1"]["UUID"] == cm.SD_PLAY and files(k["3,1"]) == ["boom"] and cm.sd_title(k["3,1"]) == "Boom"
assert {p: k[p] for p in KEYS} == KEYS and len(app.sent) == 1 and not deck["pending"]()  # what was there: untouched
assert not mapped() and len(sounds) == 4 and text("2,1").startswith("My laughs") and "3 sound(s)" in status.cget("text"), status.cget("text")
app.button("Undo", page).invoke()
assert keys() == KEYS and text("2,1") == "3,2"  # one undo
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10)
ok("put")
# nothing on a key: said. A file that's gone: said, nothing changed. Stream Deck running: asks; No = nothing changed
n = len(app.sent)
app.button("Send to Stream Deck", page).invoke()
assert "on keys first" in app.boxes.pop()[2] and len(app.sent) == n
pick("Boom")
click("2,1")
app.button("Picked sounds here", page).invoke()
(snd / "boom.wav").rename(snd / "gone")
app.button("Send to Stream Deck", page).invoke()
assert "no longer exist" in app.boxes.pop()[2] and keys() == KEYS and mapped() == {"Boom": "3,2"}
(snd / "gone").rename(snd / "boom.wav")
cm.sd_running = lambda: True
app.yes.append(False)
app.button("Send to Stream Deck", page).invoke()
assert app.asked[-1][1] == "Close Stream Deck" and keys() == KEYS and mapped() == {"Boom": "3,2"} and len(app.sent) == n
cm.sd_running = lambda: False
ok("refused")
print("picked sounds, a clicked key, the action and name; sent as one change; undo; refused ok")

# 3. onto keys in use: added to a randomizer, a sound key, a folder (as they're set, not as theirs); anything else refused at once
pick("Boom")
click("0,0")
app.button("Picked sounds here", page).invoke()
assert "something else" in status.cget("text") and mapped() == {"Boom": "3,2"}
clear()
add("a1", "a2", "a3")
V["settings"]["volume"].set(80)
pick("A1")
click("2,0")
assert V["kind"].get() == "Random Action" and V["title"].get() == "Hype"  # what's there
app.button("Picked sounds here", page).invoke()
assert text("2,0") == "Hype\n+1 to add", text("2,0")
pick("A2")
click("1,0")
assert V["kind"].get() == "Folder"
app.button("Picked sounds here", page).invoke()
pick("A3")
click("3,0")
app.button("Picked sounds here", page).invoke()
send()
k = keys()
assert files(k["2,0"]) == ["h1", "h2", "a1"] and cm.sd_title(k["2,0"]) == "Hype" and inside(k["1,0"]) == ["in folder", "a2"]
assert files(k["3,0"]) == ["preset", "a3"] and k["3,0"]["UUID"] == cm.SD_KINDS["Random Action"] and cm.sd_title(k["3,0"]) == "Preset"
assert [s["Settings"]["volume"] for s in cm.sd_sounds(k["2,0"])] == [25, 25, 100], "as it's set in the list"
app.button("Undo", page).invoke()
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10) and keys() == KEYS
assert inside(KEYS["1,0"]) == ["in folder"], "Undo takes back what went inside a folder too"
ok("in use")
print("onto keys in use: added; anything else refused ok")

# several at once onto one key that's there: all of them, whatever kind it is
clear()
add("a1", "a2", "a3")
for pos, uid in (("2,0", cm.SD_KINDS["Random Action"]), ("1,0", cm.SD_FOLDER), ("3,0", cm.SD_KINDS["Random Action"])):
    pick("A1", "A2", "A3")
    click(pos)
    app.button("Picked sounds here", page).invoke()
    assert text(pos).endswith("+3 to add") and "make it" not in status.cget("text"), (text(pos), status.cget("text"))
    send()
    ok("several onto", pos)
    k = keys()[pos]
    assert k["UUID"] == uid and (inside(k) if pos == "1,0" else files(k))[-3:] == ["a1", "a2", "a3"], (pos, files(k), pos == "1,0" and inside(k))
    app.button("Undo", page).invoke()
    deck["save"](auto=True)
    assert app.wait(lambda: not deck["saving"](), 10) and keys() == KEYS
# what was sent inside a folder, and on a page the editor hasn't shown: each Undo takes one send back, also two in a row
# without sending between; then it's sent and gone from Stream Deck's own files too; Redo brings it back
clear()
add("u1", "u2")
pick("U1")
click("1,0")
app.button("Picked sounds here", page).invoke()
send()
V["page"].set("Page 2")
app.pump(0.05)
pick("U2")
click("0,0")
app.button("Picked sounds here", page).invoke()
send()
assert files(keys(pg2)["0,0"]) == ["u2"] and inside(KEYS["1,0"]) == ["in folder", "u1"] and not deck["pending"]()
for _ in range(2):
    app.button("Undo", page).invoke()
assert not keys(pg2) and inside(KEYS["1,0"]) == ["in folder"] and len(deck["pending"]()) == 2, (keys(pg2), inside(KEYS["1,0"]), deck["pending"]())
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10) and not deck["pending"]()
assert "u1" not in fpg.read_text() and "u2" not in pg2.read_text() and "in folder" in fpg.read_text()
redo = app.tab("Stream Deck editor") and next(b for b in walk(app.nb.nametowidget(app.nb.select())) if isinstance(b, ttk.Button) and b.cget("text") == "Redo")
redo.invoke()
assert inside(KEYS["1,0"]) == ["in folder", "u1"] and not keys(pg2)
app.button("Undo", page).invoke()
app.tab("Stream Deck soundboard")
app.pump(0.2)
V["page"].set("Page 1")
assert keys() == KEYS and not deck["pending"]()
ok("undo across pages")
clear()
print("several sounds at once onto a key in use; Undo takes back what was sent in folders and on other pages ok")

# 4. keys that are there: another action, another name (one change each), edited, moved, cleared, a folder opened and left
click("2,0")
for k, uid in (("Multi Action", cm.SD_KINDS["Multi Action"]), ("Folder", cm.SD_FOLDER), ("Random Action", cm.SD_KINDS["Random Action"])):
    kind(k)
    assert keys()["2,0"]["UUID"] != uid  # picked, not done yet
    app.button("Change key", page).invoke()
    app.pump(0.05)
    a = keys()["2,0"]
    assert a["UUID"] == uid and cm.sd_title(a) == "Hype" and (inside(a) if k == "Folder" else files(a)) == ["h1", "h2"], (k, a)
kind("Single sound")
app.button("Change key", page).invoke()
assert "2 sounds" in status.cget("text") and keys()["2,0"]["UUID"] == cm.SD_KINDS["Random Action"]
V["title"].set("Hyped")
app.button("Change key", page).invoke()
assert cm.sd_title(keys()["2,0"]) == "Hyped" and text("2,0") == "Hyped\nRandom x2"
click("0,1")  # a website key: its name can change, its action can't
kind("Random Action")
app.button("Change key", page).invoke()
assert "sound key" in status.cget("text") and keys()["0,1"] == web
click("0,1")
V["title"].set("My site")
app.button("Change key", page).invoke()
assert cm.sd_title(keys()["0,1"]) == "My site" and keys()["0,1"]["UUID"] == web["UUID"]
real_dialog = cm.ui_key_dialog
cm.ui_key_dialog = lambda parent, a: dict(copy.deepcopy(a), States=[{"Title": "Edited"}])
click("3,0")
app.button("Edit key...", page).invoke()
app.pump(0.05)
assert cm.sd_title(keys()["3,0"]) == "Edited"
cm.ui_key_dialog = real_dialog
V["swap"]("2,0", "3,2")  # dragged onto an empty key, then onto one in use
assert not keys().get("2,0") and cm.sd_title(keys()["3,2"]) == "Hyped"
V["swap"]("3,2", "3,0")
assert cm.sd_title(keys()["3,0"]) == "Hyped" and cm.sd_title(keys()["3,2"]) == "Edited"
app.yes.append(False)
click("3,0")
app.button("Clear key", page).invoke()
assert keys().get("3,0") and "Delete" in app.asked[-1][1]
app.yes.append(True)
app.button("Clear key", page).invoke()
assert not keys().get("3,0") and text("3,0") == "4,1"
click("1,0", double=True)
assert V["page"].get() == "Folder: Clips" and text("1,0") == "In folder\nSound", (V["page"].get(), text("1,0"))
click("0,0", double=True)
assert V["page"].get() == "Page 1"
while keys() != KEYS:
    app.button("Undo", page).invoke()
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10) and not deck["pending"]()
ok("keys there")
print("keys there: action, name, edit, move, clear, folders opened ok")

# 5. in sets of N, from the clicked key on, on the free keys: named after their sounds; what doesn't fit stays in the list
clear()
add(*[f"line {i}" for i in range(1, 8)], "zap 1", "zap 2")
click("0,0")
V["per"].set(3)
V["set_kind"].set("Random Action")
app.button("Assign in sets", page).invoke()
app.pump(0.05)
assert mapped() == {**{f"Line {i}": "3,2" for i in (1, 2, 3)}, **{f"Line {i}": "4,2" for i in (4, 5, 6)},
                    **{n: "1,3" for n in ("Line 7", "Zap 1", "Zap 2")}}, mapped()
assert text("2,1") == "Line\nRandom x3" and text("3,1") == "Line\nRandom x3" and text("0,2") == "Line 7 + 2 more\nRandom x3", text("0,2")
send()
assert [len(files(keys()[p])) for p in ("2,1", "3,1", "0,2")] == [3, 3, 3] and files(keys()["2,1"]) == ["line 1", "line 2", "line 3"]
app.button("Undo", page).invoke()
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10)
# only the picked ones; as Folders; one by one; more sets than free keys: the rest stays, for another page
pick("Zap 1", "Zap 2")
V["set_kind"].set("Folder")
V["per"].set(2)
app.button("Assign in sets", page).invoke()
assert mapped() == {"Zap 1": "3,2", "Zap 2": "3,2"} and text("2,1") == "Zap\nFolder x2", (mapped(), text("2,1"))
V["per"].set(99)
app.button("Assign in sets", page).invoke()
assert "11" in status.cget("text") and mapped() == {"Zap 1": "3,2", "Zap 2": "3,2"}, status.cget("text")  # a folder here holds 11
click("2,2")
V["set_kind"].set("Single sound")
pick(*[f"Line {i}" for i in range(1, 8)])
app.button("Assign in sets", page).invoke()
assert mapped() == {"Zap 1": "3,2", "Zap 2": "3,2", "Line 1": "3,3", "Line 2": "4,3"} and "5 sound(s)" in status.cget("text"), (
    mapped(), status.cget("text"))
assert [sounds[int(i)]["title"] for i in tree.selection()] == [f"Line {i}" for i in range(3, 8)]  # (picked: ready for the next)
send()
assert [s["title"] for s in sounds if not s["key"]] == [s["title"] for s in sounds] and inside(keys()["2,1"]) == ["zap 1", "zap 2"]
V["page"].set("Page 2")
click("0,0")
pick(*[f"Line {i}" for i in range(3, 8)])
V["set_kind"].set("Multi Action")
V["per"].set(5)
app.button("Assign in sets", page).invoke()
send()
assert files(keys(pg2)["0,0"]) == [f"line {i}" for i in range(3, 8)] and keys(pg2)["0,0"]["UUID"] == cm.SD_KINDS["Multi Action"]
ok("sets")
print("in sets of N: random, folders, singles, multi; only free keys; the rest on another page ok")

# 6. what Stream Deck changed meanwhile: seen on Refresh (new page, new key, new name), and never written over
V["page"].set("Page 1")
app.pump(0.05)
d = json.loads(pg.read_text())
d["Controllers"][0]["Actions"]["3,1"] = cm.sd_play(wav("from stream deck"), "From SD")
pg.write_text(json.dumps(d))
pg3 = A / "Profiles" / "PAGE3" / "manifest.json"
pg3.parent.mkdir()
pg3.write_text(json.dumps(board({"0,0": cm.sd_play(wav("third"), "Third")})))
(A / "manifest.json").write_text(json.dumps(man("dev", "Live renamed", "page1", "page2", "page3")))
assert not deck["pending"]()  # what Stream Deck changed is no change of ours: never sent over it
app.button("Refresh", page).invoke()
assert app.wait(lambda: "Page 3" in V["pages"](), 10), V["pages"]()
assert "Live" in V["onto"].get() and V["page"].get() == "Page 1" and text("3,1") == "From SD\nSound", (V["onto"].get(), text("3,1"))
assert not deck["pending"]()
pick("Zap 1")
click("2,0")
app.button("Picked sounds here", page).invoke()
send()
on_disk = json.loads(pg.read_text())["Controllers"][0]["Actions"]
assert cm.sd_title(on_disk["3,1"]) == "From SD" and files(on_disk["2,0"])[-1] == "zap 1", on_disk["3,1"]
# a change not sent yet survives a Refresh; so does one undo of what was sent
deck["change"](lambda edit: cm.sd_label(cm.sd_keypad(edit(pg))["2,0"], prefix="New "), "not sent yet")
app.button("Refresh", page).invoke()
app.pump(1.0)
assert cm.sd_title(keys()["2,0"]) == "New Hype" and deck["pending"]()
app.button("Undo", page).invoke()
app.button("Undo", page).invoke()
assert files(keys()["2,0"]) == ["h1", "h2"], files(keys()["2,0"])
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10)
ok("refresh")
print("changes made in Stream Deck: seen on Refresh, never written over ok")

# sounds waiting to be added to a key go with it when it's moved
pick("Zap 1")
click("2,0")
app.button("Picked sounds here", page).invoke()
V["swap"]("1,1", "2,0")  # another key dragged onto it: they swap places
assert mapped() == {"Zap 1": "2,2"} and cm.sd_title(keys()["1,1"]) == "Hype" and text("1,1") == "Hype\n+1 to add", (mapped(), text("1,1"))
V["swap"]("1,1", "2,0")  # and the key itself dragged back
assert mapped() == {"Zap 1": "3,1"} and text("2,0") == "Hype\n+1 to add", mapped()
send()
# there already: nothing is changed, sent or undone for it
pick("Zap 1")
click("2,0")
app.button("Picked sounds here", page).invoke()
n, was = len(app.sent), copy.deepcopy(keys())
app.button("Send to Stream Deck", page).invoke()
assert len(app.sent) == n and keys() == was and "already" in status.cget("text"), status.cget("text")
app.button("Clear key", page).invoke()
# the real send, with a Stream Deck that writes a change of its own as it closes: both are there, and Undo takes back only ours
fake, n_undo = cm.sd_push, len(files(keys()["2,0"]))


def closing():
    d = json.loads(pg.read_text())
    d["Controllers"][0]["Actions"]["2,2"] = cm.sd_play(wav("as it closed"), "As it closed")
    pg.write_text(json.dumps(d))
    return True


cm.sd_push, cm.sd_running, cm.sd_stop, cm.sd_start = REAL_PUSH, lambda: True, closing, lambda: None
pick("Zap 2")
click("2,0")
app.button("Picked sounds here", page).invoke()
app.yes.append(True)
send()


def disk():
    return json.loads(pg.read_text())["Controllers"][0]["Actions"]


assert files(disk()["2,0"])[-1] == "zap 2" and cm.sd_title(disk()["2,2"]) == "As it closed" == cm.sd_title(keys()["2,2"])
assert not deck["pending"]() and text("2,2") == "As it closed\nSound"
cm.sd_stop = lambda: True
app.button("Undo", page).invoke()
assert files(keys()["2,0"])[-1] != "zap 2" and cm.sd_title(keys()["2,2"]) == "As it closed"
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10)
assert len(files(disk()["2,0"])) == n_undo and cm.sd_title(disk()["2,2"]) == "As it closed"
cm.sd_push, cm.sd_running = fake, lambda: False
ok("real send")
print("the real send: what Stream Deck writes as it closes is kept, Undo takes back only ours ok")

# 7. another deck: its own profiles and grid; a key outside it, or one mistake, never blanks the rest; a new profile as before
clear()
add("far", "near", "pair 1", "pair 2")
pick("Far")
click("3,2")
app.button("Picked sounds here", page).invoke()
pick("Near")
click("2,1")
app.button("Picked sounds here", page).invoke()
V["device"].set("This PC - Mini 3x2")
app.pump(0.1)
assert V["profiles"]() == [NEW, next(x for x in deck["profiles"]() if "Mini" in x)] and grid.size == (3, 2)
assert "Mini" in V["onto"].get() and text("0,0") == "STOP\nStop audio" and text("2,1") == "Near\nSingle", text("2,1")
assert "outside" in status.cget("text")
app.button("Send to Stream Deck", page).invoke()
assert "outside" in app.boxes.pop()[2] and "2,1" not in keys(pgm)
# a page with no free key left: said, and nothing that's assigned is taken back
deck["change"](lambda edit: cm.sd_keypad(edit(pgm)).update({f"{c},{r}": cm.sd_stop_key() for c in range(3) for r in range(2)}), "full")
was = mapped()
pick("Pair 1", "Pair 2")
app.button("Assign in sets", page).invoke()
assert "no free key" in status.cget("text") and mapped() == was, status.cget("text")
app.button("Undo", page).invoke()
V["onto"].set(NEW)
app.pump(0.1)
assert text("0,0").endswith("\nauto") and text("2,1") == "Near\nSingle", (text("0,0"), text("2,1"))  # blank, filled by itself
pick("Pair 1", "Pair 2")
click("0,1")
app.button("Picked sounds here", page).invoke()
kind("Folder")
assert text("0,1") == "Pair\nFolder x2"
pick("Far")
tree.event_generate("<<TreeviewSelect>>")
app.button("Unassign", page).invoke()
app.button("Send to Stream Deck", page).invoke()
app.pump(0.1)
out = next(cm.SD_OUT.glob("*.streamDeckProfile"))
import zipfile
with zipfile.ZipFile(out) as z:
    parts = [json.loads(z.read(n)) for n in z.namelist() if n.endswith("manifest.json")]
top = cm.sd_keypad(next(p for p in parts if p.get("Name") and "Controllers" in p))
assert top["0,1"]["UUID"] == cm.SD_FOLDER and cm.sd_title(top["0,1"]) == "Pair" and cm.sd_title(top["2,1"]) == "Near"
ok("new profile")
print("another deck; mistakes never blank the grid; a new profile with a folder key ok")

# what can't play is marked; levels: a sound too quiet at full volume gets a louder copy, one too loud its volume; nothing else
V["device"].set(XL)
app.pump(0.1)
V["onto"].set(next(x for x in V["profiles"]() if "Live" in x))
V["page"].set("Page 1")
deck["change"](lambda edit: cm.sd_keypad(edit(pg)).update({"2,2": cm.sd_play("C:/not/there.wav", "Gone")}), "a key whose file is gone")
assert str(grid.tiles["2,2"].cget("bg")).lower() == cm.UI["missing"].lower(), grid.tiles["2,2"].cget("bg")
app.button("Undo", page).invoke()
clear()
for n, a in (("quiet", 0.01), ("noisy", 0.9)):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc='{a}*sin(2*PI*440*t)':s=44100:d=1", str(snd / f"{n}.wav")],
                   check=True, creationflags=cm.NO_WINDOW)
app.picks.append([snd / "noisy.wav", snd / "quiet.wav"])
app.button("Add files...", page).invoke()
log = []


def in_levels(*steps):
    """Answer the Sound levels window once it's there: wait till everything is verified, then do these, one after the other."""
    t0, todo = time.time(), list(steps)

    def poll():
        w = next((x for x in app.windows() if x.title() == "Sound levels"), None)
        b = w and next((x for x in walk(w) if isinstance(x, ttk.Button) and str(x.cget("text")).startswith(("Apply", "Verifying", "Nothing"))), None)
        assert not b or not str(b.cget("text")).startswith("Verifying") or b.instate(["disabled"]), "Apply before it's verified"
        if not b or str(b.cget("text")).startswith("Verifying"):
            assert time.time() - t0 < 30, (w, b and b.cget("text"))
            return app.root.after(50, poll)
        tv = next(x for x in walk(w) if isinstance(x, ttk.Treeview))
        log.append({tv.item(i, "values")[0]: tv.item(i, "values")[-1] for i in tv.get_children()})
        step = todo.pop(0)
        step(w, tv, b)
        if todo:
            app.root.after(700, poll)  # (what's to be played is made first)
    app.root.after(50, poll)


def play(name, button):
    def step(w, tv, b):
        tv.selection_set(next(i for i in tv.get_children() if tv.item(i, "values")[0] == name))
        app.button(button, w).invoke()
    return step


def close(w, tv, b):
    app.button("Close", w).invoke()


def apply(w, tv, b):
    assert b.instate(["!disabled"]), b.cget("text")
    b.invoke()


# played before anything is applied: as it is now, and as it will be (measured: what's really played). Close = nothing changed
in_levels(play("Quiet", "Play as it is now"), play("Quiet", "Play as it will be"), play("Noisy", "Play as it will be"), close)
app.button("Check levels...", page).invoke()
app.pump(0.2)
heard = [x for x in app.played if x is not None]
assert len(heard) == 3 and heard[0] < -40 and abs(heard[1] + 20) < 0.3 and abs(heard[2] + 20) < 1, app.played
assert "plays at -20" in log[-1]["Quiet"] and "plays at -" in log[-1]["Noisy"] and app.played[-1] is None, log[-1]  # (stopped on close)
assert [(s["path"], s["volume"]) for s in sounds] == [(snd / "noisy.wav", 100), (snd / "quiet.wav", 100)], sounds
# one that can't be verified is never applied: said in its row, the rest is applied
real_louder = cm.sd_louder
cm.sd_louder = lambda path, db: (str(snd / "noisy.wav"), db)  # (clips: not the sound that was asked for)
noted = []


def note_of(w, tv, b):
    noted.extend(str(x.cget("text")) for x in walk(w) if isinstance(x, ttk.Label) and "Status" in str(x.cget("style")))


in_levels(play("Quiet", "Play as it will be"), note_of, apply)
app.button("Check levels...", page).invoke()
app.pump(0.2)
cm.sd_louder = real_louder
assert any("NOT applied" in str(x) for x in noted), noted
assert "NOT applied" in log[-1]["Quiet"] and sounds[1]["path"] == snd / "quiet.wav" and sounds[1]["volume"] == 100, (log[-1], sounds)
assert sounds[0]["volume"] < 20
sounds[0]["volume"] = 100
in_levels(apply)
app.button("Check levels...", page).invoke()
app.pump(0.2)
q, n = next(s for s in sounds if s["title"] == "Quiet"), next(s for s in sounds if s["title"] == "Noisy")
assert Path(q["path"]).is_relative_to(cm.SD_LOUD) and q["volume"] == 100 and abs(cm.sd_listen(q["path"])["level"] + 20) < 0.2, q
assert Path(n["path"]) == snd / "noisy.wav" and n["volume"] < 20 and "1 louder cop" in status.cget("text"), (n, status.cget("text"))
assert O_private(q["path"]) == O_private(snd / "quiet.wav") is False
app.api("obs")["mark"]([snd / "quiet.wav"])
assert app.wait(lambda: O_private(snd / "quiet.wav") and O_private(q["path"]), 8)  # a copy of a private sound is as private
# new sounds tuned as they're added: shown and verified first too; Close = added, not changed
auto = next(c for c in walk(page) if isinstance(c, ttk.Checkbutton) and "Tune new sounds" in str(c.cget("text")))
auto.invoke()
for answer_, vol in ((close, 100), (apply, None)):
    clear()
    app.picks.append([snd / "noisy.wav"])
    in_levels(answer_)
    app.button("Add files...", page).invoke()
    app.pump(0.2)
    assert sounds[0]["volume"] == vol if vol else sounds[0]["volume"] < 20, sounds
auto.invoke()
# the original gone: its copy stays as private as it was (and one whose origin can't be read is private)
copies = cm.SD_LOUD / "0123456789ab"
copies.mkdir(parents=True)
(copies / "x.wav").write_bytes(b"RIFF")
assert O_private(copies / "x.wav")
(copies / "from.json").write_text(json.dumps({"src": str(snd / "quiet.wav"), "db": 3.0}))
(snd / "quiet.wav").rename(snd / "elsewhere.wav")
assert app.wait(lambda: O_private(copies / "x.wav"), 8)
(copies / "from.json").write_text(json.dumps({"src": str(snd / "noisy.wav"), "db": 3.0}))
assert app.wait(lambda: not O_private(copies / "x.wav"), 8)
# a Refresh that was looking while something was sent never brings the old page back
real_profiles, was = cm.sd_profiles, copy.deepcopy(keys())
cm.sd_profiles = lambda *a: (time.sleep(0.6), real_profiles(*a))[1]
app.button("Refresh", page).invoke()
app.pump(0.1)
deck["change"](lambda edit: cm.sd_keypad(edit(pg)).update({"2,2": cm.sd_play(snd / "noisy.wav", "Meanwhile")}), "meanwhile")
deck["save"](auto=True)
app.pump(1.5)
cm.sd_profiles = real_profiles
assert cm.sd_title(keys()["2,2"]) == "Meanwhile" and not deck["pending"]()
app.button("Undo", page).invoke()
assert keys() == was
deck["save"](auto=True)
assert app.wait(lambda: not deck["saving"](), 10)
ok("levels")
print("levels: played and verified first; up by a louder copy, down by the volume; missing files marked ok")

# 8. the deck, profile and page are there again next time, also when the deck's label changed
V["device"].set(XL)
app.pump(0.1)
V["onto"].set(next(x for x in V["profiles"]() if "Live" in x))
V["page"].set("Page 2")
app.pump(0.05)
saved = app.close()
sc = saved["streamdeck"]
r = subprocess.run([sys.executable, "-u", __file__, REPO], env={**os.environ, "CM_SB_AGAIN": json.dumps({
    **sc, "device": sc["device"], "cols": 9, "rows": 9})}, capture_output=True, text=True, timeout=120)
assert r.returncode == 0 and "remembered deck ok" in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]
print("drive soundboard ok")
