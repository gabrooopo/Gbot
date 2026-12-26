"""The users website: a second web server (default port 8889) started together with the panel.

For normal Discord members: log in with your Discord username and the password you made with
/set password, then do (almost) everything you can do in Discord: daily, work, coinflip, pay,
store, leaderboard, lotteries and the voice soundboard. Admins and owners also get the extra tools
their rank allows in Discord (send / embed / clear / money / lotteries / ban ...).

Safety rules of this file:
  * it has NO file editor, console, settings or bot start/stop: only the paths listed in USER_OPS
    can reach the bot, and the bot checks the rank again for every one of them
  * who the caller is comes ONLY from the session cookie, never from the request body
  * login: limited tries per IP and per username, sessions end when the password is changed
stdlib only. Needs the bot to be running (money and accounts live inside the bot).
"""
import collections
import json
import mimetypes
import re
import secrets
import threading
import time
import traceback
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import tools

SITE_DIR = Path(__file__).resolve().parent / "site_web"
SHARED = {"style.css": Path(__file__).resolve().parent / "web" / "style.css"}   # same green/black theme as the panel
SESSION_SECONDS = 24 * 3600
MAX_BODY = 32 * 1024
# the only bot-side operations a browser can reach (the bot checks the rank of every one again)
USER_OPS = re.compile(
    r"^(me|daily|work|coinflip|pay|buy|leaderboard|members|lotteries|lottery_join|voice|voice_join|voice_leave|"
    r"voice_play|voice_control|sounds|admin_channels|admin_send|admin_embed|admin_clear|admin_money|"
    r"admin_voice_member|admin_lottery_new|owner_lottery_end|owner_flips|owner_luck|owner_levels|owner_reset|"
    r"owner_admins|owner_admins_add|owner_admins_remove|owner_ban|owner_voice_channel)$"
)


class SiteSessions:
    def __init__(self):
        self.tokens = {}                                   # token -> {uid, pwv, name, exp}
        self.ip_fail = collections.defaultdict(list)
        self.user_fail = collections.defaultdict(list)
        self.lock = threading.Lock()

    def create(self, info: dict) -> str:
        token = secrets.token_urlsafe(32)
        with self.lock:
            now = time.time()
            self.tokens = {t: s for t, s in self.tokens.items() if s["exp"] > now}
            mine = sorted((t for t, s in self.tokens.items() if s["uid"] == info["uid"]), key=lambda t: self.tokens[t]["exp"])
            for old in mine[:-4]:                          # at most 5 devices per person
                del self.tokens[old]
            self.tokens[token] = {**info, "exp": now + SESSION_SECONDS}
        return token

    def get(self, token):
        with self.lock:
            s = self.tokens.get(token) if token else None
            return s if s and s["exp"] > time.time() else None

    def drop(self, token) -> None:
        with self.lock:
            self.tokens.pop(token, None)

    def _recent(self, table, key, seconds):
        table[key] = [t for t in table[key] if time.time() - t < seconds]
        return table[key]

    def blocked(self, ip: str, username: str) -> bool:
        with self.lock:
            return len(self._recent(self.ip_fail, ip, 60)) >= 6 or len(self._recent(self.user_fail, username, 600)) >= 10

    def failed(self, ip: str, username: str) -> None:
        with self.lock:
            self.ip_fail[ip].append(time.time())
            self.user_fail[username].append(time.time())


def make_handler(bot, sessions: SiteSessions):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "BotSite"

        def log_message(self, *args):
            pass

        # ---- helpers
        def client_ip(self) -> str:
            peer = self.client_address[0]
            if peer in ("127.0.0.1", "::1"):               # behind a tunnel on this computer (cloudflared ...)
                forwarded = self.headers.get("CF-Connecting-IP") or (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                if forwarded:
                    return forwarded[:64]
            return peer

        def secure_headers(self):
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self'; frame-ancestors 'none'")

        def send_json(self, status: int, payload: dict, headers: dict = None):
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.secure_headers()
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def token(self):
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            return cookie["site_session"].value if "site_session" in cookie else None

        def session(self):
            return sessions.get(self.token())

        def cookie(self, value: str, age: int) -> str:
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            return f"site_session={value}; Max-Age={age}; Path=/; HttpOnly; SameSite=Strict{secure}"

        def same_origin(self) -> bool:
            origin = self.headers.get("Origin")
            return origin is None or urlparse(origin).netloc == self.headers.get("Host")

        def read_json(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise ValueError("big")
            body = json.loads((self.rfile.read(length) if length else b"{}") or b"{}")
            if not isinstance(body, dict):
                raise ValueError("not an object")
            return body

        def echo(self, text: str) -> None:
            bot.echo(f"{time.strftime('%H:%M:%S')} SITE    {text}")

        # ---- static
        def serve_static(self, path: str):
            name = "index.html" if path in ("/", "") else path.lstrip("/")
            target = SHARED.get(name) or (SITE_DIR / name).resolve()
            if target != SHARED.get(name) and SITE_DIR.resolve() not in target.parents:
                return self.send_json(404, {"error": "غير موجود"})
            if not target.is_file():
                return self.send_json(404, {"error": "غير موجود"})
            data = target.read_bytes()
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self.send_response(200)
            self.send_header("Content-Type", f"{ctype}; charset=utf-8" if ctype.startswith("text/") or ctype.endswith("javascript") else ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.secure_headers()
            self.end_headers()
            self.wfile.write(data)

        def sound_stream(self, name):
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
                else:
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
            self.secure_headers()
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
                pass

        # ---- bot calls
        def call_bot(self, op: str, body: dict, sess: dict, timeout: float = 12.0):
            payload = {**body, "uid": sess["uid"], "pwv": sess["pwv"]}      # who is calling: the session, never the browser
            status, reply = bot.api_call("POST", f"/u/{op}", payload, timeout=timeout)
            if status == 401:
                sessions.drop(self.token())
            return status, reply

        def rank_of(self, sess: dict) -> str:
            status, reply = self.call_bot("tier", {}, sess, timeout=4)
            return reply.get("rank", "user") if status == 200 else "user"

        # ---- routes
        def do_GET(self):
            url = urlparse(self.path)
            if not url.path.startswith("/api/"):
                return self.serve_static(url.path)
            sess = self.session()
            if sess is None:
                return self.send_json(401, {"error": "سجّل دخول أول"})
            if url.path == "/api/sounds/file":
                return self.sound_stream({k: v[0] for k, v in parse_qs(url.query).items()}.get("name"))
            self.send_json(404, {"error": "غير موجود"})

        def do_POST(self):
            url = urlparse(self.path)
            if not url.path.startswith("/api/") or not self.same_origin():
                return self.send_json(403, {"error": "مرفوض"})
            if url.path == "/api/sounds/upload":
                return self.sound_upload(url)
            try:
                body = self.read_json()
            except (ValueError, json.JSONDecodeError):
                return self.send_json(400, {"error": "الطلب غلط أو كبير"})
            if url.path == "/api/login":
                return self.login(body)
            if url.path == "/api/logout":
                sessions.drop(self.token())
                return self.send_json(200, {"ok": True}, {"Set-Cookie": self.cookie("", 0)})
            sess = self.session()
            if sess is None:
                return self.send_json(401, {"error": "سجّل دخول أول"})
            if url.path in ("/api/sounds/rename", "/api/sounds/delete"):
                return self.sound_edit(url.path, body, sess)
            if url.path.startswith("/api/u/"):
                op = url.path[len("/api/u/"):]
                if not USER_OPS.match(op):
                    return self.send_json(404, {"error": "غير موجود"})
                body.pop("uid", None), body.pop("pwv", None)
                status, reply = self.call_bot(op, body, sess, timeout=30 if op.startswith("voice") else 12)
                if status == 200 and op == "me":
                    reply["site_name"] = sess["name"]
                return self.send_json(status, reply, {"Set-Cookie": self.cookie("", 0)} if status == 401 else None)
            self.send_json(404, {"error": "غير موجود"})

        def login(self, body: dict):
            ip, username = self.client_ip(), str(body.get("username", "")).strip().lower()[:64]
            if sessions.blocked(ip, username):
                return self.send_json(429, {"error": "محاولات كثيرة غلط، انتظر شوي وجرّب"})
            status, reply = bot.api_call("POST", "/u/login", {"username": username, "password": str(body.get("password", ""))[:200]}, timeout=15)
            if status == 200:
                token = sessions.create({"uid": reply["uid"], "pwv": reply["pwv"], "name": reply["name"]})
                self.echo(f"{reply['name']} logged in ({ip})")
                return self.send_json(200, {"ok": True, "name": reply["name"]}, {"Set-Cookie": self.cookie(token, SESSION_SECONDS)})
            if status == 401:
                sessions.failed(ip, username)
                self.echo(f"wrong login for '{username[:30]}' from {ip}")
            if status == 503:
                return self.send_json(503, {"error": "البوت مو شغال الحين. جرّب بعد شوي"})
            self.send_json(status, {"error": reply.get("error", "ما قدرت أسجّل دخولك")})

        # ---- sounds (admins)
        def sound_upload(self, url):
            sess = self.session()
            if sess is None:
                return self.send_json(401, {"error": "سجّل دخول أول"})
            if self.rank_of(sess) == "user":
                self.close_connection = True
                return self.send_json(403, {"error": "رفع الأصوات للأدمنز بس"})
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length <= 0 or length > tools.sounds.MAX_SIZE:
                self.close_connection = True
                return self.send_json(413, {"error": f"الملف لازم يكون أقل من {tools.sounds.MAX_SIZE // 1048576} ميغا"})
            data = self.rfile.read(length)
            self.run_tool(lambda: tools.sound_save(query.get("name"), data, query.get("overwrite") == "1"))
            self.echo(f"{sess['name']} uploaded a sound")

        def sound_edit(self, path: str, body: dict, sess: dict):
            if self.rank_of(sess) == "user":
                return self.send_json(403, {"error": "هذا للأدمنز بس"})
            if path.endswith("rename"):
                return self.run_tool(lambda: tools.sound_rename(body.get("name"), body.get("to")))
            self.run_tool(lambda: tools.sound_delete(body.get("name")))

        def run_tool(self, fn):
            try:
                self.send_json(200, fn())
            except tools.ToolError as e:
                self.send_json(e.status, {"error": e.message, **e.extra})
            except Exception as e:  # noqa: BLE001 - never kill the site
                traceback.print_exc()
                self.send_json(500, {"error": f"خطأ داخلي: {type(e).__name__}"})

    return Handler


def start(bot, host: str, port: int):
    """Starts the site in a background thread. -> the server, or None if the port is busy."""
    try:
        server = ThreadingHTTPServer((host, port), make_handler(bot, SiteSessions()))
    except OSError as e:
        print(f"  Users site is OFF: cannot open port {port} ({e}). Try:  python -m panel --site-port 8890")
        return None
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True, name="users-site").start()
    return server
