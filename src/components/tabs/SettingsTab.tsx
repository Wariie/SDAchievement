// components/tabs/SettingsTab.tsx
import { VFC, useCallback } from "react";
import {
  PanelSection,
  PanelSectionRow,
  ButtonItem,
  ToggleField,
  DropdownItem,
  showModal
} from "@decky/ui";
import { FaKey, FaEye, FaGamepad, FaCheck, FaTimes, FaTools } from "../../utils/icons";
import { toaster } from "@decky/api";
import { UseSettingsReturn } from "../../hooks/useSettings";
import { GameSelectionModal } from "../game/GameSelectionModal";
import { TrackedGameActions } from "../game/TrackedGameActions";
import { ApiKeyModal } from "../modals/ApiKeyModal";
import { TroubleshootingModal } from "../modals/TroubleshootingModal";
import { GameInfo, TrackedGame } from "../../models";

interface SettingsTabModalProps {
  settings: UseSettingsReturn;
  games: GameInfo[];
  trackedGame: TrackedGame | null;
  onFullRefresh?: () => Promise<void>;
  onForceRefreshRecent?: () => Promise<void>;
  onSetTrackedGame: (game: TrackedGame) => Promise<void>;
  onClearTrackedGame: () => Promise<void>;
}

const REFRESH_INTERVALS = [
  { data: 30, label: "30 seconds" },
  { data: 60, label: "1 minute" },
  { data: 120, label: "2 minutes" },
  { data: 300, label: "5 minutes" }
];

const rowContent = { display: "flex", alignItems: "center", gap: "10px", textAlign: "left" as const };

export const SettingsTabModal: VFC<SettingsTabModalProps> = ({
  settings,
  games,
  trackedGame,
  onFullRefresh,
  onSetTrackedGame,
  onClearTrackedGame
}) => {

  const handleOpenApiKeyModal = useCallback(() => {
    const modal = showModal(
      <ApiKeyModal
        currentApiKey={settings.steamApiKey}
        onSave={async (apiKey: string) => {
          const success = await settings.saveApiKey(apiKey);
          if (success && onFullRefresh) {
            await onFullRefresh();
          }
          return success;
        }}
        closeModal={() => modal.Close()}
      />
    );
  }, [settings.steamApiKey, settings.saveApiKey, onFullRefresh]);

  const handleOpenTroubleshooting = useCallback(() => {
    const modal = showModal(
      <TroubleshootingModal
        settings={settings}
        onFullRefresh={onFullRefresh}
        closeModal={() => modal.Close()}
      />
    );
  }, [settings, onFullRefresh]);

  const handleSelectTrackedGame = useCallback(() => {
    if (!games?.length) {
      toaster.toast({
        title: "No Games Available",
        body: "Please visit the Overall tab first to load your games library.",
        critical: true
      });
      return;
    }

    const modal = showModal(
      <GameSelectionModal
        games={games}
        onSelect={async (game) => {
          await onSetTrackedGame({ app_id: game.app_id, name: game.name });
          modal.Close();
        }}
        closeModal={() => modal.Close()}
      />
    );
  }, [games, onSetTrackedGame]);

  return (
    <div style={{ padding: "0", margin: "0" }}>
      {/* Steam API: status and configuration in one row */}
      <PanelSection title="Steam API">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={handleOpenApiKeyModal}>
            <div style={rowContent}>
              <FaKey style={{ fontSize: "16px", color: "#4a9eff", flexShrink: 0 }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontSize: "14px", fontWeight: "bold" }}>API Key</div>
                <div style={{ fontSize: "12px", opacity: 0.7 }}>
                  {settings.apiKeySet ? "Configured - tap to update" : "Required for most features - tap to set up"}
                </div>
              </div>
              {settings.apiKeySet
                ? <FaCheck style={{ color: "#4CAF50", fontSize: "14px", flexShrink: 0 }} />
                : <FaTimes style={{ color: "#F44336", fontSize: "14px", flexShrink: 0 }} />}
            </div>
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      {/* Auto Refresh */}
      <PanelSection title="Auto Refresh">
        <PanelSectionRow>
          <ToggleField
            label="Auto-refresh achievements"
            description="Update automatically while viewing the current game"
            checked={settings.autoRefresh}
            onChange={(enabled) => settings.saveAutoRefresh(enabled)}
          />
        </PanelSectionRow>
        {settings.autoRefresh && (
          <PanelSectionRow>
            <DropdownItem
              label="Interval"
              menuLabel="Refresh Interval"
              rgOptions={REFRESH_INTERVALS}
              selectedOption={settings.refreshInterval}
              onChange={(option) => settings.saveRefreshInterval(option.data)}
            />
          </PanelSectionRow>
        )}
      </PanelSection>

      {/* Tracked Game */}
      <PanelSection title="Tracked Game">
        {trackedGame ? (
          <>
            <PanelSectionRow>
              <div style={{ ...rowContent, gap: "8px", fontSize: "14px", padding: "4px 0" }}>
                <FaEye style={{ color: "#4a9eff", fontSize: "14px", flexShrink: 0 }} />
                <span style={{ fontWeight: "bold", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {trackedGame.name}
                </span>
              </div>
            </PanelSectionRow>
            <PanelSectionRow>
              <TrackedGameActions onChange={handleSelectTrackedGame} onClear={onClearTrackedGame} />
            </PanelSectionRow>
          </>
        ) : (
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              description="Follow a game's achievements even when it isn't running"
              onClick={handleSelectTrackedGame}
            >
              <div style={{ ...rowContent, gap: "8px", fontSize: "14px" }}>
                <FaGamepad style={{ fontSize: "14px" }} />
                Select Tracked Game
              </div>
            </ButtonItem>
          </PanelSectionRow>
        )}
      </PanelSection>

      {/* Troubleshooting (reload, refresh and reset all live in the modal) */}
      <PanelSection title="Troubleshooting">
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={handleOpenTroubleshooting}>
            <div style={rowContent}>
              <FaTools style={{ fontSize: "16px", color: "#4a9eff", flexShrink: 0 }} />
              <div style={{ fontSize: "14px", fontWeight: "bold" }}>Troubleshooting Tools</div>
            </div>
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
};
