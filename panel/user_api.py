"""Bot side of the users website (port 8889). Registered by ControlAPI under /u/...

Who is calling is NEVER taken from the browser: the site server puts the logged-in person's
`uid` (and the password version `pwv`) in every request, and every operation checks them again
here, then checks the rank (user / admin / owner) with the same lists the Discord commands use.
So the website can't do anything the person couldn't do in Discord (or, for the extra tools,
that their rank doesn't allow).

The money / lottery / store logic is the very same code the Discord commands run (do_daily,
do_work, do_coinflip, do_pay, do_buy, lottery_*), so the two never disagree.
"""
import asyncio
import importlib
import time

import discord

from core import sounds, voice, webaccounts
from core.log import hide_banned, log
from core.permissions import is_admin, is_owner
from core.storage import data, save_data

from .api import ApiError, get_int, get_mode, get_text
from .voice_api import VoiceAPI

MAX_PLAY_GAP = 1.2            # seconds between two sound plays of the same person
ADMIN_TIERS = ("low", "mid", "high")   # like /add_admin: owners can't be made from the website


def reply(ok: bool, text: str) -> dict:
    return {"ok": ok, "text": text.replace("**", "").replace("`", "")}


class UserAPI:
    def __init__(self, api):
        self.api, self.bot = api, api.bot
        self.vapi = VoiceAPI(api)
        self.last_play = {}

    ROUTES = (
        "login", "me", "tier", "daily", "work", "coinflip", "pay", "buy", "leaderboard", "members",
        "lotteries", "lottery_join", "voice", "voice_join", "voice_leave", "voice_play", "voice_control",
        "sounds", "admin_channels", "admin_send", "admin_embed", "admin_clear", "admin_money",
        "admin_voice_member", "admin_lottery_new", "owner_lottery_end", "owner_flips", "owner_luck",
        "owner_levels", "owner_reset", "owner_admins", "owner_admins_add", "owner_admins_remove",
        "owner_ban", "owner_voice_channel",
    )

    def routes(self) -> dict:
        return {("POST", f"/u/{name}"): getattr(self, name) for name in self.ROUTES}

    # ------------------------------------------------------------ who is calling
    def caller(self, body, need=None):
        """-> (user id, rank). Raises 401 / 403."""
        uid = get_int(body, "uid", 1, 2 ** 63 - 1, "uid")
        if webaccounts.version(uid) != str(body.get("pwv", "")):
            raise ApiError(401, "انتهت الجلسة، سجّل دخول من جديد")
        rank = "owner" if is_owner(uid) else "admin" if is_admin(uid) else "user"
        if need == "admin" and rank == "user":
            raise ApiError(403, "هذا للأدمنز بس")
        if need == "owner" and rank != "owner":
            raise ApiError(403, "هذا للاونرز بس")
        return uid, rank

    def tag(self, uid: int) -> str:
        return f"{self.api.name_of(uid) or uid} ({uid}) [website]"

    def guilds_of(self, uid: int) -> list:
        found = [(g, g.get_member(uid)) for g in self.bot.guilds]
        found = [(g, m) for g, m in found if m is not None]
        if not found:
            raise ApiError(403, "ما لقيتك بأي سيرفر فيه البوت")
        return found

    def guild_member(self, uid: int, body) -> tuple:
        guild = self.bot.get_guild(get_int(body, "guild_id", 1, 2 ** 63 - 1, "السيرفر"))
        member = guild.get_member(uid) if guild else None
        if member is None:
            raise ApiError(404, "السيرفر مو موجود أو انت مو فيه")
        return guild, member

    @staticmethod
    def eco(module: str):
        try:
            return importlib.import_module(f"commands.economy.{module}")
        except ImportError:
            raise ApiError(404, "نظام الفلوس مو موجود عند البوت")

    # ------------------------------------------------------------ login / profile
    async def login(self, body, query):
        username = get_text(body, "username", 64, "اليوزر نيم", required=True)
        password = str(body.get("password", ""))[:200]
        uid = await asyncio.get_running_loop().run_in_executor(None, webaccounts.verify, username, password)
        if uid is None:
            raise ApiError(401, "اليوزر نيم أو الباسوورد غلط")
        if not any(g.get_member(uid) for g in self.bot.guilds):
            raise ApiError(403, "ما لقيتك بأي سيرفر فيه البوت")
        log("PANEL", f"{self.tag(uid)} logged in")
        return {"uid": str(uid), "pwv": webaccounts.version(uid), "name": self.api.name_of(uid) or username}

    async def tier(self, body, query):
        return {"rank": self.caller(body)[1]}

    async def me(self, body, query):
        uid, rank = self.caller(body)
        self.guilds_of(uid)
        cfg, st, lv = self.api.eco_config(), self.api.eco(), self.eco("_levels")
        u, now = st.get_user(uid), time.time()
        wl, ll = u["work_level"], u["luck_level"]
        low, high, cooldown = lv.work_stats(wl)
        work_next = luck_next = None
        if wl < cfg.MAX_LEVEL:
            nl, nh, nc = lv.work_stats(wl + 1)
            work_next = {"level": wl + 1, "low": nl, "high": nh, "cooldown": nc, "price": cfg.WORK_PRICE[wl + 1]}
        if ll < cfg.MAX_LEVEL:
            luck_next = {"level": ll + 1, "chance": round(lv.chance_at(ll + 1) * 100, 2),
                         "weight": round(lv.lottery_weight_at(ll + 1), 2), "price": cfg.LUCK_PRICE[ll + 1]}
        flips = self.eco("coinflip").recent_flips(u, now)
        flips_left = max(0, cfg.COINFLIP_MAX_USES - len(flips))
        wait = 0
        if flips_left == 0 and u["cf_bonus"] <= 0 and flips:
            wait = max(0, flips[0] + cfg.COINFLIP_WINDOW - now)
        return {
            "id": str(uid), "name": self.api.name_of(uid), "username": webaccounts.username_of(uid), "rank": rank,
            "currency": cfg.CURRENCY, "balance": u["balance"], "max_level": cfg.MAX_LEVEL,
            "daily": {"left": max(0, u["last_daily"] + cfg.DAILY_COOLDOWN - now),
                      "amount": self.eco("daily").daily_amount(u["balance"])},
            "work": {"level": wl, "low": low, "high": high, "cooldown": cooldown,
                     "left": max(0, u["last_work"] + cooldown - now), "next": work_next},
            "luck": {"level": ll, "chance": round(lv.chance_at(ll) * 100, 2),
                     "weight": round(lv.lottery_weight_at(ll), 2), "next": luck_next},
            "coinflip": {"left": flips_left, "max": cfg.COINFLIP_MAX_USES, "bonus": u["cf_bonus"],
                         "chance": round(lv.user_win_chance(u) * 100, 2), "wait": wait},
        }

    # ------------------------------------------------------------ economy (same code as the commands)
    async def daily(self, body, query):
        uid, _ = self.caller(body)
        self.guilds_of(uid)
        text = self.eco("daily").do_daily(uid, "ar")
        return {**reply(not text.startswith(("⏳", "❌")), text), "balance": self.api.eco().get_user(uid)["balance"]}

    async def work(self, body, query):
        uid, _ = self.caller(body)
        self.guilds_of(uid)
        text = self.eco("work").do_work(uid, "ar")
        return {**reply(not text.startswith(("⏳", "❌")), text), "balance": self.api.eco().get_user(uid)["balance"]}

    async def coinflip(self, body, query):
        uid, _ = self.caller(body)
        self.guilds_of(uid)
        st = self.api.eco()
        before = st.get_user(uid)["balance"]
        text = self.eco("coinflip").do_coinflip(uid, str(body.get("amount", ""))[:30], str(body.get("side", ""))[:12], "ar")
        after = st.get_user(uid)["balance"]
        ok = not text.startswith(("⏳", "❌"))
        return {**reply(ok, text), "won": ok and after > before, "balance": after}

    async def pay(self, body, query):
        uid, _ = self.caller(body)
        target = get_int(body, "to", 1, 2 ** 63 - 1, "الشخص")
        amount = get_int(body, "amount", 1, self.api.eco_config().MAX_AMOUNT, "المبلغ")
        for guild, sender in self.guilds_of(uid):
            receiver = guild.get_member(target)
            if receiver is not None:
                text = self.eco("pay").do_pay(sender, receiver, amount, "ar")
                return {**reply(not text.startswith("❌"), text), "balance": self.api.eco().get_user(uid)["balance"]}
        raise ApiError(404, "هذا الشخص مو معك بنفس السيرفر")

    async def buy(self, body, query):
        uid, _ = self.caller(body)
        self.guilds_of(uid)
        store = self.eco("store")
        kind = body.get("kind")
        if kind not in store.KINDS:
            raise ApiError(400, "نوع غلط")
        ok, text = store.do_buy(uid, kind, "ar")
        return reply(ok, text)

    async def leaderboard(self, body, query):
        uid, _ = self.caller(body)
        guilds, st = self.guilds_of(uid), self.api.eco()
        rows = []
        for key in list(st.db.keys()):
            if not key.isdigit():
                continue
            member = next((m for g, _me in guilds if (m := g.get_member(int(key))) is not None), None)
            if member is not None and not member.bot:
                rows.append((member, st.get_user(int(key))["balance"]))
        rows.sort(key=lambda r: r[1], reverse=True)
        top = [{"rank": i, "id": str(m.id), "name": m.display_name, "balance": b, "me": m.id == uid}
               for i, (m, b) in enumerate(rows[:20], start=1)]
        mine = next((i for i, (m, _b) in enumerate(rows, start=1) if m.id == uid), None)
        return {"top": top, "my_rank": mine, "players": len(rows)}

    async def members(self, body, query):
        uid, _ = self.caller(body)
        out = []
        for guild, _me in self.guilds_of(uid):
            people = [{"id": str(m.id), "name": m.display_name, "user": m.name}
                      for m in guild.members if not m.bot and m.id != uid]
            people.sort(key=lambda p: p["name"].lower())
            out.append({"id": str(guild.id), "name": guild.name, "members": people[:1500]})
        return {"guilds": out}

    # ------------------------------------------------------------ lotteries
    async def lotteries(self, body, query):
        uid, _ = self.caller(body)
        mod = self.eco("lottery")
        out = []
        for lid, lot in mod.lotteries().items():
            channel = self.bot.get_channel(int(lot.get("channel_id") or 0))
            out.append({"id": lid, "fee": lot["fee"], "players": len(lot["players"]), "pot": lot["fee"] * len(lot["players"]),
                        "joined": uid in lot["players"], "channel": f"{channel.guild.name} / #{channel.name}" if channel else ""})
        return {"lotteries": out}

    async def refresh_lottery_message(self, lid: str) -> None:
        """Keeps the Discord message of the lottery in step with a join made on the website."""
        mod = self.eco("lottery")
        lot = mod.lotteries().get(lid)
        channel = self.bot.get_channel(int((lot or {}).get("channel_id") or 0))
        if lot is None or channel is None or not lot.get("message_id"):
            return
        try:
            message = await channel.fetch_message(int(lot["message_id"]))
            await message.edit(embed=mod.build_embed(lid))
        except discord.HTTPException:
            pass

    async def lottery_join(self, body, query):
        uid, _ = self.caller(body)
        self.guilds_of(uid)
        lid = get_text(body, "id", 20, "القرعة", required=True)
        ok, text = self.eco("lottery").lottery_join(lid, uid)
        if ok:
            await self.refresh_lottery_message(lid)
        return reply(ok, text)

    # ------------------------------------------------------------ voice (everybody, with limits)
    @staticmethod
    def gate(rank: str, guild, member) -> None:
        """Normal people can only control the bot while they are in its voice channel."""
        if rank != "user":
            return
        vc = guild.voice_client
        if vc is None or not vc.is_connected():
            raise ApiError(409, "البوت مو داخل روم صوتي")
        if member.voice is None or member.voice.channel is None or member.voice.channel.id != vc.channel.id:
            raise ApiError(403, "لازم تكون داخل نفس الروم الصوتي اللي فيه البوت")

    async def voice(self, body, query):
        uid, rank = self.caller(body)
        guilds = []
        for guild, member in self.guilds_of(uid):
            mine = member.voice.channel if member.voice and member.voice.channel else None
            state = voice.describe(guild)
            perms = guild.me.guild_permissions if guild.me else discord.Permissions.none()
            channels = [{
                "id": str(c.id), "name": c.name, "limit": c.user_limit, "bitrate": c.bitrate // 1000,
                "members": [{"id": str(m.id), "name": m.display_name, "bot": m.bot,
                             "mute": bool(m.voice and m.voice.mute), "deaf": bool(m.voice and m.voice.deaf),
                             "self_mute": bool(m.voice and m.voice.self_mute), "self_deaf": bool(m.voice and m.voice.self_deaf)}
                            for m in c.members]} for c in guild.voice_channels]
            guilds.append({"id": str(guild.id), "name": guild.name, "bot": state, "channels": channels,
                           "me_channel": str(mine.id) if mine else None,
                           "same": bool(mine and state["channel_id"] == str(mine.id)),
                           "perms": {"mute": perms.mute_members, "deafen": perms.deafen_members,
                                     "move": perms.move_members, "manage": perms.manage_channels},
                           "bitrate_max": guild.bitrate_limit // 1000})
        return {"ffmpeg": voice.ffmpeg_ok(), "opus": voice.opus_ok(), "libs": voice.lib_status(), "guilds": guilds,
                "sounds": [s["name"] for s in sounds.list_sounds()], "rank": rank}

    async def sounds(self, body, query):
        self.caller(body)
        return {"sounds": sounds.list_sounds(), "max_mb": sounds.MAX_SIZE // 1048576}

    async def voice_join(self, body, query):
        uid, _ = self.caller(body)
        guild, member = self.guild_member(uid, body)
        if member.voice is None or member.voice.channel is None:
            raise ApiError(409, "ادخل روم صوتي بديسكورد أول، وبعدها اضغط")
        try:
            await voice.connect(guild, member.voice.channel)
        except voice.VoiceError as e:
            raise ApiError(400, e.ar)
        log("PANEL", f"{self.tag(uid)} made the bot join {member.voice.channel.name}")
        return {"ok": True}

    async def voice_leave(self, body, query):
        uid, rank = self.caller(body)
        guild, member = self.guild_member(uid, body)
        self.gate(rank, guild, member)
        try:
            await voice.disconnect(guild)
        except voice.VoiceError as e:
            raise ApiError(400, e.ar)
        log("PANEL", f"{self.tag(uid)} made the bot leave the voice channel")
        return {"ok": True}

    async def voice_play(self, body, query):
        uid, rank = self.caller(body)
        guild, member = self.guild_member(uid, body)
        name = get_text(body, "sound", 100, "الصوت", required=True)
        mode = body.get("mode", "now")
        if mode not in ("now", "queue"):
            raise ApiError(400, "نوع التشغيل غلط")
        now = time.monotonic()
        if now - self.last_play.get(uid, 0) < MAX_PLAY_GAP:
            raise ApiError(429, "شوي شوي، انتظر ثانية")
        self.last_play[uid] = now
        try:
            voice.check_ready()
            vc = guild.voice_client
            if vc is None or not vc.is_connected():             # like the panel: joins your room first
                if member.voice is None or member.voice.channel is None:
                    raise ApiError(409, "ادخل روم صوتي بديسكورد أول")
                await voice.connect(guild, member.voice.channel)
            self.gate(rank, guild, member)
            result = voice.play(guild, name, mode)
        except voice.VoiceError as e:
            raise ApiError(400, e.ar)
        except FileNotFoundError as e:
            raise ApiError(404, str(e))
        log("PANEL", f"{self.tag(uid)} {result} sound '{name}'")
        return {"result": result}

    async def voice_control(self, body, query):
        uid, rank = self.caller(body)
        guild, member = self.guild_member(uid, body)
        self.gate(rank, guild, member)
        action = body.get("action")
        if action not in ("stop", "skip", "pause", "resume", "loop", "clear_queue", "unqueue", "volume"):
            raise ApiError(400, "العملية غلط")
        value = body.get("value")
        if action == "volume":
            value = min(get_int(body, "value", 0, 200, "مستوى الصوت"), 200 if rank != "user" else 120)
        return await self.vapi.control({"guild_id": str(guild.id), "action": action, "value": value, "index": body.get("index")}, {})

    # ------------------------------------------------------------ admins (any admin tier)
    async def admin_channels(self, body, query):
        self.caller(body, "admin")
        return await self.api.channels({}, {})

    async def admin_send(self, body, query):
        uid, _ = self.caller(body, "admin")
        result = await self.api.send(body, query)
        log("MOD", f"{self.tag(uid)} sent a message: {hide_banned(str(body.get('content', ''))[:120])}")
        return result

    async def admin_embed(self, body, query):
        uid, _ = self.caller(body, "admin")
        result = await self.api.embed(body, query)
        log("MOD", f"{self.tag(uid)} sent an embed: {hide_banned(str(body.get('title', ''))[:120])}")
        return result

    async def admin_clear(self, body, query):
        uid, _ = self.caller(body, "admin")
        channel = self.api.channel_of(body)
        if not hasattr(channel, "purge"):
            raise ApiError(400, "هذا مو روم كتابي")
        amount = get_int(body, "amount", 1, 100, "العدد")
        try:
            deleted = await channel.purge(limit=amount)
        except discord.Forbidden:
            raise ApiError(403, "البوت ما عنده صلاحية يمسح بهذا الروم")
        except discord.HTTPException as e:
            raise ApiError(400, f"ديسكورد رفض العملية: {e.text or e}")
        log("MOD", f"{self.tag(uid)} cleared {len(deleted)} messages in #{channel.name}")
        return {"deleted": len(deleted)}

    async def admin_money(self, body, query):
        uid, rank = self.caller(body, "admin")
        mode = get_mode(body, ("add", "remove", "set"))
        if mode == "set" and rank != "owner":
            raise ApiError(403, "تحديد الرصيد للاونرز بس")
        result = await self.api.economy_money({"user_id": body.get("target"), "mode": mode, "amount": body.get("amount")}, {})
        log("ECO", f"{self.tag(uid)} money {mode} {body.get('amount')} for user {body.get('target')}")
        return result

    async def admin_voice_member(self, body, query):
        uid, _ = self.caller(body, "admin")
        log("MOD", f"{self.tag(uid)} voice action {body.get('action')} on user {body.get('user_id')}")
        return await self.vapi.member(body, {})

    async def admin_lottery_new(self, body, query):
        uid, _ = self.caller(body, "admin")
        mod = self.eco("lottery")
        fee = get_int(body, "fee", 1, self.api.eco_config().MAX_AMOUNT, "رسوم الدخول")
        channel = self.api.channel_of(body)
        lid = mod.new_lottery(fee, "ar", uid, channel.id)
        try:
            message = await channel.send(embed=mod.build_embed(lid), view=mod.LotteryView(lid, "ar"))
        except discord.HTTPException as e:
            mod.lotteries().pop(lid, None)
            raise ApiError(400, f"ما قدرت أرسل القرعة: {e.text or e}")
        mod.set_message_id(lid, message.id)
        return {"id": lid}

    # ------------------------------------------------------------ owners
    async def owner_lottery_end(self, body, query):
        uid, _ = self.caller(body, "owner")
        mod, texts = self.eco("lottery"), self.eco("_texts")
        lid = get_text(body, "id", 20, "القرعة", required=True)
        action = body.get("action")
        if action not in ("draw", "cancel"):
            raise ApiError(400, "العملية غلط")
        lot = dict(mod.lotteries().get(lid) or {})
        result, error = mod.lottery_draw(lid) if action == "draw" else mod.lottery_cancel(lid)
        if error:
            raise ApiError(400, error)
        fmt, tr = self.eco("_helpers").fmt, texts.tr
        channel = self.bot.get_channel(int(lot.get("channel_id") or 0))
        try:                                         # update the Discord message like the buttons do
            message = await channel.fetch_message(int(lot["message_id"])) if channel and lot.get("message_id") else None
            if action == "draw":
                winner = f"<@{result['winner']}>"
                final = discord.Embed(title=tr("ar", "lot_final_title"), color=discord.Color.gold(),
                                      description=tr("ar", "lot_final_desc", winner=winner, pot=fmt(result["pot"]), count=result["count"]))
                if message:
                    await message.edit(embed=final, view=None)
                if channel:
                    await channel.send(tr("ar", "lot_winner", winner=winner, pot=fmt(result["pot"]), count=result["count"]))
            elif message:
                text = tr("ar", "lot_cancelled", fee=fmt(result["fee"]), count=result["count"])
                await message.edit(embed=discord.Embed(title=tr("ar", "lot_cancel_title"), description=text, color=discord.Color.red()), view=None)
        except discord.HTTPException:
            pass
        log("LOTTERY", f"{self.tag(uid)} {action} lottery {lid}")
        return {"ok": True, **({"winner": self.api.person(result["winner"]), "pot": result["pot"]} if action == "draw" else {})}

    async def owner_flips(self, body, query):
        uid, _ = self.caller(body, "owner")
        log("ECO", f"{self.tag(uid)} extra flips {body.get('mode')} {body.get('amount')} for user {body.get('target')}")
        return await self.api.economy_flips({"user_id": body.get("target"), "mode": body.get("mode"), "amount": body.get("amount")}, {})

    async def owner_luck(self, body, query):
        uid, _ = self.caller(body, "owner")
        log("ECO", f"{self.tag(uid)} set the coinflip chance to {body.get('percent')}")
        return await self.api.economy_luck(body, {})

    async def owner_levels(self, body, query):
        uid, _ = self.caller(body, "owner")
        log("ECO", f"{self.tag(uid)} changed levels of user {body.get('target')}")
        return await self.api.economy_levels({"user_id": body.get("target"), "work_level": body.get("work_level"),
                                              "luck_level": body.get("luck_level")}, {})

    async def owner_reset(self, body, query):
        uid, _ = self.caller(body, "owner")
        log("ECO", f"{self.tag(uid)} reset the economy data of user {body.get('target')}")
        return await self.api.economy_reset({"user_id": body.get("target")}, {})

    async def owner_admins(self, body, query):
        self.caller(body, "owner")
        return await self.api.admins({}, {})

    async def owner_admins_add(self, body, query):
        uid, _ = self.caller(body, "owner")
        if body.get("tier") not in ADMIN_TIERS:
            raise ApiError(400, "الرتبة غلط")
        log("ADMIN", f"{self.tag(uid)} added user {body.get('target')} as {body.get('tier')} admin")
        return await self.api.admins_add({"user_id": body.get("target"), "tier": body.get("tier")}, {})

    async def owner_admins_remove(self, body, query):
        uid, _ = self.caller(body, "owner")
        if body.get("tier") not in ADMIN_TIERS:
            raise ApiError(400, "الرتبة غلط")
        log("ADMIN", f"{self.tag(uid)} removed user {body.get('target')} from {body.get('tier')} admins")
        return await self.api.admins_remove({"user_id": body.get("target"), "tier": body.get("tier")}, {})

    async def owner_ban(self, body, query):
        uid, _ = self.caller(body, "owner")
        guild, _me = self.guild_member(uid, body)
        target = get_int(body, "target", 1, 2 ** 63 - 1, "الشخص")
        reason = get_text(body, "reason", 200, "السبب")
        member = guild.get_member(target)
        if member is None:
            raise ApiError(404, "الشخص مو بالسيرفر")
        if member.bot or is_owner(target) or target == uid:
            raise ApiError(400, "ما تقدر تبند هذا الشخص")
        try:
            await member.ban(reason=reason or f"banned from the website by {uid}")
        except discord.Forbidden:
            raise ApiError(403, "البوت ما عنده صلاحية (Ban Members) أو رتبة الشخص أعلى منه")
        except discord.HTTPException as e:
            raise ApiError(400, f"ديسكورد رفض العملية: {e.text or e}")
        log("MOD", f"{self.tag(uid)} banned {member.display_name} ({target})" + (f", reason: {hide_banned(reason)}" if reason else ""))
        return {"ok": True}

    async def owner_voice_channel(self, body, query):
        uid, _ = self.caller(body, "owner")
        log("MOD", f"{self.tag(uid)} voice channel action {body.get('action')}")
        return await self.vapi.channel(body, {})
