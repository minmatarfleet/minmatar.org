import type { APIRoute } from 'astro'
import { i18n } from '@helpers/i18n'
import { get_request_user } from '@helpers/request_user'
import { sign_out_everywhere } from '@helpers/api.minmatar.org/authentication'
import { remove_subscription } from '@helpers/api.minmatar.org/notifications'

/**
 * The account page's "Sign out everywhere" form posts here. Every sign-in
 * token of the pilot stops working (backend users/models.py UserSignOut),
 * then this browser signs out the usual way (/auth/logout/).
 */
export const POST: APIRoute = async ({ request, cookies, locals, redirect }) => {
    const { t, translatePath } = i18n(new URL(request.url))
    const { auth_token } = get_request_user({ cookies, locals })
    if (!auth_token)
        return redirect(translatePath('/'), 303)

    // This browser's push subscription goes while the token still works.
    const subscription_id = parseInt(cookies.get('subscription_id')?.value ?? '')
    if (subscription_id > 0) {
        try {
            await remove_subscription(auth_token, subscription_id)
            cookies.delete('subscription_id', { path: '/' })
        } catch (error) {
            console.log(error.message)
        }
    }

    try {
        await sign_out_everywhere(auth_token)
    } catch (error) {
        console.log(error.message)
        cookies.set('middleware_error', t('account.sign_out_everywhere_error'), { path: '/' })
        return redirect(translatePath('/account/'), 303)
    }

    return redirect(translatePath('/auth/logout/'), 303)
}
