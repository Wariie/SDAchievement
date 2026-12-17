"""
Main plugin class that orchestrates all services
"""
import decky
import traceback
import shutil
from pathlib import Path
from typing import Dict, List, Optional

from constants import DEFAULTS

from services.settings import SettingsService
from services.game_detector import GameDetectorService
from services.achievement import AchievementService
from services.cache import FileCacheService
from services.steam_scanner import SteamScannerService
from steam_api import SteamAPI, STEAM_LANGUAGES


def _validate_app_id(app_id) -> Optional[int]:
    """Coerce a frontend-supplied app ID to a positive int, or None if invalid.

    App IDs are interpolated into file names (cache files, grid artwork), so anything
    that is not a plain positive integer is rejected to prevent path traversal.
    """
    if app_id is None or isinstance(app_id, bool):
        return None
    try:
        value = int(app_id)
    except (TypeError, ValueError):
        return None
    if value <= 0 or str(app_id).strip() != str(value):
        return None
    return value


EMPTY_PROGRESS = {
    "total_games": 0,
    "games_with_achievements": 0,
    "total_achievements": 0,
    "unlocked_achievements": 0,
    "average_completion": 0,
    "perfect_games": [],
    "perfect_games_count": 0
}


class Plugin:
    """
    Main plugin class for Steam Achievement Tracker
    Exposes the frontend-callable methods and owns the service lifecycle
    """

    def __init__(self):
        self.plugin_dir = Path(decky.DECKY_PLUGIN_DIR)
        self.settings_dir = Path(decky.DECKY_PLUGIN_SETTINGS_DIR)
        self.cache_dir = Path(decky.DECKY_PLUGIN_RUNTIME_DIR) / "cache"

        self.settings_service = SettingsService(self.settings_dir)
        self.game_detector = GameDetectorService()
        self.cache_service = FileCacheService(self.cache_dir)
        self.steam_scanner = SteamScannerService()

        # Created once an API key and user ID are configured
        self.api: Optional[SteamAPI] = None
        self.achievement_service: Optional[AchievementService] = None
        # Steam client language, reported by the frontend (kept across API re-creation)
        self.language = "english"

    async def _main(self):
        """Initialize the plugin"""
        try:
            decky.logger.info("=== Steam Achievement Tracker Starting ===")
            self.settings_dir.mkdir(parents=True, exist_ok=True)
            self.cache_dir.mkdir(parents=True, exist_ok=True)

            await self.settings_service.load()
            # The "test game" option was removed (tracking a game covers it); drop a leftover
            # value so detection is not stuck on a fake running game
            if "test_app_id" in (self.settings_service.settings or {}):
                await self.settings_service.update(test_app_id=None)
            await self._reinitialize_api()
            decky.logger.info(f"Plugin initialization complete - API ready: {bool(self.api)}")
        except Exception as e:
            decky.logger.error(f"Init failed: {e}")
            decky.logger.error(traceback.format_exc())

    async def _unload(self):
        """Cleanup when plugin is unloaded"""
        decky.logger.info("Steam Achievement Tracker unloading")
        await self._close_api()

    async def _migration(self):
        """Move settings from the plugin directory (old versions) to the settings directory"""
        old_settings_path = self.plugin_dir / "settings.json"
        new_settings_path = self.settings_dir / "settings.json"

        if old_settings_path.exists() and not new_settings_path.exists():
            decky.logger.info(f"Migrating settings from {old_settings_path}")
            try:
                shutil.move(str(old_settings_path), str(new_settings_path))
            except Exception as e:
                decky.logger.error(f"Failed to migrate settings: {e}")

    # ==================== API lifecycle ====================

    async def _close_api(self):
        if self.api:
            try:
                await self.api.close()
            except Exception as e:
                decky.logger.warning(f"Error closing Steam API session: {e}")
        self.api = None
        self.achievement_service = None

    async def _reinitialize_api(self):
        """(Re)create the API client and achievement service from the current settings"""
        await self._close_api()
        api_key = self.settings_service.api_key
        user_id = self.settings_service.user_id
        if api_key and user_id:
            self.api = SteamAPI(api_key, user_id, self.cache_dir)
            self.api.set_language(self.language)
            self.achievement_service = AchievementService(self.api, self.cache_service)
            decky.logger.info("API and achievement service initialized")
        else:
            decky.logger.warning(f"Cannot initialize API - missing {'API key' if not api_key else 'user ID'}")

    # ==================== Settings Management ====================

    def _get_settings_dict(self) -> Dict:
        settings = self.settings_service.settings or {}
        # The raw API key is never sent back to the frontend; it only needs to know whether one is set
        return {
            "steam_user_id": self.settings_service.user_id or "",
            "api_key_set": bool(self.settings_service.api_key),
            "user_id_set": bool(self.settings_service.user_id),
            "auto_refresh": settings.get("auto_refresh", DEFAULTS["AUTO_REFRESH"]),
            "refresh_interval": settings.get("refresh_interval", DEFAULTS["REFRESH_INTERVAL"]),
            "tracked_game": self.settings_service.get_tracked_game()
        }

    async def load_settings(self) -> Dict:
        """Load and return settings for UI (callable from frontend)"""
        try:
            await self.settings_service.load()
            return self._get_settings_dict()
        except Exception as e:
            decky.logger.error(f"Failed to load settings: {e}")
            return {}

    async def reload_settings(self) -> Dict:
        """Force reload settings from disk, recreate the API client and return the settings"""
        try:
            await self.settings_service.load()
            await self._reinitialize_api()
            return self._get_settings_dict()
        except Exception as e:
            decky.logger.error(f"Failed to reload settings: {e}")
            return {"error": str(e)}

    async def set_language(self, language: str) -> bool:
        """Language for achievement names/descriptions (Steam language name, e.g. "french")"""
        language = str(language or "").strip().lower()
        if language not in STEAM_LANGUAGES:
            decky.logger.info(f"Unsupported language {language!r}, keeping {self.language}")
            return False
        self.language = language
        if self.api:
            self.api.set_language(language)
        return True

    async def validate_api_key(self, api_key: str) -> Dict:
        """Check a key with the Steam API before it is saved (see SteamAPI.check_key for statuses)"""
        api_key = str(api_key or "").strip()
        user_id = self.settings_service.user_id
        if not user_id:
            # The key can't be checked without a Steam ID; saving it is still allowed
            return {"status": "unreachable", "message": "Steam user ID not detected yet - key not verified"}
        probe = SteamAPI(api_key, user_id, self.cache_dir)
        try:
            return await probe.check_key()
        finally:
            await probe.close()

    async def check_api_status(self) -> Dict:
        """Check the configured key and profile privacy (Troubleshooting diagnostics)"""
        if not self.api:
            return {"status": "invalid", "message": "API key or Steam user ID not configured"}
        return await self.api.check_key()

    async def set_auto_refresh(self, enabled: bool) -> bool:
        return await self.settings_service.update(auto_refresh=bool(enabled))

    async def set_refresh_interval(self, interval: int) -> bool:
        try:
            interval = int(interval)
        except (TypeError, ValueError):
            return False
        if not 5 <= interval <= 86400:
            decky.logger.warning(f"Rejected refresh interval {interval}")
            return False
        return await self.settings_service.update(refresh_interval=interval)

    async def set_steam_api_key(self, api_key: str) -> bool:
        success = await self.settings_service.update(steam_api_key=str(api_key).strip())
        if success:
            await self._reinitialize_api()
        return success

    async def set_steam_user_id(self, user_id: str) -> bool:
        success = await self.settings_service.update(steam_user_id=str(user_id).strip())
        if success:
            await self._reinitialize_api()
        return success

    async def set_tracked_game(self, app_id: int, name: str) -> bool:
        app_id = _validate_app_id(app_id)
        if app_id is None:
            decky.logger.warning("Rejected set_tracked_game with invalid app_id")
            return False
        return await self.settings_service.update(
            tracked_game={"app_id": app_id, "name": str(name)[:256], "last_checked": None}
        )

    async def clear_tracked_game(self) -> bool:
        return await self.settings_service.update(tracked_game=None)

    # ==================== Game Detection ====================

    async def get_current_game(self, app_id: int = None) -> Optional[Dict]:
        """Get the running game; app_id is the running app as seen by the Steam UI, if known"""
        hint = _validate_app_id(app_id) if app_id is not None else None
        result = await self.game_detector.get_current_game(self.api, hint)
        return result if result and not result.get("error") else None

    async def get_installed_games(self) -> List[Dict]:
        """Get locally installed Steam games by scanning installation files"""
        return await self.steam_scanner.get_installed_games(self.settings_service.user_id)

    async def get_user_games(self) -> List[Dict]:
        """Get user's full Steam library (requires Steam API key)"""
        if not self.achievement_service:
            return []
        return await self.achievement_service.get_user_games()

    async def get_game_artwork(self, app_id: int) -> Dict:
        """Banner artwork for a game: local hero (or grid) as a data URL, else the Store header URL.

        Only one local image is encoded per call - it is all the UI displays.
        """
        result = {"hero": None, "grid": None, "header": None}
        app_id = _validate_app_id(app_id)
        if app_id is None:
            return result
        try:
            paths = self.steam_scanner.get_game_artwork(app_id)
            for key in ("hero", "grid"):
                path = paths.get(key)
                if path:
                    try:
                        result[key] = self.steam_scanner.file_to_data_url(path)
                    except OSError as e:
                        decky.logger.warning(f"Failed to read artwork {path}: {e}")
                    if result[key]:
                        break

            # Fallback: the Store API header image. Newer games only exist on the CDN under a
            # hashed path (store_item_assets/.../<hash>/header.jpg); the legacy
            # /steam/apps/<id>/header.jpg URL the frontend would otherwise build returns 404.
            if not (result["hero"] or result["grid"]) and self.api:
                details = await self.api.get_app_details(app_id)
                header = details.get("header_image")
                if header and str(header).startswith("https://"):
                    result["header"] = header
        except Exception as e:
            decky.logger.error(f"Failed to get game artwork for {app_id}: {e}")
        return result

    # ==================== Achievement Functions ====================

    async def get_achievements(self, app_id: int = None) -> Dict:
        """Get achievements for a game (the running game if no app_id)"""
        if not self.achievement_service:
            return {"error": "Achievement service not initialized"}

        if not app_id:
            game = await self.get_current_game()
            if not game:
                return {"error": "No game running"}
            app_id = game["app_id"]

        app_id = _validate_app_id(app_id)
        if app_id is None:
            return {"error": "Invalid app ID"}
        return await self.achievement_service.get_achievements(app_id)

    async def get_recent_achievements(self, limit: int = 10) -> List[Dict]:
        if not self.achievement_service:
            return []
        return await self.achievement_service.get_recent_achievements(limit)

    async def get_achievement_progress(self, force_refresh: bool = False) -> Dict:
        """Overall achievement progress (cached on disk, recalculated on demand)"""
        if not self.achievement_service:
            return {"error": "Achievement service not initialized - API key or user ID missing", **EMPTY_PROGRESS}
        return await self.achievement_service.get_achievement_progress(force_refresh)

    async def get_progress_status(self) -> Dict:
        """Live counter of a running overall progress calculation"""
        if not self.achievement_service:
            return {"running": False, "done": 0, "total": 0}
        return dict(self.achievement_service.progress_status)

    async def get_recently_played_games(self, count: int = 20) -> List[Dict]:
        if not self.achievement_service:
            return []
        try:
            return await self.achievement_service.get_recently_played_games(count)
        except Exception as e:
            decky.logger.error(f"Failed to get recently played games: {e}")
            return []

    # ==================== Cache Management ====================

    async def refresh_cache(self, app_id: int = None) -> bool:
        """Drop cached data for one game, or everything"""
        if app_id is not None:
            app_id = _validate_app_id(app_id)
            if app_id is None:
                decky.logger.warning("Rejected refresh_cache with invalid app_id")
                return False
        if self.api:
            self.api.clear_memory_cache(app_id)
        # Also removes SteamAPI's game_<id>.json files, which live in the same directory
        return await self.cache_service.clear_cache(app_id)

    async def is_desktop_mode(self) -> bool:
        return self.steam_scanner.check_is_desktop_mode()
