import asyncio
from pathlib import Path

import pytest

import steam_api
from services.achievement import AchievementService
from services.cache import FileCacheService


class FakeSteam:
    """Canned Steam API responses keyed by endpoint; records every request."""

    def __init__(self):
        self.calls = []
        self.owned = [
            {"appid": 1, "name": "A", "has_community_visible_stats": True},
            {"appid": 2, "name": "B", "has_community_visible_stats": True},
            {"appid": 3, "name": "C"},
        ]
        self.player = {
            1: [{"apiname": "x", "achieved": 1, "unlocktime": 5}, {"apiname": "y", "achieved": 0, "unlocktime": 0}],
            2: [{"apiname": "x", "achieved": 1, "unlocktime": 5}, {"apiname": "y", "achieved": 1, "unlocktime": 9}],
        }
        self.private = False
        self.fail_apps = set()

    async def get(self, api, url, params):
        endpoint = url.rstrip("/").split("/")[-2] if "api.steampowered" in url else "appdetails"
        self.calls.append((endpoint, dict(params)))
        app = params.get("appid") or params.get("gameid") or params.get("appids")
        if endpoint == "GetOwnedGames":
            if self.private:
                return {"response": {}}
            return {"response": {"game_count": len(self.owned), "games": self.owned}}
        if endpoint == "GetPlayerAchievements":
            if self.private:
                return {"playerstats": {"success": False, "error": "Profile is not public"}}
            if app in self.fail_apps:
                return None
            return {"playerstats": {"success": True, "achievements": self.player[app]}}
        if endpoint == "GetGameAchievements":
            return {"response": {"achievements": [
                {"internal_name": "y", "localized_name": f"Why ({params['language']})", "localized_desc": "d",
                 "icon": "y.jpg", "icon_gray": "y_bw.jpg", "hidden": True, "player_percent_unlocked": "12.5"},
                {"internal_name": "x", "localized_name": "Ex", "localized_desc": "", "icon": "x.jpg",
                 "icon_gray": "x_bw.jpg", "hidden": False, "player_percent_unlocked": "80"},
                {"internal_name": "old", "localized_name": "Old", "archived": True},
            ]}}
        if endpoint == "GetRecentlyPlayedGames":
            return {"response": {"games": [{"appid": 1, "name": "A"}, {"appid": 2, "name": "B"}]}}
        if endpoint == "appdetails":
            return {str(app): {"success": True, "data": {"name": "N", "header_image": "https://h/x.jpg"}}}
        return None

    def count(self, endpoint):
        return sum(1 for e, _ in self.calls if e == endpoint)


@pytest.fixture
def fake(monkeypatch):
    fake = FakeSteam()

    async def fake_get(self, url, params):
        return await fake.get(self, url, params)

    monkeypatch.setattr(steam_api.SteamAPI, "_get", fake_get)
    return fake


@pytest.fixture
def api(fake, tmp_path: Path):
    return steam_api.SteamAPI("k" * 32, "76561190000000000", tmp_path)


@pytest.fixture
def service(api, tmp_path: Path):
    return AchievementService(api, FileCacheService(tmp_path))


def run(coro):
    return asyncio.run(coro)
