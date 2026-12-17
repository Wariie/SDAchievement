// services/api.ts
import { callable } from "@decky/api";
import {
  ApiKeyCheck,
  ProgressStatus,
  GameArtwork,
  GameInfo,
  PluginSettings
} from "../models";

// Python backend callable functions

// Game Detection
// app_id: running app reported by the Steam UI (optional hint; the backend probes otherwise)
export const getCurrentGame = callable<[app_id?: number], GameInfo | null>("get_current_game");
export const getAchievements = callable<[app_id: number], any>("get_achievements");
export const getRecentAchievements = callable<[limit: number], any[]>("get_recent_achievements");
export const getRecentlyPlayedGames = callable<[count: number], GameInfo[]>("get_recently_played_games");
export const getInstalledGames = callable<[], GameInfo[]>("get_installed_games");
export const getUserGames = callable<[], GameInfo[]>("get_user_games");
export const getGameArtwork = callable<[app_id: number], GameArtwork>("get_game_artwork");

// Settings Management  
export const loadSettings = callable<[], PluginSettings>("load_settings");
export const refreshCache = callable<[app_id?: number], boolean>("refresh_cache");
export const reloadSettings = callable<[], PluginSettings>("reload_settings");
export const saveRefreshIntervalBackend = callable<[interval: number], boolean>("set_refresh_interval");
export const saveAutoRefreshBackend = callable<[enabled: boolean], boolean>("set_auto_refresh");
export const setTrackedGame = callable<[app_id: number, name: string], boolean>("set_tracked_game");
export const clearTrackedGame = callable<[], boolean>("clear_tracked_game");
export const setSteamApiKey = callable<[api_key: string], boolean>("set_steam_api_key");
export const setSteamUserId = callable<[user_id: string], boolean>("set_steam_user_id");

export const isDesktopMode = callable<[], boolean>("is_desktop_mode");

// Steam client language (e.g. "french") for achievement names and descriptions
export const setLanguage = callable<[language: string], boolean>("set_language");
export const validateApiKey = callable<[api_key: string], ApiKeyCheck>("validate_api_key");
export const checkApiStatus = callable<[], ApiKeyCheck>("check_api_status");
export const getProgressStatus = callable<[], ProgressStatus>("get_progress_status");

// Achievement Progress
export const getAchievementProgress = callable<[force_refresh?: boolean], any>("get_achievement_progress");

