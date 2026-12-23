import type { AstroGlobal } from 'astro'

import { resolve_primary_for_claim, type PrimaryClaimAvailability } from '@helpers/api.minmatar.org/characters'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import { HTTP_400_Bad_Request } from '@helpers/http_responses'
import { i18n } from '@helpers/i18n'
import { should_redirect_to_orders_onboarding } from '@helpers/onboarding/ordersRedirect'
import { get_request_user } from '@helpers/request_user'

/** The order an order tab shows, or the response to send instead: the
 * orders briefing for a pilot who hasn't read it, a 400 for a bad address. */
export async function open_order_page(Astro: AstroGlobal): Promise<{ order_id: number, response: Response | null }> {
    const { translatePath } = i18n(Astro.url)
    const order_id = /^\d+$/.test(Astro.params.id ?? '') ? Number(Astro.params.id) : 0
    if (order_id <= 0)
        return { order_id, response: HTTP_400_Bad_Request() }

    const { auth_token, user } = get_request_user(Astro)
    if (auth_token && user && await should_redirect_to_orders_onboarding(auth_token)) {
        const return_to = encodeURIComponent(Astro.url.pathname + Astro.url.search)
        return { order_id, response: Astro.redirect(`${translatePath('/industry/orders/onboarding/')}?return=${return_to}`) }
    }
    return { order_id, response: null }
}

const REASONS = {
    login: 'industry.orders.coordinators.login_required',
    auth: 'industry.orders.coordinators.session_required',
    no_primary: 'industry.orders.coordinators.main_pilot_required',
} as const satisfies Record<Exclude<PrimaryClaimAvailability, 'ok'>, string>

/** Who volunteers or offers: the pilot's main, or why they can't yet. */
export async function get_order_volunteer(auth_token: ApiToken) {
    const { character_id, availability } = await resolve_primary_for_claim(auth_token || false)
    return { character_id, reason: availability === 'ok' ? null : REASONS[availability] }
}
