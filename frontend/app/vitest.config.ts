import { getViteConfig } from "astro/config";
import { load_build_env } from "./testing/config/build_env";

// `npm run test` exports these too; loading them here makes `npx vitest` work.
load_build_env(new URL(".env.BUILDONLY", import.meta.url));

export default getViteConfig({
  test: {
    environment: "./testing/config/happy_dom_ssr.ts",
    coverage: {
      provider: "v8",
      reporter: ["text", "json", "html"],
    },
  },
} as any);
