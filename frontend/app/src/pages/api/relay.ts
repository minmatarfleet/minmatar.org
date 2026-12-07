import type { APIRoute } from 'astro'
import { relay_envelope } from '@helpers/sentry_tunnel'

/**
 * The browser Sentry SDK's tunnel (`tunnel` in sentry.client.config.js).
 * Forwards envelopes for our own DSN only; see helpers/sentry_tunnel.ts.
 */
export const POST: APIRoute = ({ request }) =>
    relay_envelope(request, import.meta.env.PUBLIC_SENTRY_DSN)
