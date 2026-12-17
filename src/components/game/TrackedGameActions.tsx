// components/game/TrackedGameActions.tsx
import { VFC, CSSProperties } from "react";
import { DialogButton, Focusable } from "@decky/ui";
import { FaGamepad, FaTimes } from "../../utils/icons";
import { logger } from "../../utils/logger";

interface TrackedGameActionsProps {
  onChange: () => void;
  onClear: () => Promise<void>;
}

const buttonStyle: CSSProperties = {
  flex: 1,
  minWidth: 0,
  padding: "8px 4px",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  gap: "6px",
  fontSize: "13px"
};

/** "Change" and "Clear" for the tracked game, side by side on one row */
export const TrackedGameActions: VFC<TrackedGameActionsProps> = ({ onChange, onClear }) => (
  <Focusable flow-children="horizontal" style={{ display: "flex", gap: "8px", width: "100%" }}>
    <DialogButton style={buttonStyle} onClick={onChange}>
      <FaGamepad style={{ fontSize: "12px", flexShrink: 0 }} />
      Change
    </DialogButton>
    <DialogButton
      style={buttonStyle}
      onClick={async () => {
        try {
          await onClear();
        } catch (error) {
          logger.error("Failed to clear tracked game:", error);
        }
      }}
    >
      <FaTimes style={{ fontSize: "12px", flexShrink: 0 }} />
      Clear
    </DialogButton>
  </Focusable>
);
