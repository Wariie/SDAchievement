"""
Achievement service: aggregates Steam API data for the frontend views
"""
import time
import asyncio
import decky
from typing import Dict, List, Optional

from constants import CONCURRENCY, DELAYS, DEFAULTS, LIMITS, TIME_CONSTANTS
from models.validators import validate_progress_data


class AchievementService:
    """Handles achievement-related operations on top of a SteamAPI instance (owned by the caller)"""

    def __init__(self, api, cache_service):
        self.api = api
        self.cache_service = cache_service
        self._progress_lock = asyncio.Lock()  # Only one overall progress calculation at a time
        self._last_progress: Optional[Dict] = None
        self._last_progress_time = 0.0
        # Live counter of a running calculation, polled by the UI
        self.progress_status = {"running": False, "done": 0, "total": 0}

    async def get_achievements(self, app_id: int) -> Dict:
        """Get achievements for a specific game"""
        try:
            return await self.api.get_player_achievements(app_id)
        except Exception as e:
            decky.logger.error(f"Failed to get achievements: {e}")
            return {"error": f"Failed to get achievements: {e}"}

    async def get_recent_achievements(self, limit: int = 10) -> List[Dict]:
        """Get recently unlocked achievements across all games"""
        return await self.api.get_recent_achievements(limit)

    async def get_user_games(self) -> List[Dict]:
        """Owned games with community stats (i.e. likely to have achievements), most played first"""
        owned_games = await self.api.get_owned_games()
        if owned_games.get("error"):
            decky.logger.error(f"Failed to get owned games: {owned_games['error']}")
            return []

        games = [
            {
                "app_id": game["appid"],
                "name": game["name"],
                "has_achievements": True,
                "achievements": 0,
                "playtime_forever": game.get("playtime_forever", 0),
                "is_running": False
            }
            for game in owned_games.get("response", {}).get("games", [])
            if game.get("has_community_visible_stats")
        ]
        games.sort(key=lambda x: x["playtime_forever"], reverse=True)
        return games

    async def get_recently_played_games(self, count: int = 20) -> List[Dict]:
        """Recently played games with achievement counts and store header image"""
        response = await self.api.get_recently_played_games()
        if response.get("error"):
            decky.logger.error(f"Failed to get recently played games: {response['error']}")
            return []

        games = (response.get("response") or {}).get("games") or []
        games = games[:min(count, LIMITS["MAX_GAMES"])]

        async def process(game: Dict) -> Dict:
            app_id = game["appid"]
            details, counts = await asyncio.gather(
                self.api.get_app_details(app_id),
                self.api.get_achievement_counts(app_id),
                return_exceptions=True,
            )
            total = unlocked = 0
            if isinstance(counts, dict) and not counts.get("error"):
                total, unlocked = counts["total"], counts["unlocked"]
            header = details.get("header_image", "") if isinstance(details, dict) else ""
            return {
                "app_id": app_id,
                "name": game["name"],
                "playtime_forever": game.get("playtime_forever", 0),
                "playtime_2weeks": game.get("playtime_2weeks", 0),
                "img_icon_url": game.get("img_icon_url", ""),
                "img_logo_url": game.get("img_logo_url", ""),
                "header_image": header,
                "has_achievements": total > 0,
                "total_achievements": total,
                "unlocked_achievements": unlocked,
                "achievement_percentage": round(unlocked / total * 100, 1) if total else 0.0,
            }

        # The API's request semaphore bounds concurrency
        return list(await asyncio.gather(*(process(game) for game in games)))

    async def get_achievement_progress(self, force_refresh: bool = False) -> Dict:
        """Overall achievement progress across all owned games"""
        try:
            if self._progress_lock.locked():
                if not force_refresh:
                    cached = await self.cache_service.get_overall_progress()
                    if cached:
                        decky.logger.info("Progress calculation running - returning cached progress")
                        return validate_progress_data(cached)
                # Wait for the running calculation and reuse its result instead of starting another
                waited_since = time.time()
                async with self._progress_lock:
                    if self._last_progress and self._last_progress_time >= waited_since:
                        return self._last_progress
                    return await self._calculate_or_cached(force_refresh)

            async with self._progress_lock:
                return await self._calculate_or_cached(force_refresh)

        except Exception as e:
            decky.logger.error(f"Failed to get achievement progress: {e}")
            return {"error": f"Failed to calculate progress: {e}"}

    async def _calculate_or_cached(self, force_refresh: bool) -> Dict:
        """Must be called with the progress lock held"""
        if not force_refresh:
            cached = await self.cache_service.get_overall_progress()
            # A result with fetch failures is only trusted for an hour, then recalculated
            if cached and cached.get("failed_games") and \
                    time.time() - cached.get("last_updated", 0) > TIME_CONSTANTS["ONE_HOUR"]:
                decky.logger.info("Cached progress has failed games and is over an hour old - recalculating")
                cached = None
            if cached:
                owned_games = await self.api.get_owned_games()
                if not owned_games.get("error"):
                    current_count = len(owned_games.get("response", {}).get("games", []))
                    if abs(current_count - cached.get("total_games", 0)) <= DEFAULTS["GAME_COUNT_TOLERANCE"]:
                        decky.logger.info("Using cached overall progress")
                        return validate_progress_data(cached)

        result = await self._calculate_progress()
        if not result.get("error"):
            self._last_progress = result
            self._last_progress_time = time.time()
        return result

    async def _calculate_progress(self) -> Dict:
        try:
            return await self._run_progress_calculation()
        finally:
            self.progress_status["running"] = False

    async def _run_progress_calculation(self) -> Dict:
        decky.logger.info("Calculating fresh overall achievement progress")
        start_time = time.time()

        owned_games = await self.api.get_owned_games(force=True)
        if owned_games.get("error"):
            return {"error": f"Failed to get owned games: {owned_games['error']}"}

        games = owned_games.get("response", {}).get("games", [])
        # Games without community stats have no achievements - skip them to save API calls
        games_with_stats = [game for game in games if game.get("has_community_visible_stats")]
        decky.logger.info(f"Processing {len(games_with_stats)} of {len(games)} games")
        self.progress_status = {"running": True, "done": 0, "total": len(games_with_stats)}

        semaphore = asyncio.Semaphore(CONCURRENCY["MAX_GAMES"])

        async def fetch_counts(game: Dict) -> Dict:
            async with semaphore:
                try:
                    return await self.api.get_achievement_counts(game["appid"])
                except Exception as e:
                    decky.logger.warning(f"Failed to get achievements for {game.get('name', game['appid'])}: {e}")
                    return {"error": f"Failed to fetch: {e}"}

        def is_transient(counts: Dict) -> bool:
            # Network / rate limit failures; "no achievement support" style errors are final
            return "Failed to fetch" in counts.get("error", "")

        async def fetch_counted(game: Dict) -> Dict:
            result = await fetch_counts(game)
            self.progress_status["done"] += 1
            return result

        results = list(await asyncio.gather(*(fetch_counted(game) for game in games_with_stats)))

        private = next((r for r in results if r.get("private")), None)
        if private:
            return {"error": private["error"]}

        # Retry transient failures one at a time so rate-limited games aren't silently dropped
        still_failed = 0
        consecutive_failures = 0
        for i, game in enumerate(games_with_stats):
            if not is_transient(results[i]):
                continue
            # Stop hammering the API if it keeps failing (still rate limited / offline)
            if consecutive_failures >= 3:
                still_failed += 1
                continue
            await asyncio.sleep(DELAYS["RATE_LIMIT"])
            results[i] = await fetch_counts(game)
            if is_transient(results[i]):
                still_failed += 1
                consecutive_failures += 1
            else:
                consecutive_failures = 0
        if still_failed:
            decky.logger.warning(f"{still_failed} games could not be fetched - totals may be incomplete")

        total_achievements = unlocked_achievements = games_with_achievements = 0
        perfect: List[Dict] = []
        for game, counts in zip(games_with_stats, results):
            if counts.get("error") or not counts.get("total"):
                continue
            games_with_achievements += 1
            total_achievements += counts["total"]
            unlocked_achievements += counts["unlocked"]
            if counts["unlocked"] == counts["total"]:
                perfect.append((game, counts))

        # Header images only for perfect games (the only ones shown in the list)
        details = await asyncio.gather(
            *(self.api.get_app_details(game["appid"]) for game, _ in perfect), return_exceptions=True
        )
        perfect_games = [
            {
                "name": game.get("name", f"App {game['appid']}"),
                "app_id": game["appid"],
                "has_achievements": True,
                "total_achievements": counts["total"],
                "unlocked_achievements": counts["unlocked"],
                "achievement_percentage": 100.0,
                "playtime_forever": game.get("playtime_forever", 0),
                "header_image": info.get("header_image", "") if isinstance(info, dict) else ""
            }
            for (game, counts), info in zip(perfect, details)
        ]

        result = {
            "total_games": len(games),
            "games_with_achievements": games_with_achievements,
            "total_achievements": total_achievements,
            "unlocked_achievements": unlocked_achievements,
            "average_completion": round(unlocked_achievements / total_achievements * 100, 1) if total_achievements else 0,
            "perfect_games": perfect_games,
            "perfect_games_count": len(perfect_games),
            "last_updated": int(time.time()),
            "processed_games": games_with_achievements,
            "failed_games": still_failed
        }

        # Results with failures expire after an hour (see _calculate_or_cached)
        await self.cache_service.save_overall_progress(result)

        result = validate_progress_data(result)
        decky.logger.info(
            f"Progress calculation complete: {unlocked_achievements}/{total_achievements} "
            f"({result['average_completion']}%) in {time.time() - start_time:.1f}s"
        )
        return result
