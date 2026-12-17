// components/game/TrackingControls.tsx
import { VFC } from "react";
import { PanelSection, PanelSectionRow, ButtonItem } from "@decky/ui";
import { FaEye, FaPlus } from "../../utils/icons";
import { GameInfo, TrackedGame } from "../../models";

interface TrackingControlsProps {
  game: GameInfo | null;
  trackedGame?: TrackedGame | null;
  viewMode: "current" | "tracked";
  onSetTracked?: (game: TrackedGame) => Promise<void>;
  onClearTracked?: () => Promise<void>;
  onSelectTracked?: () => void;
}

export const TrackingControls: VFC<TrackingControlsProps> = ({
  game,
  trackedGame,
  viewMode,
  onSetTracked,
  onClearTracked,
  onSelectTracked
}) => {
  // No controls if missing required props
  if (!onSetTracked || !onClearTracked || !onSelectTracked) return null;

  // No game - show select option
  if (!game) {
    return (
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onSelectTracked}>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <FaEye style={{ fontSize: "14px" }} />
              {viewMode === "current" ? "Track a Game" : "Select Game to Track"}
            </div>
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    );
  }

  // Tracked game: change / clear live in the banner's menu
  if (viewMode !== "current" || trackedGame) return null;

  return (
    <PanelSection>
      {/* Current game - offer to track */}
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          onClick={() => onSetTracked({ app_id: game.app_id, name: game.name })}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "8px", fontSize: "14px" }}>
            <FaPlus style={{ fontSize: "12px" }} />
            Track This Game
          </div>
        </ButtonItem>
      </PanelSectionRow>

    </PanelSection>
  );
};