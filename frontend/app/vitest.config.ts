import { getViteConfig } from "astro/config";
import { load_build_env } from "./testing/config/build_env";

// `npm run test` exports these too; loading them here makes `npx vitest` work.
load_build_env(new URL(".env.BUILDONLY", import.meta.url));

export default getViteConfig({
  test: {
    environment: "happy-dom",
    coverage: {
      provider: "v8",
      reporter: ["text", "json", "html"],
    },
  },
} as any);
