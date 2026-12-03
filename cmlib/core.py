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


WINDOWS = sys.platform == "win32"  # else Linux: secrets in SECRETS, autostart entry, xdg-open, ffmpeg from the system


# the app's own folder: %LOCALAPPDATA%\ChannelMirror on Windows, ~/.local/share/ChannelMirror on Linux
DATA_DIR = (Path(os.environ.get("LOCALAPPDATA") or Path.home()) if WINDOWS else
            Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")) / "ChannelMirror"


# Linux: the secrets the settings name ("file:<id>"), in a file only this user can read (Windows seals them with DPAPI)
SECRETS = DATA_DIR / "secrets.json"


# first-run setup (or the Transcribe tab) downloads ffmpeg here when it isn't installed / can't transcribe (Windows)
FFMPEG_DIR = DATA_DIR / "ffmpeg"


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

    if not WINDOWS:
        raise RuntimeError("the download is the Windows build of ffmpeg; on Linux install it with your package manager"
                           " (sudo apt install ffmpeg)")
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


def open_path(p):
    """Open a file, folder or link (steam://) as the desktop does: os.startfile on Windows, xdg-open on Linux."""
    if hasattr(os, "startfile"):  # Windows (or a test standing in for it)
        return os.startfile(p)
    subprocess.Popen(["xdg-open", str(p)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


if WINDOWS:
    import winsound as SOUND  # a .wav played on this PC (the level check's before / after)
else:
    class SOUND:
        """winsound's PlaySound on Linux: through ffplay (part of ffmpeg), one sound at a time."""
        SND_ASYNC, SND_PURGE, SND_FILENAME = 0x1, 0x40, 0x20000
        _playing = None

        @classmethod
        def PlaySound(cls, sound, flags=0):
            if cls._playing:
                cls._playing.kill()
                cls._playing = None
            if sound:
                try:
                    cls._playing = subprocess.Popen(["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", str(sound)],
                                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                    stderr=subprocess.DEVNULL)
                except OSError:  # no ffplay: silent, as winsound is without speakers
                    pass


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


_SECRETS_LOCK = threading.Lock()


def _secret_file(text=None, sid=None):
    """Linux: SECRETS = {id: secret}, 0600 in its 0700 folder. text: kept there (under the id it already has, so saving
    again adds nothing) -> its id; sid: that secret, or None. OSError when the file can't be read or written."""
    import json
    import secrets
    with _SECRETS_LOCK:
        try:
            have = json.loads(SECRETS.read_text(encoding="utf-8"))
        except FileNotFoundError:
            have = {}
        except ValueError:
            raise OSError("the secrets file can't be read") from None
        if text is None:
            return have.get(sid) if isinstance(have, dict) else None
        if not isinstance(have, dict):
            raise OSError("the secrets file can't be read")
        found = next((k for k, v in have.items() if v == text), None)
        if found:
            return found
        # ponytail: one no longer named in the settings stays here (as private as the rest); prune if that matters
        sid = secrets.token_hex(16)
        SECRETS.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(SECRETS.parent, 0o700)  # also when the folder was made before (open to others)
        tmp = SECRETS.with_name(f"{SECRETS.name}.{secrets.token_hex(4)}.tmp")
        try:  # made 0600 from the start: never readable by others, not even for a moment
            with open(tmp, "x", encoding="utf-8", opener=lambda p, f: os.open(p, f, 0o600)) as out:
                out.write(json.dumps({**have, sid: text}))
                out.flush()
                os.fsync(out.fileno())  # on disk before it replaces the old one
            os.replace(tmp, SECRETS)
        finally:
            tmp.unlink(missing_ok=True)
        return sid


def secret_sealed(kept):
    """True when a value from the settings is a kept secret (not one an older version saved in plain text)."""
    return str(kept or "").startswith("dpapi:" if WINDOWS else ("dpapi:", "file:"))  # Windows: as before


def secret_keep(text):
    """A secret as the settings keep it: sealed with DPAPI for this Windows user ("dpapi:..."); on Linux, in the
    SECRETS file ("file:<id>"). OSError if it can't be."""
    import base64
    if not text:
        return ""
    if not WINDOWS:
        return "file:" + _secret_file(str(text))
    return "dpapi:" + base64.b64encode(_dpapi(str(text).encode(), True)).decode()


def secret_read(kept):
    """A secret from the settings: unsealed; an old plain value as it is; None when it can't be read here (another
    user or PC - one sealed on Windows, on Linux - or damaged)."""
    import base64
    import binascii
    kept = str(kept or "")
    if not secret_sealed(kept):
        return kept
    try:
        if kept.startswith("file:"):
            return _secret_file(sid=kept[5:])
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
