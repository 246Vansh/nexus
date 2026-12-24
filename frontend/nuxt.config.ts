import tailwindcss from "@tailwindcss/vite";

const compilerOptions = { strict: true, noUncheckedIndexedAccess: true };

export default defineNuxtConfig({
  compatibilityDate: "2026-12-01",
  // SPA mode is the proposed default (OQ-04, gate G4).
  ssr: false,
  telemetry: false,
  modules: ["@nuxt/eslint", "@pinia/nuxt", "@nuxt/test-utils/module"],
  css: ["~/assets/css/main.css"],
  vite: { plugins: [tailwindcss()] },
  app: { head: { title: "Nexus", htmlAttrs: { lang: "en" } } },
  runtimeConfig: {
    // Server side only. Override with NUXT_API_ORIGIN.
    apiOrigin: "http://127.0.0.1:8000",
  },
  typescript: {
    strict: true,
    tsConfig: { compilerOptions },
    nodeTsConfig: { compilerOptions },
    sharedTsConfig: { compilerOptions },
  },
  nitro: { typescript: { tsConfig: { compilerOptions } } },
});
