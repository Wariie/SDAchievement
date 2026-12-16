// components/common/ProgressDisplay.tsx
import { VFC, memo } from "react";
import { ProgressBar } from "@decky/ui";
import { ProgressDisplayProps } from "../../models";
import { calculateProgress, formatProgressText } from "../../services/formatters";
import { STEAM_API_DEFAULTS } from "../../constants/steam";

// Uses the bare ProgressBar rather than ProgressBarWithInfo: the latter is wrapped in Steam's
// Field row, which applies its own label column / indent and shifts the bar to the right.
export const ProgressDisplay: VFC<ProgressDisplayProps> = memo(({
  unlocked,
  total,
  showPercentage = false
}) => {
  const progress = calculateProgress(unlocked, total);
  const remaining = Math.max(0, (Number(total) || 0) - (Number(unlocked) || 0));

  return (
    <div style={{ width: "100%", boxSizing: "border-box" }}>
      <div style={{ fontSize: "13px", marginBottom: "6px" }}>
        {formatProgressText(unlocked, total, showPercentage)}
      </div>

      <ProgressBar
        nProgress={progress}
        nTransitionSec={STEAM_API_DEFAULTS.PROGRESS_TRANSITION_DURATION}
      />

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
