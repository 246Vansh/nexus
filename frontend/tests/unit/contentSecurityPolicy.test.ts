import { describe, expect, it } from "vitest";
import {
  contentSecurityPolicy,
  inlineScriptHashes,
} from "../../server/utils/contentSecurityPolicy";

// echo -n 'alert(1)' | openssl dgst -sha256 -binary | base64
const ALERT_HASH = "'sha256-bhHHL3z2vDgxUt0W3dWQOrprscmda2Y5pLsLg4GF+pI='";

describe("content security policy", () => {
  it("hashes executable inline scripts only", () => {
    const html = [
      "<script>alert(1)</script>",
      '<script type="module" src="/_nuxt/a.js"></script>',
      '<script type="application/json">{"a":1}</script>',
    ].join("");
    expect(inlineScriptHashes(html)).toEqual([ALERT_HASH]);
  });

  it("never allows unsafe-inline or another origin", () => {
    const policy = contentSecurityPolicy("<script>alert(1)</script>");
    expect(policy).toContain(`script-src 'self' ${ALERT_HASH};`);
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policy).not.toMatch(/unsafe-|https?:|\*/);
  });
});
