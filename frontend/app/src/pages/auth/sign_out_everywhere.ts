import type { APIRoute } from 'astro'
import { i18n } from '@helpers/i18n'
import { get_request_user } from '@helpers/request_user'
import { sign_out_everywhere } from '@helpers/api.minmatar.org/authentication'

/**
 * The account page's "Logout everywhere" form posts here (after a confirm
 * dialog when JavaScript runs). Every sign-in
 * token of the pilot stops working (backend users/models.py UserSignOut),
 * then this browser signs out the usual way (/auth/logout/).
 */
export const POST: APIRoute = async ({ request, cookies, locals, redirect }) => {
    const { t, translatePath } = i18n(new URL(request.url))
    // htmx (the account page's confirm dialog) follows HX-Redirect; a plain form post follows a 303.
    const go = (path: string) => request.headers.get('HX-Request') === 'true'
        ? new Response(null, { status: 204, headers: { 'HX-Redirect': path } })
        : redirect(path, 303)

    const { auth_token } = get_request_user({ cookies, locals })
    if (!auth_token)
        return go(translatePath('/'))

    // The API deletes every push subscription of the pilot; this browser's id goes with it.
    cookies.delete('subscription_id', { path: '/' })

    try {
        await sign_out_everywhere(auth_token)
    } catch (error) {
        console.log(error.message)
        cookies.set('middleware_error', t('account.sign_out_everywhere_error'), { path: '/' })
        return go(translatePath('/account/'))
    }

    return go(translatePath('/auth/logout/'))
}
