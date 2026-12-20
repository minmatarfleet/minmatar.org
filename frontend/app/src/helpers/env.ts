const API_URL = import.meta.env.API_URL
const API_PUBLIC_URL = import.meta.env.API_PUBLIC_URL ?? API_URL
const APP_URL = import.meta.env.APP_URL
const PROD_ERROR_MESSAGES = import.meta.env.PROD_ERROR_MESSAGES ?? false

export const is_prod_mode = () => {
    return import.meta.env.PROD;
}

/** Canonical website login start — always through the Discord notice gate. */
export const get_auth_url = (redirect_url: string = `${APP_URL}/account/`) => {
    return `${APP_URL}/redirects/auth_init?redirect_url=${encodeURIComponent(redirect_url)}`
}

/** Backend Discord OAuth endpoint. Keep redirect_url out of this string. */
export const get_discord_oauth_login_action = () => {
    return `${API_PUBLIC_URL}/api/users/login`
}

/** The API's public address, for links shown to people and outside tools. */
export const get_api_public_url = () => API_PUBLIC_URL

/** Where Discord OAuth returns the site after login. */
export const get_discord_oauth_redirect_url = () => {
    return `${APP_URL}/auth/login`
}

/** Where Discord OAuth returns the friend sign-in. */
export const get_friend_oauth_redirect_url = () => {
    return `${APP_URL}/friend/login`
}

/**
 * Where a sign-in starts on this site: `/auth/start` remembers a random state in a cookie, sends it
 * through Discord, and `/auth/login` keeps a token only when the same state comes back.
 */
export const AUTH_START_PATH = '/auth/start'

/** Start of the Discord sign-in (after the notice gate). */
export const get_discord_oauth_start_url = () => AUTH_START_PATH

export const get_friend_auth_url = () => `${AUTH_START_PATH}?flow=friend`

/** Backend base URL for server-side requests only. Never hand it to the browser. */
export const get_internal_api_url = () => {
    return API_URL
}

/** Backend base URL the browser can reach: links, redirects, form actions, client scripts. */
export const get_public_api_url = () => {
    return API_PUBLIC_URL
}

export const get_app_url = (path:string = '') => {
    return `${APP_URL}${path}`
}

export const prod_error_messages = () => {
    return PROD_ERROR_MESSAGES === 'true'
}

export const is_disabled_ccpwgl = () => {
    return import.meta.env.DISABLED_CCPWGL ?? true
}

export const icons_bug = () => {
    return import.meta.env.ICONS_BUG ?? false
}

export const icons_bug_percentage = () => {
    return import.meta.env.ICONS_BUG_PERCENTAGE ?? 0.15
}

export const get_prod_url = () => {
    return import.meta.env.PROD_URL ?? 'https://my.minmatar.org';
}

export const get_vapid_public_key = () => {
    return import.meta.env.VAPID_PUBLIC_KEY
}

export const get_vapid_private_key = () => {
    return import.meta.env.VAPID_PRIVATE_KEY
}

export const get_vapid_contact = () => {
    return import.meta.env.VAPID_CONTACT
}

export const get_shared_secret = () => {
    return import.meta.env.SHARED_SECRET
}