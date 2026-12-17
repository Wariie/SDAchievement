import aiohttp
import asyncio
import json
import re
import ssl
import tempfile
import time
import decky
from pathlib import Path
from typing import Optional, Dict, Any, List

from ttl_cache import TTLCache

logger = decky.logger

# Import constants
from constants import CACHE_TTL, NETWORK, CONCURRENCY, MEMORY_LIMITS, DEFAULTS

_KEY_PARAM_RE = re.compile(r"([?&]key=)[^&\s'\")]+", re.IGNORECASE)


def redact_secrets(text: str) -> str:
    """Mask the Steam API key in any string that may embed a request URL (e.g. aiohttp errors)."""
    return _KEY_PARAM_RE.sub(r"\1***", str(text))


ACHIEVEMENT_ICON_BASE = "https://shared.akamai.steamstatic.com/community_assets/images/apps"
_LEGACY_ICON_RE = re.compile(r"^https?://[^/]+/steamcommunity/public/images/apps/(\d+/[^?#]+)", re.IGNORECASE)


def achievement_icon_url(app_id: int, value: str) -> str:
    """Normalize an achievement icon (bare file name or legacy CDN URL) to the community_assets host,
    which serves icons for both old and new games (legacy hosts 404 for newer games)."""
    if not value:
        return ""
    value = str(value)
    if value.startswith(("http://", "https://")):
        match = _LEGACY_ICON_RE.match(value)
        return f"{ACHIEVEMENT_ICON_BASE}/{match.group(1)}" if match else value
    file_name = value.rsplit("/", 1)[-1]
    if not re.fullmatch(r"[\w.\-]+", file_name):
        return ""
    return f"{ACHIEVEMENT_ICON_BASE}/{int(app_id)}/{file_name}"


# Steam client language names accepted by the Web API `l` / `language` parameters
STEAM_LANGUAGES = {
    "arabic", "brazilian", "bulgarian", "czech", "danish", "dutch", "english", "finnish", "french",
    "german", "greek", "hungarian", "indonesian", "italian", "japanese", "koreana", "latam",
    "norwegian", "polish", "portuguese", "romanian", "russian", "schinese", "spanish", "swedish",
    "tchinese", "thai", "turkish", "ukrainian", "vietnamese",
}

PRIVATE_PROFILE_ERROR = (
    "Your Steam game details are private. In Steam, go to Profile > Edit Profile > "
    "Privacy Settings and set 'Game details' to Public."
)


def _to_percent(value) -> Optional[float]:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


class SteamAPI:
    BASE_URL = "https://api.steampowered.com"
    STORE_URL = "https://store.steampowered.com/api"

    def __init__(self, api_key: Optional[str] = None, steam_id: Optional[str] = None, cache_dir: Optional[Path] = None):
        self.api_key = api_key
        self.steam_id = steam_id
        self.language = "english"
        self.session: Optional[aiohttp.ClientSession] = None
        # Fallback is a private (0700) temp dir rather than a predictable shared /tmp path
        self.cache_dir = cache_dir or Path(tempfile.mkdtemp(prefix="sdachievement_cache_"))
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        self._request_semaphore = asyncio.Semaphore(CONCURRENCY["MAX_API_REQUESTS"])

        # Per-player achievement results (short TTL) and per-game metadata (long TTL)
        self.achievement_cache = TTLCache(
            maxsize=MEMORY_LIMITS["MAX_ACHIEVEMENT_CACHE_SIZE"],
            ttl=CACHE_TTL["ACHIEVEMENT_TTL"]
        )
        self.schema_cache = TTLCache(
            maxsize=MEMORY_LIMITS["MAX_SCHEMA_CACHE_SIZE"],
            ttl=CACHE_TTL["SCHEMA_TTL"]
        )
        # The owned games list is requested by several screens; it changes rarely
        self.owned_games_cache = TTLCache(maxsize=1, ttl=CACHE_TTL["OWNED_GAMES_TTL"])

        # Verified SSL context; prefer certifi's CA bundle (shipped with Decky) in case the system store is missing
        try:
            import certifi
            self.ssl_context = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            self.ssl_context = ssl.create_default_context()

    async def _ensure_session(self):
        if self.session and not self.session.closed:
            return
        # Keep-alive is left on: reusing connections avoids a TCP + TLS handshake per request
        connector = aiohttp.TCPConnector(
            ssl=self.ssl_context,
            limit=CONCURRENCY["MAX_API_REQUESTS"],
            enable_cleanup_closed=True,
            ttl_dns_cache=300,
        )
        timeout = aiohttp.ClientTimeout(
            total=NETWORK["CONNECTION_TIMEOUT"],
            connect=NETWORK["CONNECT_TIMEOUT"],
            sock_read=NETWORK["READ_TIMEOUT"]
        )
        self.session = aiohttp.ClientSession(connector=connector, timeout=timeout)

    async def _get(self, url: str, params: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """GET a JSON endpoint (rate limited). Returns None on any failure."""
        await self._ensure_session()

        async with self._request_semaphore:
            try:
                async with self.session.get(url, params=params) as resp:
                    if resp.status == 200:
                        return await resp.json(content_type=None)
                    if resp.status == 429:
                        logger.warning(f"Rate limited (status 429) for {url}")
                    elif resp.status == 403:
                        logger.warning(f"Access denied (status 403) for {url} - check API key and profile privacy")
                        # Player endpoints explain a private profile in the body
                        # ({"playerstats": {"success": false, "error": "Profile is not public"}})
                        try:
                            body = await resp.json(content_type=None)
                        except Exception:
                            body = None
                        if isinstance(body, dict) and "playerstats" in body:
                            return body
                    elif resp.status == 400:
                        response_text = await resp.text()
                        safe_params = {k: ("***" if k == "key" else v) for k, v in params.items()}
                        logger.error(f"Steam API bad request (400) for {url} params={safe_params}: "
                                     f"{response_text[:DEFAULTS['RESPONSE_TEXT_LIMIT']]}")
                    else:
                        logger.error(f"Steam API returned status {resp.status} for {url}")
                    return None
            except Exception as e:
                # aiohttp exceptions embed the full request URL, including ?key=<api key>
                logger.error(f"Steam API request failed: {url} -> {redact_secrets(e)}")
                return None

    async def close(self):
        """Close the HTTP session and drop in-memory caches"""
        if self.session and not self.session.closed:
            await self.session.close()
        self.session = None
        self.clear_memory_cache()

        try:
            self._cleanup_old_cache_files()
        except Exception as e:
            logger.warning(f"Cache cleanup error: {e}")

    def _cleanup_old_cache_files(self):
        """Remove app details cache files older than CACHE_FILE_MAX_AGE"""
        cutoff_time = time.time() - CACHE_TTL["CACHE_FILE_MAX_AGE"]
        for cache_file in self.cache_dir.glob("game_*.json"):
            if cache_file.stat().st_mtime < cutoff_time:
                cache_file.unlink()

    def set_language(self, language: str) -> bool:
        """Use a Steam language (e.g. "french") for achievement names and descriptions"""
        language = str(language or "").strip().lower()
        if language not in STEAM_LANGUAGES:
            return False
        if language != self.language:
            self.language = language
            # Cached texts are in the previous language
            self.achievement_cache.clear()
            self.schema_cache.clear()
        return True

    async def check_key(self) -> Dict[str, Any]:
        """Check the configured key against the Steam API.

        status: "valid", "invalid" (key rejected), "private" (key works, game details private)
        or "unreachable" (network / Steam error: the key could not be checked).
        """
        if not self.api_key or not self.steam_id:
            return {"status": "invalid", "message": "Missing API key or Steam user ID"}
        await self._ensure_session()
        try:
            async with self.session.get(
                f"{self.BASE_URL}/IPlayerService/GetOwnedGames/v1/",
                params={"key": self.api_key, "steamid": self.steam_id, "include_played_free_games": "1"},
            ) as resp:
                if resp.status in (401, 403):
                    return {"status": "invalid", "message": "Steam rejected this API key"}
                if resp.status != 200:
                    return {"status": "unreachable", "message": f"Steam API returned status {resp.status}"}
                response = (await resp.json(content_type=None) or {}).get("response") or {}
        except Exception as e:
            return {"status": "unreachable", "message": f"Could not reach the Steam API: {redact_secrets(e)}"}
        if "game_count" not in response:
            return {"status": "private", "message": PRIVATE_PROFILE_ERROR}
        return {"status": "valid", "game_count": response["game_count"]}

    def clear_memory_cache(self, app_id: int = None):
        """Clear in-memory caches for a specific app or everything"""
        if app_id:
            for cache, key in (
                (self.achievement_cache, f"{app_id}_{self.steam_id}"),
                (self.schema_cache, f"meta_{app_id}"),
                (self.schema_cache, f"schema_{app_id}"),
            ):
                if key in cache:
                    del cache[key]
        else:
            self.achievement_cache.clear()
            self.schema_cache.clear()
            self.owned_games_cache.clear()

    # ---------------------------
    # User & Games
    # ---------------------------

    async def get_owned_games(self, force: bool = False) -> Dict:
        if not self.api_key or not self.steam_id:
            return {"error": "Missing API key or Steam ID"}

        if not force:
            cached = self.owned_games_cache.get("owned")
            if cached is not None:
                return cached

        result = await self._get(
            f"{self.BASE_URL}/IPlayerService/GetOwnedGames/v1/",
            {"key": self.api_key, "steamid": self.steam_id, "include_appinfo": "1",
             "include_played_free_games": "1", "skip_unvetted_apps": "false"},
        )
        if not result:
            return {"error": "Failed to fetch owned games"}
        # A private profile answers 200 with an empty response (no game_count)
        if "game_count" not in (result.get("response") or {}):
            return {"error": PRIVATE_PROFILE_ERROR, "private": True}
        self.owned_games_cache["owned"] = result
        return result

    async def get_recently_played_games(self) -> Dict:
        if not self.api_key or not self.steam_id:
            return {"error": "Missing API key or Steam ID"}

        result = await self._get(
            f"{self.BASE_URL}/IPlayerService/GetRecentlyPlayedGames/v1/",
            {"key": self.api_key, "steamid": self.steam_id},
        )
        return result if result else {"error": "Failed to fetch recently played games"}

    async def get_recent_achievements(self, limit: int = 10) -> List[Dict]:
        """Get recently unlocked achievements across recently played games"""
        try:
            # Steam can be slow to report new unlocks (5-15 min delay)
            response = await self.get_recently_played_games()
            games = (response.get("response") or {}).get("games") or [] if response else []
            if not games:
                logger.info("No recently played games found")
                return []

            results = await asyncio.gather(
                *(self.get_player_achievements(game["appid"]) for game in games),
                return_exceptions=True
            )

            recent_achievements = []
            for game, data in zip(games, results):
                if isinstance(data, Exception) or not data or data.get("error"):
                    continue
                for ach in data.get("achievements", []):
                    if ach["unlocked"] and ach["unlock_time"]:
                        recent_achievements.append({
                            "game_name": game.get("name", f"App {game['appid']}"),
                            "game_id": game["appid"],
                            "achievement_name": ach["display_name"],
                            "achievement_desc": ach["description"],
                            "unlock_time": ach["unlock_time"],
                            "icon": ach["icon"],
                            "global_percent": ach.get("global_percent") or 0.0
                        })

            recent_achievements.sort(key=lambda x: x["unlock_time"], reverse=True)
            logger.info(f"Found {len(recent_achievements)} unlocked achievements in {len(games)} recent games")
            return recent_achievements[:limit]

        except Exception as e:
            logger.error(f"Failed to get recent achievements: {e}")
            return []

    # ---------------------------
    # Achievements & Stats
    # ---------------------------

    async def get_game_achievement_meta(self, app_id: int) -> Dict[str, Dict[str, Any]]:
        """Per-achievement metadata from the keyless IPlayerService/GetGameAchievements, in display order.

        One call returns names, descriptions, hidden flag, global unlock percentage and the icon
        file names served by the community_assets CDN (GetSchemaForGame icons 404 for newer games).
        Returns {api_name: entry} ({} on failure).
        """
        cache_key = f"meta_{app_id}"
        cached = self.schema_cache.get(cache_key)
        if cached is not None:
            return cached

        result = await self._get(
            f"{self.BASE_URL}/IPlayerService/GetGameAchievements/v1/",
            {"appid": app_id, "language": self.language},
        )
        meta: Dict[str, Dict[str, Any]] = {}
        for ach in ((result or {}).get("response") or {}).get("achievements") or []:
            name = ach.get("internal_name")
            if name:
                meta[name] = {
                    "display_name": ach.get("localized_name") or name,
                    "description": ach.get("localized_desc") or "",
                    "icon": ach.get("icon") or "",
                    "icon_gray": ach.get("icon_gray") or "",
                    "hidden": bool(ach.get("hidden")),
                    "archived": bool(ach.get("archived")),
                    "global_percent": _to_percent(ach.get("player_percent_unlocked")),
                }
        if meta:
            self.schema_cache[cache_key] = meta
        return meta

    async def _get_schema_meta(self, app_id: int) -> Dict[str, Dict[str, Any]]:
        """Fallback metadata from GetSchemaForGame + global percentages (2 calls, keyed)."""
        cache_key = f"schema_{app_id}"
        cached = self.schema_cache.get(cache_key)
        if cached is not None:
            return cached

        schema, global_stats = await asyncio.gather(
            self._get(f"{self.BASE_URL}/ISteamUserStats/GetSchemaForGame/v2/",
                      {"key": self.api_key, "appid": app_id, "l": self.language}),
            self._get(f"{self.BASE_URL}/ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2/",
                      {"gameid": app_id}),
        )
        percents = {
            a["name"]: a.get("percent")
            for a in ((global_stats or {}).get("achievementpercentages") or {}).get("achievements") or []
        }
        meta: Dict[str, Dict[str, Any]] = {}
        for a in (((schema or {}).get("game") or {}).get("availableGameStats") or {}).get("achievements") or []:
            meta[a["name"]] = {
                "display_name": a.get("displayName", a["name"]),
                "description": a.get("description", ""),
                "icon": a.get("icon", ""),
                "icon_gray": a.get("icongray", ""),
                "hidden": a.get("hidden", 0) == 1,
                "archived": False,
                "global_percent": _to_percent(percents.get(a["name"])),
            }
        if meta:
            self.schema_cache[cache_key] = meta
        return meta

    async def get_player_achievements_raw(self, app_id: int) -> Dict:
        if not self.api_key or not self.steam_id:
            return {"error": "Missing API key or Steam ID"}
        if not app_id or app_id <= 0:
            return {"error": f"Invalid app_id: {app_id}"}

        result = await self._get(
            f"{self.BASE_URL}/ISteamUserStats/GetPlayerAchievements/v1/",
            {"key": self.api_key, "steamid": self.steam_id, "appid": app_id, "l": self.language},
        )
        if not result:
            # Callers treat "Failed to fetch" as a transient (retryable) failure
            return {"error": f"Failed to fetch achievements for app {app_id}"}

        player_stats = result.get("playerstats") or {}
        if player_stats.get("success") is False:
            error_msg = player_stats.get("error", "Unknown error")
            if "not public" in error_msg.lower():
                return {"error": PRIVATE_PROFILE_ERROR, "private": True}
            if "no registration for app details" in error_msg.lower():
                return {"error": f"App {app_id} has no achievement support"}
            logger.debug(f"Steam API error for app {app_id}: {error_msg}")
            return {"error": f"Steam API error: {error_msg}"}
        return result

    async def get_achievement_counts(self, app_id: int) -> Dict:
        """Unlocked/total counts from a single GetPlayerAchievements call.

        The player list contains every achievement of the game with an `achieved` flag, so the
        schema / global / icon lookups needed for the detail view are not required here.
        """
        cached = self.achievement_cache.get(f"{app_id}_{self.steam_id}")
        if cached is not None:
            return {"app_id": app_id, "total": cached["total"], "unlocked": cached["unlocked"]}

        player = await self.get_player_achievements_raw(app_id)
        if player.get("error"):
            return player
        achievements = (player.get("playerstats") or {}).get("achievements") or []
        return {
            "app_id": app_id,
            "total": len(achievements),
            "unlocked": sum(1 for a in achievements if a.get("achieved") == 1),
        }

    async def get_player_achievements(self, app_id: int) -> Dict:
        """Full achievement list for the configured player (2 requests, cached)"""
        if not self.api_key or not self.steam_id:
            return {"error": "Missing API key or Steam ID"}

        cache_key = f"{app_id}_{self.steam_id}"
        cached = self.achievement_cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            player, meta = await asyncio.gather(
                self.get_player_achievements_raw(app_id),
                self.get_game_achievement_meta(app_id),
            )
            if player.get("error"):
                return player
            if not meta:
                meta = await self._get_schema_meta(app_id)

            player_achs = {
                a["apiname"]: a for a in (player.get("playerstats") or {}).get("achievements") or []
            }
            if not meta and not player_achs:
                return {
                    "app_id": app_id, "total": 0, "unlocked": 0, "percentage": 0.0,
                    "achievements": [], "error": "No achievements found for this game"
                }

            # Metadata gives the display order; archived entries the player list doesn't know are dropped.
            # Achievements missing from the metadata still count, using the player list's own text.
            names = [n for n, m in meta.items() if n in player_achs or not m["archived"]]
            names += [n for n in player_achs if n not in meta]

            achievements: List[Dict[str, Any]] = []
            unlocked_count = 0
            for api_name in names:
                m = meta.get(api_name, {})
                pl = player_achs.get(api_name, {})
                unlocked = pl.get("achieved", 0) == 1
                unlocked_count += unlocked
                achievements.append({
                    "api_name": api_name,
                    "display_name": m.get("display_name") or pl.get("name") or api_name,
                    "description": m.get("description") or pl.get("description") or "",
                    "icon": achievement_icon_url(app_id, m.get("icon", "")),
                    "icon_gray": achievement_icon_url(app_id, m.get("icon_gray", "")),
                    "hidden": m.get("hidden", False),
                    "unlocked": unlocked,
                    "unlock_time": pl.get("unlocktime"),
                    "global_percent": m.get("global_percent"),
                })

            total = len(achievements)
            result = {
                "app_id": app_id,
                "total": total,
                "unlocked": unlocked_count,
                "percentage": round(unlocked_count / total * 100, 2) if total else 0.0,
                "achievements": achievements
            }
            self.achievement_cache[cache_key] = result
            logger.debug(f"Achievement data for app {app_id}: {unlocked_count}/{total}")
            return result

        except Exception as e:
            logger.error(f"Failed to get player achievements for app {app_id}: {e}")
            return {"error": f"Failed to fetch achievement data: {e}"}

    # ---------------------------
    # Store API (no key required)
    # ---------------------------

    async def get_app_details(self, app_id: int) -> Dict:
        """Get game details from the Steam Store API (cached on disk)"""
        cache_file = self.cache_dir / f"game_{app_id}.json"
        loop = asyncio.get_running_loop()
        try:
            if cache_file.exists() and time.time() - cache_file.stat().st_mtime < CACHE_TTL["APP_DETAILS_TTL"]:
                return json.loads(await loop.run_in_executor(None, cache_file.read_text))
        except Exception as e:
            logger.debug(f"Ignoring unreadable app details cache for {app_id}: {e}")

        data = await self._get(f"{self.STORE_URL}/appdetails", {"appids": app_id})
        entry = (data or {}).get(str(app_id)) or {}
        if not entry.get("success"):
            return {"app_id": app_id, "name": f"App {app_id}", "has_achievements": False, "total_achievements": 0}

        game_data = entry.get("data") or {}
        total = (game_data.get("achievements") or {}).get("total", 0)
        info = {
            "app_id": app_id,
            "name": game_data.get("name", ""),
            "has_achievements": total > 0,
            "total_achievements": total,
            "header_image": game_data.get("header_image", ""),
        }
        try:
            await loop.run_in_executor(None, cache_file.write_text, json.dumps(info))
        except Exception as e:
            logger.warning(f"Failed to cache app details: {e}")
        return info
