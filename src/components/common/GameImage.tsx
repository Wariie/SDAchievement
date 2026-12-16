import React, { useState } from "react";
import { useGameArtwork } from "../../hooks/useGameArtwork";

interface GameImageProps {
  appId: number;
  headerImage?: string;
  alt?: string;
  style?: React.CSSProperties;
  fallbackIcon?: React.ReactNode;
  onLoad?: () => void;
  onError?: () => void;
}

/**
 * Small game thumbnail. Uses the Store header URL when the caller has one (a light, browser-cached
 * image) and only asks the backend for local artwork if that is missing or fails to load.
 */
export const GameImage: React.VFC<GameImageProps> = ({
  appId,
  headerImage,
  alt = "",
  style,
  fallbackIcon,
  onLoad,
  onError
}) => {
  const [headerFailed, setHeaderFailed] = useState(false);
  const [hasError, setHasError] = useState(false);
  const useHeader = !!headerImage && !headerFailed;
  const { artwork, getBestImage } = useGameArtwork(useHeader ? null : appId);

  // Without a header URL, wait for the backend answer (artwork stays null while loading)
  const imageSrc = hasError ? null : useHeader ? headerImage : artwork ? getBestImage() : null;

  const handleError = () => {
    if (useHeader) {
      setHeaderFailed(true);
      return;
    }
    setHasError(true);
    onError?.();
  };

  if (!imageSrc) {
    return fallbackIcon ? <div style={style}>{fallbackIcon}</div> : null;
  }

  return (
    <img
      key={imageSrc}
      src={imageSrc}
      alt={alt}
      style={style}
      onLoad={onLoad}
      onError={handleError}
    />
  );
};
