import withNuxt from "./.nuxt/eslint.config.mjs";

// Lint intents of ADR-002 §2.1. The third one, restricting GraphQL client imports, waits for the
// choice of client (ADR-007, gate G4).
const storageMessage =
  "Use the browser storage helper (app/utils/browserStorage.ts): tenant data must not outlive a tenant switch.";
const storageNames = ["localStorage", "sessionStorage"];

export default withNuxt(
  {
    rules: {
      "vue/no-v-html": "error",
      "no-restricted-globals": [
        "error",
        ...storageNames.map((name) => ({ name, message: storageMessage })),
      ],
      "no-restricted-properties": [
        "error",
        ...["window", "globalThis", "self"].flatMap((object) =>
          storageNames.map((property) => ({
            object,
            property,
            message: storageMessage,
          })),
        ),
      ],
    },
  },
  {
    // The one approved place. The helper is written when the first feature needs it.
    files: ["app/utils/browserStorage.ts"],
    rules: {
      "no-restricted-globals": "off",
      "no-restricted-properties": "off",
    },
  },
);
