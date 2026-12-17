// components/common/IconButton.tsx
import { VFC, ReactNode, CSSProperties } from "react";
import { DialogButton } from "@decky/ui";

// DialogButton keeps controller (D-pad) focus and A-button activation working.
// Its own background is replaced, so the focus state is drawn here: Steam marks the
// gamepad-focused element with `gpfocus`.
const STYLES = `
.sda-icon-btn {
  min-width: 0 !important;
  width: auto !important;
  border-radius: 14px !important;
  line-height: 1;
  transition: background-color 0.15s ease, box-shadow 0.15s ease;
}
.sda-icon-btn.overlay {
  background: rgba(0, 0, 0, 0.45) !important;
  border: 1px solid rgba(255, 255, 255, 0.25) !important;
  color: white !important;
}
.sda-icon-btn.plain {
  background: transparent !important;
  border: 1px solid transparent !important;
}
.sda-icon-btn.gpfocus, .sda-icon-btn:focus-visible, .sda-icon-btn:hover {
  box-shadow: 0 0 0 2px #fff;
  border-color: #fff !important;
}
.sda-icon-btn.plain.gpfocus, .sda-icon-btn.plain:hover {
  background: rgba(255, 255, 255, 0.15) !important;
}
`;

interface IconButtonProps {
  onClick: () => void;
  children: ReactNode;
  /** overlay: dark pill for use on top of artwork; plain: transparent, for section headers */
  variant?: "overlay" | "plain";
  style?: CSSProperties;
}

// Layout defaults are inline so callers can override them through `style`
const BASE_STYLE: CSSProperties = {
  padding: "4px 8px",
  display: "inline-flex",
  alignItems: "center",
  justifyContent: "center",
  gap: "4px"
};

export const IconButton: VFC<IconButtonProps> = ({ onClick, children, variant = "plain", style }) => (
  <>
    <style>{STYLES}</style>
    <DialogButton className={`sda-icon-btn ${variant}`} style={{ ...BASE_STYLE, ...style }} onClick={() => onClick()}>
      {children}
    </DialogButton>
  </>
);
