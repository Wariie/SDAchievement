// Shared modal styles to reduce inline object recreation
export const modalStyles = {
  container: {
    padding: "0",
    margin: "-16px -16px 0 -16px"
  },

  heroImageBanner: {
    position: "relative" as const,
    height: "120px",
    background: "linear-gradient(135deg, #1e3c72 0%, #2a5298 100%)",
    borderRadius: "0",
    overflow: "hidden" as const,
    marginBottom: "16px"
  },
} as const;
