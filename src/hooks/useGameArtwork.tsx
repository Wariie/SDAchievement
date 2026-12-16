// hooks/useGameArtwork.tsx
import { useState, useEffect } from "react";
import { getGameArtwork } from "../services/api";
import { GameArtwork } from "../models";
import { STEAM_CDN_URLS } from "../constants/steam";
import { logger } from "../utils/logger";

// One backend request per game per panel session: the banner, list rows and modals of the
// same game share the result instead of each re-reading and re-encoding the image file.
const MAX_CACHED = 30;
const artworkCache = new Map<number, Promise<GameArtwork | null>>();

const loadArtwork = (appId: number): Promise<GameArtwork | null> => {
  const cached = artworkCache.get(appId);
  if (cached) return cached;

  const request = getGameArtwork(appId).catch((error) => {
    logger.error("Failed to fetch game artwork:", error);
    artworkCache.delete(appId); // allow a retry later
    return null;
  });
  artworkCache.set(appId, request);
  // Data URLs can be large: keep only the most recent games
  if (artworkCache.size > MAX_CACHED) {
    artworkCache.delete(artworkCache.keys().next().value as number);
  }
  return request;
};

/**
 * Banner artwork for a game. Pass null as appId to skip loading (e.g. when the caller
 * already has a usable image URL).
 */
export const useGameArtwork = (appId: number | null) => {
  const [artwork, setArtwork] = useState<GameArtwork | null>(null);

  useEffect(() => {
    setArtwork(null);
    if (!appId) return;

    let cancelled = false;
    loadArtwork(appId).then((result) => {
      if (!cancelled) setArtwork(result);
    });
    return () => {
      cancelled = true;
    };
  }, [appId]);

  // Priority: local hero/grid > Store API header > caller's header_image > legacy Steam CDN
  // (the legacy CDN URL 404s for newer games, whose assets live under a hashed path)
  const getBestImage = (fallbackHeaderImage?: string): string | null =>
    artwork?.hero || artwork?.grid || artwork?.header || fallbackHeaderImage ||
    (appId ? STEAM_CDN_URLS.HEADER(appId) : null);

  return { artwork, getBestImage };
};
