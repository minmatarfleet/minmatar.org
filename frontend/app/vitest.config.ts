import { getViteConfig } from "astro/config";

export default getViteConfig({
  test: {
    environment: "./testing/config/happy_dom_ssr.ts",
    coverage: {
      provider: "v8",
      reporter: ["text", "json", "html"],
    },
  },
} as any);
