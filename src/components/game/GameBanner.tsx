// components/game/GameBanner.tsx
import { VFC } from "react";
import { Menu, MenuItem, showContextMenu } from "@decky/ui";
import { FaBullseye, FaEllipsisH, FaPlay } from "../../utils/icons";
import { IconButton } from "../common/IconButton";
import { GameBannerProps } from "../../models";
import { useGameArtwork } from "../../hooks/useGameArtwork";
import { NoGameDisplay } from "./NoGameDisplay";
import { GameInfoDisplay } from "./GameInfoDisplay";
import { TrackingControls } from "./TrackingControls";

export const GameBanner: VFC<GameBannerProps> = ({
  game,
  isLoading: _isLoading,
  onRefresh: _onRefresh,
  trackedGame,
  onSetTrackedGame,
  onClearTrackedGame,
  onSelectTrackedGame,
  onViewModeChange,
  viewMode = "current"
}) => {
  // Early return for no game
  if (!game) {
    return <NoGameDisplay 
      onSelectTracked={onSelectTrackedGame}
      onSetTrackedGame={onSetTrackedGame}
      onClearTrackedGame={onClearTrackedGame}
      trackedGame={trackedGame}
      viewMode={viewMode}
    />;
  }

  // Load artwork and prepare display data
  const { getBestImage } = useGameArtwork(game.app_id || null);

  return (
    <>
      {/* Game Banner */}
      <div style={{
        position: "relative",
        borderRadius: "8px",
        overflow: "hidden",
        marginBottom: "12px",
        minHeight: "80px",
        background: "linear-gradient(135deg, #1e3c72 0%, #2a5298 100%)"
      }}>
        {/* Background Image */}
        {(() => {
          const imageUrl = getBestImage(game.header_image);
          return imageUrl && (
            <img
              src={imageUrl}
              style={{
                width: "100%",
                height: "80px",
                objectFit: "cover",
                position: "absolute",
                top: 0,
                left: 0,
                opacity: 0.8
              }}
              alt=""
            />
          );
        })()}

        {/* Overlay */}
        <div style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          background: "linear-gradient(to right, rgba(0,0,0,0.7) 0%, rgba(0,0,0,0.3) 100%)"
        }} />

        {/* Top right: LIVE / TRACK switch (focusable, so the D-pad can reach it) */}
        {trackedGame && onViewModeChange && (
          <div style={{ position: "absolute", top: "8px", right: "8px", zIndex: 10 }}>
            <IconButton
              variant="overlay"
              style={{ padding: "2px", gap: 0 }}
              onClick={() => onViewModeChange(viewMode === "current" ? "tracked" : "current")}
            >
              {/* Current Mode Option */}
              <div
                style={{
                  padding: "6px 8px",
                  borderRadius: "12px",
                  backgroundColor: viewMode === "current" ? "rgba(76, 175, 80, 0.8)" : "transparent",
                  color: viewMode === "current" ? "white" : "rgba(255,255,255,0.6)",
                  transition: "all 0.3s ease",
                  display: "flex",
                  alignItems: "center",
                  gap: "4px",
                  fontSize: "10px",
                  fontWeight: "bold",
                  textShadow: viewMode === "current" ? "0 1px 2px rgba(0,0,0,0.5)" : "none"
                }}
              >
                <FaPlay style={{ fontSize: "8px" }} />
                <span>LIVE</span>
              </div>

              {/* Tracked Mode Option */}
              <div
                style={{
                  padding: "6px 8px",
                  borderRadius: "12px",
                  backgroundColor: viewMode === "tracked" ? "rgba(33, 150, 243, 0.8)" : "transparent",
                  color: viewMode === "tracked" ? "white" : "rgba(255,255,255,0.6)",
                  transition: "all 0.3s ease",
                  display: "flex",
                  alignItems: "center",
                  gap: "4px",
                  fontSize: "10px",
                  fontWeight: "bold",
                  textShadow: viewMode === "tracked" ? "0 1px 2px rgba(0,0,0,0.5)" : "none"
                }}
              >
                <FaBullseye style={{ fontSize: "8px" }} />
                <span>TRACK</span>
              </div>
            </IconButton>
          </div>
        )}

        {/* Bottom right: tracked game menu (change / clear) */}
        {viewMode === "tracked" && trackedGame && onSelectTrackedGame && onClearTrackedGame && (
          <div style={{ position: "absolute", bottom: "8px", right: "8px", zIndex: 10 }}>
            <IconButton
              variant="overlay"
              style={{ padding: "6px 10px" }}
              onClick={() => showContextMenu(
                <Menu label={trackedGame.name}>
                  <MenuItem onClick={onSelectTrackedGame}>Change tracked game</MenuItem>
                  <MenuItem tone="destructive" onClick={() => onClearTrackedGame()}>Clear tracked game</MenuItem>
                </Menu>
              )}
            >
              <FaEllipsisH style={{ fontSize: "12px" }} />
            </IconButton>
          </div>
        )}

        {/* Game Info */}
        <GameInfoDisplay 
          game={game}
          displayName={game.name}
        />
      </div>

      {/* Tracking Controls */}
      <TrackingControls 
        game={game}
        trackedGame={trackedGame}
        viewMode={viewMode}
        onSetTracked={onSetTrackedGame}
        onClearTracked={onClearTrackedGame}
        onSelectTracked={onSelectTrackedGame}
      />
    </>
  );
};