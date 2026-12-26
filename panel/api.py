"""Control API: a small local web server INSIDE the bot process, used by the panel.

Why inside the bot: money, admins and messages must be changed in the bot's own memory,
otherwise the bot would overwrite the changes the next time it saves.

stdlib only. Listens on 127.0.0.1 and needs the secret token from panel_config.json.
Every operation runs on the bot's event loop, the same thread as the commands, so a panel
click can never collide with a command.
"""
import asyncio
import hmac
import importlib
import json
import math
import os
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import discord

from .config import load_config


def plog(text: str) -> None:
    """Prints an action done from the panel in the bot console (kind PANEL)."""
    try:
        importlib.import_module("core.log").log("PANEL", text)
    except Exception:
        pass

STARTED_AT = time.time()
MAX_BODY = 64 * 1024
MAX_MONEY = 10 ** 15

TIERS = {"owner": "owners", "high": "high_admins", "mid": "mid_admins", "low": "low_admins"}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


# ---------------------------------------------------------------- input helpers
def get_int(body: dict, key: str, low: int = 0, high: int = MAX_MONEY, label: str = None) -> int:
    label = label or key
    try:
        value = int(str(body.get(key, "")).strip())
    except ValueError:
        raise ApiError(400, f"{label}: لازم يكون رقم صحيح")
    if not low <= value <= high:
        raise ApiError(400, f"{label}: لازم يكون بين {low:,} و {high:,}")
    return value


def get_user_id(body: dict, key: str = "user_id") -> int:
    return get_int(body, key, 1, 2 ** 63 - 1, "آيدي الشخص")


def get_text(body: dict, key: str, max_len: int, label: str, required: bool = False) -> str:
    value = str(body.get(key) or "").strip()
    if required and not value:
        raise ApiError(400, f"{label}: مطلوب")
    if len(value) > max_len:
        raise ApiError(400, f"{label}: أطول من الحد ({len(value)} من {max_len} حرف)")
    return value


def get_mode(body: dict, allowed: tuple) -> str:
    mode = body.get("mode")
    if mode not in allowed:
        raise ApiError(400, "نوع العملية غلط")
    return mode


class ControlAPI:
    def __init__(self, bot, loop, token: str, port: int):
        self.bot, self.loop, self.token, self.port = bot, loop, token, port
        self.server = None
        self.routes = {
            ("GET", "/status"): self.status,
            ("GET", "/members"): self.members,
            ("GET", "/channels"): self.channels,
            ("POST", "/send"): self.send,
            ("POST", "/embed"): self.embed,
            ("GET", "/economy"): self.economy,
            ("POST", "/economy/money"): self.economy_money,
            ("POST", "/economy/flips"): self.economy_flips,
            ("POST", "/economy/luck"): self.economy_luck,
            ("POST", "/economy/levels"): self.economy_levels,
            ("POST", "/economy/reset"): self.economy_reset,
            ("POST", "/words/reload"): self.words_reload,
            ("GET", "/admins"): self.admins,
            ("POST", "/admins/add"): self.admins_add,
            ("POST", "/admins/remove"): self.admins_remove,
            ("POST", "/shutdown"): self.shutdown,
        }
        from .voice_api import VoiceAPI  # here, because voice_api imports this file
        self.routes.update(VoiceAPI(self).routes())
        from .user_api import UserAPI  # the users website (port 8889)
        self.routes.update(UserAPI(self).routes())

    # ------------------------------------------------------------ server
    def start(self) -> bool:
        api = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # keep the bot console clean
                pass

            def _reply(self, status: int, payload: dict):
                data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _handle(self, method: str):
                try:
                    given = self.headers.get("X-Panel-Token", "")
                    if not hmac.compare_digest(given.encode(), api.token.encode()):
                        return self._reply(401, {"error": "token غلط"})
                    url = urlparse(self.path)
                    op = api.routes.get((method, url.path))
                    if op is None:
                        return self._reply(404, {"error": "مسار غير موجود"})
                    body = {}
                    if method == "POST":
                        length = int(self.headers.get("Content-Length") or 0)
                        if length > MAX_BODY:
                            return self._reply(413, {"error": "الطلب كبير"})
                        raw = self.rfile.read(length) if length else b"{}"
                        try:
                            body = json.loads(raw or b"{}")
                        except json.JSONDecodeError:
                            return self._reply(400, {"error": "JSON غلط"})
                        if not isinstance(body, dict):
                            return self._reply(400, {"error": "JSON غلط"})
                    query = {k: v[0] for k, v in parse_qs(url.query).items()}
                    future = asyncio.run_coroutine_threadsafe(op(body, query), api.loop)
                    self._reply(200, future.result(timeout=25))
                except ApiError as e:
                    self._reply(e.status, {"error": e.message})
                except Exception as e:  # never let a panel request crash anything
                    traceback.print_exc()
                    self._reply(500, {"error": f"خطأ داخلي: {type(e).__name__}: {e}"})

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        try:
            self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        except OSError as e:
            print(f"panel: control API is OFF, port {self.port} is not available ({e})")
            return False
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True, name="panel-api").start()
        return True

    async def stop(self) -> None:
        if self.server is not None:
            server, self.server = self.server, None
            await self.loop.run_in_executor(None, server.shutdown)
            server.server_close()

    # ------------------------------------------------------------ helpers
    def name_of(self, uid: int):
        for guild in self.bot.guilds:
            member = guild.get_member(uid)
            if member:
                return member.display_name
        user = self.bot.get_user(uid)
        return user.display_name if user else None

    def person(self, uid: int) -> dict:
        return {"id": str(uid), "name": self.name_of(uid)}  # ids are strings: JS can't hold 64-bit numbers

    @staticmethod
    def eco():
        try:
            return importlib.import_module("commands.economy._storage")
        except ImportError:
            raise ApiError(404, "مجلد economy مو موجود عند البوت")

    @staticmethod
    def eco_config():
        return importlib.import_module("commands.economy._config")

    def channel_of(self, body: dict):
        channel = self.bot.get_channel(get_int(body, "channel_id", 1, 2 ** 63 - 1, "الروم"))
        if channel is None or not hasattr(channel, "send"):
            raise ApiError(404, "الروم مو موجود أو البوت ما يشوفه")
        return channel

    # ------------------------------------------------------------ bot info
    async def status(self, body, query):
        bot = self.bot
        latency = bot.latency if bot.is_ready() else float("nan")
        return {
            "ready": bot.is_ready(),
            "name": bot.user.name if bot.user else None,
            "id": str(bot.user.id) if bot.user else None,
            "latency_ms": round(latency * 1000) if math.isfinite(latency) else None,
            "guilds": len(bot.guilds),
            "prefix_commands": len(bot.commands),
            "slash_commands": len(bot.tree.get_commands()),
            "started_at": STARTED_AT,
        }

    async def members(self, body, query):
        include_bots = query.get("bots") == "1"
        seen = {}
        for m in self.bot.get_all_members():
            if m.id in seen or (m.bot and not include_bots):
                continue
            seen[m.id] = {"id": str(m.id), "name": m.display_name, "user": m.name}
        people = sorted(seen.values(), key=lambda p: p["name"].lower())
        return {"members": people[:3000]}

    async def channels(self, body, query):
        guilds = []
        for g in self.bot.guilds:
            items = []
            for c in g.text_channels:
                if g.me is not None and not c.permissions_for(g.me).send_messages:
                    continue
                items.append({"id": str(c.id), "name": c.name})
            guilds.append({"id": str(g.id), "name": g.name, "channels": items})
        return {"guilds": guilds}

    # ------------------------------------------------------------ messages
    async def _deliver(self, channel, **kwargs) -> dict:
        try:
            message = await channel.send(**kwargs)
        except discord.Forbidden:
            raise ApiError(403, "البوت ما عنده صلاحية يرسل بهذا الروم")
        except discord.HTTPException as e:
            raise ApiError(400, f"ديسكورد رفض الرسالة: {e.text or e}")
        plog(f"message sent to #{getattr(channel, 'name', channel.id)}")
        return {"message_id": str(message.id), "url": message.jump_url}

    async def send(self, body, query):
        content = get_text(body, "content", 2000, "الرسالة", required=True)
        return await self._deliver(self.channel_of(body), content=content)

    async def embed(self, body, query):
        title = get_text(body, "title", 256, "العنوان")
        description = get_text(body, "description", 4096, "الوصف")
        text = get_text(body, "text", 2000, "النص قبل الـ embed")
        link = get_text(body, "url", 500, "الرابط")
        color = get_text(body, "color", 7, "اللون")
        if not title and not description:
            raise ApiError(400, "اكتب عنوان أو وصف للـ embed")
        if link and not link.lower().startswith(("http://", "https://")):
            raise ApiError(400, "الرابط لازم يبدأ بـ http:// أو https://")
        try:
            colour = discord.Color(int(color.lstrip("#"), 16)) if color else discord.Color.default()
        except ValueError:
            raise ApiError(400, "اللون لازم يكون مثل #ff0000")
        embed = discord.Embed(
            title=title or None, description=description or None, url=link or None, color=colour
        )
        return await self._deliver(self.channel_of(body), content=text or None, embed=embed)

    # ------------------------------------------------------------ economy
    async def economy(self, body, query):
        st, cfg = self.eco(), self.eco_config()
        now = time.time()
        users, total = [], 0
        for key in list(st.db.keys()):
            if not key.isdigit():
                continue  # special keys like "__lotteries__"
            u = st.get_user(int(key))
            total += u["balance"]
            users.append({
                **self.person(int(key)),
                "balance": u["balance"],
                "work_level": u["work_level"],
                "luck_level": u["luck_level"],
                "cf_bonus": u["cf_bonus"],
                "cf_used": sum(1 for t in u["cf_times"] if now - t < cfg.COINFLIP_WINDOW),
            })
        users.sort(key=lambda x: x["balance"], reverse=True)
        lotteries = [
            {"id": lid, "fee": lot["fee"], "players": len(lot["players"]),
             "pot": lot["fee"] * len(lot["players"]), "channel_id": str(lot.get("channel_id") or "")}
            for lid, lot in st.lotteries().items()
        ]
        return {
            "users": users,
            "total": total,
            "luck_percent": round(st.win_chance() * 100, 4),
            "luck_default": round(cfg.COINFLIP_WIN_CHANCE * 100, 4),
            "flips_max": cfg.COINFLIP_MAX_USES,
            "max_level": cfg.MAX_LEVEL,
            "lotteries": lotteries,
        }

    async def economy_money(self, body, query):
        st = self.eco()
        uid = get_user_id(body)
        mode = get_mode(body, ("add", "remove", "set"))
        amount = get_int(body, "amount", 0 if mode == "set" else 1, label="المبلغ")
        u = st.get_user(uid)
        if mode == "add":
            u["balance"] += amount
        elif mode == "remove":
            u["balance"] = max(0, u["balance"] - amount)
        else:
            u["balance"] = amount
        st.save_db()
        plog(f"money {mode} {amount} for {self.person(uid)['name'] or uid} (balance {u['balance']})")
        return {"balance": u["balance"]}

    async def economy_flips(self, body, query):
        st = self.eco()
        uid = get_user_id(body)
        mode = get_mode(body, ("add", "remove", "set"))
        amount = get_int(body, "amount", 0 if mode == "set" else 1, label="عدد المحاولات")
        u = st.get_user(uid)
        if mode == "add":
            u["cf_bonus"] += amount
        elif mode == "remove":
            u["cf_bonus"] = max(0, u["cf_bonus"] - amount)
        else:
            u["cf_bonus"] = amount
        st.save_db()
        plog(f"extra coinflips {mode} {amount} for {self.person(uid)['name'] or uid} (bonus now {u['cf_bonus']})")
        return {"cf_bonus": u["cf_bonus"]}

    async def economy_luck(self, body, query):
        st = self.eco()
        try:
            percent = float(str(body.get("percent", "")).strip())
        except ValueError:
            raise ApiError(400, "النسبة لازم تكون رقم")
        if not math.isfinite(percent) or not 0 <= percent <= 100:
            raise ApiError(400, "النسبة لازم تكون من 0 إلى 100")
        st.settings()["coinflip_win_chance"] = percent / 100
        st.save_db()
        plog(f"coinflip win chance set to {round(st.win_chance() * 100, 4)}%")
        return {"luck_percent": round(st.win_chance() * 100, 4)}

    async def economy_levels(self, body, query):
        st, cfg = self.eco(), self.eco_config()
        uid = get_user_id(body)
        u = st.get_user(uid)
        changed = []
        for key, label in (("work_level", "لفل العمل"), ("luck_level", "لفل الحظ")):
            if body.get(key) not in (None, ""):
                u[key] = get_int(body, key, 0, cfg.MAX_LEVEL, label)
                changed.append(f"{key} {u[key]}")
        if not changed:
            raise ApiError(400, "حدد لفل واحد على الأقل")
        st.save_db()
        plog(f"levels for {self.person(uid)['name'] or uid}: " + ", ".join(changed))
        return {"work_level": u["work_level"], "luck_level": u["luck_level"]}

    async def economy_reset(self, body, query):
        st = self.eco()
        uid = get_user_id(body)
        if str(uid) not in st.db:
            raise ApiError(404, "هذا الشخص ما عنده بيانات")
        del st.db[str(uid)]
        st.save_db()
        plog(f"economy data of {self.person(uid)['name'] or uid} was reset")
        return {"ok": True}

    async def words_reload(self, body, query):
        words = importlib.import_module("core.wordfilter")
        words.reload()
        plog("banned word lists reloaded")  # the words themselves are never printed
        return {"en": len(words.EN_WORDS), "ar": len(words.AR_WORDS)}

    # ------------------------------------------------------------ admins
    @staticmethod
    def core():
        return importlib.import_module("core.storage")

    async def admins(self, body, query):
        data = self.core().data
        return {
            tier: [self.person(uid) for uid in data[key]]
            for tier, key in TIERS.items()
        }

    async def admins_add(self, body, query):
        core = self.core()
        uid = get_user_id(body)
        tier = body.get("tier")
        if tier not in TIERS:
            raise ApiError(400, "الرتبة غلط")
        group = core.data[TIERS[tier]]
        if uid in group:
            raise ApiError(409, "هذا الشخص موجود بهذي الرتبة من قبل")
        group.append(uid)
        core.save_data()
        plog(f"added {self.person(uid)['name'] or uid} to {tier}")
        return {"ok": True}

    async def admins_remove(self, body, query):
        core = self.core()
        uid = get_user_id(body)
        tier = body.get("tier")
        if tier not in TIERS:
            raise ApiError(400, "الرتبة غلط")
        group = core.data[TIERS[tier]]
        if uid not in group:
            raise ApiError(404, "هذا الشخص مو بهذي الرتبة")
        if tier == "owner" and len(group) <= 1:
            raise ApiError(400, "ما تقدر تشيل آخر اونر، البوت راح يفقد صلاحيات الاونر")
        group.remove(uid)
        core.save_data()
        plog(f"removed {self.person(uid)['name'] or uid} from {tier}")
        return {"ok": True}

    # ------------------------------------------------------------ stop
    async def shutdown(self, body, query):
        plog("stop requested from the panel")
        async def later():
            await asyncio.sleep(0.3)  # let the answer reach the panel first
            try:
                await self.bot.close()
            finally:
                os._exit(0)

        self.loop.create_task(later())
        return {"ok": True}


async def attach(bot) -> None:
    """Called once when the bot starts. Does nothing if the panel was never set up."""
    cfg = load_config(create=False)
    if not cfg or not cfg.get("api_token"):
        print("panel: no panel_config.json yet, control API is off")
        return
    api = ControlAPI(bot, asyncio.get_running_loop(), cfg["api_token"], int(cfg["api_port"]))
    if not api.start():
        return
    original_close = bot.close

    async def close():
        await api.stop()
        await original_close()

    bot.close = close
    print(f"panel: control API ready on 127.0.0.1:{api.port}")
