import type { APIRoute } from 'astro'
import type { PublishingSubmissionRequest } from '@dtypes/api.minmatar.org'
import { get_request_user } from '@helpers/request_user'
import { i18n } from '@helpers/i18n'
import { create_submission, mark_uploaded } from '@helpers/api.minmatar.org/publishing'

/**
 * The media submit page's uploader (/media/submit/). The browser sends the
 * files straight to the private bucket with signed links; this route only
 * starts the submission ({action: 'create'}) and says the upload finished
 * ({action: 'uploaded', id}). Answers JSON: the API's body, or {detail}.
 */
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
    status: status,
    headers: { 'Content-Type': 'application/json' },
})

export const POST: APIRoute = async ({ request, cookies, locals }) => {
    const { t } = i18n(new URL(request.url))
    if (request.headers.get('Content-Type') !== 'application/json')
        return json({ detail: t('media.api.bad_request') }, 400)

    const { auth_token } = get_request_user({ cookies, locals })
    if (!auth_token)
        return json({ detail: t('media.api.signed_out') }, 403)

    let body: { action?: string, id?: number, submission?: PublishingSubmissionRequest }
    try {
        body = await request.json()
    } catch (_) {
        return json({ detail: t('media.api.bad_request') }, 400)
    }

    try {
        if (body.action === 'create' && body.submission)
            return json(await create_submission(auth_token, body.submission), 201)
        if (body.action === 'uploaded' && Number.isInteger(body.id) && (body.id as number) > 0)
            return json(await mark_uploaded(auth_token, body.id as number))
    } catch (error) {
        const status = Number((error as Error).cause) || 502
        return json({ detail: (error as Error).message }, status >= 400 && status < 600 ? status : 502)
    }
    return json({ detail: t('media.api.bad_request') }, 400)
}
