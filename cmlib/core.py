"""Shared basics: file types, settings path, ffmpeg (found or downloaded), helpers every part uses."""
import os
import subprocess
import sys
import threading
from pathlib import Path


FRAMES_PER_READ = 1 << 18


SOURCES = ("Auto (loudest)", "L", "R")


TARGETS = {"Both": "both", "Left": "left", "Right": "right"}


# used for the file picker / folder scan; any other file ffmpeg finds audio in also works ("All files", drag-drop)
AUDIO_EXT = (".wav", ".mp3", ".flac", ".m4a", ".m4b", ".aac", ".ogg", ".oga", ".opus", ".spx", ".aiff", ".aif",
             ".aifc", ".wma", ".alac", ".ape", ".wv", ".mka", ".ac3", ".eac3", ".dts", ".amr", ".au", ".snd",
             ".caf", ".mp2", ".mpc", ".tta", ".tak", ".shn", ".dsf", ".dff", ".w64", ".rf64", ".voc", ".gsm", ".ra")


VIDEO_EXT = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".wmv", ".flv", ".mpg", ".mpeg", ".ts", ".mts",
             ".m2ts", ".3gp", ".3g2", ".vob", ".ogv", ".asf", ".rm", ".rmvb", ".f4v", ".mxf", ".divx", ".dv")


# dropdown label -> mode: "same", "audio" (audio only, source codec) or an output extension
OUTPUT_TYPES = {"Same as input (videos keep video)": "same", "Audio only (match source codec)": "audio",
                "WAV": "wav", "MP3": "mp3", "FLAC": "flac", "M4A (AAC)": "m4a", "OGG (Vorbis)": "ogg",
                "OPUS": "opus", "AIFF": "aiff", "MP4 (video + audio)": "mp4", "MKV (video + audio)": "mkv",
                "MOV (video + audio)": "mov"}


VIDEO_OUT = ("mp4", "mkv", "mov")


ENCODER_OPTS = {"mp3": ["-q:a", "2"], "ogg": ["-q:a", "6"], "opus": ["-b:a", "160k"],
                "m4a": ["-b:a", "192k"], "mp4": ["-b:a", "192k"], "mov": ["-b:a", "192k"]}


# audio-only output from a video: container per audio codec; pcm_* -> .wav, anything else -> .mka (holds any codec)
AUDIO_ONLY_EXT = {"aac": ".m4a", "alac": ".m4a", "mp3": ".mp3", "opus": ".opus", "vorbis": ".ogg",
                  "flac": ".flac", "ac3": ".ac3", "eac3": ".eac3"}


SETTINGS = Path.home() / ".channel_mirror.json"


# ponytail: pythonw has no console, so keep ffmpeg/ffprobe from flashing one per file
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# first-run setup (or the Transcribe tab) downloads ffmpeg here when it isn't installed / can't transcribe
FFMPEG_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ChannelMirror" / "ffmpeg"


# gyan.dev's builds (the ones ffmpeg.org links for Windows), published with a sha256 per file on GitHub. The full build
# is the one with the whisper filter (Transcribe); "shared" = the exes + their DLLs, ~105 MB (essentials has no whisper)
FFMPEG_RELEASE = "https://api.github.com/repos/GyanD/codexffmpeg/releases/latest"
FFMPEG_ASSET = "full_build-shared.zip"


# ffmpeg is looked for: next to the packaged ChannelMirror.exe (portable), then the one this app downloaded (so it
# wins over an older one without whisper elsewhere), then the PATH
os.environ["PATH"] = os.pathsep.join(([str(Path(sys.executable).parent)] if getattr(sys, "frozen", False) else [])
                                     + [str(FFMPEG_DIR), os.environ.get("PATH", "")])


ROOT = Path(__file__).resolve().parent.parent  # the folder that holds the master file
MAIN = ROOT / "channel_mirror.py"  # the master file: what python runs
BUNDLE = Path(getattr(sys, "_MEIPASS", ROOT))  # _MEIPASS = unpacked exe bundle


def ffmpeg_release(release=FFMPEG_RELEASE):
    """(zip url, sha256) of the newest full ffmpeg build, from its GitHub release."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen(release, timeout=30) as r:
            assets = json.load(r)["assets"]
        a = next(a for a in assets if a["name"].endswith(FFMPEG_ASSET))
        algo, want = a["digest"].split(":", 1)
    except (KeyError, StopIteration, ValueError, AttributeError) as e:
        raise RuntimeError(f"couldn't find the ffmpeg download ({e!r})") from None
    if algo != "sha256":
        raise RuntimeError("the ffmpeg download has no sha256 to check it with")
    return a["browser_download_url"], want.lower()


def download_ffmpeg(progress=print, url=None, dest=FFMPEG_DIR, sha256=None, release=FFMPEG_RELEASE):
    """Download the ffmpeg zip (no url: the newest full build, the one with whisper), check its sha256 (the release's,
    or the .sha256 published beside url), and put ffmpeg.exe + ffprobe.exe (+ the DLLs they need) in dest."""
    import hashlib
    import tempfile
    import urllib.request
    import zipfile

    if url is None:
        url, sha256 = ffmpeg_release(release)
    want = sha256
    if not want:
        with urllib.request.urlopen(url + ".sha256", timeout=30) as r:
            want = r.read().decode().split()[0].lower()
    h = hashlib.sha256()
    with tempfile.TemporaryFile() as tmp:
        with urllib.request.urlopen(url, timeout=30) as r:
            total, got = int(r.headers.get("Content-Length") or 0), 0
            while chunk := r.read(1 << 16):
                tmp.write(chunk)
                h.update(chunk)
                got += len(chunk)
                progress(f"Downloading ffmpeg... {got >> 20} MB" + (f" of {total >> 20} MB" if total else ""))
        if h.hexdigest() != want:
            raise RuntimeError("the download is damaged (checksum mismatch); please try again")
        progress("Unpacking ffmpeg...")
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(tmp) as z:
            names = z.namelist()
            for name in ("ffmpeg.exe", "ffprobe.exe"):
                if not any(m.endswith("/bin/" + name) for m in names):
                    raise RuntimeError(f"{name} is missing from the download")
            # the two exes + the DLLs beside them (a shared build); plain file names only, so nothing lands elsewhere
            files = []
            for member in names:
                folder, _, name = member.rpartition("/")
                if (folder.endswith("/bin") and name == Path(name).name and not set("\\:") & set(name)
                        and (name in ("ffmpeg.exe", "ffprobe.exe") or name.lower().endswith(".dll"))):
                    files.append((member, name))
            files.sort(key=lambda f: f[1].endswith(".exe"))  # the DLLs first, the exes last
            parts = [dest / (name + ".part") for _, name in files]  # never a half-written file under a real name
            try:
                for (member, _), part in zip(files, parts):  # all unpacked before any is swapped in
                    part.write_bytes(z.read(member))
                for (_, name), part in zip(files, parts):
                    os.replace(part, dest / name)  # in use (music playing): PermissionError, the old exes stay
            finally:
                for part in parts:
                    part.unlink(missing_ok=True)


def atomic_write(path, text):
    """Write a text file whole or not at all (a temp file beside it, then swapped in)."""
    import secrets
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


_SETTINGS_LOCK = threading.Lock()


def settings_put(**sections):
    """Write these sections of the settings now (the rest of the file as it is on disk), never half-written.
    OSError (nothing written) when the file is there but can't be read - it's never replaced by a part of itself."""
    import json
    with _SETTINGS_LOCK:
        try:
            cfg = json.loads(SETTINGS.read_text(encoding="utf-8"))
        except FileNotFoundError:
            cfg = {}
        except ValueError as e:
            raise OSError(f"the settings file can't be read: {e}") from None
        if not isinstance(cfg, dict):
            raise OSError("the settings file can't be read")
        atomic_write(SETTINGS, json.dumps({**cfg, **sections}))


def _dpapi(data, protect):
    """Windows DPAPI (this Windows user only): CryptProtectData / CryptUnprotectData. OSError when it can't."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    try:
        crypt, kernel = ctypes.windll.crypt32, ctypes.windll.kernel32
    except AttributeError:
        raise OSError("DPAPI is Windows only") from None
    bufs = [ctypes.create_string_buffer(b, len(b)) for b in (data, b"ChannelMirror secret")]  # alive until the end
    src, extra = (Blob(len(b), ctypes.cast(b, ctypes.POINTER(ctypes.c_char))) for b in bufs)
    out = Blob()
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    if not fn(ctypes.byref(src), None, ctypes.byref(extra), None, None, 1, ctypes.byref(out)):  # 1 = never ask
        raise OSError("Windows couldn't " + ("protect" if protect else "read") + " the secret")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel.LocalFree(out.pbData)


def secret_keep(text):
    """A secret as the settings keep it: sealed with DPAPI for this Windows user ("dpapi:..."). OSError if it can't be."""
    import base64
    return "dpapi:" + base64.b64encode(_dpapi(str(text).encode(), True)).decode() if text else ""


def secret_read(kept):
    """A secret from the settings: unsealed; an old plain value as it is; None when it can't be read here (another
    user or PC, or damaged)."""
    import base64
    import binascii
    kept = str(kept or "")
    if not kept.startswith("dpapi:"):
        return kept
    try:
        return _dpapi(base64.b64decode(kept[6:], validate=True), False).decode()
    except (OSError, ValueError, binascii.Error):
        return None


def _parts():
    """The loaded parts, and the master file (as a module, or as __main__ when run as a script)."""
    return [m for k, m in list(sys.modules.items()) if k.startswith(__package__ + ".") or k in ("channel_mirror", "__main__")
            and getattr(m, "__file__", None) and Path(m.__file__).resolve() == MAIN]


def shared(name):
    """A module-level setting's current value. The app was one file; each part holds its own copy of the names it
    uses, so settings are read with shared() / changed with set_shared() wherever the app changes them at run time."""
    for m in _parts():
        if name in vars(m):
            return vars(m)[name]
    raise KeyError(name)


def set_shared(name, value):
    """Change a module-level setting in every part that holds it (Setup tab choices; tests swapping a function)."""
    import types
    for m in _parts():
        if name in vars(m):
            types.ModuleType.__setattr__(m, name, value)
