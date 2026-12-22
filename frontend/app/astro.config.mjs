import { defineConfig } from 'astro/config';
// import tailwind from '@astrojs/tailwind';
import tailwindcss from '@tailwindcss/vite';
import node from '@astrojs/node';
import sentry from "@sentry/astro";
import { loadEnv } from "vite";
import { css_order } from "./css_order.mjs";
import { runtime_env } from "./runtime_env.mjs";
import { template_spacing } from "./template_spacing.mjs";

const env = loadEnv(import.meta.env?.MODE ?? process.env.NODE_ENV ?? "production", process.cwd(), "")

const SENTRY_AUTH_TOKEN = env.SENTRY_AUTH_TOKEN ?? false
const SENTRY_DSN = env.SENTRY_DSN
const SENTRY_PROJECT = env.SENTRY_PROJECT

if (SENTRY_DSN === undefined)
    throw new Error(`Please define enviroment variable SENTRY_DSN`)

if (SENTRY_PROJECT === undefined)
    throw new Error(`Please define enviroment variable SENTRY_PROJECT`)

const integrations = [
  //tailwind()
]

if (SENTRY_AUTH_TOKEN) {
    const sentry_dsn = SENTRY_DSN || ''
    const sentry_enabled = Boolean(sentry_dsn)
        && !sentry_dsn.includes('DUMMY')
        && process.env.NODE_ENV === 'production'
    integrations.push(sentry({
        dsn: sentry_dsn,
        enabled: sentry_enabled,
        environment: sentry_enabled ? 'production' : undefined,
        sourceMapsUploadOptions: {
            project: SENTRY_PROJECT,
            authToken: SENTRY_AUTH_TOKEN,
        },
        _experiments: {
            enableLogs: true,
        },
    }))
}

// https://astro.build/config
export default defineConfig({
    site: 'https://my.minmatar.org',
    output: 'server',
    // Astro 7 drops the whitespace between inline elements by default ('jsx').
    // The pages are written for the HTML rules, so keep those (template_spacing.mjs has the rest).
    compressHTML: true,
    adapter: node({
        mode: 'standalone'
    }),
    security: {
        checkOrigin: false,
        // The address pages see (Astro.url) comes from the proxy's headers only for this host
        // over https. Production's proxy sends no X-Forwarded-Proto, so there Astro.url says
        // localhost: build links with get_site_origin() or public_url() (src/helpers/seo.ts).
        allowedDomains: [{ hostname: 'my.minmatar.org', protocol: 'https' }],
    },
    devToolbar: { enabled: false },
    prefetch: false,
    integrations: integrations,
    image: {
        remotePatterns: [{
                protocol: 'https',
                hostname: 'preview.redd.it'
            }, {
                protocol: 'https',
                hostname: 'external-preview.redd.it'
            }, {
                protocol: 'https',
                hostname: 'i.redd.it'
            }, {
                protocol: "http",
                hostname: "localhost"
            }, {
                protocol: "https",
                hostname: "i.ytimg.com"
            }, {
                protocol: "https",
                hostname: "my.minmatar.org"
            }
        ],
    },
    vite: {
        build: {
            // Vite 8 writes CSS for the newest browsers only: `(width<=48rem)`, which a phone on
            // iOS 16.3 or older ignores, and with it every phone layout. These browsers get
            // `(max-width:48rem)`. Older ones would have `:is()` rewritten, which changes which
            // rule wins.
            cssTarget: ['chrome103', 'edge103', 'firefox100', 'safari15.4'],
        },
        define: {
            'import.meta.env.PUBLIC_SENTRY_DSN': JSON.stringify(SENTRY_DSN || ''),
        },
        server: {
            hmr: false,
            // The e2e stack in CI sets E2E_NO_WATCH: nothing edits files
            // during a run, and polling the tree takes CPU from the tests.
            watch: process.env.E2E_NO_WATCH ? null : {
                usePolling: true,
            }
        },
        plugins: [tailwindcss(), runtime_env(), template_spacing(), css_order()],
    }
});
