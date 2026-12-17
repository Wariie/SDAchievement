import asyncio

import steam_api
from conftest import run
from steam_api import PRIVATE_PROFILE_ERROR, achievement_icon_url, redact_secrets


def test_redact_secrets_masks_key():
    text = "GET https://api.steampowered.com/x?key=ABCDEF0123&steamid=1 failed"
    assert "ABCDEF0123" not in redact_secrets(text)
    assert "key=***" in redact_secrets(text)


def test_achievement_icon_url_normalizes_legacy_and_bare_names():
    legacy = "https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps/620/abc.jpg"
    assert achievement_icon_url(620, legacy) == f"{steam_api.ACHIEVEMENT_ICON_BASE}/620/abc.jpg"
    assert achievement_icon_url(620, "abc.jpg") == f"{steam_api.ACHIEVEMENT_ICON_BASE}/620/abc.jpg"
    assert achievement_icon_url(620, "../../etc/passwd x") == ""
    assert achievement_icon_url(620, "") == ""


def test_detail_view_merges_metadata_in_two_requests(api, fake):
    result = run(api.get_player_achievements(1))

    assert fake.count("GetPlayerAchievements") == 1 and fake.count("GetGameAchievements") == 1
    assert fake.count("GetSchemaForGame") == 0
    # metadata order, archived entry unknown to the player dropped
    assert [a["api_name"] for a in result["achievements"]] == ["y", "x"]
    y = result["achievements"][0]
    assert y["hidden"] and y["global_percent"] == 12.5 and not y["unlocked"]
    assert y["icon"].endswith("/1/y.jpg")
    assert result["total"] == 2 and result["unlocked"] == 1 and result["percentage"] == 50.0


def test_language_is_sent_and_invalidates_cache(api, fake):
    assert api.set_language("french")
    assert not api.set_language("klingon") and api.language == "french"

    result = run(api.get_player_achievements(1))
    assert result["achievements"][0]["display_name"] == "Why (french)"
    params = {e: p for e, p in fake.calls}
    assert params["GetPlayerAchievements"]["l"] == "french"
    assert params["GetGameAchievements"]["language"] == "french"

    api.set_language("german")
    assert run(api.get_player_achievements(1))["achievements"][0]["display_name"] == "Why (german)"


def test_counts_use_a_single_request(api, fake):
    counts = run(api.get_achievement_counts(2))
    assert counts == {"app_id": 2, "total": 2, "unlocked": 2}
    assert fake.count("GetPlayerAchievements") == 1 and fake.count("GetGameAchievements") == 0


def test_owned_games_cached_and_private_profile_detected(api, fake):
    run(api.get_owned_games())
    run(api.get_owned_games())
    assert fake.count("GetOwnedGames") == 1

    fake.private = True
    result = run(api.get_owned_games(force=True))
    assert result["private"] and result["error"] == PRIVATE_PROFILE_ERROR
    player = run(api.get_player_achievements_raw(1))
    assert player["private"] and player["error"] == PRIVATE_PROFILE_ERROR


def test_recent_achievements_sorted_newest_first(api, fake):
    recent = run(api.get_recent_achievements(10))
    assert [a["unlock_time"] for a in recent] == [9, 5, 5]


class _FakeResponse:
    def __init__(self, status, body):
        self.status, self._body = status, body

    async def json(self, content_type=None):
        return self._body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class _FakeSession:
    closed = False

    def __init__(self, response):
        self._response = response

    def get(self, url, params=None):
        if isinstance(self._response, Exception):
            raise self._response
        return self._response

    async def close(self):
        pass


def _check_key_with(api, response):
    api.session = _FakeSession(response)
    return run(api.check_key())


def test_check_key_statuses(api):
    assert _check_key_with(api, _FakeResponse(401, None))["status"] == "invalid"
    assert _check_key_with(api, _FakeResponse(403, None))["status"] == "invalid"
    assert _check_key_with(api, _FakeResponse(500, None))["status"] == "unreachable"
    assert _check_key_with(api, _FakeResponse(200, {"response": {}}))["status"] == "private"
    valid = _check_key_with(api, _FakeResponse(200, {"response": {"game_count": 3, "games": []}}))
    assert valid == {"status": "valid", "game_count": 3}
    down = _check_key_with(api, OSError("boom https://x?key=SECRETKEY"))
    assert down["status"] == "unreachable" and "SECRETKEY" not in down["message"]


def test_ttl_cache_expiry_and_lru():
    from ttl_cache import TTLCache

    now = [0.0]
    cache = TTLCache(maxsize=2, ttl=10, timer=lambda: now[0])
    cache["a"], cache["b"] = 1, 2
    assert cache.get("a") == 1           # refreshes recency of "a"
    cache["c"] = 3                       # evicts least recently used: "b"
    assert "b" not in cache and cache.get("a") == 1
    now[0] = 11
    assert cache.get("a") is None and len(cache) == 0


def test_semaphore_limits_concurrency(api, fake, monkeypatch):
    active, peak = 0, 0

    async def slow_get(self, url, params):
        nonlocal active, peak
        async with self._request_semaphore:
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
        return None

    monkeypatch.setattr(steam_api.SteamAPI, "_get", slow_get)

    async def many():
        await asyncio.gather(*(api._get("u", {}) for _ in range(20)))

    run(many())
    assert peak <= steam_api.CONCURRENCY["MAX_API_REQUESTS"]
