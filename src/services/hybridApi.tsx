// services/hybridApi.tsx
import { Router } from "@decky/ui";
import { GameInfo, AchievementData, RecentAchievement, OverallProgress } from "../models";
import * as pythonApi from "./api";
import { steamClientAPI } from "../utils/steam_client";
import { STEAM_API_DEFAULTS } from "../constants/steam";
import { logger } from "../utils/logger";

const CLIENT_TIMEOUT_MS = 3000;

const withTimeout = <T,>(promise: Promise<T>, ms: number): Promise<T | null> =>
  Promise.race([
    promise.catch(() => null),
    new Promise<null>((resolve) => setTimeout(() => resolve(null), ms))
  ]);

/** Backend data with the Steam client's (up to date) unlock state applied */
export const mergeClientUnlocks = (backend: AchievementData, client: AchievementData): AchievementData => {
  const clientById = new Map(client.achievements.map((a) => [a.api_name, a]));
  const achievements = backend.achievements.map((a) => {
    const fromClient = clientById.get(a.api_name);
    if (!fromClient) return a;
    return {
      ...a,
      unlocked: fromClient.unlocked,
      unlock_time: fromClient.unlocked ? (fromClient.unlock_time || a.unlock_time) : null
    };
  });
  const unlocked = achievements.filter((a) => a.unlocked).length;
  const total = achievements.length;
  return {
    ...backend,
    achievements,
    unlocked,
    total,
    percentage: total > 0 ? Math.round((unlocked / total) * 10000) / 100 : 0
  };
};

export class HybridSteamAPI {

  /**
   * Get current game
   */
  async getCurrentGame(): Promise<GameInfo | null> {
    // The Steam UI knows the running app instantly; the backend only probes files/processes without it
    let runningAppId: number | undefined;
    try {
      const appId = Number(Router.MainRunningApp?.appid);
      runningAppId = Number.isInteger(appId) && appId > 0 ? appId : undefined;
    } catch (error) {
      logger.debug('Router.MainRunningApp unavailable:', error);
    }
    return await pythonApi.getCurrentGame(runningAppId);
  }

  /**
   * Get achievements. The backend (Steam Web API) and the Steam client are asked in parallel:
   * the Web API reports unlocks 5-15 minutes late, the client knows them immediately, so the
   * client's unlock state wins while the backend supplies icons, global % and hidden flags.
   * Without backend data (no API key, private profile, offline) the client data is used alone.
   */
  async getAchievements(appId?: number): Promise<AchievementData> {
    const targetAppId = appId || (await this.getCurrentGame())?.app_id;

    if (!targetAppId) {
      return { error: "No game running and no app ID provided" } as AchievementData;
    }

    const [backend, client] = await Promise.all([
      pythonApi.getAchievements(targetAppId).catch((error: unknown) => {
        logger.warn('Python backend getAchievements failed:', error);
        return null;
      }) as Promise<AchievementData | null>,
      withTimeout(steamClientAPI.getMyAchievementsForApp(targetAppId), CLIENT_TIMEOUT_MS)
    ]);

    if (backend && !backend.error) {
      return client ? mergeClientUnlocks(backend, client) : backend;
    }
    if (client) {
      return client;
    }
    // Keep the backend's explanation (e.g. private profile) when there is one
    return backend?.error ? backend : { error: "Achievement data not available" } as AchievementData;
  }

  /**
   * Tracked game - Always use Python backend
   */
  async setTrackedGame(appId: number, name: string): Promise<boolean> {
    return await pythonApi.setTrackedGame(appId, name);
  }

  async clearTrackedGame(): Promise<boolean> {
    return await pythonApi.clearTrackedGame();
  }

  /**
   * Get games list - Use full library if API key available, otherwise installed games (with caching)
   */
  async getGames(): Promise<GameInfo[]> {

    // Try to get full user library first (requires Steam API key)
    try {
      const userGames = await pythonApi.getUserGames();
      if (userGames?.length > 0) {
        return userGames;
      }
    } catch (error) {
      logger.warn('Failed to get user games (likely no API key), falling back to installed games:', error);
    }

    // Fallback to installed games (local scanning)
    try {
      const installedGames = await pythonApi.getInstalledGames();
      return installedGames;
    } catch (error) {
      logger.error('Failed to get any games:', error);
      return [];
    }
  }

  /**
   * Get recent achievements - Use Python backend (faster and more reliable)
   * Note: Steam API has 5-15 minute delay for new achievements
   */
  async getRecentAchievements(limit: number = STEAM_API_DEFAULTS.RECENT_ACHIEVEMENTS_LIMIT, forceRefresh: boolean = false): Promise<RecentAchievement[]> {
    if (forceRefresh) {
      logger.info('Force refreshing recent achievements');
    }

    // Use Python backend (faster and more reliable)
    logger.info('Using Python backend for recent achievements');
    try {
      // The backend already returns RecentAchievement-shaped objects
      return (await pythonApi.getRecentAchievements(limit)) ?? [];
    } catch (error) {
      logger.warn('Python backend getRecentAchievements failed:', error);
    }

    // Return empty data when Python fails
    return [];
  }

  /**
   * Get recently played games - Use Python backend (faster and more reliable)
   */
  async getRecentlyPlayedGames(count: number = STEAM_API_DEFAULTS.RECENT_GAMES_COUNT): Promise<GameInfo[]> {
    // Use Python backend (faster and more reliable)
    logger.info('Using Python backend for recently played games');
    try {
      const pythonResult = await pythonApi.getRecentlyPlayedGames(count);

      if (pythonResult?.length > 0) {
        return pythonResult;
      }
    } catch (error) {
      logger.warn('Python backend getRecentlyPlayedGames failed:', error);
    }

    // No data available
    return [];
  }

  /**
   * Get overall achievement progress - Use Python backend with caching and fast processing
   */
  async getAchievementProgress(forceRefresh: boolean = false): Promise<OverallProgress> {
    logger.info('Using Python backend for overall progress calculation');
    let error: string | undefined;
    try {
      const pythonResult = await pythonApi.getAchievementProgress(forceRefresh);

      // Pass backend errors through so callers can poll on "in progress" and show real failures
      error = pythonResult?.error;
      if (pythonResult && !pythonResult.error) {
        return {
          total_games: pythonResult.total_games || 0,
          games_with_achievements: pythonResult.games_with_achievements || 0,
          total_achievements: pythonResult.total_achievements || 0,
          unlocked_achievements: pythonResult.unlocked_achievements || 0,
          average_completion: pythonResult.average_completion || 0,
          perfect_games: pythonResult.perfect_games || [],
          perfect_games_count: pythonResult.perfect_games_count || 0
        };
      }
    } catch (err) {
      logger.warn('Python backend getAchievementProgress failed:', err);
      throw err;
    }

    // Return empty progress data with the backend error
    return {
      total_games: 0,
      games_with_achievements: 0,
      total_achievements: 0,
      unlocked_achievements: 0,
      average_completion: 0,
      perfect_games: [],
      perfect_games_count: 0,
      error: error || "No progress data returned"
    };
  }

  /**
   * Check if running in Desktop Mode
   */
  async isDesktopMode(): Promise<boolean> {
    return await pythonApi.isDesktopMode();
  }

  /**
   * Refresh achievement cache
   */
  async refreshCache(appId?: number): Promise<boolean> {
    // Backend handles all caching - just call backend refresh
    return await pythonApi.refreshCache(appId);
  }
}

// Export singleton instance
export const hybridAPI = new HybridSteamAPI();