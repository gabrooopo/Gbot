"""Voice part of the control API (inside the bot process): channels, members, bot player.

Registered by ControlAPI. Playing/joining goes through core/voice.py, the same code the
!join / !leave commands use, so the panel and the commands never disagree.
"""
import discord

from core import sounds, voice

from .api import ApiError, get_int, get_text, plog

MEMBER_ACTIONS = {
    "mute": ("Mute Members", dict(mute=True)),
    "unmute": ("Mute Members", dict(mute=False)),
    "deafen": ("Deafen Members", dict(deafen=True)),
    "undeafen": ("Deafen Members", dict(deafen=False)),
}


class VoiceAPI:
    def __init__(self, api):
        self.api, self.bot = api, api.bot

    def routes(self) -> dict:
        return {
            ("GET", "/voice"): self.overview,
            ("POST", "/voice/join"): self.join,
            ("POST", "/voice/leave"): self.leave,
            ("POST", "/voice/self"): self.self_state,
            ("POST", "/voice/play"): self.play,
            ("POST", "/voice/control"): self.control,
            ("POST", "/voice/member"): self.member,
            ("POST", "/voice/channel"): self.channel,
        }

    # ------------------------------------------------------------ lookups
    def guild_of(self, body) -> discord.Guild:
        guild = self.bot.get_guild(get_int(body, "guild_id", 1, 2 ** 63 - 1, "السيرفر"))
        if guild is None:
            raise ApiError(404, "السيرفر مو موجود أو البوت مو فيه")
        return guild

    @staticmethod
    def channel_in(guild, body, key="channel_id"):
        channel = guild.get_channel(get_int(body, key, 1, 2 ** 63 - 1, "الروم"))
        if channel is None or not hasattr(channel, "voice_states"):
            raise ApiError(404, "هذا مو روم صوتي بهذا السيرفر")
        return channel

    @staticmethod
    def wrap(error: voice.VoiceError) -> ApiError:
        return ApiError(400, error.ar)

    # ------------------------------------------------------------ overview
    async def overview(self, body, query):
        guilds = []
        for g in self.bot.guilds:
            perms = g.me.guild_permissions if g.me else discord.Permissions.none()
            channels = []
            for c in g.voice_channels:
                members = []
                for m in c.members:
                    vs = m.voice
                    members.append({
                        "id": str(m.id), "name": m.display_name, "bot": m.bot,
                        "mute": bool(vs and vs.mute), "deaf": bool(vs and vs.deaf),
                        "self_mute": bool(vs and vs.self_mute), "self_deaf": bool(vs and vs.self_deaf),
                        "stream": bool(vs and vs.self_stream), "video": bool(vs and vs.self_video),
                    })
                channels.append({
                    "id": str(c.id), "name": c.name, "limit": c.user_limit,
                    "bitrate": c.bitrate // 1000, "category": c.category.name if c.category else None,
                    "members": members,
                })
            guilds.append({
                "id": str(g.id), "name": g.name, "channels": channels, "bot": voice.describe(g),
                "bitrate_max": g.bitrate_limit // 1000,
                "perms": {"mute": perms.mute_members, "deafen": perms.deafen_members, "move": perms.move_members,
                          "manage": perms.manage_channels},
            })
        return {"ffmpeg": voice.ffmpeg_ok(), "opus": voice.opus_ok(), "libs": voice.lib_status(), "guilds": guilds}

    # ------------------------------------------------------------ the bot in voice
    async def join(self, body, query):
        guild = self.guild_of(body)
        channel = self.channel_in(guild, body)
        try:
            await voice.connect(guild, channel)
        except voice.VoiceError as e:
            raise self.wrap(e)
        plog(f"voice: joined {channel.name}")
        return {"ok": True}

    async def leave(self, body, query):
        guild = self.guild_of(body)
        try:
            await voice.disconnect(guild)
        except voice.VoiceError as e:
            raise self.wrap(e)
        plog(f"voice: left the voice channel in {guild.name}")
        return {"ok": True}

    async def self_state(self, body, query):
        guild = self.guild_of(body)
        vc = guild.voice_client
        if vc is None or not vc.is_connected():
            raise ApiError(409, "البوت مو داخل روم صوتي")
        me = guild.me.voice
        mute = bool(body["mute"]) if "mute" in body else bool(me and me.self_mute)
        deaf = bool(body["deaf"]) if "deaf" in body else bool(me and me.self_deaf)
        await guild.change_voice_state(channel=vc.channel, self_mute=mute, self_deaf=deaf)
        plog(f"voice: bot mute={mute} deaf={deaf}")
        return {"self_mute": mute, "self_deaf": deaf}

    # ------------------------------------------------------------ sounds
    async def play(self, body, query):
        guild = self.guild_of(body)
        name = get_text(body, "sound", 100, "الصوت", required=True)
        mode = body.get("mode", "now")
        if mode not in ("now", "queue"):
            raise ApiError(400, "نوع التشغيل غلط")
        try:
            voice.check_ready()
            vc = guild.voice_client
            if (vc is None or not vc.is_connected()) and body.get("channel_id"):
                await voice.connect(guild, self.channel_in(guild, body))      # joins first
            result = voice.play(guild, name, mode)
        except voice.VoiceError as e:
            raise self.wrap(e)
        except FileNotFoundError as e:
            raise ApiError(404, str(e))
        plog(f"voice: {result} sound '{name}'")
        return {"result": result}

    async def control(self, body, query):
        guild = self.guild_of(body)
        action = body.get("action")
        try:
            if action == "stop":
                voice.stop(guild)
            elif action == "skip":
                voice.skip(guild)
            elif action == "pause":
                voice.pause(guild, True)
            elif action == "resume":
                voice.pause(guild, False)
            elif action == "loop":
                voice.player_of(guild.id).loop = bool(body.get("value"))
            elif action == "clear_queue":
                voice.player_of(guild.id).queue.clear()
            elif action == "unqueue":
                index = get_int(body, "index", 0, voice.MAX_QUEUE, "رقم الصوت")
                queue = voice.player_of(guild.id).queue
                if index < len(queue):
                    queue.pop(index)
            elif action == "volume":
                voice.set_volume(guild, get_int(body, "value", 0, 200, "مستوى الصوت"))
            else:
                raise ApiError(400, "العملية غلط")
        except voice.VoiceError as e:
            raise self.wrap(e)
        if action in ("stop", "skip", "pause", "resume"):
            plog(f"voice: {action}")
        return {"ok": True}

    # ------------------------------------------------------------ people in voice
    async def member(self, body, query):
        guild = self.guild_of(body)
        uid = get_int(body, "user_id", 1, 2 ** 63 - 1, "الشخص")
        if self.bot.user and uid == self.bot.user.id:
            raise ApiError(400, "للبوت استعمل أزرار البوت (كتم، سماعة، خروج)")
        member = guild.get_member(uid)
        if member is None:
            raise ApiError(404, "الشخص مو بالسيرفر")
        if member.voice is None or member.voice.channel is None:
            raise ApiError(409, "الشخص مو داخل روم صوتي")
        action = body.get("action")
        reason = "Panel"
        try:
            if action in MEMBER_ACTIONS:
                needs, kwargs = MEMBER_ACTIONS[action]
                await member.edit(reason=reason, **kwargs)
            elif action == "disconnect":
                needs = "Move Members"
                await member.move_to(None, reason=reason)
            elif action == "move":
                needs = "Move Members"
                await member.move_to(self.channel_in(guild, body), reason=reason)
            else:
                raise ApiError(400, "العملية غلط")
        except discord.Forbidden:
            raise ApiError(403, f"البوت ما عنده صلاحية ({needs}) أو رتبة الشخص أعلى منه")
        except discord.HTTPException as e:
            raise ApiError(400, f"ديسكورد رفض العملية: {e.text or e}")
        plog(f"voice: {action} {member.display_name}")
        return {"ok": True}

    # ------------------------------------------------------------ channels
    async def channel(self, body, query):
        guild = self.guild_of(body)
        action = body.get("action")
        reason = "Panel"
        try:
            if action == "create":
                name = get_text(body, "name", 100, "اسم الروم", required=True)
                limit = get_int(body, "limit", 0, 99, "الحد الأقصى") if body.get("limit") not in (None, "") else 0
                channel = await guild.create_voice_channel(name, user_limit=limit, reason=reason)
                plog(f"voice: created channel {name}")
                return {"id": str(channel.id)}
            channel = self.channel_in(guild, body)
            if action == "rename":
                name = get_text(body, "name", 100, "اسم الروم", required=True)
                await channel.edit(name=name, reason=reason)
            elif action == "limit":
                await channel.edit(user_limit=get_int(body, "value", 0, 99, "الحد الأقصى"), reason=reason)
            elif action == "bitrate":
                kbps = get_int(body, "value", 8, guild.bitrate_limit // 1000, "البت ريت (kbps)")
                await channel.edit(bitrate=kbps * 1000, reason=reason)
            elif action == "delete":
                await channel.delete(reason=reason)
            else:
                raise ApiError(400, "العملية غلط")
        except discord.Forbidden:
            raise ApiError(403, "البوت ما عنده صلاحية (Manage Channels)")
        except discord.HTTPException as e:
            raise ApiError(400, f"ديسكورد رفض العملية: {e.text or e}")
        plog(f"voice: {action} channel {channel.name}")
        return {"ok": True}
