import type { APIRoute } from 'astro'
import { get_request_user } from '@helpers/request_user'
import { i18n } from '@helpers/i18n'
import { start_fleet_screenshot } from '@helpers/api.minmatar.org/fleets'

/**
 * A signed link for one screenshot a pilot shares from a fleet
 * (helpers/fleet_media.ts): the browser sends the file straight to the
 * bucket. Answers the API's body, or {detail}.
 */
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
    status: status,
    headers: { 'Content-Type': 'application/json' },
})

export const POST: APIRoute = async ({ request, cookies, locals }) => {
    const url = new URL(request.url)
    const { t } = i18n(url)
    const failed = { detail: t('fleets.media.image_failed') }
    // Another site can't send JSON here without the browser asking first.
    if (request.headers.get('Content-Type') !== 'application/json')
        return json(failed, 400)

    const { auth_token } = get_request_user({ cookies, locals })
    if (!auth_token)
        return json({ detail: t('media.api.signed_out') }, 403)

    const fleet_id = Number(url.searchParams.get('fleet_id'))
    const size = await request.json().then((body) => body?.size, () => null)
    if (!Number.isInteger(fleet_id) || fleet_id <= 0 || !Number.isInteger(size))
        return json(failed, 400)

    try {
        return json(await start_fleet_screenshot(auth_token, fleet_id, size), 201)
    } catch (error) {
        const status = Number((error as Error).cause) || 502
        return json(status === 400 ? { detail: (error as Error).message } : failed, status >= 400 && status < 600 ? status : 502)
    }
}
