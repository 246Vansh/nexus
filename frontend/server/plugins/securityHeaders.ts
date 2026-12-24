// Sets the page headers of SECURITY §4.2 and §4.3 in the same-origin setup of Phase 1. Where they
// are set in production, and HSTS, stay open (OQ-09). The SPA shell holds no user data, so hashing
// the scripts it contains cannot approve injected content.
export default defineNitroPlugin((nitroApp) => {
  // The development server injects its own inline scripts.
  if (import.meta.dev) return;

  nitroApp.hooks.hook("render:response", (response) => {
    if (typeof response.body !== "string") return;
    response.headers = {
      ...response.headers,
      "content-security-policy": contentSecurityPolicy(response.body),
      "permissions-policy": "camera=(), geolocation=(), microphone=()",
      "referrer-policy": "strict-origin-when-cross-origin",
      "x-content-type-options": "nosniff",
    };
  });
});
