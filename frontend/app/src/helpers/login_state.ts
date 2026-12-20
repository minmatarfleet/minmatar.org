import { new_login_state, login_state_matches } from '@helpers/voice_session'

export { new_login_state, login_state_matches }

/** The cookie that remembers which sign-in this browser started. */
export const LOGIN_STATE_COOKIE = 'login_state'
export const LOGIN_STATE_MINUTES = 10

export const login_state_cookie_options = () => ({
    path: '/',
    httpOnly: true,
    secure: import.meta.env.PROD,
    sameSite: 'lax' as const,
    maxAge: LOGIN_STATE_MINUTES * 60,
})

/**
 * True when the sign-in that came back is the one this browser started. The cookie is used up either
 * way, so a state works once.
 */
export function take_login_state(astro: { cookies: any, url: URL }): boolean {
    const expected = astro.cookies.get(LOGIN_STATE_COOKIE)?.value
    astro.cookies.delete(LOGIN_STATE_COOKIE, { path: '/' })
    return login_state_matches(astro.url.searchParams.get('state'), expected)
}
