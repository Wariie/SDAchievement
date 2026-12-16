"""
Game detection service
"""
import asyncio
import os
import re
import decky
from pathlib import Path
from typing import Dict, Optional

_APP_ID_RE = re.compile(r"AppId=(\d+)")
_REGISTRY_RE = re.compile(r'"RunningAppID"\s+"(\d+)"')

# /dev/shm paths are read-only files written by Steam itself
_SHM_FILES = ("/dev/shm/SteamOverlayAppId", "/dev/shm/SteamAppId", "/dev/shm/steam_appid.txt")  # nosec B108


def _positive_int(value) -> Optional[int]:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


class GameDetectorService:
    """Detects the running Steam game"""

    async def get_current_game(self, test_app_id: Optional[int], api, hint_app_id: Optional[int] = None) -> Dict:
        """Get the currently running game.

        hint_app_id is the running app reported by the Steam UI (frontend); it skips the
        file/process probing, which is only a fallback.
        """
        try:
            if test_app_id:
                info = await self._get_game_info(test_app_id, api)
                return self._game_dict(test_app_id, info, prefix="[TEST] ")

            app_id = hint_app_id or await asyncio.get_running_loop().run_in_executor(None, self._detect_running_app_id)
            if not app_id:
                return {"error": "No game currently running"}

            info = await self._get_game_info(app_id, api)
            return self._game_dict(app_id, info)
        except Exception as e:
            decky.logger.error(f"Failed to get current game: {e}")
            return {"error": f"Failed to get current game: {e}"}

    @staticmethod
    def _game_dict(app_id: int, info: Dict, prefix: str = "") -> Dict:
        return {
            "app_id": app_id,
            "name": f"{prefix}{info.get('name') or f'App {app_id}'}",
            "is_running": True,
            "has_achievements": info.get("has_achievements", False),
            "total_achievements": info.get("total_achievements", 0),
            "header_image": info.get("header_image", "")
        }

    @staticmethod
    async def _get_game_info(app_id: int, api) -> Dict:
        if api:
            try:
                return await api.get_app_details(app_id)
            except Exception as e:
                decky.logger.error(f"Failed to get game info for {app_id}: {e}")
        return {}

    @staticmethod
    def _detect_running_app_id() -> Optional[int]:
        """Blocking probe (run in an executor): env, Steam's /dev/shm files, reaper processes, registry.vdf"""
        app_id = _positive_int(os.environ.get("SteamAppId"))
        if app_id:
            return app_id

        for shm_file in _SHM_FILES:
            try:
                app_id = _positive_int(Path(shm_file).read_text())
                if app_id:
                    return app_id
            except OSError:
                continue

        # Steam launches games through `reaper ... AppId=<id>`
        try:
            for proc in Path("/proc").iterdir():
                if not proc.name.isdigit():
                    continue
                try:
                    cmdline = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="ignore")
                except OSError:
                    continue
                if "reaper" in cmdline:
                    match = _APP_ID_RE.search(cmdline)
                    app_id = _positive_int(match.group(1)) if match else None
                    if app_id:
                        return app_id
        except OSError:
            pass

        home = Path(decky.DECKY_USER_HOME)
        for registry_file in (home / ".steam/registry.vdf", home / ".local/share/Steam/registry.vdf"):
            try:
                match = _REGISTRY_RE.search(registry_file.read_text(encoding="utf-8", errors="ignore"))
                app_id = _positive_int(match.group(1)) if match else None
                if app_id:
                    return app_id
            except OSError:
                continue
        return None
