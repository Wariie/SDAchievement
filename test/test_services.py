import asyncio

import main
from conftest import run
from steam_api import PRIVATE_PROFILE_ERROR


def test_progress_counts_one_request_per_game(service, fake):
    progress = run(service.get_achievement_progress(force_refresh=True))

    assert progress["total_achievements"] == 4 and progress["unlocked_achievements"] == 3
    assert progress["games_with_achievements"] == 2 and progress["perfect_games_count"] == 1
    assert progress["perfect_games"][0]["header_image"] == "https://h/x.jpg"
    # app 3 has no community stats and is skipped; schema/metadata endpoints are not needed
    assert fake.count("GetPlayerAchievements") == 2 and fake.count("GetGameAchievements") == 0
    assert service.progress_status == {"running": False, "done": 2, "total": 2}


def test_cached_progress_makes_no_requests(service, fake):
    run(service.get_achievement_progress(force_refresh=True))
    fake.calls.clear()
    assert run(service.get_achievement_progress())["total_achievements"] == 4
    assert fake.calls == []  # saved progress + cached owned games


def test_concurrent_refreshes_share_one_calculation(service, fake):
    async def both():
        return await asyncio.gather(
            service.get_achievement_progress(force_refresh=True),
            service.get_achievement_progress(force_refresh=True),
        )

    first, second = run(both())
    assert first == second and fake.count("GetOwnedGames") == 1


def test_transient_failures_are_retried(service, fake, monkeypatch):
    monkeypatch.setitem(main.DEFAULTS, "GAME_COUNT_TOLERANCE", 5)
    import services.achievement as achievement
    monkeypatch.setitem(achievement.DELAYS, "RATE_LIMIT", 0)
    fake.fail_apps = {2}
    progress = run(service.get_achievement_progress(force_refresh=True))
    assert progress["games_with_achievements"] == 1
    assert fake.count("GetPlayerAchievements") == 3  # 2 games + 1 retry


def test_private_profile_returns_explanation(service, fake):
    fake.private = True
    progress = run(service.get_achievement_progress(force_refresh=True))
    assert PRIVATE_PROFILE_ERROR in progress["error"]


def test_recently_played_games_have_counts(service, fake):
    games = run(service.get_recently_played_games(5))
    assert [g["achievement_percentage"] for g in games] == [50.0, 100.0]
    assert all(g["header_image"] for g in games)


def test_validate_app_id():
    assert main._validate_app_id(620) == 620
    assert main._validate_app_id("620") == 620
    assert main._validate_app_id(" 620 ") == 620  # surrounding whitespace is trimmed
    for bad in (None, True, 0, -1, "../620", "6 20", "6e2", 1.5, "abc"):
        assert main._validate_app_id(bad) is None, bad


def _plugin():
    plugin = main.Plugin()
    run(plugin._main())
    return plugin


def test_plugin_settings_roundtrip():
    plugin = _plugin()
    assert run(plugin.set_refresh_interval(30)) and not run(plugin.set_refresh_interval(1))
    assert run(plugin.set_tracked_game(10, "G"))
    assert run(plugin.load_settings())["tracked_game"]["app_id"] == 10
    assert run(plugin.clear_tracked_game())
    assert run(plugin.load_settings())["tracked_game"] is None
    assert "steam_api_key" not in run(plugin.load_settings())
    assert run(plugin.get_game_artwork("../x")) == {"hero": None, "grid": None, "header": None}


def test_leftover_test_game_is_dropped_on_startup():
    plugin = _plugin()
    run(plugin.settings_service.update(test_app_id=620))
    plugin = _plugin()
    assert "test_app_id" not in plugin.settings_service.settings


def test_language_survives_api_recreation(fake):
    plugin = _plugin()
    assert run(plugin.set_language("french")) and not run(plugin.set_language("../x"))
    run(plugin.settings_service.update(steam_api_key="k" * 32, steam_user_id="76561190000000000"))
    run(plugin._reinitialize_api())
    assert plugin.api.language == "french"
    run(plugin._close_api())


def test_validate_api_key_needs_user_id():
    plugin = _plugin()
    run(plugin.settings_service.update(steam_user_id=None))
    assert run(plugin.validate_api_key("k" * 32))["status"] == "unreachable"
