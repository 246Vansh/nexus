// @vitest-environment node
import { ESLint } from "eslint";
import { beforeAll, describe, expect, it } from "vitest";

// Proves that the project's own configuration enforces the lint intents of ADR-002 §2.1.
const eslint = new ESLint();

async function brokenRules(code: string, filePath: string): Promise<string[]> {
  const results = await eslint.lintText(code, { filePath });
  return results.flatMap(({ messages }) =>
    messages.map(({ ruleId, message }) => ruleId ?? message),
  );
}

describe("lint restrictions", () => {
  // The first call loads the whole ESLint configuration, which can take long on a cold disk.
  beforeAll(() => brokenRules("", "app/utils/warmUp.ts"), 120_000);

  it("blocks v-html", async () => {
    const code = `<template>\n  <p v-html="'text'" />\n</template>\n`;
    expect(await brokenRules(code, "app/components/UserText.vue")).toEqual([
      "vue/no-v-html",
    ]);
  });

  it.each([
    ["localStorage.clear();\n", "no-restricted-globals"],
    ["sessionStorage.clear();\n", "no-restricted-globals"],
    ["window.localStorage.clear();\n", "no-restricted-properties"],
    ["globalThis.sessionStorage.clear();\n", "no-restricted-properties"],
    ["self.localStorage.clear();\n", "no-restricted-properties"],
  ])("blocks browser storage: %s", async (code, rule) => {
    expect(await brokenRules(code, "app/composables/example.ts")).toEqual([
      rule,
    ]);
  });

  it("allows browser storage in the one helper file only", async () => {
    const code = "localStorage.clear();\nwindow.sessionStorage.clear();\n";
    expect(await brokenRules(code, "app/utils/browserStorage.ts")).toEqual([]);
    expect(await brokenRules(code, "app/utils/other.ts")).toHaveLength(2);
  });
});
