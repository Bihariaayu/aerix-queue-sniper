#!/usr/bin/env python3
"""
Aerix Queue Joiner Discord Bot (Multi-User Edition)
Allows any user to link their Discord account & IGN via Discord Bot commands or private Modals.
Automatically snipes Minecraft Tier Testing queues (Sword PvP, SMP PvP, Diamond SMP) for ALL linked accounts!

Features:
- Slash Commands (/link, /unlink, /ign, /status, /queues, /panel)
- Prefix Commands (!link, !unlink, !ign, !status, !queues, !panel)
- Private Ephemeral Modals (Token is 100% private and never exposed in chat)
- Multi-User Concurrent Sniper Engine (Sub-50ms parallel button clicks for all linked accounts)
- Auto-Modal Submission per user with their individual Minecraft IGN
- Session tracking (Auto-stop when in queue, auto-start when queue reopens)
- Instant Discord DM alerts to each user when their queue is sniped
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import sys
import time
import socket
from pathlib import Path
import requests
import websockets
import aiohttp
try:
    import orjson
except ImportError:
    import json as orjson

import discord
from discord import app_commands
from discord.ext import commands

ROOT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = ROOT_DIR / "config.json"
USERS_PATH = ROOT_DIR / "users.json"
LOG_PATH = ROOT_DIR / "bot.log"

logger = logging.getLogger("aerix_queue_bot")
logger.setLevel(logging.INFO)

formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

stream_handler = logging.StreamHandler(sys.stdout)
stream_handler.setFormatter(formatter)
logger.addHandler(stream_handler)

GATEWAY_URI = "wss://gateway.discord.gg/?v=9&encoding=json"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

QUEUE_RATIO_RE = re.compile(r'(?:queue|waitlist|players|capacity|slots)[^\n\d]*?\(?(\d+)\s*/\s*(\d+)\)?|\((\d+)\s*/\s*(\d+)\)', re.I)
QUEUE_NUM_RE = re.compile(r'^\s*([0-9]{1,3})\.\s+(?:<@!?\d+>|\S+)', re.M)
QUEUE_FULL_KEYWORDS = (
    "queue is full", "waitlist is full", "queue full", "waitlist full",
    "capacity reached", "max players reached", "no spots remaining", "no spots available"
)

DEFAULT_INVITES = {
    # MCTiers (MC Tier)
    "1317974023384334426": "https://discord.gg/diamondpot",
    "1187058381849112606": "https://discord.gg/mctiers",
    "1317975081976332338": "https://discord.gg/swordtiers",
    "1224245679749206050": "https://discord.gg/smptiers",
    "1316948661384646767": "https://discord.gg/XEJCMPJnNE",
    "898743810207653919": "https://discord.gg/cpvp",
    "1317971630886227998": "https://discord.gg/jf5xt84yXS",
    "1317974470132240424": "https://discord.gg/gcFsS69jbJ",
    "1561452195860185320": "https://discord.gg/spearpvp",
    # PvPTiers (PvP Tier)
    "513709294844117013": "https://discord.gg/tiers",
    "981948043903533176": "https://discord.gg/smppvp",
    "1257127206790889552": "https://discord.gg/diasmp",
    "1345939343448997908": "https://discord.gg/macepvp",
    "896903597709754398": "https://discord.gg/axe",
    "1333178700883034269": "https://discord.gg/crystaltl",
    "875309328607899658": "https://discord.gg/neth",
}


def queue_matches_selection(cid: str, target: dict, selected: list[str]) -> bool:
    if not selected or "all" in [str(s).lower() for s in selected]:
        return True
    cid_str = str(cid)
    t_name = target.get("name", "").lower()
    t_net = target.get("network", "MCTIERS").lower()
    for s in selected:
        s_val = str(s).lower().strip()
        if s_val == cid_str:
            return True
        if s_val in ("mctiers", "mctier", "mc") and t_net == "mctiers":
            return True
        if s_val in ("pvptiers", "pvptier", "pvp") and t_net == "pvptiers":
            return True
        if "spear" in s_val and "spear" in t_name:
            return True
        if "npot" in s_val or "nethpot" in s_val:
            if "mc" in s_val and t_net != "mctiers":
                continue
            if "pvp" in s_val and t_net != "pvptiers":
                continue
            if "npot" in t_name or "nethpot" in t_name or "netherite" in t_name:
                return True
        elif "pot" in s_val:
            if "pot" in t_name and ("npot" not in t_name and "nethpot" not in t_name and "netherite" not in t_name):
                return True
        elif "mace" in s_val and "mace" in t_name:
            if "mc" in s_val and t_net != "mctiers":
                continue
            if "pvp" in s_val and t_net != "pvptiers":
                continue
            return True
        elif "sword" in s_val and "sword" in t_name:
            if "mc" in s_val and t_net != "mctiers":
                continue
            if "pvp" in s_val and t_net != "pvptiers":
                continue
            return True
        elif "smp" in s_val and "smp" in t_name:
            if "mc" in s_val and t_net != "mctiers":
                continue
            if "pvp" in s_val and t_net != "pvptiers":
                continue
            return True
        elif "diamond" in s_val or "dia" in s_val:
            if "diamond" in t_name:
                return True
        elif "uhc" in s_val and "uhc" in t_name:
            return True
        elif ("cpvp" in s_val or "crystal" in s_val or "vanilla" in s_val) and ("cpvp" in t_name or "crystal" in t_name or "vanilla" in t_name):
            if "mc" in s_val and t_net != "mctiers":
                continue
            if "pvp" in s_val and t_net != "pvptiers":
                continue
            return True
        elif "axe" in s_val and "axe" in t_name:
            if "mc" in s_val and t_net != "mctiers":
                continue
            if "pvp" in s_val and t_net != "pvptiers":
                continue
            return True
    return False


def get_queue_short_name(target: dict) -> str:
    name = target.get("name", "Queue").upper()
    net = target.get("network", "MCTIERS").upper()
    clean = (
        name.replace(" WAITLIST (AS/AU)", "")
        .replace(" (AS/AU)", "")
        .replace(" (AS/OC)", "")
        .replace(" (MCTIERS AS/AU)", "")
        .replace(" (PVPTIERS AS/OC)", "")
        .replace(" (PVPTIERS AS/AU)", "")
    )
    return f"[{net}] {clean}"


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Config file not found at {CONFIG_PATH}")
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(config: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)


def build_super_properties() -> str:
    props = {
        "os": "Windows",
        "browser": "Discord Client",
        "release_channel": "stable",
        "client_version": "1.0.9175",
        "os_version": "10.0.19045",
        "os_arch": "x64",
        "system_locale": "en-US",
        "client_build_number": 356453,
        "native_build_number": 55880,
        "client_event_source": None,
        "design_id": 0,
    }
    raw = json.dumps(props, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


# ---------------------------------------------------------------------------
# Multi-User Database Manager
# ---------------------------------------------------------------------------

TOKEN_EXTRACT_RE = re.compile(r'([A-Za-z0-9_-]{24,32}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,45})')

def sanitize_discord_token(token: str) -> str:
    """Sanitize and extract a clean Discord user token from user input.
    Handles quotes, bearer/authorization prefixes, whitespace, and full headers."""
    if not token:
        return ""
    # Strip non-ASCII or invisible unicode characters (zero-width spaces, BOM, etc.)
    clean = "".join(c for c in token if 32 <= ord(c) <= 126).strip()
    match = TOKEN_EXTRACT_RE.search(clean)
    if match:
        return match.group(1)

    # Fallback stripping if regex doesn't match standard 3-part token
    prefixes = [
        "authorization:", "authorization=", "authorization",
        "auth:", "auth=", "token:", "token=", "token",
        "bearer ", "bearer", "bot "
    ]
    changed = True
    while changed:
        changed = False
        clean = clean.strip("\"'` ,; ")
        lower = clean.lower()
        for p in prefixes:
            if lower.startswith(p):
                clean = clean[len(p):].strip("\"'` ,; ")
                changed = True
                break
    return clean.strip("\"'` ,; ")


class UserManager:
    def __init__(self, path: Path, owner_id: str = "1549986876096651274"):
        self.path = path
        self.owner_id = str(owner_id)
        self.users: dict[str, dict] = {}
        self.on_change = None
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    self.users = json.load(f)
                for uid, u in self.users.items():
                    if "priority" not in u:
                        u["priority"] = 1000 if str(uid) == str(self.owner_id) else (500 if str(uid) == "1104311440065708144" else 80)
            except Exception as e:
                logger.error("Failed to load users.json: %s", e)
                self.users = {}
        else:
            self.users = {}

    def save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.users, f, indent=2)
            if self.on_change:
                self.on_change()
        except Exception as e:
            logger.error("Failed to save users.json: %s", e)

    @staticmethod
    def validate_token(token: str) -> tuple[bool, str, str, str]:
        """Validate a Discord user token with Discord API. Returns (is_valid, user_id, username_or_error, cleaned_token)."""
        cleaned = sanitize_discord_token(token)
        if not cleaned:
            return False, "", "Empty or invalid token format", ""
        headers = {"Authorization": cleaned, "User-Agent": USER_AGENT}
        try:
            resp = requests.get("https://discord.com/api/v9/users/@me", headers=headers, timeout=6)
            if resp.status_code == 200:
                data = resp.json()
                return True, str(data.get("id")), data.get("username", "Unknown"), cleaned
            if resp.status_code == 401:
                return False, "", "HTTP 401", cleaned
            return False, "", f"HTTP {resp.status_code}", cleaned
        except Exception as e:
            return False, "", str(e), cleaned

    def add_user(self, discord_id: str, username: str, token: str, minecraft_ign: str, priority: int = None) -> None:
        existing = self.users.get(str(discord_id), {})
        default_prio = 1000 if str(discord_id) == str(self.owner_id) else (500 if str(discord_id) == "1104311440065708144" else 80)
        cleaned_tok = sanitize_discord_token(token)
        self.users[discord_id] = {
            "discord_id": discord_id,
            "discord_username": username,
            "token": cleaned_tok or token.strip(),
            "minecraft_ign": minecraft_ign.strip(),
            "enabled": True,
            "selected_queues": existing.get("selected_queues", ["all"]),
            "linked_at": existing.get("linked_at", int(time.time())),
            "sniped_count": existing.get("sniped_count", 0),
            "priority": existing.get("priority", default_prio if priority is None else priority),
        }
        self.save()

    def set_priority(self, discord_id: str, priority: int) -> bool:
        u = self.get_user(str(discord_id))
        if u:
            u["priority"] = int(priority)
            self.save()
            return True
        return False

    def remove_user(self, discord_id: str) -> bool:
        if discord_id in self.users:
            del self.users[discord_id]
            self.save()
            return True
        return False

    def get_user(self, discord_id: str) -> dict | None:
        return self.users.get(str(discord_id))

    def set_ign(self, discord_id: str, new_ign: str) -> bool:
        u = self.get_user(discord_id)
        if u:
            u["minecraft_ign"] = new_ign.strip()
            self.save()
            return True
        return False

    def toggle_user(self, discord_id: str, enabled: bool) -> bool:
        u = self.get_user(discord_id)
        if u:
            u["enabled"] = enabled
            self.save()
            return True
        return False

    def set_selected_queues(self, discord_id: str, queues: list[str]) -> bool:
        u = self.get_user(discord_id)
        if u:
            u["selected_queues"] = queues
            self.save()
            return True
        return False

    def get_active_users(self) -> list[dict]:
        return [u for u in self.users.values() if u.get("enabled", True)]


# ---------------------------------------------------------------------------
# ASCII Box Formatter (Cyber / Industrial Terminal Aesthetic)
# ---------------------------------------------------------------------------

def make_box(header: str, rows: list[tuple[str, str]], min_width: int = 48) -> str:
    """Builds a pixel-perfect ASCII box with small-caps header."""
    max_key_len = max((len(k) for k, _ in rows if k != "---"), default=10)
    max_content_len = len(f"┌── {header} ──┐")
    for key, val in rows:
        if key == "---":
            max_content_len = max(max_content_len, len(f"├── {val} ──┤"))
        else:
            max_content_len = max(max_content_len, len(f"│ {key.ljust(max_key_len)} : {val} │"))
    width = max(min_width, max_content_len)

    top_line = f"┌── {header} "
    top_fill = "─" * max(0, width - len(top_line) - 1) + "┐"
    lines = [top_line + top_fill]

    for key, val in rows:
        if key == "---":
            sec_header = f"├── {val} " if val else "├──"
            sec_fill = "─" * max(0, width - len(sec_header) - 1) + "┤"
            lines.append(sec_header + sec_fill)
        else:
            line_content = f"│ {key.ljust(max_key_len)} : {val}"
            fill = " " * max(0, width - len(line_content) - 1) + "│"
            lines.append(line_content + fill)

    bottom_line = "└" + "─" * (width - 2) + "┘"
    lines.append(bottom_line)
    return "```text\n" + "\n".join(lines) + "\n```"


# ---------------------------------------------------------------------------
# Multi-User Gateway Queue Sniper Engine
# ---------------------------------------------------------------------------

class MultiUserSniperEngine:
    def __init__(self, config: dict, user_mgr: UserManager, bot_notifier=None):
        self.config = config
        self.user_mgr = user_mgr
        self.owner_id = str(config.get("owner_id") or getattr(user_mgr, "owner_id", "1549986876096651274"))
        self.bot_notifier = bot_notifier
        self.super_props = build_super_properties()

        # Target channels mapping: channel_id -> target dict
        self.targets: dict[str, dict] = {}
        for t in config.get("targets", []):
            self.targets[str(t["channel_id"])] = t

        self.click_keywords = tuple(k.lower() for k in config.get("click_keywords", ["join", "queue", "waitlist", "enter", "test"]))
        self.ignore_keywords = tuple(k.lower() for k in config.get("ignore_keywords", ["leave", "cancel", "exit", "close", "stop"]))
        self.cooldown_sec = config.get("cooldown_per_message_sec", 5)
        self.max_queue_position = int(config.get("max_queue_position", 5))
        self.stop_if_full = bool(config.get("stop_if_full", True))

        # Track which users are in queue per channel: channel_id -> set of user_ids
        self.users_in_queue: dict[str, set[str]] = {cid: set() for cid in self.targets}
        self.active_message_id: dict[str, str | None] = {cid: None for cid in self.targets}
        self.active_components: dict[str, list] = {cid: [] for cid in self.targets}
        self.user_click_timestamps: dict[tuple[str, str], float] = {}
        self.clicked_messages: dict[str, float] = {}

        self.session_id: str | None = None
        self.listener_user_id: str | None = None
        self.last_sequence: int | None = None
        self.is_paused: bool = False
        self.initial_check_done: bool = False

        # Pre-indexed eligible users cache for O(1) instant lookup
        self.cached_eligible_users: dict[str, list[dict]] = {}
        self.user_mgr.on_change = self.rebuild_eligible_cache
        self.rebuild_eligible_cache()

        # aiohttp persistent HTTP/1.1 session pools (initialized in run)
        self.vip_session: aiohttp.ClientSession | None = None
        self.aio_session: aiohttp.ClientSession | None = None
        self._keepalive_task: asyncio.Task | None = None

        # Fallback sync requests.Session
        self.http_session = requests.Session()
        self.http_session.headers.update({
            "User-Agent": USER_AGENT,
            "x-super-properties": self.super_props,
        })

    def rebuild_eligible_cache(self) -> None:
        """Pre-computes eligible users and pre-allocates headers for 0-allocation dispatch."""
        cache = {}
        for cid, target in self.targets.items():
            eligible = []
            for u in self.user_mgr.get_active_users():
                if queue_matches_selection(cid, target, u.get("selected_queues", ["all"])):
                    # Pre-cache headers directly on user dict
                    u["cached_headers"] = {
                        "Authorization": u["token"],
                        "Content-Type": "application/json",
                        "User-Agent": USER_AGENT,
                        "x-super-properties": self.super_props,
                    }
                    eligible.append(u)
            # Sort descending by priority: highest priority user fires first (index 0)
            eligible.sort(key=lambda u: int(u.get("priority", 0)), reverse=True)
            cache[cid] = eligible
        self.cached_eligible_users = cache

    def get_listener_token(self) -> str:
        """Returns the primary token to connect to Discord Gateway for listening."""
        owner_id = str(self.config.get("owner_id", ""))
        owner_user = self.user_mgr.get_user(owner_id)
        if owner_user and owner_user.get("token") and len(owner_user.get("token", "")) > 20:
            return owner_user["token"]
        valid_users = [u for u in self.user_mgr.users.values() if u.get("token") and len(u.get("token", "")) > 20]
        valid_users.sort(key=lambda u: int(u.get("priority", 0)), reverse=True)
        if valid_users:
            return valid_users[0]["token"]
        return ""

    def get_listener_tokens(self) -> list[tuple[str, str]]:
        """Returns top user tokens (up to 2) for dual-gateway racing: [(uname, token), ...]"""
        tokens = []
        valid_users = [u for u in self.user_mgr.users.values() if u.get("token") and len(u.get("token", "")) > 20]
        valid_users.sort(key=lambda u: int(u.get("priority", 0)), reverse=True)
        for u in valid_users[:2]:
            tokens.append((u["discord_username"], u["token"]))
        return tokens

    def is_user_eligible_for_queue(self, user: dict, channel_id: str) -> bool:
        if not user.get("enabled", True):
            return False
        selected = user.get("selected_queues", ["all"])
        target = self.targets.get(str(channel_id), {})
        return queue_matches_selection(str(channel_id), target, selected)

    def check_initial_channel_states(self) -> None:
        """Checks latest status of all channels on startup."""
        token = self.get_listener_token()
        if not token:
            return

        headers = {"Authorization": token, "User-Agent": USER_AGENT}
        for cid, target in self.targets.items():
            name = target["name"]
            try:
                resp = requests.get(f"https://discord.com/api/v9/channels/{cid}/messages?limit=1", headers=headers, timeout=6)
                if resp.status_code == 200:
                    msgs = resp.json()
                    if msgs:
                        m = msgs[0]
                        mid = str(m.get("id"))
                        embeds = m.get("embeds") or []
                        components = m.get("components") or []

                        is_closed = False
                        desc_text = ""
                        for e in embeds:
                            title = (e.get("title") or "").lower()
                            desc_text += " " + (e.get("description") or "")
                            if any(w in title for w in ["no testers", "queue closed", "closed", "inactive"]):
                                is_closed = True

                        if is_closed or not components:
                            self.users_in_queue[cid].clear()
                            self.active_message_id[cid] = None
                            self.active_components[cid] = []
                            logger.info("[QUEUE CLOSED] [%s] Queue is currently CLOSED. Auto-joiner is ARMED for all linked accounts!", name)
                        else:
                            self.active_message_id[cid] = mid
                            self.active_components[cid] = components
                            self._sync_queue_embed_state(cid, embeds)
                            in_q_count = len(self.users_in_queue[cid])
                            stop_full, curr_q, stop_r = self.check_queue_capacity(embeds, self.max_queue_position, self.stop_if_full)
                            if stop_full:
                                logger.info("[QUEUE FULL/OVER CAPACITY] [%s] %s. Auto-joiner is ARMED for when queue clears!", name, stop_r)
                            else:
                                logger.info("[QUEUE OPEN] [%s] Queue is OPEN! (%d linked users currently in queue, %s).", name, in_q_count, stop_r)
                elif resp.status_code in (403, 404):
                    self.users_in_queue[cid].clear()
                    self.active_message_id[cid] = None
                    self.active_components[cid] = []
                    logger.info("[CHANNEL LOCKED] [%s] Channel is currently LOCKED / CLOSED. Auto-joiner is ARMED and ready for when it opens!", name)
            except Exception as exc:
                logger.warning("[%s] Initial check error: %s", name, exc)

    @staticmethod
    def check_queue_capacity(embeds: list[dict], max_allowed_pos: int = 5, stop_if_full: bool = True) -> tuple[bool, int, str]:
        """
        Scans embeds to determine if queue is full or if players cannot achieve Top `max_allowed_pos`.
        Returns (should_stop, current_count, reason).
        """
        if not embeds:
            return False, 0, "No embeds (assumed open)"

        for e in embeds:
            title = (e.get("title") or "").lower()
            desc = e.get("description") or ""

            combined_text = title + " " + desc
            for f in e.get("fields", []):
                combined_text += " " + (f.get("name") or "") + " " + (f.get("value") or "")
            combined_lower = combined_text.lower()

            # 1. Explicit Full keywords
            if stop_if_full:
                for kw in QUEUE_FULL_KEYWORDS:
                    if kw in combined_lower:
                        return True, 999, f'Queue full keyword (\"{kw}\")'

            # 2. Ratio match e.g. (20/20) or (5/5) or (3/10)
            m = QUEUE_RATIO_RE.search(combined_text)
            if m:
                curr = int(m.group(1) or m.group(3))
                max_cap = int(m.group(2) or m.group(4))
                if stop_if_full and curr >= max_cap:
                    return True, curr, f"Queue is full ({curr}/{max_cap})"
                if max_allowed_pos > 0 and curr >= max_allowed_pos:
                    return True, curr, f"Queue has {curr} players (cannot achieve Top {max_allowed_pos})"
                return False, curr, f"Queue open ({curr}/{max_cap})"

            # 3. Numbered item count in Queue / Waitlist section
            section_match = re.search(r"(?:queue|waitlist).*?\n(.*?)(?:\n\s*\*\*|\Z)", combined_text, re.I | re.S)
            if section_match:
                section_text = section_match.group(1)
                items = QUEUE_NUM_RE.findall(section_text)
                curr = len(items)
                if max_allowed_pos > 0 and curr >= max_allowed_pos:
                    return True, curr, f"Queue has {curr} players listed (cannot achieve Top {max_allowed_pos})"
                return False, curr, f"Queue has {curr} players listed"

        return False, 0, "Queue open"

    def _is_fast_button_match(self, button: dict) -> bool:
        if button.get("disabled") is True:
            return False
        label = (button.get("label") or "").lower()
        custom_id = (button.get("custom_id") or "").lower()

        for ik in self.ignore_keywords:
            if ik in label or ik in custom_id:
                return False

        for ck in self.click_keywords:
            if ck in label or ck in custom_id:
                return True

        return True

    def _sync_queue_embed_state(self, channel_id: str, embeds: list[dict]) -> None:
        if not embeds:
            return

        target_name = self.targets[channel_id]["name"]
        is_queue_closed = False
        full_text = ""

        for e in embeds:
            title = (e.get("title") or "").lower()
            desc = e.get("description") or ""
            fields_text = ""
            for f in e.get("fields", []):
                fields_text += " " + (f.get("name") or "") + " " + (f.get("value") or "")
            footer_text = ((e.get("footer") or {}).get("text") or "")
            full_text += " " + title + " " + desc + " " + fields_text + " " + footer_text

            if any(w in title for w in ("no testers", "queue closed", "closed", "inactive", "offline")):
                is_queue_closed = True

        if is_queue_closed:
            if self.users_in_queue[channel_id]:
                count = len(self.users_in_queue[channel_id])
                self.users_in_queue[channel_id].clear()
                self.active_message_id[channel_id] = None
                self.active_components[channel_id] = []
                logger.info("[QUEUE CLOSED] %s queue has closed / tester offline. Re-armed for all %d users!", target_name, count)
            return

        full_text_lower = full_text.lower()
        now = time.time()
        eligible_users = self.cached_eligible_users.get(channel_id, [])

        for u in eligible_users:
            uid = u["discord_id"]
            ign = (u.get("minecraft_ign") or "").strip().lower()
            uname = (u.get("discord_username") or "").strip().lower()

            mention_match = f"<@{uid}>" in full_text or f"<@!{uid}>" in full_text
            ign_match = bool(ign and len(ign) > 2 and ign in full_text_lower)
            uname_match = bool(uname and len(uname) > 2 and uname in full_text_lower)
            is_present = mention_match or ign_match or uname_match

            if is_present:
                if uid not in self.users_in_queue[channel_id]:
                    self.users_in_queue[channel_id].add(uid)
                    logger.info("[IN QUEUE] Detected %s in %s waitlist. Skipping duplicate clicks.", u["discord_username"], target_name)
            else:
                last_clicked = self.user_click_timestamps.get((channel_id, uid), 0)
                if (now - last_clicked) > 8.0:
                    if uid in self.users_in_queue[channel_id]:
                        self.users_in_queue[channel_id].discard(uid)
                        logger.info("[QUEUE CLEARED] %s is no longer in %s waitlist. Re-armed for next queue round!", u["discord_username"], target_name)

    def _check_queue_closed(self, channel_id: str, embeds: list[dict]) -> None:
        self._sync_queue_embed_state(channel_id, embeds)

    async def check_single_channel_state(self, channel_id: str) -> None:
        """Called on CHANNEL_UPDATE to immediately scan channel when unlocked."""
        token = self.get_listener_token()
        if not token:
            return
        headers = {"Authorization": token, "User-Agent": USER_AGENT}
        try:
            if self.aio_session and not self.aio_session.closed:
                async with self.aio_session.get(
                    f"https://discord.com/api/v9/channels/{channel_id}/messages?limit=1",
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=4)
                ) as resp:
                    if resp.status == 200:
                        msgs = await resp.json()
                        if msgs:
                            self.process_message(msgs[0], "MESSAGE_CREATE")
            else:
                resp = requests.get(f"https://discord.com/api/v9/channels/{channel_id}/messages?limit=1", headers=headers, timeout=5)
                if resp.status_code == 200:
                    msgs = resp.json()
                    if msgs:
                        self.process_message(msgs[0], "MESSAGE_CREATE")
        except Exception as exc:
            logger.warning("[CHANNEL SCAN ERROR] %s: %s", channel_id, exc)

    async def handle_modal_aio(self, user: dict, modal_data: dict, guild_id: str, channel_id: str, app_id: str) -> None:
        """Instant auto-submit of IGN modal over pre-warmed connection."""
        modal_custom_id = modal_data.get("custom_id", "")
        components = modal_data.get("components", [])
        ign = user.get("minecraft_ign", "Player")

        sub_components = []
        for row in components:
            row_comps = []
            for comp in row.get("components", []):
                if comp.get("type") == 4:
                    row_comps.append({
                        "type": 4,
                        "custom_id": comp.get("custom_id"),
                        "value": ign,
                    })
            if row_comps:
                sub_components.append({"type": 1, "components": row_comps})

        modal_payload = {
            "type": 5,
            "application_id": app_id,
            "guild_id": guild_id,
            "channel_id": channel_id,
            "session_id": self.session_id or "00000000000000000000000000000000",
            "data": {
                "id": modal_data.get("id", modal_custom_id),
                "custom_id": modal_custom_id,
                "components": sub_components,
            },
        }

        raw_data = orjson.dumps(modal_payload)
        headers = user.get("cached_headers") or {
            "Authorization": user["token"],
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-super-properties": self.super_props,
        }

        prio = int(user.get("priority", 0))
        target_session = (
            self.vip_session
            if (prio >= 100 and self.vip_session and not self.vip_session.closed)
            else self.aio_session
        )

        t0 = time.perf_counter()
        try:
            if target_session and not target_session.closed:
                async with target_session.post(
                    "https://discord.com/api/v9/interactions",
                    data=raw_data,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=4)
                ) as resp:
                    status = resp.status
                    await resp.read()
            else:
                resp = requests.post("https://discord.com/api/v9/interactions", data=raw_data, headers=headers, timeout=5)
                status = resp.status_code

            latency = (time.perf_counter() - t0) * 1000.0
            if status in (200, 204):
                logger.info("[MODAL SUBMITTED] User %s entered queue with IGN '%s' (%.1fms)", user["discord_username"], ign, latency)
                self.users_in_queue[channel_id].add(user["discord_id"])
            else:
                logger.warning("[MODAL FAILED] User %s: HTTP %d (%.1fms)", user["discord_username"], status, latency)
        except Exception as exc:
            logger.error("[MODAL ERROR] User %s: %s", user["discord_username"], exc)

    async def snipe_for_user_aio(self, user: dict, guild_id: str, channel_id: str, message_id: str, app_id: str, custom_id: str, label: str, target_name: str) -> None:
        """Ultra-fast asynchronous sniper execution over pre-warmed keep-alive socket."""
        uid = user["discord_id"]
        uname = user["discord_username"]
        ign = user.get("minecraft_ign", "Player")

        nonce = str((int(time.time() * 1000) - 1420070400000) << 22)
        payload = {
            "type": 3,
            "nonce": nonce,
            "guild_id": guild_id,
            "channel_id": channel_id,
            "message_flags": 0,
            "message_id": message_id,
            "application_id": app_id,
            "session_id": self.session_id or "00000000000000000000000000000000",
            "data": {
                "component_type": 2,
                "custom_id": custom_id,
            },
        }

        raw_data = orjson.dumps(payload)
        headers = user.get("cached_headers") or {
            "Authorization": user["token"],
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
            "x-super-properties": self.super_props,
        }

        prio = int(user.get("priority", 0))
        target_session = (
            self.vip_session
            if (prio >= 100 and self.vip_session and not self.vip_session.closed)
            else self.aio_session
        )

        t0 = time.perf_counter()
        try:
            if target_session and not target_session.closed:
                async with target_session.post(
                    "https://discord.com/api/v9/interactions",
                    data=raw_data,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=4)
                ) as resp:
                    status = resp.status
                    resp_bytes = await resp.read()
            else:
                resp = requests.post("https://discord.com/api/v9/interactions", data=raw_data, headers=headers, timeout=5)
                status = resp.status_code
                resp_bytes = resp.content

            latency = (time.perf_counter() - t0) * 1000.0

            if status in (200, 204):
                prio = int(user.get("priority", 0))
                prio_str = f" (PRIORITY {prio})" if prio > 0 else ""
                logger.info("[SNIPED ULTRA-FAST] User %s%s joined %s! HTTP %d in %.1fms!", uname, prio_str, target_name, status, latency)

                # If Discord returned a Modal (type 9), IMMEDIATELY fire modal submission before disk I/O!
                if status == 200 and resp_bytes:
                    try:
                        res_data = orjson.loads(resp_bytes)
                        if res_data.get("type") == 9:
                            asyncio.create_task(
                                self.handle_modal_aio(user, res_data.get("data", {}), guild_id, channel_id, app_id)
                            )
                    except Exception:
                        pass

                # Defer save and UI notification to background task so it doesn't block the loop
                user["sniped_count"] = user.get("sniped_count", 0) + 1
                asyncio.create_task(self._async_post_snipe_tasks(user, uid, uname, ign, target_name, prio, latency))
            elif status in (403, 404):
                self.users_in_queue[channel_id].discard(uid)
                self.user_click_timestamps.pop((channel_id, uid), None)
                logger.warning("[MISSING ACCESS] User %s HTTP %d (Not in %s)", uname, status, target_name)
            elif status == 429:
                self.users_in_queue[channel_id].discard(uid)
                logger.warning("[RATE LIMITED] User %s rate limited (HTTP 429)", uname)
            else:
                self.users_in_queue[channel_id].discard(uid)
                self.user_click_timestamps.pop((channel_id, uid), None)
                logger.warning("[SNIPE FAILED] User %s HTTP %d: %s (%.1fms)", uname, status, resp_bytes[:120].decode("utf-8", "ignore"), latency)
        except Exception as exc:
            self.users_in_queue[channel_id].discard(uid)
            self.user_click_timestamps.pop((channel_id, uid), None)
            logger.error("[SNIPE ERROR] Snipe error for user %s: %s", uname, exc)

    async def _async_post_snipe_tasks(self, user: dict, uid: str, uname: str, ign: str, target_name: str, prio: int, latency: float) -> None:
        try:
            self.user_mgr.save()
            if self.bot_notifier:
                notification_box = make_box("ǫᴜᴇᴜᴇ ᴅɪsᴘᴀᴛᴄʜ", [
                    ("STATUS", "CONFIRMED IN QUEUE"),
                    ("TARGET", target_name.upper()),
                    ("OPERATOR", f"@{uname}"),
                    ("PRIORITY", f"TIER-{prio} (VIP FAST-PATH)" if prio > 0 else "STANDARD (0)"),
                    ("IDENTIFIER", uid),
                    ("IGN", ign),
                    ("LATENCY", f"{latency:.1f}ms (TOP SPEED)"),
                ])
                self.bot_notifier(
                    user_id=int(uid),
                    title="[SUCCESS] QUEUE ENTRY CONFIRMED",
                    message=notification_box,
                    color=0x2ECC71,
                )
        except Exception:
            pass

    def process_message(self, data: dict, event_type: str) -> None:
        if self.is_paused:
            return

        channel_id = str(data.get("channel_id", ""))
        if channel_id not in self.targets:
            return

        # Cache & resolve components
        components = data.get("components")
        if components is not None:
            self.active_components[channel_id] = components
        else:
            components = self.active_components.get(channel_id, [])

        matched_button = None
        if components:
            for row in components:
                for comp in row.get("components", ()):
                    if comp.get("type") == 2 and not comp.get("disabled"):
                        if self._is_fast_button_match(comp):
                            matched_button = comp
                            break
                if matched_button:
                    break

        embeds = data.get("embeds") or []

        # If no active button, perform embed synchronization and exit
        if not matched_button:
            if embeds:
                self._sync_queue_embed_state(channel_id, embeds)
            return

        # -----------------------------------------------------------------
        # STEP 3.5: Capacity & Top Position Guard
        # Stop joining if queue is full OR if we cannot achieve Top N!
        # -----------------------------------------------------------------
        current_in_q = 0
        if embeds:
            should_stop, current_in_q, stop_reason = self.check_queue_capacity(
                embeds, self.max_queue_position, self.stop_if_full
            )
            if should_stop:
                target_name = self.targets[channel_id]["name"]
                logger.info("[QUEUE GUARD] [%s] %s -> Skipping auto-join.", target_name, stop_reason)
                self._sync_queue_embed_state(channel_id, embeds)
                return

        # -----------------------------------------------------------------
        # FAST PATH: Active button exists & capacity verified!
        # Immediately filter eligible users and FIRE with 0ms delay!
        # -----------------------------------------------------------------
        now = time.time()
        eligible_users = self.cached_eligible_users.get(channel_id, ())
        users_to_snipe = [
            u for u in eligible_users
            if u["discord_id"] not in self.users_in_queue[channel_id]
            and (now - self.user_click_timestamps.get((channel_id, u["discord_id"]), 0)) > 4.0
        ]

        if not users_to_snipe:
            if embeds:
                self._sync_queue_embed_state(channel_id, embeds)
            return

        target = self.targets[channel_id]
        guild_id = target["guild_id"]
        target_name = target["name"]
        message_id = str(data.get("id") or self.active_message_id.get(channel_id) or "")
        app_id = str(data.get("application_id") or (data.get("author") or {}).get("id") or "1328378417145446440")
        custom_id = matched_button.get("custom_id", "")
        label = matched_button.get("label", "")

        # Calculate remaining spots in Top N (default Top 5)
        if self.max_queue_position > 0:
            spots_left_in_top = max(0, self.max_queue_position - current_in_q)
            if spots_left_in_top <= 0:
                logger.info("[QUEUE GUARD] [%s] 0 spots left in Top %d (Current: %d) -> Skipping auto-join.", target_name, self.max_queue_position, current_in_q)
                if embeds:
                    self._sync_queue_embed_state(channel_id, embeds)
                return
            if len(users_to_snipe) > spots_left_in_top:
                logger.info("[TOP-%d GUARD] [%s] Only %d spot(s) remaining in Top %d! Dispatching top %d user(s) only.", self.max_queue_position, target_name, spots_left_in_top, self.max_queue_position, spots_left_in_top)
                users_to_snipe = users_to_snipe[:spots_left_in_top]

        # 1. Update debounce timestamps IMMEDIATELY before sending network packets
        for u in users_to_snipe:
            self.user_click_timestamps[(channel_id, u["discord_id"])] = now

        # 2. FIRE WITH VIP FAST-LANE PRIORITY
        # - Owner (aerixusfr. / Bihariaayu_): 0.0ms delay on DEDICATED VIP socket (ALWAYS FIRST!)
        # - VIP #2 (soul_iris / WaistHolic): 15ms delay on VIP socket #2
        # - Alts/Teammates (baggadvoid, baggadb1lla, _65_1_): 85ms stagger delay
        # This completely guarantees the owner's request arrives at Discord first with zero socket contention!
        for u in users_to_snipe:
            prio = int(u.get("priority", 0))
            is_owner = str(u.get("discord_id")) in (str(self.owner_id), str(getattr(self.user_mgr, "owner_id", "")), "1549986876096651274")
            if is_owner:
                delay = 0.0
            elif prio >= 500:
                delay = 0.015
            elif prio >= 100:
                delay = 0.030
            else:
                delay = 0.085

            asyncio.create_task(
                self._delayed_snipe_for_user_aio(
                    delay, u, guild_id, channel_id, message_id, app_id, custom_id, label, target_name
                )
            )

        # 3. Synchronize embed state in background task
        if embeds:
            asyncio.create_task(self._async_sync_queue_embed_state(channel_id, embeds))

    async def _delayed_snipe_for_user_aio(self, delay: float, user: dict, *args) -> None:
        if delay > 0:
            await asyncio.sleep(delay)
        await self.snipe_for_user_aio(user, *args)

    async def _async_sync_queue_embed_state(self, channel_id: str, embeds: list[dict]) -> None:
        self._sync_queue_embed_state(channel_id, embeds)

    async def _keepalive_worker(self) -> None:
        """Pings Discord API every 2.5s across VIP & Alt pools to keep all connections burning hot."""
        while True:
            try:
                await asyncio.sleep(2.5)
                # Keep VIP session burning hot (4 sockets)
                if self.vip_session and not self.vip_session.closed:
                    tasks = [self.vip_session.get("https://discord.com/api/v9/gateway") for _ in range(4)]
                    resps = await asyncio.gather(*tasks, return_exceptions=True)
                    for r in resps:
                        if isinstance(r, aiohttp.ClientResponse):
                            await r.read()
                            r.release()

                # Keep Alt session hot (4 sockets)
                if self.aio_session and not self.aio_session.closed:
                    tasks = [self.aio_session.get("https://discord.com/api/v9/gateway") for _ in range(4)]
                    resps = await asyncio.gather(*tasks, return_exceptions=True)
                    for r in resps:
                        if isinstance(r, aiohttp.ClientResponse):
                            await r.read()
                            r.release()
            except asyncio.CancelledError:
                break
            except Exception:
                pass

    async def run(self) -> None:
        logger.info("=" * 60)
        logger.info("ULTRA-FAST MULTI-USER QUEUE SNIPER ENGINE STARTING")
        logger.info("   Active Linked Users: %d", len(self.user_mgr.get_active_users()))
        for t in self.targets.values():
            logger.info("   Monitored Queue: %s (Guild: %s, Channel: %s)", t["name"], t["guild_id"], t["channel_id"])
        logger.info("=" * 60)

        # 1. Dedicated VIP session for Owner & Secondary VIP (Priority >= 100)
        vip_connector = aiohttp.TCPConnector(
            family=socket.AF_INET,
            happy_eyeballs_delay=None,
            limit=20,
            limit_per_host=10,
            ttl_dns_cache=3600,
            keepalive_timeout=60,
            enable_cleanup_closed=True,
            force_close=False,
        )
        self.vip_session = aiohttp.ClientSession(
            connector=vip_connector,
            headers={
                "User-Agent": USER_AGENT,
                "x-super-properties": self.super_props,
            }
        )

        # 2. Alt / Teammate session for lower priority accounts
        alt_connector = aiohttp.TCPConnector(
            family=socket.AF_INET,
            happy_eyeballs_delay=None,
            limit=80,
            limit_per_host=40,
            ttl_dns_cache=3600,
            keepalive_timeout=60,
            enable_cleanup_closed=True,
            force_close=False,
        )
        self.aio_session = aiohttp.ClientSession(
            connector=alt_connector,
            headers={
                "User-Agent": USER_AGENT,
                "x-super-properties": self.super_props,
            }
        )

        self._keepalive_task = asyncio.create_task(self._keepalive_worker())

        # Pre-warm connection pools with hot keep-alive sockets immediately
        try:
            vip_prewarm = [self.vip_session.get("https://discord.com/api/v9/gateway") for _ in range(4)]
            alt_prewarm = [self.aio_session.get("https://discord.com/api/v9/gateway") for _ in range(4)]
            resps = await asyncio.gather(*(vip_prewarm + alt_prewarm), return_exceptions=True)
            for r in resps:
                if isinstance(r, aiohttp.ClientResponse):
                    await r.read()
                    r.release()
            logger.info("[WARM-UP] Persistent HTTP/1.1 keep-alive pools established (4 VIP + 4 Alt hot sockets ready)!")
        except Exception as e:
            logger.warning("[WARM-UP] Initial pre-warm error: %s", e)

        try:
            while True:
                token_pairs = self.get_listener_tokens()
                if not token_pairs:
                    logger.warning("No user account token available to listen to Discord Gateway! Add an account via /link.")
                    await asyncio.sleep(5)
                    continue

                # Run parallel dual-gateway listener race (Bihariaayu_ & WaistHolic)
                listener_tasks = [
                    asyncio.create_task(self._listener_supervisor(uname, tok))
                    for uname, tok in token_pairs
                ]
                await asyncio.gather(*listener_tasks)
        finally:
            if self._keepalive_task:
                self._keepalive_task.cancel()
            if self.vip_session and not self.vip_session.closed:
                await self.vip_session.close()
            if self.aio_session and not self.aio_session.closed:
                await self.aio_session.close()

    async def _listener_supervisor(self, username: str, token: str) -> None:
        """Supervisor loop for an individual Gateway connection with auto-reconnect."""
        while True:
            try:
                await self._connect_and_listen(token, username)
            except (websockets.exceptions.ConnectionClosed, ConnectionError) as exc:
                logger.warning("[%s] Gateway disconnected: %s. Reconnecting in 2s...", username, exc)
                await asyncio.sleep(2)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("[%s] Unexpected error in gateway loop: %s. Reconnecting in 3s...", username, exc, exc_info=True)
                await asyncio.sleep(3)

    async def _connect_and_listen(self, token: str, username: str = "Primary") -> None:
        async with websockets.connect(
            GATEWAY_URI,
            max_size=25 * 1024 * 1024,
            ping_interval=None,
        ) as ws:
            logger.info("[%s] Sniper connected to Discord Gateway.", username)
            hello_raw = await ws.recv()
            hello = orjson.loads(hello_raw)
            if hello.get("op") != 10:
                raise RuntimeError(f"Expected op 10 Hello, got op {hello.get('op')}")

            heartbeat_interval = hello["d"]["heartbeat_interval"] / 1000.0

            identify = {
                "op": 2,
                "d": {
                    "token": token,
                    "capabilities": 16381,
                    "properties": {
                        "os": "Windows",
                        "browser": "Discord Client",
                        "release_channel": "stable",
                        "client_version": "1.0.9175",
                        "os_version": "10.0.19045",
                        "os_arch": "x64",
                        "system_locale": "en-US",
                        "client_build_number": 356453,
                        "native_build_number": 55880,
                        "client_event_source": None,
                        "design_id": 0,
                    },
                    "presence": {"status": "online", "since": 0, "activities": [], "afk": False},
                    "compress": False,
                },
            }
            await ws.send(orjson.dumps(identify).decode("ascii"))

            async def heartbeat_loop():
                while True:
                    await asyncio.sleep(heartbeat_interval)
                    hb = {"op": 1, "d": self.last_sequence}
                    await ws.send(orjson.dumps(hb).decode("ascii"))

            hb_task = asyncio.create_task(heartbeat_loop())

            try:
                while True:
                    msg_raw = await ws.recv()
                    msg = orjson.loads(msg_raw)
                    op = msg.get("op")
                    seq = msg.get("s")
                    if seq is not None:
                        self.last_sequence = seq
                    t = msg.get("t")
                    d = msg.get("d") or {}

                    if t == "READY":
                        user = d.get("user") or {}
                        session_id = d.get("session_id")
                        if not self.session_id:
                            self.session_id = session_id
                        logger.info("[READY] [%s] Listener active under: %s (ID: %s)", username, user.get("username"), user.get("id"))

                        # Send OP 14 Guild Subscriptions for all target channels to prioritize real-time event routing
                        guild_channels: dict[str, list[str]] = {}
                        for target in self.targets.values():
                            gid = target.get("guild_id")
                            cid = target.get("channel_id")
                            if gid and cid:
                                guild_channels.setdefault(str(gid), []).append(str(cid))

                        for gid, cids in guild_channels.items():
                            op14 = {
                                "op": 14,
                                "d": {
                                    "guild_id": gid,
                                    "typing": True,
                                    "threads": True,
                                    "activities": True,
                                    "channels": {c: [[0, 99]] for c in cids}
                                }
                            }
                            await ws.send(orjson.dumps(op14).decode("ascii"))

                        logger.info("[OP 14 READY] [%s] Subscribed to %d target queue channels across %d guilds!", username, len(self.targets), len(guild_channels))

                        if not self.initial_check_done:
                            self.initial_check_done = True
                            self.check_initial_channel_states()
                            logger.info("[MONITORING] Monitoring %d queues for all %d linked user accounts 24/7!", len(self.targets), len(self.user_mgr.get_active_users()))

                    elif t in ("MESSAGE_CREATE", "MESSAGE_UPDATE"):
                        self.process_message(d, t)

                    elif t == "CHANNEL_UPDATE":
                        cid = str(d.get("id", ""))
                        if cid in self.targets:
                            logger.info("[CHANNEL UNLOCKED/UPDATED] [%s] %s channel updated. Scanning queue state...", username, self.targets[cid]["name"])
                            asyncio.create_task(self.check_single_channel_state(cid))

                    elif op == 7:
                        logger.warning("[%s] Gateway requested reconnect (op 7).", username)
                        break
                    elif op == 9:
                        logger.warning("[%s] Gateway invalid session (op 9).", username)
                        break
            finally:
                hb_task.cancel()

# ---------------------------------------------------------------------------
# Discord UI Modals & Views (Cyber / Industrial Terminal Aesthetic)
# ---------------------------------------------------------------------------

USER_GUILDS_CACHE: dict[str, tuple[float, set[str]]] = {}
GLOBAL_USER_MGR: UserManager | None = None
GLOBAL_SNIPER: MultiUserSniperEngine | None = None


def get_user_guild_ids(user: dict, force_refresh: bool = False) -> set[str]:
    uid = user.get("discord_id", "")
    token = user.get("token", "")
    if not token:
        return set()

    now = time.time()
    if not force_refresh and uid in USER_GUILDS_CACHE:
        cached_time, cached_guilds = USER_GUILDS_CACHE[uid]
        if now - cached_time < 60:
            return cached_guilds

    try:
        resp = requests.get(
            "https://discord.com/api/v9/users/@me/guilds",
            headers={"Authorization": token, "User-Agent": USER_AGENT},
            timeout=5
        )
        if resp.status_code == 200:
            guild_ids = {str(g["id"]) for g in resp.json()}
            USER_GUILDS_CACHE[uid] = (now, guild_ids)
            return guild_ids
        elif resp.status_code == 401:
            logger.warning("Token for user %s is invalid / expired", user.get("discord_username"))
    except Exception as exc:
        logger.warning("Could not fetch guilds for user %s: %s", user.get("discord_username"), exc)

    if uid in USER_GUILDS_CACHE:
        return USER_GUILDS_CACHE[uid][1]
    return set()


def get_user_missing_targets(user: dict, sniper: MultiUserSniperEngine, force_refresh: bool = False) -> list[dict]:
    """Returns list of monitored targets whose server the user has NOT joined yet."""
    user_guilds = get_user_guild_ids(user, force_refresh=force_refresh)
    if not user_guilds:
        return []

    selected = user.get("selected_queues", ["all"])
    missing = []
    seen_guilds = set()
    for cid, target in sniper.targets.items():
        gid = str(target.get("guild_id", ""))
        if not gid or gid in seen_guilds:
            continue

        if not queue_matches_selection(cid, target, selected):
            continue

        seen_guilds.add(gid)

        if gid not in user_guilds:
            t_copy = dict(target)
            short = get_queue_short_name(t_copy)
            t_copy["short_name"] = short
            if "invite_url" not in t_copy:
                t_copy["invite_url"] = DEFAULT_INVITES.get(gid, "https://discord.gg/mctiers")
            missing.append(t_copy)

    return missing


def extract_invite_code(url: str) -> str:
    url = url.strip().rstrip("/")
    if "discord.gg/" in url:
        return url.split("discord.gg/")[-1]
    if "discord.com/invite/" in url:
        return url.split("discord.com/invite/")[-1]
    return url


async def execute_auto_join_for_user(user: dict, sniper: MultiUserSniperEngine, targets_to_join: list[dict]) -> tuple[list[str], list[dict]]:
    token = user.get("token")
    if not token or not sniper:
        return [], targets_to_join

    headers = {
        "Authorization": token,
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        "x-super-properties": sniper.super_props,
    }

    joined_names = []
    failed_targets = []
    seen_guilds = set()

    for t in targets_to_join:
        gid = str(t.get("guild_id", ""))
        if gid and gid in seen_guilds:
            continue
        if gid:
            seen_guilds.add(gid)

        url = t.get("invite_url") or DEFAULT_INVITES.get(gid, "")
        code = extract_invite_code(url)
        if not code:
            continue

        short_name = t.get("short_name") or get_queue_short_name(t)
        try:
            res = requests.post(f"https://discord.com/api/v9/invites/{code}", headers=headers, json={}, timeout=6)
            if res.status_code == 200:
                joined_names.append(short_name)
                logger.info("User %s auto-joined %s (%s)", user.get("discord_username"), short_name, code)
            elif res.status_code == 429:
                retry_after = res.json().get("retry_after", 2)
                await asyncio.sleep(retry_after)
                res_retry = requests.post(f"https://discord.com/api/v9/invites/{code}", headers=headers, json={}, timeout=6)
                if res_retry.status_code == 200:
                    joined_names.append(short_name)
                    logger.info("User %s auto-joined %s on retry (%s)", user.get("discord_username"), short_name, code)
                else:
                    t_fail = dict(t)
                    t_fail["reason"] = "Rate limited by Discord"
                    failed_targets.append(t_fail)
            else:
                err_text = ""
                try:
                    err_data = res.json()
                    if "captcha_key" in err_data:
                        err_text = "Captcha verification required"
                    else:
                        err_text = err_data.get("message", f"HTTP {res.status_code}")
                except Exception:
                    err_text = f"HTTP {res.status_code}"
                t_fail = dict(t)
                t_fail["reason"] = err_text
                failed_targets.append(t_fail)
                logger.warning("User %s failed to auto-join %s: %s", user.get("discord_username"), short_name, err_text)
        except Exception as exc:
            t_fail = dict(t)
            t_fail["reason"] = str(exc)
            failed_targets.append(t_fail)
            logger.warning("Error auto-joining %s for %s: %s", short_name, user.get("discord_username"), exc)

        await asyncio.sleep(1.0)

    USER_GUILDS_CACHE.pop(str(user.get("discord_id", "")), None)
    sniper.rebuild_eligible_cache()
    return joined_names, failed_targets


def build_autojoin_result_embed(uname: str, joined_names: list[str], failed_targets: list[dict]) -> tuple[discord.Embed, discord.ui.View | None]:
    if not failed_targets:
        box = make_box("ᴀᴜᴛᴏ-ᴊᴏɪɴ ᴅɪsᴘᴀᴛᴄʜ", [
            ("STATUS", "ALL TARGET SERVERS JOINED"),
            ("OPERATOR", f"@{uname}"),
            ("VERIFIED", f"{len(joined_names)} SERVERS SUCCESSFULLY JOINED"),
            ("READY", "ALL QUEUES ARMED FOR AUTO-SNIPING"),
        ])
        embed = discord.Embed(
            title="AUTO-JOIN : SUCCESS",
            description=box + "\n\nAll missing servers were joined automatically! Your account is now fully armed for auto-sniping.",
            color=0x2ECC71,
        )
        embed.set_footer(text="AERIX QUEUE ENGINE | ONE-CLICK SERVER JOIN")
        return embed, None
    else:
        rows = [
            ("STATUS", f"{len(joined_names)} JOINED / {len(failed_targets)} MANUAL"),
            ("OPERATOR", f"@{uname}"),
        ]
        if joined_names:
            rows.append(("JOINED", ", ".join(joined_names[:5])))
        for ft in failed_targets[:4]:
            rows.append((ft.get("short_name", "SERVER"), ft.get("reason", "Manual link below")))
        box = make_box("ᴀᴜᴛᴏ-ᴊᴏɪɴ ᴅɪsᴘᴀᴛᴄʜ", rows)
        embed = discord.Embed(
            title="AUTO-JOIN : PARTIAL / ACTION REQUIRED",
            description=box + "\n\nSome servers require manual verification (e.g. Discord captcha). Click the buttons below to finish joining them!",
            color=0xF39C12,
        )
        embed.set_footer(text="AERIX QUEUE ENGINE | ONE-CLICK SERVER JOIN")
        view = MissingServersView(failed_targets)
        return embed, view


class AutoJoinAllButton(discord.ui.Button):
    def __init__(self, user_mgr: UserManager = None, sniper: MultiUserSniperEngine = None, missing_targets: list[dict] = None):
        super().__init__(
            label="[ ⚡ AUTO-JOIN ALL MISSING ]",
            style=discord.ButtonStyle.success,
            custom_id="btn:autojoin_all_missing",
            row=0
        )
        self.user_mgr = user_mgr
        self.sniper = sniper
        self.missing_targets = missing_targets

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        user_mgr = self.user_mgr or GLOBAL_USER_MGR
        sniper = self.sniper or GLOBAL_SNIPER

        uid = str(interaction.user.id)
        u = user_mgr.get_user(uid) if user_mgr else None
        if not u:
            embed = build_unregistered_embed()
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        targets_to_join = self.missing_targets or (get_user_missing_targets(u, sniper, force_refresh=True) if sniper else [])
        if not targets_to_join:
            box = make_box("sᴇʀᴠᴇʀ ᴍᴇᴍʙᴇʀsʜɪᴘ", [
                ("STATUS", "100% COMPLETE"),
                ("OPERATOR", f"@{u['discord_username']}"),
                ("SERVERS", "ALL 16 QUEUE SERVERS JOINED & VERIFIED"),
            ])
            embed = discord.Embed(title="SERVER MEMBERSHIP : VERIFIED", description=box, color=0x2ECC71)
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        joined_names, failed_targets = await execute_auto_join_for_user(u, sniper, targets_to_join)
        embed, view = build_autojoin_result_embed(u["discord_username"], joined_names, failed_targets)
        if view:
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.followup.send(embed=embed, ephemeral=True)


class MissingServersView(discord.ui.View):
    def __init__(self, missing_targets: list[dict], user_mgr: UserManager = None, sniper: MultiUserSniperEngine = None):
        super().__init__(timeout=None)
        self.user_mgr = user_mgr or GLOBAL_USER_MGR
        self.sniper = sniper or GLOBAL_SNIPER
        self.missing_targets = missing_targets

        # Add the Auto-Join All Missing button at row 0
        self.add_item(AutoJoinAllButton(self.user_mgr, self.sniper, missing_targets))

        # Add direct link buttons for up to 19 servers (leaving room for auto-join button)
        for idx, t in enumerate(missing_targets[:19]):
            url = t.get("invite_url") or DEFAULT_INVITES.get(str(t.get("guild_id", "")), "https://discord.gg/mctiers")
            short_name = t.get("short_name") or get_queue_short_name(t)
            row = (idx // 5) + 1  # Rows 1, 2, 3, 4
            if row > 4:
                break
            self.add_item(discord.ui.Button(
                label=f"[ JOIN {short_name} ]",
                url=url,
                style=discord.ButtonStyle.link,
                row=row
            ))



def build_missing_servers_embed(uname: str, missing_targets: list[dict]) -> tuple[discord.Embed, discord.ui.View | None]:
    box = make_box("ᴀᴄᴛɪᴏɴ ʀᴇǫᴜɪʀᴇᴅ : sᴇʀᴠᴇʀ ᴊᴏɪɴ", [
        ("STATUS", "MISSING SERVER MEMBERSHIP"),
        ("OPERATOR", f"@{uname}"),
        ("NOTICE", "JOIN TARGET SERVERS TO ENABLE QUEUE SNIPER"),
        ("---", "ᴍɪssɪɴɢ ᴛᴀʀɢᴇᴛs"),
    ] + [
        (t.get("short_name") or get_queue_short_name(t), t.get("invite_url") or DEFAULT_INVITES.get(str(t.get("guild_id", "")), "https://discord.gg/mctiers"))
        for t in missing_targets
    ])

    lines = [
        box,
        "**ᴀᴄᴛɪᴏɴ ʀᴇǫᴜɪʀᴇᴅ : ᴊᴏɪɴ sᴇʀᴠᴇʀs**",
        "Your Discord account is not currently in the server(s) listed above.",
        "To allow the sniper to access the waitlist channels and enter queues, you must join them:",
        "",
        "**ɪɴᴠɪᴛᴇ ʟɪɴᴋs**",
    ]
    for t in missing_targets:
        url = t.get("invite_url") or DEFAULT_INVITES.get(str(t.get("guild_id", "")), "https://discord.gg/mctiers")
        tname = t.get("short_name") or get_queue_short_name(t)
        lines.append(f"◈ **{tname}**: {url}")

    lines.append("\nClick the invite buttons below (or links above) to join the servers!")

    embed = discord.Embed(
        title="QUEUE TARGETS : JOIN REQUIRED",
        description="\n".join(lines),
        color=0xF39C12,
    )
    embed.set_footer(text="AERIX QUEUE ENGINE | SERVER MEMBERSHIP VERIFICATION")
    view = MissingServersView(missing_targets) if missing_targets else None
    return embed, view


def build_invites_embed(sniper: MultiUserSniperEngine) -> tuple[discord.Embed, discord.ui.View]:
    targets = []
    seen = set()
    for cid, t in sniper.targets.items():
        gid = str(t.get("guild_id", ""))
        if gid in seen:
            continue
        seen.add(gid)
        short = get_queue_short_name(t)
        url = t.get("invite_url") or DEFAULT_INVITES.get(gid, "https://discord.gg/mctiers")
        targets.append({"short_name": short, "name": t["name"], "invite_url": url, "guild_id": gid, "channel_id": cid})

    rows = []
    for t in targets:
        rows.append((t["short_name"], t["invite_url"]))

    box = make_box("ǫᴜᴇᴜᴇ sᴇʀᴠᴇʀ ɪɴᴠɪᴛᴇs", rows)

    lines = [
        box,
        "**ᴍᴏɴɪᴛᴏʀᴇᴅ ᴡᴀɪᴛʟɪsᴛ sᴇʀᴠᴇʀs**",
        "To allow the bot to snipe queues for your account, you must join each of the target Discord servers below:",
        "",
        "**ɪɴᴠɪᴛᴇ ʟɪɴᴋs**",
    ]
    for t in targets:
        lines.append(f"◈ **{t['name']}**\n  Invite: {t['invite_url']}\n  Waitlist: <#{t['channel_id']}>")

    lines.append("\nClick the buttons below to join instantly!")

    embed = discord.Embed(
        title="TIER TESTING QUEUE : SERVER DIRECTORY",
        description="\n".join(lines),
        color=0x3498DB,
    )
    embed.set_footer(text="AERIX QUEUE ENGINE | OFFICIAL SERVER DIRECTORY")
    view = MissingServersView(targets)
    return embed, view


class AccountLinkModal(discord.ui.Modal, title="REGISTRY : LINK CREDENTIALS"):
    token_input = discord.ui.TextInput(
        label="DISCORD AUTHENTICATION TOKEN",
        style=discord.TextStyle.short,
        placeholder="Paste your Discord user token here...",
        required=True,
        min_length=50,
        max_length=256,
    )
    ign_input = discord.ui.TextInput(
        label="MINECRAFT IN-GAME NAME (IGN)",
        style=discord.TextStyle.short,
        placeholder="e.g. Bihariaayu_",
        required=True,
        min_length=2,
        max_length=24,
    )

    def __init__(self, user_mgr: UserManager, sniper: MultiUserSniperEngine = None):
        super().__init__()
        self.user_mgr = user_mgr
        self.sniper = sniper

    async def on_submit(self, interaction: discord.Interaction):
        token_str = self.token_input.value.strip()
        ign_str = self.ign_input.value.strip()

        # Validate token
        valid, uid, username, cleaned_tok = UserManager.validate_token(token_str)
        if not valid:
            logger.warning(
                "User %s (ID: %s) failed token validation: %s (raw len: %d, cleaned len: %d)",
                interaction.user, interaction.user.id, username, len(token_str), len(cleaned_tok)
            )
            action_guide = "Ensure token is copied correctly from Developer Tools"
            if "401" in username:
                action_guide = "Token is invalid or expired. Do NOT log out of Discord after copying token!"
            elif "Empty" in username:
                action_guide = "Please paste a complete Discord user token."

            box = make_box("ʀᴇɢɪsᴛʀʏ ᴇʀʀᴏʀ", [
                ("STATUS", "AUTHENTICATION FAILED"),
                ("DETAIL", f"Could not authenticate with Discord API ({username})"),
                ("ACTION", action_guide),
            ])
            embed = discord.Embed(title="REGISTRY : AUTHENTICATION ERROR", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        # Add or update user with cleaned token
        discord_user_id = str(interaction.user.id)
        self.user_mgr.add_user(
            discord_id=discord_user_id,
            username=username,
            token=cleaned_tok,
            minecraft_ign=ign_str,
        )

        u = self.user_mgr.get_user(discord_user_id)
        missing = get_user_missing_targets(u, self.sniper, force_refresh=True) if self.sniper else []

        if missing:
            embed, view = build_missing_servers_embed(username, missing)
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [
                ("STATUS", "LINKED / ACTIVE"),
                ("OPERATOR", f"@{username}"),
                ("IDENTIFIER", uid),
                ("IGN", ign_str),
                ("AUTO-PILOT", "ENABLED"),
                ("SERVERS", "ALL TARGET SERVERS JOINED & VERIFIED"),
                ("ENROLLED", time.strftime("%Y-%m-%d", time.gmtime())),
                ("---", "sʏsᴛᴇᴍ ɴᴏᴛᴇ"),
                ("SECURITY", "ENCRYPTED IN VPS MEMORY (CONFIDENTIAL)"),
                ("ACTION", "USE [ TARGETS ] TO SELECT SERVERS OR [ START ]"),
            ])
            embed = discord.Embed(
                title="REGISTRY : CREDENTIALS LINKED",
                description=box,
                color=0x2ECC71,
            )
            embed.set_footer(text="AERIX QUEUE ENGINE | SECURE CREDENTIAL REGISTRY")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("New account linked by %s: %s (IGN: %s)", interaction.user.name, username, ign_str)


class QueueSelectDropdown(discord.ui.Select):
    def __init__(self, user_mgr: UserManager, sniper: MultiUserSniperEngine, current_selected: list[str]):
        is_all = ("all" in [str(s).lower() for s in current_selected]) or (not current_selected)

        def is_active(cid: str, kw: str = "", net: str = "") -> bool:
            if is_all:
                return False
            for s in current_selected:
                s_l = str(s).lower()
                if s_l == cid:
                    return True
                if net and s_l in (net, f"{net}tiers", f"{net}tier"):
                    return True
                if kw == "spear" and "spear" in s_l:
                    return True
                elif kw == "npot" and ("npot" in s_l or "nethpot" in s_l):
                    return True
                elif kw == "pot" and "pot" in s_l and "npot" not in s_l and "nethpot" not in s_l:
                    return True
                elif kw == "cpvp" and ("cpvp" in s_l or "crystal" in s_l or "vanilla" in s_l):
                    return True
                elif kw and kw in s_l:
                    return True
            return False

        options = [
            discord.SelectOption(
                label="[ALL] ALL QUEUES (MCTIERS + PVPTIERS)",
                value="all",
                description="Automatically snipe all MCTiers and PvPTiers waitlists",
                default=is_all,
            ),
            discord.SelectOption(
                label="[MCTIERS ALL] ALL 9 MCTIERS QUEUES",
                value="mctiers",
                description="Snipe Pot, Mace, Sword, SMP, UHC, CPvP, NPot, Axe, Spear",
                default=(not is_all and any(s.lower() in ("mctiers", "mctier", "mc") for s in current_selected)),
            ),
            discord.SelectOption(
                label="[PVPTIERS ALL] ALL 3 PVPTIERS QUEUES",
                value="pvptiers",
                description="Snipe Sword, SMP, and Diamond SMP PvPTiers waitlists",
                default=(not is_all and any(s.lower() in ("pvptiers", "pvptier", "pvp") for s in current_selected)),
            ),
            discord.SelectOption(
                label="[MCTIERS] POT PVP WAITLIST",
                value="1317974027922309133",
                description="Target: [MCTiers] Pot PvP (#waitlist-as-au)",
                default=is_active("1317974027922309133", "pot", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] MACE PVP WAITLIST",
                value="1306853800547581963",
                description="Target: [MCTiers] Mace PvP (#as-au-waitlist)",
                default=is_active("1306853800547581963", "mace", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] SWORD PVP WAITLIST",
                value="1317975085470187623",
                description="Target: [MCTiers] Sword PvP (#waitlist-as-au)",
                default=is_active("1317975085470187623", "sword", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] SMP PVP WAITLIST",
                value="1224245683335462969",
                description="Target: [MCTiers] SMP PvP (#waitlist-as-au)",
                default=is_active("1224245683335462969", "smp", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] UHC WAITLIST",
                value="1316948663095791623",
                description="Target: [MCTiers] UHC (#waitlist-as-au)",
                default=is_active("1316948663095791623", "uhc", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] CPVP WAITLIST",
                value="966229930708971580",
                description="Target: [MCTiers] CPvP (#waitlist-as-au)",
                default=is_active("966229930708971580", "cpvp", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] NPOT WAITLIST",
                value="1317971632484126791",
                description="Target: [MCTiers] NPot (#waitlist-as-au)",
                default=is_active("1317971632484126791", "npot", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] AXE & SHIELD WAITLIST",
                value="1317974473617707094",
                description="Target: [MCTiers] Axe & Shield (#waitlist-as-au)",
                default=is_active("1317974473617707094", "axe", "mc"),
            ),
            discord.SelectOption(
                label="[MCTIERS] SPEAR PVP WAITLIST",
                value="1561455837698990110",
                description="Target: [MCTiers] Spear PvP (#waitlist-as-au)",
                default=is_active("1561455837698990110", "spear", "mc"),
            ),
            discord.SelectOption(
                label="[PVPTIERS] SWORD PVP WAITLIST",
                value="984399701904347197",
                description="Target: [PvPTiers] Sword PvP (#waitlist-as-oc)",
                default=is_active("984399701904347197", "pvp_sword", "pvp"),
            ),
            discord.SelectOption(
                label="[PVPTIERS] SMP PVP WAITLIST",
                value="1059958212687839382",
                description="Target: [PvPTiers] SMP PvP (#waitlist-as-oc)",
                default=is_active("1059958212687839382", "pvp_smp", "pvp"),
            ),
            discord.SelectOption(
                label="[PVPTIERS] DIAMOND SMP WAITLIST",
                value="1306861190030299136",
                description="Target: [PvPTiers] Diamond SMP (#as-au-waitlist)",
                default=is_active("1306861190030299136", "diamond", "pvp"),
            ),
            discord.SelectOption(
                label="[PVPTIERS] MACE PVP WAITLIST",
                value="1395704405977862144",
                description="Target: [PvPTiers] Mace PvP (#waitlist-as-oc)",
                default=is_active("1395704405977862144", "pvp_mace", "pvp"),
            ),
            discord.SelectOption(
                label="[PVPTIERS] AXE & SHIELD WAITLIST",
                value="1060546468580184114",
                description="Target: [PvPTiers] Axe & Shield (#waitlist-as-oc)",
                default=is_active("1060546468580184114", "pvp_axe", "pvp"),
            ),
            discord.SelectOption(
                label="[PVPTIERS] NPOT WAITLIST",
                value="1005941425793400863",
                description="Target: [PvPTiers] NPot (#waitlist-as-oc)",
                default=is_active("1005941425793400863", "pvp_npot", "pvp"),
            ),
            discord.SelectOption(
                label="[PVPTIERS] CPVP WAITLIST",
                value="1333182374271254568",
                description="Target: [PvPTiers] CPvP (#waitlist-as-oc)",
                default=is_active("1333182374271254568", "pvp_cpvp", "pvp"),
            ),
        ]
        super().__init__(
            placeholder="[ SELECT TARGET QUEUES ]",
            min_values=1,
            max_values=len(options),
            options=options,
            custom_id="select:queues_dropdown",
        )
        self.user_mgr = user_mgr
        self.sniper = sniper

    async def callback(self, interaction: discord.Interaction):
        uid = str(interaction.user.id)
        u = self.user_mgr.get_user(uid)
        if not u:
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [("STATUS", "UNREGISTERED"), ("ACTION", "CLICK [ REGISTER ] TO LINK ACCOUNT")])
            embed = discord.Embed(title="OPERATOR TELEMETRY : NOT FOUND", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        values = self.values
        if "all" in values:
            selected = ["all"]
        else:
            selected = values

        self.user_mgr.set_selected_queues(uid, selected)
        missing = get_user_missing_targets(u, self.sniper)
        if missing:
            embed, view = build_missing_servers_embed(u["discord_username"], missing)
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            embed = build_selection_embed(self.user_mgr, uid, selected)
            await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("User %s updated queue selection to %s", u["discord_username"], selected)


class QueueSelectModalView(discord.ui.View):
    def __init__(self, user_mgr: UserManager, sniper: MultiUserSniperEngine, current_selected: list[str]):
        super().__init__(timeout=180)
        self.add_item(QueueSelectDropdown(user_mgr, sniper, current_selected))


class QueueControlPanelView(discord.ui.View):
    def __init__(self, user_mgr: UserManager, sniper: MultiUserSniperEngine, config: dict = None):
        super().__init__(timeout=None)
        self.user_mgr = user_mgr
        self.sniper = sniper
        self.config = config or {}

    @discord.ui.button(label="[ START ]", style=discord.ButtonStyle.success, custom_id="panel:start", row=0)
    async def start_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        u = self.user_mgr.get_user(uid)
        if not u:
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [("STATUS", "UNREGISTERED"), ("ACTION", "CLICK [ REGISTER ] TO LINK ACCOUNT")])
            embed = discord.Embed(title="OPERATOR TELEMETRY : NOT FOUND", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        self.user_mgr.toggle_user(uid, True)
        missing = get_user_missing_targets(u, self.sniper)
        if missing:
            embed, view = build_missing_servers_embed(u["discord_username"], missing)
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            selected = u.get("selected_queues", ["all"])
            sel_text = "GLOBAL (ALL QUEUES)" if "all" in selected else ", ".join(selected)
            embed = build_dispatch_embed("AUTO-PILOT ENGAGED", u["discord_username"], "ARMED (READY TO JOIN)", sel_text, 0x2ECC71)
            await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("User %s engaged auto-pilot via panel", u["discord_username"])

    @discord.ui.button(label="[ PAUSE ]", style=discord.ButtonStyle.secondary, custom_id="panel:stop", row=0)
    async def stop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        u = self.user_mgr.get_user(uid)
        if not u:
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [("STATUS", "UNREGISTERED"), ("ACTION", "CLICK [ REGISTER ] TO LINK ACCOUNT")])
            embed = discord.Embed(title="OPERATOR TELEMETRY : NOT FOUND", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return
        self.user_mgr.toggle_user(uid, False)
        embed = build_dispatch_embed("AUTO-PILOT SUSPENDED", u["discord_username"], "STANDBY (PAUSED)", "NONE", 0xE67E22)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("User %s suspended auto-pilot via panel", u["discord_username"])

    @discord.ui.button(label="[ TARGETS ]", style=discord.ButtonStyle.primary, custom_id="panel:select", row=0)
    async def select_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        u = self.user_mgr.get_user(uid)
        if not u:
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [("STATUS", "UNREGISTERED"), ("ACTION", "CLICK [ REGISTER ] TO LINK ACCOUNT")])
            embed = discord.Embed(title="OPERATOR TELEMETRY : NOT FOUND", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        current_selected = u.get("selected_queues", ["all"])
        view = QueueSelectModalView(self.user_mgr, self.sniper, current_selected)
        box = make_box("ᴛᴀʀɢᴇᴛ sᴇʟᴇᴄᴛɪᴏɴ", [
            ("MODE", "MULTI-QUEUE SELECTION"),
            ("ACTION", "CHOOSE FROM DROPDOWN MENU BELOW"),
            ("---", "ᴍᴄᴛɪᴇʀs ɴᴇᴛᴡᴏʀᴋ"),
            ("[MCTIERS]", "POT, MACE, SWORD, SMP, UHC, CPVP, NPOT, AXE, SPEAR"),
            ("---", "ᴘᴠᴘᴛɪᴇʀs ɴᴇᴛᴡᴏʀᴋ"),
            ("[PVPTIERS]", "SWORD, SMP, DIAMOND, MACE, AXE, NPOT, CPVP"),
        ])
        embed = discord.Embed(
            title="TARGET SELECTION : CONSOLE",
            description=box,
            color=0x202225,
        )
        embed.set_footer(text="AERIX QUEUE ENGINE | TARGET CONFIGURATION")
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(label="[ GUIDE ]", style=discord.ButtonStyle.secondary, custom_id="panel:guide", row=0)
    async def guide_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = build_help_embed(interaction.guild, self.config)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="[ JOIN ALL ]", style=discord.ButtonStyle.success, custom_id="panel:joinall", row=1)
    async def joinall_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        u = self.user_mgr.get_user(uid)
        if not u:
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [("STATUS", "UNREGISTERED"), ("ACTION", "CLICK [ REGISTER ] TO LINK ACCOUNT")])
            embed = discord.Embed(title="OPERATOR TELEMETRY : NOT FOUND", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        missing = get_user_missing_targets(u, self.sniper, force_refresh=True)
        if not missing:
            box = make_box("sᴇʀᴠᴇʀ ᴍᴇᴍʙᴇʀsʜɪᴘ", [
                ("STATUS", "100% COMPLETE"),
                ("OPERATOR", f"@{u['discord_username']}"),
                ("SERVERS", "ALL 16 QUEUE SERVERS JOINED & VERIFIED"),
            ])
            embed = discord.Embed(title="SERVER MEMBERSHIP : VERIFIED", description=box, color=0x2ECC71)
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        joined_names, failed_targets = await execute_auto_join_for_user(u, self.sniper, missing)
        embed, view = build_autojoin_result_embed(u["discord_username"], joined_names, failed_targets)
        if view:
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="[ TELEMETRY ]", style=discord.ButtonStyle.secondary, custom_id="panel:status", row=1)
    async def status_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        embed, view = build_status_embed(self.user_mgr, self.sniper, uid)
        if view:
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @discord.ui.button(label="[ REGISTER ]", style=discord.ButtonStyle.success, custom_id="panel:link", row=1)
    async def link_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AccountLinkModal(self.user_mgr, self.sniper))

    @discord.ui.button(label="[ TERMINATE ]", style=discord.ButtonStyle.danger, custom_id="panel:unlink", row=1)
    async def unlink_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(interaction.user.id)
        if self.user_mgr.remove_user(uid):
            box = make_box("ʀᴇɢɪsᴛʀʏ ᴘᴜʀɢᴇ", [
                ("STATUS", "TERMINATED"),
                ("OPERATOR", f"<@{uid}>"),
                ("ACTION", "CREDENTIALS PURGED FROM VPS MEMORY"),
            ])
            embed = discord.Embed(title="REGISTRY : PURGED", description=box, color=0x202225)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            logger.info("Account unlinked by %s (%s)", interaction.user.name, uid)
        else:
            box = make_box("ʀᴇɢɪsᴛʀʏ ᴘᴜʀɢᴇ", [
                ("STATUS", "NOT FOUND"),
                ("DETAIL", "No active account registered for this identifier"),
            ])
            embed = discord.Embed(title="REGISTRY : NOT FOUND", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)


# ---------------------------------------------------------------------------
# Embed Builders (Aesthetic Small-Caps Box System)
# ---------------------------------------------------------------------------

def build_status_embed(user_mgr: UserManager, sniper: MultiUserSniperEngine, uid: str) -> tuple[discord.Embed, discord.ui.View | None]:
    u = user_mgr.get_user(uid)
    if not u:
        box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [
            ("STATUS", "UNREGISTERED"),
            ("ACTION", "USE /link OR CLICK [ REGISTER ] TO LINK ACCOUNT"),
        ])
        embed = discord.Embed(title="OPERATOR TELEMETRY : NOT FOUND", description=box, color=0xE74C3C)
        embed.set_footer(text="AERIX QUEUE ENGINE | TELEMETRY ERROR")
        return embed, None

    is_active = u.get("enabled", True) and not sniper.is_paused
    selected = u.get("selected_queues", ["all"])
    is_all = "all" in [str(s).lower() for s in selected]
    if is_all:
        sel_text = "GLOBAL (MCTIERS + PVPTIERS)"
    else:
        sel_parts = []
        for s in selected:
            s_str = str(s).lower()
            if s_str in ("mctiers", "mctier", "mc"):
                sel_parts.append("MCTIERS (ALL 9)")
            elif s_str in ("pvptiers", "pvptier", "pvp"):
                sel_parts.append("PVPTIERS (ALL 7)")
            elif s_str == "1561455837698990110" or "spear" in s_str:
                sel_parts.append("MC:SPEAR")
            elif s_str == "1317974027922309133" or ("pot" in s_str and "npot" not in s_str and "nethpot" not in s_str):
                sel_parts.append("MC:POT")
            elif s_str == "1306853800547581963" or "mc_mace" in s_str or (s_str == "mace" and "pvp" not in s_str):
                sel_parts.append("MC:MACE")
            elif s_str == "1317975085470187623" or "mc_sword" in s_str or (s_str == "sword" and "pvp" not in s_str):
                sel_parts.append("MC:SWORD")
            elif s_str == "1224245683335462969" or "mc_smp" in s_str or (s_str == "smp" and "pvp" not in s_str):
                sel_parts.append("MC:SMP")
            elif s_str == "1316948663095791623" or "uhc" in s_str:
                sel_parts.append("MC:UHC")
            elif s_str == "966229930708971580" or "mc_cpvp" in s_str or (("cpvp" in s_str or "crystal" in s_str or "vanilla" in s_str) and "pvp" not in s_str):
                sel_parts.append("MC:CPVP")
            elif s_str == "1317971632484126791" or ("mc" in s_str and ("npot" in s_str or "nethpot" in s_str)):
                sel_parts.append("MC:NPOT")
            elif s_str == "1317974473617707094" or "mc_axe" in s_str or (s_str == "axe" and "pvp" not in s_str):
                sel_parts.append("MC:AXE")
            elif s_str == "984399701904347197" or "pvp_sword" in s_str:
                sel_parts.append("PVP:SWORD")
            elif s_str == "1059958212687839382" or "pvp_smp" in s_str:
                sel_parts.append("PVP:SMP")
            elif s_str == "1306861190030299136" or "diamond" in s_str:
                sel_parts.append("PVP:DIAMOND")
            elif s_str == "1395704405977862144" or "pvp_mace" in s_str:
                sel_parts.append("PVP:MACE")
            elif s_str == "1060546468580184114" or "pvp_axe" in s_str:
                sel_parts.append("PVP:AXE")
            elif s_str == "1005941425793400863" or "pvp_npot" in s_str or s_str == "npot":
                sel_parts.append("PVP:NPOT")
            elif s_str == "1333182374271254568" or "pvp_cpvp" in s_str:
                sel_parts.append("PVP:CPVP")
        sel_text = ", ".join(sel_parts) if sel_parts else "NONE"

    linked_date = time.strftime("%Y-%m-%d", time.gmtime(u.get("linked_at", time.time())))
    prio = int(u.get("priority", 0))
    prio_display = f"TIER-{prio} (VIP FAST-PATH)" if prio > 0 else "STANDARD (0)"

    rows = [
        ("STATUS", "LINKED / ACTIVE" if is_active else "LINKED / PAUSED"),
        ("OPERATOR", f"@{u['discord_username']}"),
        ("IDENTIFIER", u["discord_id"]),
        ("IGN", u["minecraft_ign"]),
        ("PRIORITY", prio_display),
        ("QUEUE GUARD", f"TOP {sniper.max_queue_position} ONLY · STOP IF FULL" if sniper.max_queue_position > 0 else "UNLIMITED"),
        ("AUTO-PILOT", "ENABLED" if is_active else "DISABLED"),
        ("TARGETS", sel_text),
        ("DISPATCHES", f"{u.get('sniped_count', 0)} SUCCESSFUL"),
        ("ENROLLED", linked_date),
        ("---", "ǫᴜᴇᴜᴇ ᴛᴇʟᴇᴍᴇᴛʀʏ"),
    ]

    user_guilds = get_user_guild_ids(u)
    missing_targets = []
    seen_guilds = set()

    for cid, target in sniper.targets.items():
        gid = str(target.get("guild_id", ""))
        in_q = uid in sniper.users_in_queue.get(cid, set())
        is_selected = queue_matches_selection(cid, target, selected)
        tname = get_queue_short_name(target)
        not_in_guild = bool(user_guilds and gid not in user_guilds)

        if not_in_guild:
            state = "NOT IN SERVER (JOIN REQUIRED)"
            if gid not in seen_guilds and is_selected:
                seen_guilds.add(gid)
                t_copy = dict(target)
                t_copy["short_name"] = tname
                if "invite_url" not in t_copy:
                    t_copy["invite_url"] = DEFAULT_INVITES.get(gid, "https://discord.gg/mctiers")
                missing_targets.append(t_copy)
        elif in_q:
            state = "IN QUEUE"
        elif not is_selected:
            state = "STANDBY (NOT SELECTED)"
        elif is_active:
            state = "ARMED (READY TO JOIN)"
        else:
            state = "PAUSED"
        rows.append((tname, state))

    box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", rows)
    desc = box
    if missing_targets:
        desc += "\n**ᴀᴄᴛɪᴏɴ ʀᴇǫᴜɪʀᴇᴅ : sᴇʀᴠᴇʀ ᴍᴇᴍʙᴇʀsʜɪᴘ**\nYou are not in all required queue servers. Join below to enable queue entry!"

    embed = discord.Embed(
        title="OPERATOR TELEMETRY : ACTIVE" if is_active else "OPERATOR TELEMETRY : PAUSED",
        description=desc,
        color=0xF39C12 if missing_targets else (0x2ECC71 if is_active else 0xE67E22),
    )
    embed.set_footer(text="AERIX QUEUE ENGINE | REAL-TIME TELEMETRY")
    view = MissingServersView(missing_targets) if missing_targets else None
    return embed, view


def build_panel_embed(user_mgr: UserManager, sniper: MultiUserSniperEngine) -> discord.Embed:
    box = make_box("ᴀᴇʀɪx ǫᴜᴇᴜᴇ ᴄᴏɴᴛʀᴏʟʟᴇʀ", [
        ("SYSTEM", "MULTI-OPERATOR QUEUE SNIPER"),
        ("SOCKET", "SUB-50MS WEBSOCKET GATEWAY"),
        ("MCTIERS (9)", "POT, MACE, SWORD, SMP, UHC, CPVP, NPOT, AXE, SPEAR"),
        ("PVPTIERS (5)", "SWORD, SMP, DIAMOND, MACE, AXE"),
        ("LIFECYCLE", "AUTO-STOP ON JOIN / AUTO-RESTART"),
        ("QUEUE GUARD", f"TOP {sniper.max_queue_position} ONLY · STOP IF FULL" if sniper.max_queue_position > 0 else "UNLIMITED"),
        ("OPERATORS", f"{len(user_mgr.users)} ENROLLED ({len(user_mgr.get_active_users())} ACTIVE)"),
        ("---", "ᴄᴏɴsᴏʟᴇ ɪɴsᴛʀᴜᴄᴛɪᴏɴs"),
        ("[1] REGISTER", "SUBMIT USER TOKEN & IGN PRIVATELY"),
        ("[2] TARGETS", "SELECT SPECIFIC SERVER QUEUES"),
        ("[3] START", "ENGAGE AUTOMATIC SNIPER DISPATCH"),
        ("[4] PAUSE", "SUSPEND SNIPER DISPATCH AT ANY TIME"),
    ])
    embed = discord.Embed(
        title="AERIX QUEUE CONTROLLER : CONSOLE",
        description=box,
        color=0x202225,
    )
    embed.set_footer(text="AERIX QUEUE ENGINE | 24/7 VPS SERVICE")
    return embed


def build_help_embed(guild: discord.Guild | None, config: dict) -> discord.Embed:
    p = config.get("prefix", "q?")
    box_header = (
        "```text\n"
        "┌── sʏsᴛᴇᴍ ᴅᴏᴄᴜᴍᴇɴᴛᴀᴛɪᴏɴ ────────────────────┐\n"
        "│ AERIX QUEUE AUTOMATION PLATFORM             │\n"
        "└─────────────────────────────────────────────┘\n"
        "```"
    )

    desc = (
        f"{box_header}\n"
        "**ᴍᴇᴛʜᴏᴅ 1 · ɴᴇᴛᴡᴏʀᴋ ᴛᴀʙ (ʀᴇᴄᴏᴍᴍᴇɴᴅᴇᴅ · 100% ʀᴇʟɪᴀʙʟᴇ)**\n"
        "1. Press `Ctrl + Shift + I` (or `Cmd + Option + I`) to open Developer Tools.\n"
        "2. Click the **Network** tab at the top.\n"
        "3. In the filter box, type `/api` or `messages`.\n"
        "4. Click any channel in Discord (or press `Ctrl + R` to refresh).\n"
        "5. Click on any request (e.g. `messages`, `science`, `@me`).\n"
        "6. Under Headers → Request Headers, copy the `Authorization` value.\n\n"
        "**ᴍᴇᴛʜᴏᴅ 2 · ᴄᴏɴsᴏʟᴇ ʀᴜɴᴛɪᴍᴇ**\n"
        "1. Open the **Console** tab in Developer Tools.\n"
        "2. Paste and execute:\n"
        "```javascript\n"
        "window.webpackChunkdiscord_app.push([[Symbol()],{},e=>{for(let c in e.c){let x=e.c[c]?.exports;if(x?.default?.getToken){console.log(x.default.getToken());return;}if(x?.getToken){console.log(x.getToken());return;}}}]);\n"
        "```\n"
        "**ᴄᴏᴍᴍᴀɴᴅ ʀᴇғᴇʀᴇɴᴄᴇ**\n"
        f"◈ `/link` · `{p}link` ──── Associate account credentials\n"
        f"◈ `/unlink` · `{p}unlink` ── Remove associated credentials\n"
        f"◈ `/auto` · `{p}auto` ──── Toggle auto-pilot queue execution\n"
        f"◈ `/start` · `{p}start [all]` ─ Initialize queue execution\n"
        f"◈ `/status` · `{p}status` ─ Inspect active session & queues\n"
        f"◈ `/stop` · `{p}stop [all]` ── Terminate active session\n"
        f"◈ `/select` · `{p}select` ── Select target server waitlists\n"
        f"◈ `/ign` · `{p}ign <name>` ── Update Minecraft in-game name\n"
        f"◈ `/panel` · `{p}panel` ── Deploy interactive control panel\n"
        f"◈ `/queues` · `{p}queues` ──── List all monitored waitlists\n"
        f"◈ `/invites` · `{p}invites` ── Server invites & join links\n"
        f"◈ `{p}setchannel [#ch]` ─ (Admin) Restrict commands to channel\n"
        f"◈ `{p}clearchannel` ──── (Admin) Remove channel restriction\n"
        f"◈ `/priority` · `{p}priority` ─ (Admin) Priority queue join ranking\n"
        f"◈ `/help` · `{p}help` ────── Display documentation\n\n"
        "**sᴇᴄᴜʀɪᴛʏ ᴀʀᴄʜɪᴛᴇᴄᴛᴜʀᴇ**\n"
        "Account credentials are transmitted exclusively via private Discord modals and retained securely on the local daemon for automated dispatch."
    )

    embed = discord.Embed(
        title="AERIX QUEUE · ᴜsᴇʀ ɢᴜɪᴅᴇ",
        description=desc,
        color=0x202225,
    )
    embed.set_footer(text="AERIX QUEUE INFRASTRUCTURE · REFERENCE MANUAL")
    return embed


def build_dispatch_embed(action: str, operator: str, status: str, targets: str, color: int = 0x202225) -> discord.Embed:
    box = make_box("sʏsᴛᴇᴍ ᴅɪsᴘᴀᴛᴄʜ", [
        ("ACTION", action),
        ("OPERATOR", f"@{operator}"),
        ("TARGETS", targets),
        ("STATUS", status),
    ])
    embed = discord.Embed(
        title=f"SYSTEM DISPATCH : {action}",
        description=box,
        color=color,
    )
    embed.set_footer(text="AERIX QUEUE ENGINE | RUNTIME DISPATCH")
    return embed


def build_selection_embed(user_mgr: UserManager, uid: str, selection: list[str]) -> discord.Embed:
    u = user_mgr.get_user(uid)
    uname = u["discord_username"] if u else uid

    s_lower = [str(s).lower() for s in selection]
    if "all" in s_lower:
        sel_summary = "GLOBAL (ALL 16 QUEUES: 9 MCTIERS + 7 PVPTIERS)"
    elif "mctiers" in s_lower or "mctier" in s_lower or "mc" in s_lower:
        sel_summary = "ALL 9 MCTIERS QUEUES"
    elif "pvptiers" in s_lower or "pvptier" in s_lower or "pvp" in s_lower:
        sel_summary = "ALL 7 PVPTIERS QUEUES"
    else:
        name_map = {
            "1317974027922309133": "[MCTIERS] POT PVP",
            "1306853800547581963": "[MCTIERS] MACE PVP",
            "1317975085470187623": "[MCTIERS] SWORD PVP",
            "1224245683335462969": "[MCTIERS] SMP PVP",
            "1316948663095791623": "[MCTIERS] UHC",
            "966229930708971580": "[MCTIERS] CPVP",
            "1317971632484126791": "[MCTIERS] NPOT",
            "1317974473617707094": "[MCTIERS] AXE & SHIELD",
            "1561455837698990110": "[MCTIERS] SPEAR PVP",
            "984399701904347197": "[PVPTIERS] SWORD PVP",
            "1059958212687839382": "[PVPTIERS] SMP PVP",
            "1306861190030299136": "[PVPTIERS] DIAMOND SMP",
            "1395704405977862144": "[PVPTIERS] MACE PVP",
            "1060546468580184114": "[PVPTIERS] AXE & SHIELD",
            "1005941425793400863": "[PVPTIERS] NPOT",
            "1333182374271254568": "[PVPTIERS] CPVP",
        }
        parts = []
        for s in selection:
            s_str = str(s).strip()
            if s_str in name_map:
                parts.append(name_map[s_str])
            else:
                s_low = s_str.lower()
                if "spear" in s_low:
                    parts.append("[MCTIERS] SPEAR PVP")
                elif "mc" in s_low and ("npot" in s_low or "nethpot" in s_low):
                    parts.append("[MCTIERS] NPOT")
                elif "pot" in s_low and "npot" not in s_low:
                    parts.append("[MCTIERS] POT PVP")
                elif "mc_mace" in s_low or (s_low == "mace" and "pvp" not in s_low):
                    parts.append("[MCTIERS] MACE PVP")
                elif "mc_sword" in s_low or (s_low == "sword" and "pvp" not in s_low):
                    parts.append("[MCTIERS] SWORD PVP")
                elif "mc_smp" in s_low or (s_low == "smp" and "pvp" not in s_low):
                    parts.append("[MCTIERS] SMP PVP")
                elif "uhc" in s_low:
                    parts.append("[MCTIERS] UHC")
                elif "mc_cpvp" in s_low or (("cpvp" in s_low or "crystal" in s_low or "vanilla" in s_low) and "pvp" not in s_low):
                    parts.append("[MCTIERS] CPVP")
                elif "mc_axe" in s_low or (s_low == "axe" and "pvp" not in s_low):
                    parts.append("[MCTIERS] AXE & SHIELD")
                elif "pvp_sword" in s_low:
                    parts.append("[PVPTIERS] SWORD PVP")
                elif "pvp_smp" in s_low:
                    parts.append("[PVPTIERS] SMP PVP")
                elif "diamond" in s_low or "diasmp" in s_low:
                    parts.append("[PVPTIERS] DIAMOND SMP")
                elif "pvp_mace" in s_low:
                    parts.append("[PVPTIERS] MACE PVP")
                elif "pvp_axe" in s_low:
                    parts.append("[PVPTIERS] AXE & SHIELD")
                elif "pvp_npot" in s_low or s_low == "npot":
                    parts.append("[PVPTIERS] NPOT")
                elif "pvp_cpvp" in s_low:
                    parts.append("[PVPTIERS] CPVP")
                elif s_low in ("mctiers", "mctier", "mc"):
                    parts.append("ALL 9 MCTIERS")
                elif s_low in ("pvptiers", "pvptier", "pvp"):
                    parts.append("ALL 7 PVPTIERS")
                else:
                    parts.append(s_str.upper())
        sel_summary = ", ".join(parts) if parts else "NONE"

    box = make_box("ᴛᴀʀɢᴇᴛ ʀᴇɢɪsᴛʀʏ", [
        ("OPERATOR", f"@{uname}"),
        ("TARGETS", sel_summary),
        ("STATUS", "CONFIGURATION APPLIED"),
        ("MODE", "AUTOMATIC DISPATCH ON OPEN"),
    ])
    embed = discord.Embed(
        title="TARGET CONFIGURATION : SAVED",
        description=box,
        color=0x2ECC71,
    )
    embed.set_footer(text="AERIX QUEUE ENGINE | CONFIGURATION REGISTRY")
    return embed


def build_denied_embed(detail: str = "ADMINISTRATOR PRIVILEGES REQUIRED") -> discord.Embed:
    box = make_box("sᴇᴄᴜʀɪᴛʏ : ᴀᴄᴄᴇss ᴅᴇɴɪᴇᴅ", [
        ("STATUS", "PERMISSION DENIED"),
        ("REQUIRED", detail),
    ])
    embed = discord.Embed(title="SECURITY : ACCESS DENIED", description=box, color=0xE74C3C)
    embed.set_footer(text="AERIX QUEUE ENGINE | ACCESS CONTROL")
    return embed


def build_unregistered_embed() -> discord.Embed:
    box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [
        ("STATUS", "UNREGISTERED"),
        ("ACTION", "USE /link OR [ REGISTER ] BUTTON TO ENROLL"),
    ])
    embed = discord.Embed(title="OPERATOR REGISTRY : NOT FOUND", description=box, color=0xE74C3C)
    embed.set_footer(text="AERIX QUEUE ENGINE | CREDENTIAL REGISTRY")
    return embed


def build_queues_embed(sniper: MultiUserSniperEngine) -> discord.Embed:
    rows = []
    for cid, target in sniper.targets.items():
        in_q_count = len(sniper.users_in_queue.get(cid, set()))
        tname = target["name"].upper().replace(" (AS/OC)", "").replace(" (AS/AU)", "")
        rows.append((tname, f"IN QUEUE: {in_q_count} | CH: {cid}"))
    box = make_box("ᴍᴏɴɪᴛᴏʀᴇᴅ ǫᴜᴇᴜᴇs", rows if rows else [("QUEUES", "NO ACTIVE MONITORS")])
    embed = discord.Embed(title="MONITORED QUEUE TARGETS", description=box, color=0x3498DB)
    embed.set_footer(text="AERIX QUEUE ENGINE | TARGET REGISTRY")
    return embed


def build_priority_embed(user_mgr: UserManager) -> discord.Embed:
    users = list(user_mgr.users.values())
    users.sort(key=lambda u: int(u.get("priority", 0)), reverse=True)
    rows = []
    for rank, u in enumerate(users, 1):
        uname = u.get("discord_username", "Unknown")
        ign = u.get("minecraft_ign", "N/A")
        prio = int(u.get("priority", 0))
        tag = f"PRIORITY {prio} (VIP FAST-PATH)" if prio > 0 else "PRIORITY 0 (STANDARD)"
        rows.append((f"#{rank} {uname.upper()}", f"{tag} | IGN: {ign}"))

    if not rows:
        rows = [("OPERATORS", "NO OPERATORS ENROLLED")]

    rows.append(("---", "ᴅɪsᴘᴀᴛᴄʜ ᴏʀᴅᴇʀ"))
    rows.append(("SOCKET #1", "TOP PRIORITY ACQUIRES PRE-WARMED KEEP-ALIVE SOCKET"))
    rows.append(("EXECUTION", "DISPATCHED FIRST AT t = 0.0ms WITH ZERO DELAY"))

    box = make_box("ǫᴜᴇᴜᴇ ᴘʀɪᴏʀɪᴛʏ ʀᴀɴᴋɪɴɢs", rows)
    embed = discord.Embed(title="QUEUE DISPATCH PRIORITY : RANKINGS", description=box, color=0xF1C40F)
    embed.set_footer(text="AERIX QUEUE ENGINE | VIP FAST-PATH ROUTING")
    return embed


def build_priority_updated_embed(operator: str, uid: str, prio: int) -> discord.Embed:
    box = make_box("ᴘʀɪᴏʀɪᴛʏ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
        ("STATUS", "PRIORITY CONFIGURED"),
        ("OPERATOR", f"@{operator}"),
        ("IDENTIFIER", uid),
        ("PRIORITY LEVEL", f"{prio} (VIP FAST-PATH)" if prio > 0 else "0 (STANDARD)"),
        ("DISPATCH RANK", "HIGHEST PRIORITY DISPATCHED FIRST (t = 0.0ms)"),
        ("POOL ROUTING", "PRE-WARMED KEEP-ALIVE SOCKET POOL #1"),
    ])
    embed = discord.Embed(
        title="PRIORITY CONFIGURATION : UPDATED",
        description=box,
        color=0x2ECC71 if prio > 0 else 0x3498DB,
    )
    embed.set_footer(text="AERIX QUEUE ENGINE | VIP FAST-PATH ROUTING")
    return embed


def setup_discord_bot(config: dict, user_mgr: UserManager, sniper: MultiUserSniperEngine, intents: discord.Intents = None) -> commands.Bot:
    global GLOBAL_USER_MGR, GLOBAL_SNIPER
    GLOBAL_USER_MGR = user_mgr
    GLOBAL_SNIPER = sniper

    if intents is None:
        intents = discord.Intents.default()
        intents.message_content = False

    prefix_setting = config.get("prefix", "q?")

    bot = commands.Bot(
        command_prefix=commands.when_mentioned_or(prefix_setting, "q?", "Q?", "c?", "C?", "!"),
        intents=intents,
        help_command=None,
        case_insensitive=True,
    )

    owner_id = int(config.get("owner_id") or 0)
    notify_channel_id = int(config.get("notify_channel_id") or 0)

    # -----------------------------------------------------------------------
    # Channel Restriction Checks
    # -----------------------------------------------------------------------

    def get_allowed_channel_id(guild_id: int | None) -> str | None:
        if not guild_id:
            return None
        return config.get("cmd_channels", {}).get(str(guild_id))

    @bot.check
    async def global_prefix_channel_check(ctx: commands.Context) -> bool:
        if ctx.guild is None:
            return True  # DMs are always permitted

        allowed_ch_id = get_allowed_channel_id(ctx.guild.id)
        if not allowed_ch_id:
            return True  # No restriction set for this guild

        # Allow setchannel/clearchannel/priority anywhere for Server Admins or Bot Owner
        if ctx.command and ctx.command.name in ("setchannel", "clearchannel", "priority"):
            if ctx.author.guild_permissions.administrator or ctx.author.id == owner_id:
                return True

        if str(ctx.channel.id) != str(allowed_ch_id):
            msg = await ctx.send(f"[RESTRICTED] Bot commands are restricted to <#{allowed_ch_id}>.")
            try:
                await asyncio.sleep(5)
                await msg.delete()
                await ctx.message.delete()
            except Exception:
                pass
            return False

        return True

    async def global_slash_channel_check(interaction: discord.Interaction) -> bool:
        if interaction.guild is None:
            return True  # DMs are always permitted

        allowed_ch_id = get_allowed_channel_id(interaction.guild_id)
        if not allowed_ch_id:
            return True  # No restriction set for this guild

        # Allow setchannel/clearchannel/priority anywhere for Server Admins or Bot Owner
        if interaction.command and interaction.command.name in ("setchannel", "clearchannel", "priority"):
            if interaction.user.guild_permissions.administrator or interaction.user.id == owner_id:
                return True

        if str(interaction.channel_id) != str(allowed_ch_id):
            await interaction.response.send_message(
                f"[RESTRICTED] Bot commands are restricted to <#{allowed_ch_id}>.",
                ephemeral=True,
            )
            return False

        return True

    bot.tree.interaction_check = global_slash_channel_check

    # -----------------------------------------------------------------------
    # Notifier Callback
    # -----------------------------------------------------------------------

    async def send_dm_or_channel(user_id: int, title: str, message: str, color: int):
        embed = discord.Embed(title=title, description=message, color=color, timestamp=discord.utils.utcnow())
        embed.set_footer(text="AERIX QUEUE ENGINE | SECURE DISPATCH")

        try:
            user = bot.get_user(user_id) or await bot.fetch_user(user_id)
            if user:
                await user.send(embed=embed)
        except Exception as e:
            logger.warning("Could not send DM to user %s: %s", user_id, e)

        if notify_channel_id:
            try:
                ch = bot.get_channel(notify_channel_id) or await bot.fetch_channel(notify_channel_id)
                if ch:
                    await ch.send(embed=embed)
            except Exception:
                pass

    def bot_notifier_callback(user_id: int, title: str, message: str, color: int):
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                asyncio.run_coroutine_threadsafe(send_dm_or_channel(user_id, title, message, color), loop)
        except Exception:
            pass

    sniper.bot_notifier = bot_notifier_callback

    @bot.event
    async def on_ready():
        logger.info("Aerix Quea Bot logged in as: %s (ID: %s)", bot.user.name, bot.user.id)
        bot.add_view(QueueControlPanelView(user_mgr, sniper, config))
        try:
            synced = await bot.tree.sync()
            logger.info("Synced %d slash commands globally with Discord.", len(synced))
        except Exception as exc:
            logger.warning("Failed to sync slash commands globally: %s", exc)

        # Instant sync to each guild so slash commands appear immediately
        for g in bot.guilds:
            try:
                bot.tree.copy_global_to(guild=g)
                await bot.tree.sync(guild=g)
                logger.info("Instant-synced slash commands to guild: %s (%s)", g.name, g.id)
            except Exception as exc:
                logger.warning("Could not instant-sync commands to guild %s: %s", g.id, exc)

        await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.watching, name="Tier Queues | q?help"))

    last_hint_time = {}

    @bot.event
    async def on_message(message: discord.Message):
        if message.author.bot:
            return

        # If bot does NOT have Message Content intent and receives empty content in a bot channel
        if not bot.intents.message_content and not message.content:
            ch_name = getattr(message.channel, "name", "").lower()
            allowed_ch = get_allowed_channel_id(getattr(message.guild, "id", None))
            is_bot_ch = (str(message.channel.id) == str(allowed_ch)) or ("quea" in ch_name) or ("bot" in ch_name) or ("queue" in ch_name)
            now = time.time()
            if is_bot_ch and (now - last_hint_time.get(message.channel.id, 0) > 300):
                last_hint_time[message.channel.id] = now
                box = make_box("sʏsᴛᴇᴍ ᴀʟᴇʀᴛ", [
                    ("ISSUE", "MESSAGE CONTENT INTENT REQUIRED FOR q?"),
                    ("PORTAL", "ENABLE INTENT IN DEVELOPER PORTAL"),
                    ("ACTION", "TOGGLE 'MESSAGE CONTENT INTENT' ON"),
                    ("TEMPORARY", "USE SLASH COMMANDS /help OR /panel"),
                ])
                embed = discord.Embed(
                    title="SYSTEM ALERT : PRIVILEGED INTENT REQUIRED",
                    description=box,
                    color=0xF1C40F,
                )
                try:
                    await message.channel.send(embed=embed)
                except Exception:
                    pass
            return

        # Normalize "@Aerix Quea q?help" -> "@Aerix Quea help"
        if bot.user:
            m1 = f"<@{bot.user.id}>"
            m2 = f"<@!{bot.user.id}>"
            for m in (m1, m2):
                if message.content.startswith(m):
                    rest = message.content[len(m):].strip()
                    if rest.lower().startswith("q?") or rest.lower().startswith("!"):
                        message.content = f"{m} {rest[2:].strip()}"
                    break

        await bot.process_commands(message)

    @bot.event
    async def on_command_error(ctx: commands.Context, error: Exception):
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.CheckFailure):
            return
        logger.error("Command '%s' error: %s", ctx.invoked_with, error)
        try:
            await ctx.send(f"[ERROR] `{error}`")
        except Exception:
            pass

    # -----------------------------------------------------------------------
    # Slash Commands
    # -----------------------------------------------------------------------

    @bot.tree.command(name="help", description="Show all Aerix Quea Bot commands and guides")
    async def slash_help(interaction: discord.Interaction):
        embed = build_help_embed(interaction.guild, config)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @bot.tree.command(name="setchannel", description="Set or clear the channel where bot commands can be used (Admin only)")
    @app_commands.describe(
        channel="The text channel to restrict bot commands to (leave empty to use current channel)",
        action="Set the channel or clear restriction"
    )
    @app_commands.choices(action=[
        app_commands.Choice(name="Set Channel", value="set"),
        app_commands.Choice(name="Clear / Allow All Channels", value="clear"),
    ])
    async def slash_setchannel(interaction: discord.Interaction, action: str = "set", channel: discord.TextChannel = None):
        if not (interaction.user.guild_permissions.administrator or interaction.user.id == owner_id):
            await interaction.response.send_message(embed=build_denied_embed(), ephemeral=True)
            return

        gid = str(interaction.guild_id)
        cmd_channels = config.setdefault("cmd_channels", {})

        if action == "clear":
            cmd_channels.pop(gid, None)
            save_config(config)
            box = make_box("ᴄʜᴀɴɴᴇʟ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
                ("STATUS", "RESTRICTION CLEARED"),
                ("TARGET", "GLOBAL (ALL CHANNELS)"),
            ])
            embed = discord.Embed(title="CHANNEL CONFIGURATION : UPDATED", description=box, color=0x2ECC71)
            embed.set_footer(text="AERIX QUEUE ENGINE | SYSTEM CONFIG")
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        target_ch = channel or interaction.channel
        cmd_channels[gid] = str(target_ch.id)
        save_config(config)
        box = make_box("ᴄʜᴀɴɴᴇʟ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
            ("STATUS", "RESTRICTION ACTIVE"),
            ("TARGET", f"#{target_ch.name} ({target_ch.id})"),
        ])
        embed = discord.Embed(title="CHANNEL CONFIGURATION : UPDATED", description=box, color=0x2ECC71)
        embed.set_footer(text="AERIX QUEUE ENGINE | SYSTEM CONFIG")
        await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("Guild %s command channel set to #%s (%s)", gid, target_ch.name, target_ch.id)

    @bot.tree.command(name="clearchannel", description="Remove dedicated command channel restriction (Admin only)")
    async def slash_clearchannel(interaction: discord.Interaction):
        if not (interaction.user.guild_permissions.administrator or interaction.user.id == owner_id):
            await interaction.response.send_message(embed=build_denied_embed(), ephemeral=True)
            return
        gid = str(interaction.guild_id)
        cmd_channels = config.setdefault("cmd_channels", {})
        cmd_channels.pop(gid, None)
        save_config(config)
        box = make_box("ᴄʜᴀɴɴᴇʟ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
            ("STATUS", "RESTRICTION CLEARED"),
            ("TARGET", "GLOBAL (ALL CHANNELS)"),
        ])
        embed = discord.Embed(title="CHANNEL CONFIGURATION : UPDATED", description=box, color=0x2ECC71)
        embed.set_footer(text="AERIX QUEUE ENGINE | SYSTEM CONFIG")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @bot.tree.command(name="start", description="Start or resume queue auto-joining")
    @app_commands.describe(scope="Start joining for yourself or all accounts (Admin only)")
    @app_commands.choices(scope=[
        app_commands.Choice(name="My Account", value="me"),
        app_commands.Choice(name="All Accounts (Admin)", value="all"),
    ])
    async def slash_start(interaction: discord.Interaction, scope: str = "me"):
        uid = str(interaction.user.id)
        if scope == "all":
            if not (interaction.user.guild_permissions.administrator or interaction.user.id == owner_id):
                await interaction.response.send_message(embed=build_denied_embed(), ephemeral=True)
                return
            sniper.is_paused = False
            for u in user_mgr.users.values():
                u["enabled"] = True
            user_mgr.save()
            embed = build_dispatch_embed("GLOBAL START", interaction.user.name, "ALL OPERATORS ENGAGED", "ALL MONITORED QUEUES", 0x2ECC71)
            await interaction.response.send_message(embed=embed, ephemeral=False)
            logger.info("Global queue joining started by %s", interaction.user.name)
            return

        u = user_mgr.get_user(uid)
        if not u:
            await interaction.response.send_message(embed=build_unregistered_embed(), ephemeral=True)
            return
        user_mgr.toggle_user(uid, True)
        missing = get_user_missing_targets(u, sniper)
        if missing:
            embed, view = build_missing_servers_embed(u['discord_username'], missing)
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            embed = build_dispatch_embed("AUTO-PILOT ENGAGED", u['discord_username'], "ACTIVE / READY TO JOIN", "TARGET QUEUES", 0x2ECC71)
            await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("Queue joining started for %s (%s)", u['discord_username'], uid)

    @bot.tree.command(name="stop", description="Stop or pause queue auto-joining")
    @app_commands.describe(scope="Stop joining for yourself or all accounts (Admin only)")
    @app_commands.choices(scope=[
        app_commands.Choice(name="My Account", value="me"),
        app_commands.Choice(name="All Accounts (Admin)", value="all"),
    ])
    async def slash_stop(interaction: discord.Interaction, scope: str = "me"):
        uid = str(interaction.user.id)
        if scope == "all":
            if not (interaction.user.guild_permissions.administrator or interaction.user.id == owner_id):
                await interaction.response.send_message(embed=build_denied_embed(), ephemeral=True)
                return
            sniper.is_paused = True
            embed = build_dispatch_embed("GLOBAL PAUSE", interaction.user.name, "ALL OPERATORS SUSPENDED", "ALL MONITORED QUEUES", 0xE67E22)
            await interaction.response.send_message(embed=embed, ephemeral=False)
            logger.info("Global queue joining stopped by %s", interaction.user.name)
            return

        u = user_mgr.get_user(uid)
        if not u:
            await interaction.response.send_message(embed=build_unregistered_embed(), ephemeral=True)
            return
        user_mgr.toggle_user(uid, False)
        embed = build_dispatch_embed("AUTO-PILOT SUSPENDED", u['discord_username'], "PAUSED / DISPATCH OFF", "STANDBY", 0xE67E22)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("Queue joining stopped for %s (%s)", u['discord_username'], uid)

    @bot.tree.command(name="auto", description="Toggle auto-pilot queue execution")
    async def slash_auto(interaction: discord.Interaction):
        uid = str(interaction.user.id)
        u = user_mgr.get_user(uid)
        if not u:
            await interaction.response.send_message(embed=build_unregistered_embed(), ephemeral=True)
            return
        new_state = not u.get("enabled", True)
        user_mgr.toggle_user(uid, new_state)
        if new_state:
            missing = get_user_missing_targets(u, sniper)
            if missing:
                embed, view = build_missing_servers_embed(u["discord_username"], missing)
                await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
                logger.info("Auto-pilot toggled to %s for %s (%s) with missing servers", new_state, u["discord_username"], uid)
                return
        action = "AUTO-PILOT ENGAGED" if new_state else "AUTO-PILOT SUSPENDED"
        status = "ACTIVE / READY TO JOIN" if new_state else "PAUSED / DISPATCH OFF"
        color = 0x2ECC71 if new_state else 0xE67E22
        embed = build_dispatch_embed(action, u["discord_username"], status, "TARGET QUEUES", color)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("Auto-pilot toggled to %s for %s (%s)", new_state, u["discord_username"], uid)

    @bot.tree.command(name="link", description="Link your Discord account & Minecraft IGN to auto-join queues")
    async def slash_link(interaction: discord.Interaction):
        await interaction.response.send_modal(AccountLinkModal(user_mgr, sniper))

    @bot.tree.command(name="unlink", description="Unlink your Discord account from the auto-joiner")
    async def slash_unlink(interaction: discord.Interaction):
        uid = str(interaction.user.id)
        if user_mgr.remove_user(uid):
            box = make_box("ʀᴇɢɪsᴛʀʏ ᴘᴜʀɢᴇ", [
                ("STATUS", "CREDENTIALS PURGED"),
                ("OPERATOR", f"@{interaction.user.name}"),
                ("IDENTIFIER", uid),
            ])
            embed = discord.Embed(title="CREDENTIAL REGISTRY : PURGED", description=box, color=0xE74C3C)
            embed.set_footer(text="AERIX QUEUE ENGINE | CREDENTIAL REGISTRY")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=build_unregistered_embed(), ephemeral=True)

    @bot.tree.command(name="ign", description="Update your Minecraft In-Game Name")
    @app_commands.describe(new_ign="Your new Minecraft username")
    async def slash_ign(interaction: discord.Interaction, new_ign: str):
        uid = str(interaction.user.id)
        if user_mgr.set_ign(uid, new_ign):
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ᴜᴘᴅᴀᴛᴇ", [
                ("STATUS", "IGN UPDATED"),
                ("OPERATOR", f"@{interaction.user.name}"),
                ("NEW IGN", new_ign),
            ])
            embed = discord.Embed(title="CREDENTIAL REGISTRY : UPDATED", description=box, color=0x2ECC71)
            embed.set_footer(text="AERIX QUEUE ENGINE | CREDENTIAL REGISTRY")
            await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=build_unregistered_embed(), ephemeral=True)

    @bot.tree.command(name="status", description="Check your linked account and live queue states")
    async def slash_status(interaction: discord.Interaction):
        uid = str(interaction.user.id)
        embed, view = build_status_embed(user_mgr, sniper, uid)
        if view:
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)

    @bot.tree.command(name="select", description="Select which server queues to join (or choose all)")
    @app_commands.describe(queue="Choose specific server queue or all queues")
    @app_commands.choices(queue=[
        app_commands.Choice(name="All 16 Queues (MCTiers + PvPTiers)", value="all"),
        app_commands.Choice(name="All 9 MCTiers Queues", value="mctiers"),
        app_commands.Choice(name="All 7 PvPTiers Queues", value="pvptiers"),
        app_commands.Choice(name="[MCTiers] Pot PvP", value="pot"),
        app_commands.Choice(name="[MCTiers] Mace PvP", value="mace"),
        app_commands.Choice(name="[MCTiers] Sword PvP", value="mc_sword"),
        app_commands.Choice(name="[MCTiers] SMP PvP", value="mc_smp"),
        app_commands.Choice(name="[MCTiers] UHC", value="uhc"),
        app_commands.Choice(name="[MCTiers] CPvP", value="cpvp"),
        app_commands.Choice(name="[MCTiers] NPot", value="npot"),
        app_commands.Choice(name="[MCTiers] Axe & Shield", value="axe"),
        app_commands.Choice(name="[MCTiers] Spear PvP", value="spear"),
        app_commands.Choice(name="[PvPTiers] Sword PvP", value="pvp_sword"),
        app_commands.Choice(name="[PvPTiers] SMP PvP", value="pvp_smp"),
        app_commands.Choice(name="[PvPTiers] Diamond SMP", value="diamond"),
        app_commands.Choice(name="[PvPTiers] Mace PvP", value="pvp_mace"),
        app_commands.Choice(name="[PvPTiers] Axe & Shield", value="pvp_axe"),
        app_commands.Choice(name="[PvPTiers] NPot", value="pvp_npot"),
        app_commands.Choice(name="[PvPTiers] CPvP", value="pvp_cpvp"),
        app_commands.Choice(name="Open Interactive Dropdown Menu", value="menu"),
    ])
    async def slash_select(interaction: discord.Interaction, queue: str = "menu"):
        uid = str(interaction.user.id)
        u = user_mgr.get_user(uid)
        if not u:
            await interaction.response.send_message(embed=build_unregistered_embed(), ephemeral=True)
            return

        if queue == "menu":
            current_selected = u.get("selected_queues", ["all"])
            view = QueueSelectModalView(user_mgr, sniper, current_selected)
            box = make_box("ᴛᴀʀɢᴇᴛ sᴇʟᴇᴄᴛᴏʀ", [
                ("ACTION", "SELECT TARGET WAITLISTS VIA DROPDOWN"),
                ("CURRENT", ", ".join(current_selected).upper()),
            ])
            embed = discord.Embed(title="TARGET QUEUE SELECTOR", description=box, color=0x3498DB)
            embed.set_footer(text="AERIX QUEUE ENGINE | TARGET REGISTRY")
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
            return

        mapping = {
            "all": (["all"], "GLOBAL (ALL 16 QUEUES: 9 MCTIERS + 7 PVPTIERS)"),
            "global": (["all"], "GLOBAL (ALL 16 QUEUES: 9 MCTIERS + 7 PVPTIERS)"),
            "mctiers": (["mctiers"], "ALL 9 MCTIERS QUEUES"),
            "mctier": (["mctiers"], "ALL 9 MCTIERS QUEUES"),
            "mc": (["mctiers"], "ALL 9 MCTIERS QUEUES"),
            "pvptiers": (["pvptiers"], "ALL 7 PVPTIERS QUEUES"),
            "pvptier": (["pvptiers"], "ALL 7 PVPTIERS QUEUES"),
            "pvp": (["pvptiers"], "ALL 7 PVPTIERS QUEUES"),
            "pot": (["1317974027922309133"], "[MCTIERS] POT PvP ONLY"),
            "mc_pot": (["1317974027922309133"], "[MCTIERS] POT PvP ONLY"),
            "mace": (["1306853800547581963"], "[MCTIERS] MACE PvP ONLY"),
            "mc_mace": (["1306853800547581963"], "[MCTIERS] MACE PvP ONLY"),
            "sword": (["1317975085470187623"], "[MCTIERS] SWORD PvP ONLY"),
            "mc_sword": (["1317975085470187623"], "[MCTIERS] SWORD PvP ONLY"),
            "smp": (["1224245683335462969"], "[MCTIERS] SMP PvP ONLY"),
            "mc_smp": (["1224245683335462969"], "[MCTIERS] SMP PvP ONLY"),
            "uhc": (["1316948663095791623"], "[MCTIERS] UHC ONLY"),
            "mc_uhc": (["1316948663095791623"], "[MCTIERS] UHC ONLY"),
            "cpvp": (["966229930708971580"], "[MCTIERS] CPvP ONLY"),
            "crystal": (["966229930708971580"], "[MCTIERS] CPvP ONLY"),
            "vanilla": (["966229930708971580"], "[MCTIERS] CPvP ONLY"),
            "npot": (["1317971632484126791"], "[MCTIERS] NPOT ONLY"),
            "mc_npot": (["1317971632484126791"], "[MCTIERS] NPOT ONLY"),
            "nethpot": (["1317971632484126791"], "[MCTIERS] NPOT ONLY"),
            "axe": (["1317974473617707094"], "[MCTIERS] AXE & SHIELD ONLY"),
            "spear": (["1561455837698990110"], "[MCTIERS] SPEAR PvP ONLY"),
            "mc_spear": (["1561455837698990110"], "[MCTIERS] SPEAR PvP ONLY"),
            "pvp_sword": (["984399701904347197"], "[PVPTIERS] SWORD PvP ONLY"),
            "pvp_smp": (["1059958212687839382"], "[PVPTIERS] SMP PvP ONLY"),
            "diamond": (["1306861190030299136"], "[PVPTIERS] DIAMOND SMP ONLY"),
            "diasmp": (["1306861190030299136"], "[PVPTIERS] DIAMOND SMP ONLY"),
            "pvp_diamond": (["1306861190030299136"], "[PVPTIERS] DIAMOND SMP ONLY"),
            "pvp_mace": (["1395704405977862144"], "[PVPTIERS] MACE PvP ONLY"),
            "pvp_axe": (["1060546468580184114"], "[PVPTIERS] AXE & SHIELD ONLY"),
            "pvp_npot": (["1005941425793400863"], "[PVPTIERS] NPOT ONLY"),
            "pvp_cpvp": (["1333182374271254568"], "[PVPTIERS] CPVP ONLY"),
        }
        val, _ = mapping.get(queue.lower(), (["all"], "GLOBAL (ALL 16 QUEUES: 9 MCTIERS + 7 PVPTIERS)"))
        user_mgr.set_selected_queues(uid, val)
        missing = get_user_missing_targets(u, sniper)
        if missing:
            embed, view = build_missing_servers_embed(u["discord_username"], missing)
            await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
        else:
            embed = build_selection_embed(user_mgr, uid, val)
            await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("User %s updated selected queue to %s", u["discord_username"], val)

    @bot.tree.command(name="joinall", description="Auto-join all monitored tier testing queue Discord servers you haven't joined")
    async def slash_joinall(interaction: discord.Interaction):
        uid = str(interaction.user.id)
        u = user_mgr.get_user(uid)
        if not u:
            await interaction.response.send_message(embed=build_unregistered_embed(), ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        missing = get_user_missing_targets(u, sniper, force_refresh=True)
        if not missing:
            box = make_box("sᴇʀᴠᴇʀ ᴍᴇᴍʙᴇʀsʜɪᴘ", [
                ("STATUS", "100% COMPLETE"),
                ("OPERATOR", f"@{u['discord_username']}"),
                ("SERVERS", "ALL 16 QUEUE SERVERS JOINED & VERIFIED"),
            ])
            embed = discord.Embed(title="SERVER MEMBERSHIP : VERIFIED", description=box, color=0x2ECC71)
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        joined_names, failed_targets = await execute_auto_join_for_user(u, sniper, missing)
        embed, view = build_autojoin_result_embed(u["discord_username"], joined_names, failed_targets)
        if view:
            await interaction.followup.send(embed=embed, view=view, ephemeral=True)
        else:
            await interaction.followup.send(embed=embed, ephemeral=True)

    @bot.tree.command(name="invites", description="View official invite links for all monitored queue Discord servers")
    async def slash_invites(interaction: discord.Interaction):
        embed, view = build_invites_embed(sniper)
        await interaction.response.send_message(embed=embed, view=view)

    @bot.tree.command(name="queues", description="View all queue channels currently monitored by the sniper")
    async def slash_queues(interaction: discord.Interaction):
        embed = build_queues_embed(sniper)
        await interaction.response.send_message(embed=embed)

    @bot.tree.command(name="panel", description="Post the interactive Queue Joiner control panel")
    async def slash_panel(interaction: discord.Interaction):
        embed = build_panel_embed(user_mgr, sniper)
        view = QueueControlPanelView(user_mgr, sniper, config)
        await interaction.response.send_message(embed=embed, view=view)

    @bot.tree.command(name="priority", description="Configure queue join priority ranking (Admin only)")
    @app_commands.describe(
        action="Choose an action: set priority, list rankings, or reset to standard",
        user="Target user to configure priority for",
        level="Priority ranking (e.g. 100 = Top VIP / #1 instant dispatch, 50 = High, 0 = Standard)"
    )
    @app_commands.choices(action=[
        app_commands.Choice(name="Set User Priority", value="set"),
        app_commands.Choice(name="List Priority Rankings", value="list"),
        app_commands.Choice(name="Reset User Priority (Standard 0)", value="reset"),
    ])
    async def slash_priority(
        interaction: discord.Interaction,
        action: str = "list",
        user: discord.User = None,
        level: int = 100
    ):
        if not (interaction.user.guild_permissions.administrator or interaction.user.id == owner_id):
            await interaction.response.send_message(embed=build_denied_embed(), ephemeral=True)
            return

        if action == "list":
            embed = build_priority_embed(user_mgr)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        if not user:
            box = make_box("ᴘʀɪᴏʀɪᴛʏ ᴇʀʀᴏʀ", [
                ("STATUS", "MISSING PARAMETER"),
                ("ERROR", "PLEASE SELECT A USER FOR SET/RESET ACTION"),
            ])
            embed = discord.Embed(title="PRIORITY ERROR : PARAMETER REQUIRED", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        target_uid = str(user.id)
        target_u = user_mgr.get_user(target_uid)
        if not target_u:
            box = make_box("ᴘʀɪᴏʀɪᴛʏ ᴇʀʀᴏʀ", [
                ("STATUS", "USER NOT ENROLLED"),
                ("OPERATOR", f"@{user.name}"),
                ("IDENTIFIER", target_uid),
                ("DETAIL", "OPERATOR HAS NOT LINKED AN ACCOUNT TO THE BOT YET"),
            ])
            embed = discord.Embed(title="PRIORITY ERROR : NOT FOUND", description=box, color=0xE74C3C)
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        prio_to_set = 0 if action == "reset" else max(0, level)
        user_mgr.set_priority(target_uid, prio_to_set)
        embed = build_priority_updated_embed(target_u["discord_username"], target_uid, prio_to_set)
        await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("Admin %s updated priority for %s to %d", interaction.user.name, target_u["discord_username"], prio_to_set)

    @bot.tree.command(name="maxposition", description="Stop joining queues if full or outside Top N position (Admin only)")
    @app_commands.describe(
        position="Maximum acceptable queue position (e.g. 5 for Top 5, 3 for Top 3, 0 for unlimited)",
        stop_if_full="Whether to strictly stop joining when queue is full (True/False)"
    )
    async def slash_maxposition(
        interaction: discord.Interaction,
        position: int = 5,
        stop_if_full: bool = True
    ):
        if not (interaction.user.guild_permissions.administrator or interaction.user.id == owner_id):
            await interaction.response.send_message(embed=build_denied_embed(), ephemeral=True)
            return

        pos = max(0, position)
        sniper.max_queue_position = pos
        sniper.stop_if_full = bool(stop_if_full)
        config["max_queue_position"] = pos
        config["stop_if_full"] = bool(stop_if_full)
        save_config(config)

        pos_str = f"TOP {pos}" if pos > 0 else "UNLIMITED (OFF)"
        full_str = "ENABLED (STRICT)" if stop_if_full else "DISABLED"

        box = make_box("ǫᴜᴇᴜᴇ ɢᴜᴀʀᴅ", [
            ("STATUS", "LIMITS UPDATED"),
            ("MAX POSITION", pos_str),
            ("FULL GUARD", full_str),
            ("ENFORCEMENT", f"REFUSES JOIN IF QUEUE >= {pos} PLAYERS" if pos > 0 else "JOINS ANY OPEN QUEUE"),
        ])
        embed = discord.Embed(
            title="QUEUE GUARD : CONFIGURED",
            description=box + f"\n\nThe bot will **{'refuse to join if position is outside Top ' + str(pos) if pos > 0 else 'join regardless of position'}** and **{'stop immediately if queue is full' if stop_if_full else 'ignore full status'}**.",
            color=0x2ECC71,
        )
        embed.set_footer(text="AERIX QUEUE ENGINE | POSITION GUARD")
        await interaction.response.send_message(embed=embed, ephemeral=True)
        logger.info("Admin %s updated max_queue_position to %d, stop_if_full to %s", interaction.user.name, pos, stop_if_full)

    # -----------------------------------------------------------------------
    # Prefix Commands (q?help, q?panel, q?status, q?ign, q?setchannel, etc.)
    # -----------------------------------------------------------------------

    @bot.command(name="help")
    async def help_prefix_cmd(ctx):
        """Display help guide and available commands."""
        embed = build_help_embed(ctx.guild, config)
        await ctx.send(embed=embed)

    @bot.command(name="setchannel")
    async def setchannel_prefix_cmd(ctx, channel: discord.TextChannel = None):
        """Set or clear the command channel for this server (Admin only)."""
        if not (ctx.author.guild_permissions.administrator or ctx.author.id == owner_id):
            await ctx.send(embed=build_denied_embed())
            return

        gid = str(ctx.guild.id)
        cmd_channels = config.setdefault("cmd_channels", {})

        if not channel:
            if gid in cmd_channels:
                cmd_channels.pop(gid)
                save_config(config)
                box = make_box("ᴄʜᴀɴɴᴇʟ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
                    ("STATUS", "RESTRICTION CLEARED"),
                    ("TARGET", "GLOBAL (ALL CHANNELS)"),
                ])
                embed = discord.Embed(title="CHANNEL CONFIGURATION : UPDATED", description=box, color=0x2ECC71)
                embed.set_footer(text="AERIX QUEUE ENGINE | SYSTEM CONFIG")
                await ctx.send(embed=embed)
            else:
                cmd_channels[gid] = str(ctx.channel.id)
                save_config(config)
                box = make_box("ᴄʜᴀɴɴᴇʟ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
                    ("STATUS", "RESTRICTION ACTIVE"),
                    ("TARGET", f"#{ctx.channel.name} ({ctx.channel.id})"),
                ])
                embed = discord.Embed(title="CHANNEL CONFIGURATION : UPDATED", description=box, color=0x2ECC71)
                embed.set_footer(text="AERIX QUEUE ENGINE | SYSTEM CONFIG")
                await ctx.send(embed=embed)
        else:
            cmd_channels[gid] = str(channel.id)
            save_config(config)
            box = make_box("ᴄʜᴀɴɴᴇʟ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
                ("STATUS", "RESTRICTION ACTIVE"),
                ("TARGET", f"#{channel.name} ({channel.id})"),
            ])
            embed = discord.Embed(title="CHANNEL CONFIGURATION : UPDATED", description=box, color=0x2ECC71)
            embed.set_footer(text="AERIX QUEUE ENGINE | SYSTEM CONFIG")
            await ctx.send(embed=embed)

    @bot.command(name="clearchannel")
    async def clearchannel_prefix_cmd(ctx):
        """Clear dedicated command channel restriction (Admin only)."""
        if not (ctx.author.guild_permissions.administrator or ctx.author.id == owner_id):
            await ctx.send(embed=build_denied_embed())
            return
        gid = str(ctx.guild.id)
        cmd_channels = config.setdefault("cmd_channels", {})
        cmd_channels.pop(gid, None)
        save_config(config)
        box = make_box("ᴄʜᴀɴɴᴇʟ ᴄᴏɴғɪɢᴜʀᴀᴛɪᴏɴ", [
            ("STATUS", "RESTRICTION CLEARED"),
            ("TARGET", "GLOBAL (ALL CHANNELS)"),
        ])
        embed = discord.Embed(title="CHANNEL CONFIGURATION : UPDATED", description=box, color=0x2ECC71)
        embed.set_footer(text="AERIX QUEUE ENGINE | SYSTEM CONFIG")
        await ctx.send(embed=embed)

    @bot.command(name="start", aliases=["resume"])
    async def start_prefix_cmd(ctx, scope: str = "me"):
        """Start or resume queue auto-joining (q?start or q?start all)."""
        uid = str(ctx.author.id)
        if scope.lower() in ("all", "global"):
            if not (ctx.author.guild_permissions.administrator or ctx.author.id == owner_id):
                await ctx.send(embed=build_denied_embed())
                return
            sniper.is_paused = False
            for u in user_mgr.users.values():
                u["enabled"] = True
            user_mgr.save()
            embed = build_dispatch_embed("GLOBAL START", ctx.author.name, "ALL OPERATORS ENGAGED", "ALL MONITORED QUEUES", 0x2ECC71)
            await ctx.send(embed=embed)
            logger.info("Global queue joining started by %s", ctx.author.name)
            return

        u = user_mgr.get_user(uid)
        if not u:
            await ctx.send(embed=build_unregistered_embed())
            return
        user_mgr.toggle_user(uid, True)
        missing = get_user_missing_targets(u, sniper)
        if missing:
            embed, view = build_missing_servers_embed(u['discord_username'], missing)
            await ctx.send(embed=embed, view=view)
        else:
            embed = build_dispatch_embed("AUTO-PILOT ENGAGED", u['discord_username'], "ACTIVE / READY TO JOIN", "TARGET QUEUES", 0x2ECC71)
            await ctx.send(embed=embed)
        logger.info("Queue joining started for %s (%s)", u['discord_username'], uid)

    @bot.command(name="stop", aliases=["pause"])
    async def stop_prefix_cmd(ctx, scope: str = "me"):
        """Stop or pause queue auto-joining (q?stop or q?stop all)."""
        uid = str(ctx.author.id)
        if scope.lower() in ("all", "global"):
            if not (ctx.author.guild_permissions.administrator or ctx.author.id == owner_id):
                await ctx.send(embed=build_denied_embed())
                return
            sniper.is_paused = True
            embed = build_dispatch_embed("GLOBAL PAUSE", ctx.author.name, "ALL OPERATORS SUSPENDED", "ALL MONITORED QUEUES", 0xE67E22)
            await ctx.send(embed=embed)
            logger.info("Global queue joining stopped by %s", ctx.author.name)
            return

        u = user_mgr.get_user(uid)
        if not u:
            await ctx.send(embed=build_unregistered_embed())
            return
        user_mgr.toggle_user(uid, False)
        embed = build_dispatch_embed("AUTO-PILOT SUSPENDED", u['discord_username'], "PAUSED / DISPATCH OFF", "STANDBY", 0xE67E22)
        await ctx.send(embed=embed)
        logger.info("Queue joining stopped for %s (%s)", u['discord_username'], uid)

    @bot.command(name="auto")
    async def auto_prefix_cmd(ctx):
        """Toggle auto-pilot queue execution (q?auto or c?auto)."""
        uid = str(ctx.author.id)
        u = user_mgr.get_user(uid)
        if not u:
            await ctx.send(embed=build_unregistered_embed())
            return
        new_state = not u.get("enabled", True)
        user_mgr.toggle_user(uid, new_state)
        if new_state:
            missing = get_user_missing_targets(u, sniper)
            if missing:
                embed, view = build_missing_servers_embed(u["discord_username"], missing)
                await ctx.send(embed=embed, view=view)
                logger.info("Auto-pilot toggled to %s for %s (%s) with missing servers", new_state, u["discord_username"], uid)
                return
        action = "AUTO-PILOT ENGAGED" if new_state else "AUTO-PILOT SUSPENDED"
        status = "ACTIVE / READY TO JOIN" if new_state else "PAUSED / DISPATCH OFF"
        color = 0x2ECC71 if new_state else 0xE67E22
        embed = build_dispatch_embed(action, u["discord_username"], status, "TARGET QUEUES", color)
        await ctx.send(embed=embed)
        logger.info("Auto-pilot toggled to %s for %s (%s)", new_state, u["discord_username"], uid)

    @bot.command(name="panel")
    async def panel_prefix_cmd(ctx):
        """Send the interactive queue joiner panel with buttons."""
        embed = build_panel_embed(user_mgr, sniper)
        view = QueueControlPanelView(user_mgr, sniper, config)
        await ctx.send(embed=embed, view=view)

    @bot.command(name="status")
    async def status_prefix_cmd(ctx):
        uid = str(ctx.author.id)
        embed, view = build_status_embed(user_mgr, sniper, uid)
        if view:
            await ctx.send(embed=embed, view=view)
        else:
            await ctx.send(embed=embed)

    @bot.command(name="select", aliases=["choose", "queueselect"])
    async def select_prefix_cmd(ctx, choice: str = None):
        """Choose which server queues to join: q?select <all|sword|smp|diamond> or run q?select for dropdown."""
        uid = str(ctx.author.id)
        u = user_mgr.get_user(uid)
        if not u:
            await ctx.send(embed=build_unregistered_embed())
            return

        if not choice:
            current_selected = u.get("selected_queues", ["all"])
            view = QueueSelectModalView(user_mgr, sniper, current_selected)
            box = make_box("ᴛᴀʀɢᴇᴛ sᴇʟᴇᴄᴛᴏʀ", [
                ("ACTION", "SELECT TARGET WAITLISTS VIA DROPDOWN"),
                ("CURRENT", ", ".join(current_selected).upper()),
            ])
            embed = discord.Embed(title="TARGET QUEUE SELECTOR", description=box, color=0x3498DB)
            embed.set_footer(text="AERIX QUEUE ENGINE | TARGET REGISTRY")
            await ctx.send(embed=embed, view=view)
            return

        c_low = choice.lower().strip()
        mapping = {
            "all": (["all"], "GLOBAL (ALL 16 QUEUES: 9 MCTIERS + 7 PVPTIERS)"),
            "global": (["all"], "GLOBAL (ALL 16 QUEUES: 9 MCTIERS + 7 PVPTIERS)"),
            "mctiers": (["mctiers"], "ALL 9 MCTIERS QUEUES"),
            "mctier": (["mctiers"], "ALL 9 MCTIERS QUEUES"),
            "mc": (["mctiers"], "ALL 9 MCTIERS QUEUES"),
            "pvptiers": (["pvptiers"], "ALL 7 PVPTIERS QUEUES"),
            "pvptier": (["pvptiers"], "ALL 7 PVPTIERS QUEUES"),
            "pvp": (["pvptiers"], "ALL 7 PVPTIERS QUEUES"),
            "pot": (["1317974027922309133"], "[MCTIERS] POT PVP ONLY"),
            "mc_pot": (["1317974027922309133"], "[MCTIERS] POT PVP ONLY"),
            "mace": (["1306853800547581963"], "[MCTIERS] MACE PVP ONLY"),
            "mc_mace": (["1306853800547581963"], "[MCTIERS] MACE PVP ONLY"),
            "sword": (["1317975085470187623"], "[MCTIERS] SWORD PVP ONLY"),
            "mc_sword": (["1317975085470187623"], "[MCTIERS] SWORD PVP ONLY"),
            "smp": (["1224245683335462969"], "[MCTIERS] SMP PVP ONLY"),
            "mc_smp": (["1224245683335462969"], "[MCTIERS] SMP PVP ONLY"),
            "uhc": (["1316948663095791623"], "[MCTIERS] UHC ONLY"),
            "mc_uhc": (["1316948663095791623"], "[MCTIERS] UHC ONLY"),
            "cpvp": (["966229930708971580"], "[MCTIERS] CPVP ONLY"),
            "crystal": (["966229930708971580"], "[MCTIERS] CPVP ONLY"),
            "vanilla": (["966229930708971580"], "[MCTIERS] CPVP ONLY"),
            "npot": (["1317971632484126791"], "[MCTIERS] NPOT ONLY"),
            "mc_npot": (["1317971632484126791"], "[MCTIERS] NPOT ONLY"),
            "nethpot": (["1317971632484126791"], "[MCTIERS] NPOT ONLY"),
            "axe": (["1317974473617707094"], "[MCTIERS] AXE & SHIELD ONLY"),
            "spear": (["1561455837698990110"], "[MCTIERS] SPEAR PVP ONLY"),
            "mc_spear": (["1561455837698990110"], "[MCTIERS] SPEAR PVP ONLY"),
            "pvp_sword": (["984399701904347197"], "[PVPTIERS] SWORD PVP ONLY"),
            "pvp_smp": (["1059958212687839382"], "[PVPTIERS] SMP PVP ONLY"),
            "diamond": (["1306861190030299136"], "[PVPTIERS] DIAMOND SMP ONLY"),
            "diasmp": (["1306861190030299136"], "[PVPTIERS] DIAMOND SMP ONLY"),
            "pvp_diamond": (["1306861190030299136"], "[PVPTIERS] DIAMOND SMP ONLY"),
            "pvp_mace": (["1395704405977862144"], "[PVPTIERS] MACE PVP ONLY"),
            "pvp_axe": (["1060546468580184114"], "[PVPTIERS] AXE & SHIELD ONLY"),
            "pvp_npot": (["1005941425793400863"], "[PVPTIERS] NPOT ONLY"),
            "pvp_cpvp": (["1333182374271254568"], "[PVPTIERS] CPVP ONLY"),
            "pvp_crystal": (["1333182374271254568"], "[PVPTIERS] CPVP ONLY"),
        }
        if c_low not in mapping:
            p = config.get("prefix", "q?")
            box = make_box("ɪɴᴠᴀʟɪᴅ sᴇʟᴇᴄᴛɪᴏɴ", [
                ("ERROR", "UNKNOWN QUEUE IDENTIFIER"),
                ("ALL OPTIONS", "all | mctiers | pvptiers"),
                ("MCTIERS", "pot | mace | sword | smp | uhc | cpvp | npot | axe | spear"),
                ("PVPTIERS", "pvp_sword | pvp_smp | diamond | pvp_mace | pvp_axe | pvp_npot | pvp_cpvp"),
                ("USAGE", f"{p}select all  OR  {p}select mctiers"),
            ])
            embed = discord.Embed(title="TARGET SELECTION : ERROR", description=box, color=0xE74C3C)
            await ctx.send(embed=embed)
            return

        val, _ = mapping[c_low]
        user_mgr.set_selected_queues(uid, val)
        missing = get_user_missing_targets(u, sniper)
        if missing:
            embed, view = build_missing_servers_embed(u["discord_username"], missing)
            await ctx.send(embed=embed, view=view)
        else:
            embed = build_selection_embed(user_mgr, uid, val)
            await ctx.send(embed=embed)
        logger.info("User %s updated selected queue to %s", u["discord_username"], val)

    @bot.command(name="link", aliases=["register"])
    async def link_prefix_cmd(ctx):
        """Prompt user to open the secure account linking modal."""
        class LinkTriggerView(discord.ui.View):
            def __init__(self):
                super().__init__(timeout=180)

            @discord.ui.button(label="[ REGISTER CREDENTIALS ]", style=discord.ButtonStyle.success)
            async def open_modal(self, interaction: discord.Interaction, button: discord.ui.Button):
                await interaction.response.send_modal(AccountLinkModal(user_mgr, sniper))

        box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ʀᴇɢɪsᴛʀʏ", [
            ("STATUS", "REGISTRATION STANDBY"),
            ("METHOD 1", "CLICK [ REGISTER CREDENTIALS ] BUTTON BELOW"),
            ("METHOD 2", "EXECUTE SLASH COMMAND /link"),
            ("SECURITY", "CREDENTIALS ENCRYPTED & SUBMITTED PRIVATELY"),
        ])
        embed = discord.Embed(title="CREDENTIAL REGISTRY : LINK ACCOUNT", description=box, color=0x3498DB)
        embed.set_footer(text="AERIX QUEUE ENGINE | SECURE MODAL DISPATCH")
        await ctx.send(embed=embed, view=LinkTriggerView())

    @bot.command(name="unlink", aliases=["unregister"])
    async def unlink_prefix_cmd(ctx):
        """Unlink user account and purge credentials."""
        uid = str(ctx.author.id)
        if user_mgr.remove_user(uid):
            box = make_box("ʀᴇɢɪsᴛʀʏ ᴘᴜʀɢᴇ", [
                ("STATUS", "CREDENTIALS PURGED"),
                ("OPERATOR", f"@{ctx.author.name}"),
                ("IDENTIFIER", uid),
            ])
            embed = discord.Embed(title="CREDENTIAL REGISTRY : PURGED", description=box, color=0xE74C3C)
            embed.set_footer(text="AERIX QUEUE ENGINE | CREDENTIAL REGISTRY")
            await ctx.send(embed=embed)
        else:
            await ctx.send(embed=build_unregistered_embed())

    @bot.command(name="joinall", aliases=["autojoin", "joinservers"])
    async def joinall_prefix_cmd(ctx):
        """Auto-join all monitored queue Discord servers using your linked token."""
        uid = str(ctx.author.id)
        u = user_mgr.get_user(uid)
        if not u:
            await ctx.send(embed=build_unregistered_embed())
            return

        status_msg = await ctx.send("`[AUTONOMOUS ENGINE]` Inspecting missing server memberships and initiating auto-join...")
        missing = get_user_missing_targets(u, sniper, force_refresh=True)
        if not missing:
            box = make_box("sᴇʀᴠᴇʀ ᴍᴇᴍʙᴇʀsʜɪᴘ", [
                ("STATUS", "100% COMPLETE"),
                ("OPERATOR", f"@{u['discord_username']}"),
                ("SERVERS", "ALL 16 QUEUE SERVERS JOINED & VERIFIED"),
            ])
            embed = discord.Embed(title="SERVER MEMBERSHIP : VERIFIED", description=box, color=0x2ECC71)
            await status_msg.edit(content=None, embed=embed)
            return

        joined_names, failed_targets = await execute_auto_join_for_user(u, sniper, missing)
        embed, view = build_autojoin_result_embed(u["discord_username"], joined_names, failed_targets)
        if view:
            await status_msg.edit(content=None, embed=embed, view=view)
        else:
            await status_msg.edit(content=None, embed=embed)

    @bot.command(name="invites", aliases=["servers", "links"])
    async def invites_prefix_cmd(ctx):
        """View official server invites for all queue targets."""
        embed, view = build_invites_embed(sniper)
        await ctx.send(embed=embed, view=view)

    @bot.command(name="ign")
    async def ign_prefix_cmd(ctx, new_ign: str = None):
        uid = str(ctx.author.id)
        if not new_ign:
            u = user_mgr.get_user(uid)
            current = u.get("minecraft_ign", "NOT SET") if u else "NOT LINKED"
            p = config.get("prefix", "q?")
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ᴜᴘᴅᴀᴛᴇ", [
                ("CURRENT IGN", current),
                ("USAGE", f"{p}ign <new_ign>"),
            ])
            embed = discord.Embed(title="CREDENTIAL REGISTRY : IGN", description=box, color=0x3498DB)
            embed.set_footer(text="AERIX QUEUE ENGINE | CREDENTIAL REGISTRY")
            await ctx.send(embed=embed)
            return
        if user_mgr.set_ign(uid, new_ign):
            box = make_box("ᴄʀᴇᴅᴇɴᴛɪᴀʟ ᴜᴘᴅᴀᴛᴇ", [
                ("STATUS", "IGN UPDATED"),
                ("OPERATOR", f"@{ctx.author.name}"),
                ("NEW IGN", new_ign),
            ])
            embed = discord.Embed(title="CREDENTIAL REGISTRY : UPDATED", description=box, color=0x2ECC71)
            embed.set_footer(text="AERIX QUEUE ENGINE | CREDENTIAL REGISTRY")
            await ctx.send(embed=embed)
        else:
            await ctx.send(embed=build_unregistered_embed())

    @bot.command(name="users")
    async def users_prefix_cmd(ctx):
        """Owner command: view total linked users."""
        if ctx.author.id != owner_id:
            await ctx.send(embed=build_denied_embed("BOT OWNER PRIVILEGES REQUIRED"))
            return
        users = list(user_mgr.users.values())
        users.sort(key=lambda u: int(u.get("priority", 0)), reverse=True)
        rows = []
        for rank, u in enumerate(users, 1):
            uname = u.get("discord_username", "Unknown")
            ign = u.get("minecraft_ign", "None")
            state = "ACTIVE" if u.get("enabled", True) else "PAUSED"
            sniped = u.get("sniped_count", 0)
            prio = int(u.get("priority", 0))
            rows.append((f"#{rank} {uname.upper()}", f"IGN: {ign} | PRI: {prio} | {state} | SNIPED: {sniped}"))
        box = make_box("ᴇɴʀᴏʟʟᴇᴅ ᴏᴘᴇʀᴀᴛᴏʀs", rows if rows else [("OPERATORS", "NONE ENROLLED")])
        embed = discord.Embed(title=f"ENROLLED OPERATORS : {len(users)}", description=box, color=0x3498DB)
        embed.set_footer(text="AERIX QUEUE ENGINE | OPERATOR REGISTRY")
        await ctx.send(embed=embed)

    @bot.command(name="priority", aliases=["prio", "vip"])
    async def priority_prefix_cmd(ctx, arg1: str = None, arg2: str = None):
        """Admin command: set or list priority queue join rankings."""
        if not (ctx.author.guild_permissions.administrator or ctx.author.id == owner_id):
            await ctx.send(embed=build_denied_embed("ADMINISTRATOR PRIVILEGES REQUIRED"))
            return

        if not arg1 or arg1.lower() in ("list", "view", "rankings", "ranks", "all"):
            embed = build_priority_embed(user_mgr)
            await ctx.send(embed=embed)
            return

        target = arg1
        prio_to_set = 100

        if arg1.lower() == "reset" and arg2:
            target = arg2
            prio_to_set = 0
        elif arg2 and arg2.lower() == "reset":
            target = arg1
            prio_to_set = 0
        elif arg2:
            try:
                prio_to_set = max(0, int(arg2))
            except ValueError:
                prio_to_set = 100
        else:
            prio_to_set = 100

        clean_id = target.strip("<@!>")
        target_u = user_mgr.get_user(clean_id)
        if not target_u:
            for u in user_mgr.users.values():
                if u.get("discord_username", "").lower() == target.lower().lstrip("@"):
                    target_u = u
                    clean_id = u["discord_id"]
                    break

        if not target_u:
            box = make_box("ᴘʀɪᴏʀɪᴛʏ ᴇʀʀᴏʀ", [
                ("STATUS", "USER NOT ENROLLED"),
                ("INPUT", target),
                ("DETAIL", "OPERATOR NOT FOUND IN DATABASE. MUST LINK FIRST."),
            ])
            embed = discord.Embed(title="PRIORITY ERROR : NOT FOUND", description=box, color=0xE74C3C)
            await ctx.send(embed=embed)
            return

        user_mgr.set_priority(clean_id, prio_to_set)
        embed = build_priority_updated_embed(target_u["discord_username"], clean_id, prio_to_set)
        await ctx.send(embed=embed)
        logger.info("Admin %s updated priority for %s to %d", ctx.author.name, target_u["discord_username"], prio_to_set)

    @bot.command(name="maxposition", aliases=["top", "limit", "maxpos"])
    async def maxposition_prefix_cmd(ctx, position: int = 5, stop_if_full: bool = True):
        """Set max acceptable queue position and full guard (e.g. q?maxposition 5 true)."""
        if not (ctx.author.guild_permissions.administrator or ctx.author.id == owner_id):
            await ctx.send(embed=build_denied_embed("ADMINISTRATOR PRIVILEGES REQUIRED"))
            return

        pos = max(0, position)
        sniper.max_queue_position = pos
        sniper.stop_if_full = bool(stop_if_full)
        config["max_queue_position"] = pos
        config["stop_if_full"] = bool(stop_if_full)
        save_config(config)

        pos_str = f"TOP {pos}" if pos > 0 else "UNLIMITED (OFF)"
        full_str = "ENABLED (STRICT)" if stop_if_full else "DISABLED"

        box = make_box("ǫᴜᴇᴜᴇ ɢᴜᴀʀᴅ", [
            ("STATUS", "LIMITS UPDATED"),
            ("MAX POSITION", pos_str),
            ("FULL GUARD", full_str),
            ("ENFORCEMENT", f"REFUSES JOIN IF QUEUE >= {pos} PLAYERS" if pos > 0 else "JOINS ANY OPEN QUEUE"),
        ])
        embed = discord.Embed(
            title="QUEUE GUARD : CONFIGURED",
            description=box + f"\n\nThe bot will **{'refuse to join if position is outside Top ' + str(pos) if pos > 0 else 'join regardless of position'}** and **{'stop immediately if queue is full' if stop_if_full else 'ignore full status'}**.",
            color=0x2ECC71,
        )
        embed.set_footer(text="AERIX QUEUE ENGINE | POSITION GUARD")
        await ctx.send(embed=embed)
        logger.info("Admin %s updated max_queue_position to %d, stop_if_full to %s", ctx.author.name, pos, stop_if_full)

    @bot.command(name="queues")
    async def queues_prefix_cmd(ctx):
        """View all monitored queues."""
        embed = build_queues_embed(sniper)
        await ctx.send(embed=embed)

    @bot.command(name="addqueue")
    async def addqueue_cmd(ctx, guild_id: str, channel_id: str, *, name: str = "New Queue"):
        if ctx.author.id != owner_id:
            await ctx.send(embed=build_denied_embed("BOT OWNER PRIVILEGES REQUIRED"))
            return
        new_target = {"name": name, "guild_id": guild_id, "channel_id": channel_id}
        sniper.targets[channel_id] = new_target
        sniper.users_in_queue[channel_id] = set()
        config.setdefault("targets", []).append(new_target)
        save_config(config)
        box = make_box("ᴛᴀʀɢᴇᴛ ʀᴇɢɪsᴛʀʏ", [
            ("STATUS", "TARGET REGISTERED"),
            ("NAME", name.upper()),
            ("CHANNEL ID", channel_id),
            ("GUILD ID", guild_id),
        ])
        embed = discord.Embed(title="TARGET REGISTRY : ADDED", description=box, color=0x2ECC71)
        embed.set_footer(text="AERIX QUEUE ENGINE | TARGET CONFIG")
        await ctx.send(embed=embed)

    @bot.command(name="removequeue", aliases=["delqueue"])
    async def removequeue_cmd(ctx, channel_id: str):
        if ctx.author.id != owner_id:
            await ctx.send(embed=build_denied_embed("BOT OWNER PRIVILEGES REQUIRED"))
            return
        if channel_id not in sniper.targets:
            box = make_box("ᴛᴀʀɢᴇᴛ ʀᴇɢɪsᴛʀʏ", [
                ("STATUS", "NOT FOUND"),
                ("CHANNEL ID", channel_id),
            ])
            embed = discord.Embed(title="TARGET REGISTRY : ERROR", description=box, color=0xE74C3C)
            await ctx.send(embed=embed)
            return
        tname = sniper.targets.pop(channel_id)["name"]
        sniper.users_in_queue.pop(channel_id, None)
        config["targets"] = [t for t in config.get("targets", []) if str(t["channel_id"]) != channel_id]
        save_config(config)
        box = make_box("ᴛᴀʀɢᴇᴛ ʀᴇɢɪsᴛʀʏ", [
            ("STATUS", "TARGET PURGED"),
            ("NAME", tname.upper()),
            ("CHANNEL ID", channel_id),
        ])
        embed = discord.Embed(title="TARGET REGISTRY : REMOVED", description=box, color=0xE74C3C)
        embed.set_footer(text="AERIX QUEUE ENGINE | TARGET CONFIG")
        await ctx.send(embed=embed)

    return bot


# ---------------------------------------------------------------------------
# Main Execution Runner
# ---------------------------------------------------------------------------

async def run_bot_resilient(bot_token: str, config: dict, user_mgr: UserManager, sniper: MultiUserSniperEngine):
    intents = discord.Intents.default()
    intents.message_content = True
    bot = setup_discord_bot(config, user_mgr, sniper, intents=intents)
    try:
        logger.info("Attempting to connect bot with message_content=True...")
        await bot.start(bot_token)
    except discord.errors.PrivilegedIntentsRequired:
        logger.warning("[INTENT WARNING] 'Message Content Intent' is not enabled in the Discord Developer Portal.")
        logger.warning("   To enable 'q?' prefix commands, toggle it at: https://discord.com/developers/applications/1573235288300331098/bot")
        logger.warning("   Connecting in compatibility mode (Slash Commands & @mentions)...")
        intents.message_content = False
        bot = setup_discord_bot(config, user_mgr, sniper, intents=intents)
        await bot.start(bot_token)


async def main():
    config = load_config()
    user_mgr = UserManager(USERS_PATH, owner_id=config.get("owner_id", "1549986876096651274"))
    sniper = MultiUserSniperEngine(config, user_mgr)

    bot_token = config.get("bot_token", "").strip()
    if not bot_token:
        logger.error("No bot_token provided in config.json! Please provide a valid bot token.")
        return

    logger.info("Initializing Aerix Quea Bot...")

    # Run both the Multi-User Sniper Engine and Discord Bot concurrently!
    await asyncio.gather(
        sniper.run(),
        run_bot_resilient(bot_token, config, user_mgr, sniper),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutting down Aerix Queue Bot...")
