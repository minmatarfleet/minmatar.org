import type { CorporationForumPost, CorporationForumPostUpdate, NamedLink, NamedLinkRequest, QuizMatch, QuizResultRequest } from '@dtypes/api.minmatar.org'
import { api_request, api_response } from '@helpers/api.minmatar.org/client'
import { get_shared_secret } from '@helpers/env'
import { query_string } from '@helpers/string'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/recruitment`

/** Thrown for a 400: `message` is the API's error code (e.g. `not_eve_forums`). */
export class ForumPostError extends Error {}

/** The corporation's linked forum thread, or null when the user is not the CEO. */
export async function get_corporation_forum_post(access_token: string, corporation_id: number) {
    return await api_request<CorporationForumPost>(`${API_ENDPOINT}/corporations/${corporation_id}/forum-post`, {
        token: access_token,
        allow: [403, 404],
    })
}

/** Link or change the thread; an empty url removes the link. */
export async function update_corporation_forum_post(
    access_token: string,
    corporation_id: number,
    payload: CorporationForumPostUpdate,
) {
    const response = await api_response(`${API_ENDPOINT}/corporations/${corporation_id}/forum-post`, {
        method: 'PUT',
        token: access_token,
        body: payload,
        allow: [400],
    })
    if (response.status === 400) {
        const body = await response.json().catch(() => ({}))
        throw new ForumPostError(body.detail ?? 'invalid')
    }
    return await response.json() as CorporationForumPost
}

/** The corporation that fits the quiz's answers, or null when none is recruiting. */
export async function get_quiz_match(answers: Pick<QuizResultRequest, 'activity' | 'when' | 'offset' | 'experience' | 'characters' | 'size'>) {
    const { characters, when, ...rest } = answers
    const query = new URLSearchParams(query_string(characters ? { ...rest, characters } : rest))
    when.forEach((pick) => query.append('when', pick))
    return await api_request<QuizMatch>(`${API_ENDPOINT}/quiz/match?${query}`, { allow: [404] })
}

/** Every named quiz link and what came of it, the most accepted pilots first. */
export const get_named_links = (token: string) => api_request<NamedLink[]>(`${API_ENDPOINT}/links`, { token })

export const make_named_link = (token: string, link: NamedLinkRequest) =>
    api_request<NamedLink>(`${API_ENDPOINT}/links`, { method: 'POST', token, body: link })

/** A new name; the address stays the same. */
export const rename_named_link = (token: string, code: string, name: string) =>
    api_request<NamedLink>(`${API_ENDPOINT}/links/${encodeURIComponent(code)}`, { method: 'PATCH', token, body: { name } })

/**
 * Tell the API about a visitor. Never throws: they get their page whether or
 * not it was saved. The API accepts these from the frontend server only, which
 * proves itself with the shared secret.
 */
async function record_visit(endpoint: string, body: object) {
    try {
        await api_response(endpoint, {
            method: 'POST',
            headers: { 'X-Shared-Secret': get_shared_secret() ?? '' },
            body,
            signal: AbortSignal.timeout(1500),
        })
    } catch (error) {
        console.log(`POST ${endpoint} failed: ${error.message}`)
    }
}

/** Record a visit through a tracked recruitment link. Server-side only. */
export async function record_scout_click(code: string, target: string, client_ip: string, user_agent: string) {
    await record_visit(`${API_ENDPOINT}/scout/clicks`, { code, target, client_ip, user_agent })
}

/** Record a finished corporation quiz. Server-side only. */
export async function record_quiz_result(result: QuizResultRequest) {
    await record_visit(`${API_ENDPOINT}/quiz/results`, result)
}
