"""LectureCue. Local files, private Voicebox connection, no hosted services."""
import base64, hashlib, io, json, os, re, secrets, shlex, subprocess, sys
import tempfile, threading, wave, webbrowser, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from pacing import PRESETS, assemble, phrases

os.umask(0o077)
HOME = Path.home() / "Library/Application Support/LectureCue"
CACHE = HOME / "audio"
CACHE.mkdir(mode=0o700, parents=True, exist_ok=True)
SETTINGS = HOME / "settings.json"
CONFIG = json.loads(SETTINGS.read_text()) if SETTINGS.exists() else {}
VOICE = CONFIG.get("voice", "")
SERVER = CONFIG.get("server", "")
PORT = int(CONFIG.get("port", 17493))
TOKEN = "/" + secrets.token_urlsafe(24) + "/"
LOCK = threading.Lock()
RATE = 48000
MAX_UPLOAD = 30 * 1024**2


def run(args, data, timeout=600):
    p = subprocess.run(args, input=data, capture_output=True, timeout=timeout)
    if p.returncode:
        raise ValueError(p.stderr.decode(errors="replace")[-400:] or "Command failed")
    return p.stdout


def synthesize(text):
    if not VOICE:
        raise ValueError("Set your Voicebox profile in settings.json first. See README.")
    args = ["curl", "--noproxy", "*", "-fsS", "--max-time", "570",
            f"http://127.0.0.1:{PORT}/v1/audio/speech", "-H",
            "Content-Type: application/json", "--data-binary", "@-"]
    if SERVER:
        args = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                "-o", "ConnectTimeout=10", "--", SERVER, shlex.join(args)]
    source = run(args, json.dumps(dict(model="qwen-tts-1.7B", voice=VOICE,
                     input=text, response_format="wav")).encode())
    pcm = run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1",
               "-ar", str(RATE), "-f", "s16le", "pipe:1"], source)
    if len(pcm) < RATE // 3 or not any(pcm):
        raise ValueError("Voicebox returned empty audio. Try a new take.")
    return pcm


def wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", ""))
        stream.writeframes(pcm)
    return buf.getvalue()


MIME = {"wav": "audio/wav", "m4a": "audio/mp4", "mp3": "audio/mpeg"}


def encode(audio, fmt):
    if fmt == "wav":
        return audio
    codec = {"m4a": ["-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart"],
             "mp3": ["-c:a", "libmp3lame", "-b:a", "128k"]}[fmt]
    # Seekable output lets FFmpeg finalise the container and gapless metadata.
    with tempfile.TemporaryDirectory() as folder:
        output = Path(folder) / ("take." + fmt)
        run(["ffmpeg", "-v", "error", "-nostdin", "-f", "wav", "-i", "pipe:0",
             "-map_metadata", "-1", *codec, str(output)], audio)
        return output.read_bytes()


def split(text):
    result = []
    for paragraph in re.split(r'\n\s*\n', text):
        line = " ".join(paragraph.split())
        while len(line) > 280:
            cuts = [m.end() for m in re.finditer(r'[.!?]["”]?\s+', line[:281])]
            cut = cuts[-1] if cuts else line.rfind(" ", 0, 280)
            if cut < 1:
                cut = 280
            result.append(line[:cut].strip())
            line = line[cut:].strip()
        if line:
            result.append(line)
    if not result:
        raise ValueError("No selectable text found. For scanned PDFs, use local OCR first.")
    if len(result) > 500:
        raise ValueError("Import a shorter section, up to 500 cues at a time.")
    return result


def extract(data, ext):
    if ext in ("txt", "md"):
        return data.decode("utf-8-sig")
    if ext == "pdf":
        return run(["pdftotext", "-enc", "UTF-8", "-nopgbrk", "-", "-"], data, 60).decode()
    if ext == "docx":
        from xml.etree import ElementTree as ET
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            item = z.getinfo("word/document.xml")
            if item.file_size > 32 * 1024**2:
                raise ValueError("Document too large")
            xml = ET.fromstring(z.read(item))
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        return "\n\n".join("".join(t.text or "" for t in p.iter(w+"t")) for p in xml.iter(w+"p"))
    raise ValueError("Choose a TXT, MD, DOCX or PDF file.")


def stamp(samples):
    seconds, ms = divmod(round(samples * 1000 / RATE), 1000)
    minutes, s = divmod(seconds, 60)
    h, m = divmod(minutes, 60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def asset(key):
    if not re.fullmatch("[0-9a-f]{32}", key):
        raise ValueError("Invalid take")
    return CACHE / (key + ".wav")


def render(text, take="", pace="lecture"):
    settings = [SERVER, PORT, VOICE, text, take]
    if pace != "original":
        if pace not in PRESETS:
            raise ValueError("Unknown pacing preset")
        chunks = list(phrases(text))
        if len(chunks) > 1:
            settings.extend(["pace-v1", pace])
        else:
            pace = "original"
    key = hashlib.sha256(json.dumps(settings).encode()).hexdigest()[:32]
    path = asset(key)
    if not path.exists():
        if pace == "original":
            pcm = synthesize(text)
        else:
            def parts():
                for phrase, kind in chunks:
                    source = asset(render(phrase, take, "original"))
                    with wave.open(str(source)) as w:
                        yield w.readframes(w.getnframes()), kind
            pcm = assemble(parts(), pace, RATE)
        with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
            tmp.write(wav(pcm))
        Path(tmp.name).replace(path)
    return key


def mix(items, pause):
    if not 0 <= pause <= 5000 or not 1 <= len(items) <= 500:
        raise ValueError("Invalid sequence")
    frames = bytearray()
    captions = []
    for i, item in enumerate(items, 1):
        with wave.open(str(asset(item["key"]))) as w:
            if i > 1:
                frames.extend(bytes(round(RATE * pause / 1000) * 2))
            start = stamp(len(frames)//2)
            frames.extend(w.readframes(w.getnframes()))
            if len(frames) > 300_000_000:
                raise ValueError("Export a shorter sequence of under 50 minutes.")
            end = stamp(len(frames)//2)
        captions.append(f"{i}\n{start} --> {end}\n{item['text']}\n\n")
    return wav(frames), "".join(captions)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, kind="application/json", code=200):
        if kind == "application/json":
            data = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; media-src blob:; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get("Host") != host or self.path != TOKEN:
            return self.send_error(404)
        self.send(Path(__file__).with_name("studio.html").read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        if self.headers.get("Host") != host or self.path != TOKEN or self.headers.get("Origin") != "http://"+host:
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size < 44 * 1024**2:
                raise ValueError("File too large")
            x = json.loads(self.rfile.read(size))
            action = x["action"]
            if action == "init":
                return self.send(dict(voice=VOICE))
            if action == "import":
                return self.send(dict(text=extract(base64.b64decode(x["data"]), x["ext"])))
            if action == "split":
                return self.send(dict(lines=split(x["text"])))
            if action == "render":
                text = x["text"].strip()
                if not 0 < len(text) <= 400:
                    raise ValueError("Each cue needs 1 to 400 characters. Split long passages first.")
                with LOCK:
                    key = render(text, x.get("take", ""), x.get("pace", "original"))
                path = asset(key)
                return self.send(dict(key=key, audio=base64.b64encode(path.read_bytes()).decode()))
            fmt = x.get("format", "wav")
            if fmt not in MIME:
                raise ValueError("Choose M4A, MP3 or WAV.")
            if action == "clip":
                return self.send(encode(asset(x["key"]).read_bytes(), fmt), MIME[fmt])
            if action in ("mix", "track", "export"):
                audio, captions = mix(x["items"], int(x["pause"]))
                if action == "mix":
                    return self.send(audio, "audio/wav")
                audio = encode(audio, fmt)
                if action == "track":
                    return self.send(audio, MIME[fmt])
                out = io.BytesIO()
                with zipfile.ZipFile(out, "w") as z:
                    z.writestr(f"narration.{fmt}", audio)
                    z.writestr("cue-timing.srt", captions)
                    z.writestr("script.txt", "\n\n".join(t["text"] for t in x["items"]))
                    for i, item in enumerate(x["items"],1):
                        z.writestr(f"clips/{i:03}.{fmt}", encode(asset(item["key"]).read_bytes(), fmt))
                return self.send(out.getvalue(), "application/zip")
            raise ValueError("Unknown action")
        except Exception as e:
            return self.send({"error":str(e)},code=400)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    host = f"127.0.0.1:{server.server_port}"
    url = "http://"+host+TOKEN
    print("Keep this window open while narrating. Press Control-C to quit.", flush=True)
    if "--test" in sys.argv:
        (HOME / "test-url").write_text(url)
    else:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
