"""Voice: joining a voice channel and playing soundboard sounds (one player per server).

Used by commands/join.py, commands/leave.py and the panel (panel/voice_api.py).
Needs on the bot's computer:  ffmpeg (to read mp3),  libopus + PyNaCl (discord.py[voice]).
"""
import asyncio
import importlib.util
import os
import shutil
import subprocess
import time

import discord

from . import sounds
from .log import log

MAX_QUEUE = 50


class VoiceError(Exception):
    """str(e) is English (for Discord replies), e.ar is Arabic (for the panel)."""

    def __init__(self, en: str, ar: str = None):
        super().__init__(en)
        self.ar = ar or en


# ------------------------------------------------------------------ requirements
def ffmpeg_ok() -> bool:
    return shutil.which("ffmpeg") is not None


def opus_ok() -> bool:
    """Loads libopus if discord.py didn't find it (Termux keeps it in $PREFIX/lib)."""
    if discord.opus.is_loaded():
        return True
    names = ["opus", "libopus.so.0", "libopus.so", "libopus.0.dylib", "libopus-0.dll"]
    prefix = os.environ.get("PREFIX")
    if prefix:
        names.insert(0, os.path.join(prefix, "lib", "libopus.so"))
    for name in names:
        try:
            discord.opus.load_opus(name)
            return True
        except OSError:
            continue
    return discord.opus.is_loaded()


DAVE_MIN = (2, 7)       # since March 2026 Discord rejects voice clients without DAVE (close code 4017)


def lib_status() -> dict:
    """What the voice libraries look like on this computer (the panel shows it)."""
    return {
        "discord_version": discord.__version__,
        "dave_ok": (discord.version_info.major, discord.version_info.minor) >= DAVE_MIN,
        "nacl": importlib.util.find_spec("nacl") is not None,
        "davey": importlib.util.find_spec("davey") is not None,
    }


def check_libs() -> None:
    """Joining voice needs discord.py 2.7+, PyNaCl and davey. Says exactly which one is missing."""
    s = lib_status()
    fix = 'pip install -U "discord.py[voice]"'
    if not s["dave_ok"]:
        raise VoiceError(
            f"discord.py {s['discord_version']} is too old for Discord voice (needs 2.7+). Run:  {fix}",
            f"نسخة discord.py ({s['discord_version']}) قديمة وديسكورد يرفض الصوت منها (خطأ 4017). حدّثها: {fix}")
    if not s["nacl"]:
        raise VoiceError(f"PyNaCl isn't installed. Run:  {fix}", f"مكتبة PyNaCl ناقصة. نصّبها: {fix}")
    if not s["davey"]:
        raise VoiceError(f"The 'davey' library isn't installed. Run:  {fix}",
                         f"مكتبة davey ناقصة (تشفير الصوت الجديد حق ديسكورد). نصّبها: {fix}")


def check_ready() -> None:
    check_libs()
    if not ffmpeg_ok():
        raise VoiceError("ffmpeg isn't installed on the bot's computer (Termux: pkg install ffmpeg).",
                         "ffmpeg مو منصّب على جهاز البوت (تيرموكس: pkg install ffmpeg)")
    if not opus_ok():
        raise VoiceError("The opus library isn't installed (Termux: pkg install libopus).",
                         "مكتبة opus مو منصّبة (تيرموكس: pkg install libopus)")


# ------------------------------------------------------------------ player state
class Player:
    def __init__(self):
        self.queue = []          # names waiting
        self.current = None      # name playing now
        self.loop = False
        self.volume = 1.0        # 1.0 = 100 %
        self.source = None
        self.gen = 0             # changes when a track is replaced, so the old track's "finished" is ignored
        self.skipping = False
        self.started = 0.0       # when the current track began (monotonic)
        self.last_error = None   # last playback problem, shown in the panel


players = {}                     # guild id -> Player


def player_of(guild_id: int) -> Player:
    return players.setdefault(guild_id, Player())


def _connected(guild):
    vc = guild.voice_client
    return vc if vc is not None and vc.is_connected() else None


# ------------------------------------------------------------------ join / leave
_locks = {}                      # guild id -> lock, so two clicks can't join/leave at the same time


def _lock(guild_id: int) -> asyncio.Lock:
    return _locks.setdefault(guild_id, asyncio.Lock())


async def connect(guild: discord.Guild, channel) -> None:
    """Joins `channel`, or moves there if the bot is already in this server's voice."""
    check_libs()
    async with _lock(guild.id):
        vc = guild.voice_client
        try:
            if vc is not None and vc.is_connected():
                if vc.channel.id == channel.id:
                    return
                await vc.move_to(channel)
            else:
                if vc is not None:                          # a half-dead connection from before
                    await vc.disconnect(force=True)
                await channel.connect(timeout=30)
        except discord.Forbidden:
            raise VoiceError(f"I don't have permission to join {channel.name} (I need View Channel + Connect).",
                             f"البوت ما عنده صلاحية يدخل «{channel.name}» (يحتاج View Channel + Connect)")
        except asyncio.TimeoutError:
            raise VoiceError("Discord took too long to answer. Try again in a moment.",
                             "ديسكورد تأخر بالرد، جرّب بعد شوي")
        except discord.ConnectionClosed as e:
            if e.code == 4017:
                raise VoiceError('Discord refused the voice connection (4017: DAVE encryption). Run:  pip install -U "discord.py[voice]"',
                                 'ديسكورد رفض الاتصال الصوتي (4017: التشفير الجديد). حدّث المكتبة: pip install -U "discord.py[voice]"')
            raise VoiceError(f"The voice connection closed (code {e.code}). Try again.",
                             f"انقطع الاتصال الصوتي (الكود {e.code}). جرّب مرة ثانية")
        except discord.ClientException as e:
            raise VoiceError(f"I couldn't join: {e}", f"ما قدرت أدخل: {e}")
        except RuntimeError as e:
            # discord.py raises this when a voice library is missing (PyNaCl, or davey on new versions)
            log("ERROR", f"voice library problem: {e}")
            raise VoiceError(f"Voice isn't set up on the bot's computer: {e}\nInstall it with:  pip install -U \"discord.py[voice]\"",
                             f"مكتبة الصوت ناقصة: {e}\nنصّبها: pip install -U \"discord.py[voice]\"")


async def disconnect(guild: discord.Guild) -> None:
    async with _lock(guild.id):
        vc = guild.voice_client
        if vc is None:
            raise VoiceError("I'm not in a voice channel.", "البوت مو داخل روم صوتي")
        stop(guild)
        players.pop(guild.id, None)
        await vc.disconnect(force=True)


# ------------------------------------------------------------------ playing
def _start(guild, vc, player: Player, name: str) -> None:
    try:
        path = sounds.path_of(name)
    except FileNotFoundError as e:
        raise VoiceError(f"Sound '{name}' doesn't exist.", str(e))
    player.gen += 1                         # from now on the previous track's "finished" is ignored
    gen = player.gen
    if vc.is_playing() or vc.is_paused():   # never fail with "Already playing audio"
        vc.stop()
    try:
        # -nostdin: ffmpeg must never read the keyboard (it would steal the panel's answer box / stop in a terminal)
        source = discord.PCMVolumeTransformer(
            discord.FFmpegPCMAudio(str(path), before_options="-nostdin", options="-vn", stderr=subprocess.DEVNULL),
            volume=player.volume)
    except discord.ClientException as e:
        raise VoiceError(f"Couldn't start ffmpeg: {e}", f"ما قدرت أشغّل ffmpeg: {e}")
    player.current, player.source, player.skipping = path.stem, source, False
    player.started, player.last_error = time.monotonic(), None
    loop = asyncio.get_running_loop()

    def after(error):                       # runs in the audio thread
        try:
            loop.call_soon_threadsafe(_finished, guild, player, gen, error)
        except RuntimeError:                # the bot is shutting down
            pass

    vc.play(source, after=after)
    log("BOT", f"voice: playing '{path.stem}' in {vc.channel.name}")


def _finished(guild, player: Player, gen: int, error) -> None:
    if gen != player.gen:                   # that track was replaced or stopped on purpose
        return
    if error:
        player.last_error = f"{error}"
        log("ERROR", f"voice playback error: {error}")
    last = player.current
    ran = time.monotonic() - player.started if player.started else None
    broken = not error and not player.skipping and ran is not None and ran < 0.2
    if broken:                              # ffmpeg died at once: the file is unreadable or ffmpeg is broken
        player.last_error = "الصوت انتهى فوراً. الملف يمكن تالف أو ffmpeg ما يقدر يقراه"
        log("ERROR", f"voice: '{last}' ended instantly (bad file or ffmpeg problem)")
    player.current = player.source = None
    vc = _connected(guild)
    if vc is None:
        return
    try:
        if player.loop and last and not player.skipping and not error and not broken:
            _start(guild, vc, player, last)
        elif player.queue:
            _start(guild, vc, player, player.queue.pop(0))
    except VoiceError as e:
        log("ERROR", f"voice: {e}")
        if player.queue:                    # skip a sound that vanished and go on
            _finished(guild, player, player.gen, None)


def play(guild: discord.Guild, name: str, mode: str = "now") -> str:
    """mode "now": plays at once (replaces the current sound). "queue": after the others.
    -> "playing" or "queued"."""
    check_ready()
    vc = _connected(guild)
    if vc is None:
        raise VoiceError("The bot isn't in a voice channel. Use !join first.", "البوت مو داخل روم صوتي")
    sounds.path_of(name)                     # fails early with a clear message
    player = player_of(guild.id)
    busy = vc.is_playing() or vc.is_paused()
    if mode == "queue" and busy:
        if len(player.queue) >= MAX_QUEUE:
            raise VoiceError("The queue is full.", "الطابور ممتلئ")
        player.queue.append(sounds.path_of(name).stem)
        return "queued"
    player.gen += 1                          # the old track's callback must not start the next one
    if busy:
        vc.stop()
    _start(guild, vc, player, sounds.path_of(name).stem)
    return "playing"


def stop(guild: discord.Guild) -> None:
    player = player_of(guild.id)
    player.queue.clear()
    player.gen += 1
    player.current = player.source = None
    vc = guild.voice_client
    if vc is not None and (vc.is_playing() or vc.is_paused()):
        vc.stop()


def skip(guild: discord.Guild) -> None:
    vc = _connected(guild)
    player = player_of(guild.id)
    if vc is None or not (vc.is_playing() or vc.is_paused()):
        raise VoiceError("Nothing is playing.", "ما فيه شي يشتغل")
    player.skipping = True
    vc.stop()                                # the "finished" callback starts the next one


def pause(guild: discord.Guild, paused: bool) -> None:
    vc = _connected(guild)
    if vc is None:
        raise VoiceError("The bot isn't in a voice channel.", "البوت مو داخل روم صوتي")
    if paused and vc.is_playing():
        vc.pause()
    elif not paused and vc.is_paused():
        vc.resume()


def set_volume(guild: discord.Guild, percent: float) -> None:
    player = player_of(guild.id)
    player.volume = max(0.0, min(2.0, percent / 100))
    if player.source is not None:
        player.source.volume = player.volume


def describe(guild: discord.Guild) -> dict:
    """What the panel shows about the bot's voice in this server."""
    vc = _connected(guild)
    player = players.get(guild.id) if vc is not None else None
    if vc is None:
        players.pop(guild.id, None)
    me = guild.me.voice if guild.me is not None else None
    return {
        "connected": vc is not None,
        "channel_id": str(vc.channel.id) if vc else None,
        "channel_name": vc.channel.name if vc else None,
        "playing": bool(vc and vc.is_playing()),
        "paused": bool(vc and vc.is_paused()),
        "current": player.current if player else None,
        "queue": list(player.queue) if player else [],
        "loop": bool(player and player.loop),
        "error": player.last_error if player else None,
        "volume": round((player.volume if player else 1.0) * 100),
        "self_mute": bool(me and me.self_mute),
        "self_deaf": bool(me and me.self_deaf),
    }
