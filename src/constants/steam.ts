// constants/steam.ts

/**
 * Steam CDN URL templates for game artwork
 */
export const STEAM_CDN_URLS = {
  HEADER: (appId: number) => `https://cdn.akamai.steamstatic.com/steam/apps/${appId}/header.jpg`,
  GRID: (appId: number) => `https://cdn.akamai.steamstatic.com/steam/apps/${appId}/library_600x900.jpg`,
  ICON: (appId: number) => `https://cdn.akamai.steamstatic.com/steam/apps/${appId}/icon.jpg`,
  LOGO: (appId: number) => `https://cdn.akamai.steamstatic.com/steam/apps/${appId}/logo.png`
};

/**
 * Achievement icon URLs from GetSchemaForGame point at legacy hosts
 * (steamcdn-a.akamaihd.net / cdn.*.steamstatic.com .../steamcommunity/public/images/apps/...).
 * Icons of newer games only exist on the community_assets host and 404 on the legacy ones;
 * community_assets serves older games too, so always rewrite to it.
 */
const LEGACY_ACHIEVEMENT_ICON_RE = /^https?:\/\/[^/]+\/steamcommunity\/public\/images\/apps\/(\d+\/[^?#]+)/i;

export const achievementIconUrl = (url?: string | null): string | undefined => {
  if (!url) return undefined;
  const match = LEGACY_ACHIEVEMENT_ICON_RE.exec(url);
  return match ? `https://shared.akamai.steamstatic.com/community_assets/images/apps/${match[1]}` : url;
};

/**
 * Small game icon from its icon hash (GetOwnedGames / GetRecentlyPlayedGames img_icon_url).
 * The legacy media.steampowered.com host 404s for newer games; community_assets serves all.
 */
export const gameIconUrl = (appId: number, iconHash?: string | null): string | undefined =>
  iconHash && /^[0-9a-f]+$/i.test(iconHash)
    ? `https://shared.akamai.steamstatic.com/community_assets/images/apps/${appId}/${iconHash}.jpg`
    : undefined;

/**
 * Default limits and counts for Steam API calls
 */
export const STEAM_API_DEFAULTS = {
  RECENT_ACHIEVEMENTS_LIMIT: 15,        // More recent achievements for better overview
  RECENT_GAMES_COUNT: 25,               // Match UI count - get what we show
  RECENT_GAMES_UI_COUNT: 25,            // Show more games in UI (better for users with many games)
  PROGRESS_TRANSITION_DURATION: 0.2,    // Faster transitions for snappier UI
  
  // Progress calculation polling settings  
  PROGRESS_POLL_MAX_ATTEMPTS: 15,       // Reasonable attempts for responsiveness
  PROGRESS_POLL_DELAY: 1200             // Faster polling for better responsiveness
};

/**
 * Rarity filter thresholds (percentages)
 */
export const ACHIEVEMENT_RARITY = {
  ALL: 0,
  VERY_RARE: 1,
  RARE: 5,
  UNCOMMON: 10,
  COMMON: 25
};