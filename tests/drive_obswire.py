"""The OBS tab started through Denwright's quick wire (CM_OBS_PORT / CM_OBS_PASSWORD), in the main window: each case is
the whole app in its own process (the environment is read as the app starts), with two FAKE OBSes on 127.0.0.1 (the
wired one, and the one in the user's own settings) - the real OBS is never touched (harness.safe_obs). Covers: it
connects by itself with what it was started with and says so; neither the fields nor the settings file ever hold it
(while open, saved, closed, after Disconnect); what it starts doesn't inherit it; Connect afterwards uses the user's own
values; a wrong password stops, and "connect" stays as the user had it; a port that can't be one is ignored.
Usage: python -u drive_obswire.py <repo>"""
import json
import os
import re
import subprocess
import sys

from harness import REPO, App, cm
from cmlib.selftest import FakeObs

OWN, WIRED = "pw-own", "pw-wired-7f3a"
case = os.environ.pop("CM_WIRE_CASE", "")


class Counted(FakeObs):
    tries = 0

    def _serve(self, c):
        self.tries += 1
        super()._serve(c)


def child():
    """One case, in the app."""
    had, port = json.loads(os.environ.pop("CM_WIRE_HAD")), int(os.environ.pop("CM_WIRE_PORT"))
    own = had["port"]
    seen = subprocess.run([sys.executable, "-c", "import os; print([k for k in os.environ if k.startswith('CM_OBS_')])"],
                          capture_output=True, text=True, timeout=60).stdout.strip()
    assert seen == "[]", f"what the app starts inherits {seen}"
    app = App({"obs": had})
    app.obs_ports.update((port, own))
    cfg, real_obs = {}, cm.obs_tab

    def obs_page(page, c, *a):
        cfg.update(all=c)
        api = real_obs(page, c, *a)
        if case == "early":  # Connect pressed before it connected by itself
            app.button("Connect", page).invoke()
        return api
    cm.obs_tab = obs_page
    app.start()
    page, O = app.tab("OBS"), app.api("obs")
    v, st = O["vars"], O["state"]

    def must(cond, secs, what):
        assert app.wait(cond, secs), f"{what} | conn {v['conn'].get()!r} | errors {app.errors[-2:]}"

    def fields():
        assert (v["port"].get(), v["password"].get()) == (str(own), OWN), f"in the fields: {v['port'].get()}"

    def settings(text, connect):
        o = json.loads(text)["obs"]
        assert o["port"] == own and cm.secret_read(o["password"]) == OWN, o
        assert o["connect"] is connect, f"connect is {o['connect']}"
        assert WIRED not in text and "pw-nope" not in text and not re.search(rf"\b{port}\b", text), text

    def connected(to):
        must(lambda: st["client"] and st["client"].connected and st["client"].port == to, 10, f"connected to {to}")
        must(lambda: f"Connected to OBS 30.2.0 on 127.0.0.1:{to}" in v["conn"].get(), 5, "says so")
        assert v["conn"].get().startswith("Denwright's quick wire: ") == (to == port), v["conn"].get()
        assert app.button("Disconnect", page)
        must(lambda: len(O["scenes"].winfo_children()) == 2, 5, "its scenes")

    if case in ("ignored", "early"):  # as if it wasn't there
        connected(own)
        app.pump(2)  # past when it would connect by itself
        connected(own)
    elif case == "wrong":
        must(lambda: v["conn"].get().startswith("Denwright's quick wire: Wrong password"), 10, "wrong password said")
        must(lambda: st["client"] is None and app.button("Connect", page), 5, "stopped")
        app.pump(2.5)  # longer than the wait before a second try
        assert st["client"] is None
    else:
        connected(port)
    fields()
    O["save"]()
    cm.settings_put(**cfg["all"])  # (what the main window writes)
    settings(cm.SETTINGS.read_text(), had["connect"] or case == "early")
    if case in ("stopped", "own"):
        app.button("Disconnect", page).invoke()
        assert st["client"] is None and v["conn"].get() == "Disconnected."
        fields()
    if case in ("own", "wrong"):  # Connect: the user's own values, kept as always
        app.button("Connect", page).invoke()
        connected(own)
        fields()
    saved = app.close()
    settings(json.dumps(saved), True if case in ("own", "wrong", "early") else had["connect"])
    print("case ok")


def run(name, port=None, password=WIRED, connect=False):
    """One case in a process of its own -> how often each fake OBS was reached: (the wired one, the user's own)."""
    wired, own = Counted(WIRED), Counted(OWN)
    try:
        p = subprocess.run([sys.executable, "-u", __file__, REPO], capture_output=True, text=True, timeout=150, env={
            **os.environ, "CM_OBS_PORT": port or str(wired.port), "CM_OBS_PASSWORD": password, "CM_WIRE_CASE": name,
            "CM_WIRE_PORT": str(wired.port),
            "CM_WIRE_HAD": json.dumps({"port": own.port, "password": OWN, "connect": connect})})
        assert p.returncode == 0, f"{name}, connect {connect}: {p.stdout}\n{p.stderr}"
        return wired.tries, own.tries
    finally:
        wired.stop()
        own.stop()


if case:
    child()
else:
    import importlib.util
    from unittest import mock
    with mock.patch.object(importlib.util, "find_spec", lambda name: None), mock.patch.object(
            subprocess, "check_call") as pip, mock.patch.dict(os.environ, {"CM_OBS_PASSWORD": WIRED}):
        cm.need_numpy()  # from source without numpy: pip runs before the app has read what it was started with
    env = pip.call_args.kwargs.get("env") or {"CM_OBS_PASSWORD": "inherited"}
    assert "CM_OBS_PASSWORD" not in env and "PATH" in env, "pip inherits the password"
    for had in (False, True):  # (connect in the user's settings: not the user's own OBS as well)
        assert run("wired", connect=had) == (1, 0)
    print("wired: connected by itself and says so; the fields, the settings and what it starts don't have it")
    assert run("stopped", connect=True) == (1, 0)
    print("wired, then Disconnect: the settings stay as the user had them")
    assert run("own") == (1, 1)
    print("wired, Disconnect, Connect: the user's own port and password")
    assert run("early") == (0, 1)
    print("Connect pressed before it connected by itself: the user's own, left connected")
    for had in (False, True):
        assert run("wrong", password="pw-nope", connect=had) == (1, 1)
    print("a wrong wired password: said, tried once, nothing changed; Connect then uses the user's own")
    for bad in ("80", "65536", "x4455"):
        assert run("ignored", port=bad, connect=True) == (0, 1), bad
    print("a port that isn't 1024 - 65535: ignored, the user's own OBS as always")
    print("drive obswire ok")
