// components/common/ProgressDisplay.tsx
import { VFC, memo } from "react";
import { ProgressDisplayProps } from "../../models";
import { calculateProgress, formatProgressText } from "../../services/formatters";
import { STEAM_API_DEFAULTS } from "../../constants/steam";

// Self-drawn bar instead of Steam's ProgressBar / ProgressBarWithInfo: both inherit Steam's
// Field/row layout rules inside a PanelSectionRow, which offset the bar to the right
// (it started at roughly half the column width on the Deck).
export const ProgressDisplay: VFC<ProgressDisplayProps> = memo(({
  unlocked,
  total,
  showPercentage = false
}) => {
  const progress = Math.min(100, Math.max(0, Number(calculateProgress(unlocked, total)) || 0));
  const remaining = Math.max(0, (Number(total) || 0) - (Number(unlocked) || 0));

  return (
    <div style={{ width: "100%", boxSizing: "border-box", padding: 0, margin: 0 }}>
      <div style={{ fontSize: "13px", marginBottom: "6px" }}>
        {formatProgressText(unlocked, total, showPercentage)}
      </div>

      <div
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
        style={{
          width: "100%",
          height: "8px",
          borderRadius: "4px",
          backgroundColor: "rgba(255, 255, 255, 0.15)",
          overflow: "hidden"
        }}
      >
        <div style={{
          width: `${progress}%`,
          height: "100%",
          borderRadius: "4px",
          background: "linear-gradient(90deg, #1a9fff, #00ccff)",
          transition: `width ${STEAM_API_DEFAULTS.PROGRESS_TRANSITION_DURATION}s ease-out`
        }} />
      </div>

      <div style={{
        display: "flex",
        justifyContent: "space-between",
        fontSize: "12px",
        marginTop: "4px"
      }}>
        <span>{progress}% complete</span>
        <span>{remaining} remaining</span>
      </div>
    </div>
  );
});
