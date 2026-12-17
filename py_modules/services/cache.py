"""
File cache service: overall progress result and cache invalidation
"""
import json
import time
import asyncio
import decky
from pathlib import Path
from typing import Dict, Optional
from constants import TIME_CONSTANTS, CACHE_TTL

PROGRESS_FILE = "overall_progress.json"


class FileCacheService:
    """File-based cache in the plugin runtime directory (shared with SteamAPI's game_<id>.json files)"""

    def __init__(self, cache_dir: Path):
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    async def get_overall_progress(self) -> Optional[Dict]:
        """Get cached overall progress if younger than PROGRESS_FILE_TTL"""
        cache_file = self.cache_dir / PROGRESS_FILE
        try:
            if not cache_file.exists():
                return None
            cache_age = time.time() - cache_file.stat().st_mtime
            if cache_age >= CACHE_TTL["PROGRESS_FILE_TTL"]:
                return None
            content = await asyncio.get_running_loop().run_in_executor(None, cache_file.read_text)
            decky.logger.info(f"Found cached progress (age: {cache_age / TIME_CONSTANTS['ONE_HOUR']:.1f} hours)")
            return json.loads(content)
        except Exception as e:
            decky.logger.warning(f"Failed to read cache: {e}")
            return None

    async def save_overall_progress(self, data: Dict) -> bool:
        """Save overall progress to cache"""
        try:
            content = json.dumps(data)
            await asyncio.get_running_loop().run_in_executor(
                None, (self.cache_dir / PROGRESS_FILE).write_text, content
            )
            return True
        except Exception as e:
            decky.logger.warning(f"Failed to cache progress: {e}")
            return False

    async def clear_cache(self, app_id: int = None) -> bool:
        """Clear one game's cached details, or everything.

        A single-game refresh (e.g. after an unlock) keeps the saved overall progress: dropping it
        would force a full library recalculation. The Overall tab's refresh recalculates it.
        """
        try:
            if app_id:
                files = [self.cache_dir / f"game_{app_id}.json"]
            else:
                files = list(self.cache_dir.glob("*.json"))
            for cache_file in files:
                cache_file.unlink(missing_ok=True)
            decky.logger.info(f"Cache cleared ({f'app {app_id}' if app_id else 'all'})")
            return True
        except Exception as e:
            decky.logger.error(f"Failed to clear cache: {e}")
            return False
