"""The panel web server.   python -m panel   [--host 0.0.0.0] [--port 8787] [--start]

- starts / stops / restarts the bot (as a child process) and shows its console
- password login, then passes money / admins / messages requests to the control API in the bot
stdlib only, nothing to install.
"""
import argparse
import atexit
import collections
import hmac
import http.client
import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import tools
from .config import BASE_DIR, _write as write_config, load_config

WEB_DIR = Path(__file__).resolve().parent / "web"
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
SESSION_SECONDS = 12 * 3600
MAX_BODY = 64 * 1024
BIG_BODY = 2 * 1024 * 1024          # file editor / word lists
BIG_PATHS = ("/api/files/write", "/api/words")
INPUT_MARKER = "[waiting for your answer"   # printed by core/setup.py when the bot asks something
# only these bot-side paths can be reached through the panel
PROXY_ALLOWED = re.compile(
    r"^/(status|members|channels|send|embed|economy|economy/(money|flips|luck|levels|reset)|words/reload|voice|voice/(join|leave|self|play|control|member|channel)"
    r"|admins|admins/(add|remove))$"
)


# ====================================================================== bot process
class BotProcess:
    """Runs `python -m panel.runner` and keeps the last console lines."""

    def __init__(self, config: dict):
        self.config = config
        self.proc = None
        self.started_at = None
        self.exit_code = None
        self.lock = threading.RLock()
        self.lines = collections.deque(maxlen=3000)  # (seq, text)
        self.seq = 0
        self.waiting_input = False      # the bot asked something (first start) and waits for an answer

    # ---- console
    def add_line(self, text: str) -> None:
        with self.lock:
            self.lines.append((self.seq, text))
            self.seq += 1

    def lines_since(self, since: int):
        with self.lock:
            return [{"n": n, "t": t} for n, t in self.lines if n >= since], self.seq

    @staticmethod
    def echo(text: str) -> None:
        """Prints a line in the terminal where the panel runs."""
        try:
            print(text, flush=True)
        except (OSError, ValueError):
            pass

    def _read_output(self, proc) -> None:
        try:
            for raw in proc.stdout:
                line = ANSI.sub("", raw.rstrip("\r\n"))
                if INPUT_MARKER in line:
                    self.waiting_input = True
                self.add_line(line)                      # the web console
                self.echo(line)                          # and this terminal too
        except (ValueError, OSError):
            pass
        code = proc.wait()
        with self.lock:
            if self.proc is proc:
                self.exit_code = code
        self.add_line(f"[panel] البوت وقف (رمز الخروج {code})")
        self.echo(f"{time.strftime('%H:%M:%S')} PANEL   bot process stopped (exit code {code})")

    # ---- state
    def running(self) -> bool:
        with self.lock:
            return self.proc is not None and self.proc.poll() is None

    def snapshot(self) -> dict:
        with self.lock:
            running = self.running()
            return {
                "running": running,
                "pid": self.proc.pid if running else None,
                "started_at": self.started_at if running else None,
                "exit_code": None if running else self.exit_code,
                "waiting_input": bool(running and self.waiting_input),
            }

    def send_input(self, text: str, secret: bool = False):
        """Types a line for the bot (its first-start questions). -> (ok, message)"""
        text = str(text).replace("\r", "").replace("\n", " ")[:600]
        with self.lock:
            if not self.running() or self.proc.stdin is None:
                return False, "البوت مو شغال من اللوحة"
            try:
                self.proc.stdin.write(text + "\n")
                self.proc.stdin.flush()
            except (OSError, ValueError):
                return False, "ما قدرت أرسل للبوت"
            self.waiting_input = False
        self.add_line("> " + ("*" * min(len(text), 8) if secret else text))   # a token is never shown
        return True, "انرسل"

    # ---- bot API (the control API inside the bot)
    def api_call(self, method: str, path: str, body=None, timeout: float = 8.0):
        """-> (http status, dict). Status 503 when the bot is not reachable."""
        conn = http.client.HTTPConnection("127.0.0.1", int(self.config["api_port"]), timeout=timeout)
        try:
            payload = json.dumps(body).encode() if body is not None else None
            headers = {"X-Panel-Token": self.config["api_token"]}
            if payload is not None:
                headers["Content-Type"] = "application/json"
            conn.request(method, path, body=payload, headers=headers)
            response = conn.getresponse()
            raw = response.read()
            try:
                return response.status, json.loads(raw or b"{}")
            except json.JSONDecodeError:
                return 502, {"error": "رد غير مفهوم من البوت"}
        except (OSError, http.client.HTTPException):
            return 503, {"error": "البوت مو شغال، أو ما قدرت أوصل له"}
        finally:
            conn.close()

    def bot_online(self) -> bool:
        return self.api_call("GET", "/status", timeout=1.5)[0] == 200

    # ---- start / stop
    def start(self):
        """-> (ok, message)"""
        with self.lock:
            if self.running():
                return False, "البوت يشتغل من قبل"
            if self.bot_online():
                return False, "فيه بوت شغال برا اللوحة. اضغط إيقاف أول، وبعدها شغّله من هنا"
            if not (BASE_DIR / "main.py").exists():
                return False, "ما لقيت main.py بمجلد المشروع"
            env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
            try:
                self.proc = subprocess.Popen(
                    [sys.executable, "-m", "panel.runner"],
                    cwd=str(BASE_DIR), env=env, stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, encoding="utf-8", errors="replace", bufsize=1,
                    start_new_session=(os.name != "nt"),
                )
            except OSError as e:
                return False, f"ما قدرت أشغّل البوت: {e}"
            self.started_at, self.exit_code, self.waiting_input = time.time(), None, False
            self.add_line("[panel] جاري تشغيل البوت...")
            self.echo(f"{time.strftime('%H:%M:%S')} PANEL   starting the bot...")
            threading.Thread(target=self._read_output, args=(self.proc,), daemon=True).start()
            return True, "انشغّل البوت"

    def stop(self, wait: float = 8.0):
        """Asks the bot to close nicely, then terminates it. Also stops a bot that
        was started outside the panel (through its control API)."""
        with self.lock:
            proc = self.proc if self.running() else None
        if proc is None and not self.bot_online():
            return False, "البوت واقف أصلاً"
        self.api_call("POST", "/shutdown", {}, timeout=3)  # graceful: closes the Discord connection
        deadline = time.time() + wait
        while time.time() < deadline:
            if proc is not None and proc.poll() is not None:
                break
            if proc is None and not self.bot_online():
                break
            time.sleep(0.2)
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(4)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(4)
        return True, "وقف البوت"

    def restart(self):
        self.stop()
        return self.start()


# ====================================================================== web server
class Sessions:
    def __init__(self):
        self.tokens = {}
        self.failures = collections.defaultdict(list)
        self.lock = threading.Lock()

    def create(self) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            self.tokens = {t: e for t, e in self.tokens.items() if e > now}
            self.tokens[token] = now + SESSION_SECONDS
        return token

    def reset_all(self) -> str:
        """Logs everybody out and returns a fresh session for the caller."""
        with self.lock:
            self.tokens = {}
        return self.create()

    def valid(self, token) -> bool:
        with self.lock:
            return bool(token) and self.tokens.get(token, 0) > time.time()

    def drop(self, token) -> None:
        with self.lock:
            self.tokens.pop(token, None)

    def blocked(self, ip: str) -> bool:
        with self.lock:
            recent = [t for t in self.failures[ip] if time.time() - t < 60]
            self.failures[ip] = recent
            return len(recent) >= 5

    def failed(self, ip: str) -> None:
        with self.lock:
            self.failures[ip].append(time.time())


def _int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


GET_TOOLS = {
    "/api/files/list": lambda q: tools.list_files(),
    "/api/files/read": lambda q: tools.read_file(q.get("path"), q.get("backup")),
    "/api/files/backups": lambda q: tools.list_backups(q.get("path")),
    "/api/words": lambda q: tools.read_words(q.get("lang")),
    "/api/log": lambda q: tools.tail_log(_int(q.get("lines"), 300), q.get("q", "")),
    "/api/info": lambda q: tools.info(),
    "/api/sounds": lambda q: tools.sounds_list(),
}
POST_TOOLS = {
    "/api/files/write": lambda b: tools.write_file(b.get("path"), b.get("content"), b.get("check", True) is not False,
                                                    bool(b.get("create")), b.get("eol", "lf")),
    "/api/files/delete": lambda b: tools.delete_file(b.get("path")),
    "/api/files/rename": lambda b: tools.rename_file(b.get("path"), b.get("to")),
    "/api/files/restore": lambda b: tools.restore_file(b.get("path"), b.get("backup")),
    "/api/sounds/rename": lambda b: tools.sound_rename(b.get("name"), b.get("to")),
    "/api/sounds/delete": lambda b: tools.sound_delete(b.get("name")),
}


def make_handler(config: dict, bot: BotProcess, sessions: Sessions):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "BotPanel"

        def log_message(self, *args):
            pass

        # ---- helpers
        def send_json(self, status: int, payload: dict, headers: dict = None):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def send_file(self, path: str, name: str, ctype: str, remove: bool = False):
            """Streams a file as a download (the file is removed afterwards for temp copies)."""
            try:
                size = os.path.getsize(path)
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with open(path, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            finally:
                if remove:
                    shutil.rmtree(os.path.dirname(path), ignore_errors=True)

        def session_token(self):
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            return cookie["panel_session"].value if "panel_session" in cookie else None

        def authed(self) -> bool:
            return sessions.valid(self.session_token())

        def read_json(self, limit: int = MAX_BODY):
            length = int(self.headers.get("Content-Length") or 0)
            if length > limit:
                raise ValueError("big")
            raw = self.rfile.read(length) if length else b"{}"
            body = json.loads(raw or b"{}")
            if not isinstance(body, dict):
                raise ValueError("not an object")
            return body

        def same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            return origin is None or urlparse(origin).netloc == self.headers.get("Host")

        # ---- static files
        def serve_static(self, path: str):
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            target = (WEB_DIR / name).resolve()
            if WEB_DIR.resolve() not in target.parents or not target.is_file():
                return self.send_json(404, {"error": "غير موجود"})
            data = target.read_bytes()
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8" if ctype.startswith("text/") or ctype.endswith("javascript") else ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(data)

        # ---- routes
        def do_GET(self):
            url = urlparse(self.path)
            if not url.path.startswith("/api/"):
                return self.serve_static(url.path)
            if not self.authed():
                return self.send_json(401, {"error": "سجّل دخول أول"})
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path == "/api/state":
                return self.api_state(url.query)
            if url.path.startswith("/api/b/"):
                return self.proxy("GET", url)
            if url.path.startswith("/api/download/"):
                return self.download(url.path.rsplit("/", 1)[1])
            if url.path == "/api/sounds/file":
                return self.sound_stream(query.get("name"))
            route = GET_TOOLS.get(url.path)
            if route is not None:
                return self.run_tool(lambda: route(query))
            self.send_json(404, {"error": "غير موجود"})

        def run_tool(self, fn, headers=None):
            try:
                self.send_json(200, fn(), headers)
            except tools.ToolError as e:
                self.send_json(e.status, {"error": e.message, **e.extra})
            except Exception as e:  # noqa: BLE001 - a tool problem must never kill the panel
                traceback.print_exc()
                self.send_json(500, {"error": f"خطأ داخلي: {type(e).__name__}: {e}"})

        def download(self, what: str):
            try:
                if what == "db":
                    path, name = tools.database_copy()
                    bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   data.db backup downloaded (token removed from the copy)")
                    return self.send_file(path, name, "application/octet-stream", remove=True)
                if what == "project":
                    data, name = tools.project_zip()
                    folder = tempfile.mkdtemp(prefix="panel-zip-")
                    path = os.path.join(folder, name)
                    with open(path, "wb") as f:
                        f.write(data)
                    return self.send_file(path, name, "application/zip", remove=True)
                if what == "log":
                    if not tools.LOG_FILE.is_file():
                        raise tools.ToolError(404, "ما فيه log.log بعد")
                    return self.send_file(str(tools.LOG_FILE), "log.log", "text/plain; charset=utf-8")
                raise tools.ToolError(404, "غير موجود")
            except tools.ToolError as e:
                self.send_json(e.status, {"error": e.message})

        def sound_stream(self, name):
            """An mp3 of the soundboard, with Range support so the browser player can seek."""
            try:
                path = tools.sound_file(name)
            except tools.ToolError as e:
                return self.send_json(e.status, {"error": e.message})
            size = path.stat().st_size
            start, end, status = 0, size - 1, 200
            match = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", ""))
            if match and (match.group(1) or match.group(2)):
                if match.group(1):
                    start = int(match.group(1))
                    end = min(int(match.group(2)), size - 1) if match.group(2) else size - 1
                else:                                        # "bytes=-500": the last 500 bytes
                    start = max(0, size - int(match.group(2)))
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = 206
            length = end - start + 1
            self.send_response(status)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            try:
                with open(path, "rb") as f:
                    f.seek(start)
                    left = length
                    while left > 0:
                        chunk = f.read(min(65536, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass                                          # the browser stopped listening

        def sound_upload(self, query):
            """Raw mp3 bytes in the body, name in the URL (?name=...&overwrite=1)."""
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length <= 0 or length > tools.sounds.MAX_SIZE:
                self.close_connection = True
                return self.send_json(413, {"error": f"الملف لازم يكون أقل من {tools.sounds.MAX_SIZE // 1048576} ميغا"})
            data = self.rfile.read(length)
            def save():
                result = tools.sound_save(query.get("name"), data, query.get("overwrite") == "1")
                bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   sound saved: {result['name']} ({result['size'] // 1024} KB)")
                return result
            self.run_tool(save)

        def do_POST(self):
            url = urlparse(self.path)
            if not url.path.startswith("/api/") or not self.same_origin():
                return self.send_json(403, {"error": "مرفوض"})
            is_login = url.path == "/api/login"
            if not is_login and url.path != "/api/logout" and not self.authed():
                return self.send_json(401, {"error": "سجّل دخول أول"})
            if url.path == "/api/sounds/upload":
                return self.sound_upload({k: v[0] for k, v in parse_qs(url.query).items()})
            try:
                body = self.read_json(BIG_BODY if url.path in BIG_PATHS else MAX_BODY)
            except (ValueError, json.JSONDecodeError):
                return self.send_json(400, {"error": "الطلب غلط أو كبير"})

            if is_login:
                return self.api_login(body)
            if url.path == "/api/logout":
                sessions.drop(self.session_token())
                return self.send_json(200, {"ok": True}, {"Set-Cookie": "panel_session=; Max-Age=0; Path=/; HttpOnly; SameSite=Strict"})

            actions = {"/api/bot/start": bot.start, "/api/bot/stop": bot.stop, "/api/bot/restart": bot.restart}
            if url.path in actions:
                bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   {url.path.rsplit('/', 1)[1]} requested from the panel")
                ok, message = actions[url.path]()
                return self.send_json(200 if ok else 409, {"ok": ok, "message": message} if ok else {"error": message})
            if url.path == "/api/bot/input":
                ok, message = bot.send_input(body.get("text", ""), bool(body.get("secret")))
                return self.send_json(200 if ok else 409, {"ok": ok} if ok else {"error": message})
            if url.path == "/api/settings/password":
                return self.change_password(body)
            if url.path == "/api/settings/token":
                if bot.running() or bot.bot_online():
                    return self.send_json(409, {"error": "أوقف البوت أول، التوكين الجديد ينقرأ عند التشغيل"})
                self.run_tool(lambda: tools.set_token(body.get("token")))
                bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   bot token changed from the panel")
                return
            if url.path == "/api/words":
                result = {}

                def save_words():
                    result.update(tools.write_words(body.get("lang"), body.get("content")))
                    # tell the running bot to load the new list (silently skipped when it is stopped)
                    status, reply = bot.api_call("POST", "/words/reload", {}, timeout=3)
                    result["reloaded"] = status == 200
                    bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   word list ({body.get('lang')}) saved from the panel")
                    return result
                return self.run_tool(save_words)
            route = POST_TOOLS.get(url.path)
            if route is not None:
                def call():
                    result = route(body)
                    bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   file action {url.path.rsplit('/', 1)[1]}: {str(body.get('path', ''))[:80]}")
                    return result
                return self.run_tool(call)
            if url.path.startswith("/api/b/"):
                return self.proxy("POST", url, body)
            self.send_json(404, {"error": "غير موجود"})

        def change_password(self, body: dict):
            ip = self.client_address[0]
            if sessions.blocked(ip):
                return self.send_json(429, {"error": "محاولات كثيرة غلط، انتظر دقيقة وجرّب"})
            current, new = str(body.get("current", "")), str(body.get("new", ""))
            if not hmac.compare_digest(current.encode(), str(config["password"]).encode()):
                sessions.failed(ip)
                return self.send_json(401, {"error": "الباسوورد الحالي غلط"})
            if not 6 <= len(new) <= 100:
                return self.send_json(400, {"error": "الباسوورد الجديد من 6 إلى 100 حرف"})
            config["password"] = new
            write_config(config)
            token = sessions.reset_all()          # every other device is logged out
            bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   panel password changed")
            cookie = f"panel_session={token}; Max-Age={SESSION_SECONDS}; Path=/; HttpOnly; SameSite=Strict"
            self.send_json(200, {"ok": True}, {"Set-Cookie": cookie})

        def api_login(self, body: dict):
            ip = self.client_address[0]
            if sessions.blocked(ip):
                return self.send_json(429, {"error": "محاولات كثيرة غلط، انتظر دقيقة وجرّب"})
            given = str(body.get("password", ""))
            if hmac.compare_digest(given.encode(), str(config["password"]).encode()):
                token = sessions.create()
                bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   someone logged in to the panel ({ip})")
                cookie = f"panel_session={token}; Max-Age={SESSION_SECONDS}; Path=/; HttpOnly; SameSite=Strict"
                return self.send_json(200, {"ok": True}, {"Set-Cookie": cookie})
            sessions.failed(ip)
            bot.echo(f"{time.strftime('%H:%M:%S')} PANEL   wrong password from {ip}")
            self.send_json(401, {"error": "الباسوورد غلط. تلقاه بملف panel_config.json"})

        def api_state(self, query: str):
            try:
                since = int(dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("since", 0))
            except ValueError:
                since = 0
            proc = bot.snapshot()
            status, info = bot.api_call("GET", "/status", timeout=1.5)
            online = status == 200
            lines, nxt = bot.lines_since(since)
            self.send_json(200, {
                **proc,
                "api_online": online,
                "external": online and not proc["running"],
                "bot": info if online else None,
                "lines": lines,
                "next": nxt,
                "server_time": time.time(),
            })

        def proxy(self, method: str, url, body=None):
            path = url.path[len("/api/b"):]
            if not PROXY_ALLOWED.match(path):
                return self.send_json(404, {"error": "غير موجود"})
            target = path + (f"?{url.query}" if url.query else "")
            status, payload = bot.api_call(method, target, body if method == "POST" else None,
                                           timeout=30 if path.startswith("/voice") else 8.0)
            self.send_json(status, payload)

    return Handler


# ====================================================================== main
def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m panel", description="Bot control panel")
    parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets other devices on your Wi-Fi open the panel")
    parser.add_argument("--port", type=int, help="panel port (default from panel_config.json, 8787)")
    parser.add_argument("--site-port", type=int, help="users website port (default from panel_config.json, 8889)")
    parser.add_argument("--site-host", help="users website address (default: same as --host)")
    parser.add_argument("--no-site", action="store_true", help="do not start the users website")
    parser.add_argument("--start", action="store_true", help="start the bot as soon as the panel starts")
    parser.add_argument("--reset-password", action="store_true", help="make a new password")
    args = parser.parse_args()

    config = load_config(create=True, reset_password=args.reset_password)
    port = args.port or int(config["panel_port"])
    bot = BotProcess(config)
    sessions = Sessions()

    try:
        server = ThreadingHTTPServer((args.host, port), make_handler(config, bot, sessions))
    except OSError as e:
        sys.exit(f"Cannot open port {port}: {e}\nTry another port:  python -m panel --port 8790")
    server.daemon_threads = True

    def shutdown(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, shutdown)
    atexit.register(lambda: bot.running() and bot.stop())

    site_server, site_host, site_port = None, args.site_host or args.host, args.site_port or int(config["site_port"])
    if not args.no_site:
        from . import site
        site_server = site.start(bot, site_host, site_port)
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print("=" * 52)
    print(f"  Panel:     http://{shown}:{port}")
    print(f"  Password:  {config['password']}")
    print("  (password is saved in panel_config.json)")
    if site_server:
        print(f"  Users site: http://{'127.0.0.1' if site_host in ('0.0.0.0', '::') else site_host}:{site_port}  (members log in with /set password)")
    if args.host == "0.0.0.0":
        print("  open to other devices on your network")
    print("  Press Ctrl+C to stop the panel (this stops the bot too)")
    print("=" * 52)

    if args.start:
        ok, _ = bot.start()
        print("Bot started" if ok else "Bot did not start, open the panel to see why")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        server.server_close()
        if site_server:
            site_server.shutdown()
            site_server.server_close()
        if bot.running():
            bot.stop()


if __name__ == "__main__":
    main()
