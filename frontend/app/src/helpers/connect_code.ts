/**
 * Connect flows (YouTube, Twitch, Reddit, the publishing platforms, the
 * Discord bot installs) start with a one-time code, never the session token
 * in a URL.
 *
 * The site's server sets a random nonce in a `connect_nonce` cookie on the
 * browser and mints a code for the signed-in pilot with it
 * (`POST /api/users/connect-codes`). The API accepts the code once, for two
 * minutes, and only from a browser holding that nonce
 * (`backend/users/connect_codes.py`), so a forwarded link starts nothing.
 */
import type { AstroCookies } from 'astro'
import { api_request } from '@helpers/api.minmatar.org/client'
import { get_app_url, get_internal_api_url } from '@helpers/env'

// Secure-prefixed in production, so a plain-HTTP page on another
// minmatar.org host can't plant one (backend/users/connect_codes.py).
export const CONNECT_NONCE_COOKIE = import.meta.env.PROD ? '__Secure-connect_nonce' : 'connect_nonce'
const CONNECT_NONCE_SECONDS = 5 * 60

const IP_ADDRESS = /^\d+\.\d+\.\d+\.\d+$|^\[?[0-9a-f:]+\]?$/i

/**
 * The cookie domain both the site and the API can read: their shared
 * parent (`minmatar.org` for my. and api.), or undefined when they share
 * the host (localhost, an address) or nothing.
 */
export function connect_cookie_domain(site_host: string, api_host: string): string | undefined {
    if (site_host === api_host || IP_ADDRESS.test(site_host) || !site_host.includes('.'))
        return undefined
    const parent = site_host.split('.').slice(-2).join('.')
    return api_host === parent || api_host.endsWith(`.${parent}`) ? parent : undefined
}

export function new_connect_nonce(): string {
    const bytes = crypto.getRandomValues(new Uint8Array(32))
    return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
}

/** Mint a connect code for the pilot and bind it to this browser. */
export async function start_connect(
    astro: { cookies: AstroCookies },
    auth_token: string,
    public_api_url: string,
): Promise<string> {
    const nonce = new_connect_nonce()
    astro.cookies.set(CONNECT_NONCE_COOKIE, nonce, {
        path: '/',
        httpOnly: true,
        secure: import.meta.env.PROD,
        sameSite: 'lax',
        maxAge: CONNECT_NONCE_SECONDS,
        domain: connect_cookie_domain(new URL(get_app_url()).hostname, new URL(public_api_url).hostname),
    })
    const response = await api_request<{ code: string }>(`${get_internal_api_url()}/api/users/connect-codes`, {
        method: 'POST',
        token: auth_token,
        body: { nonce },
        error: 'Error starting the connection',
    })
    return response.code
}
