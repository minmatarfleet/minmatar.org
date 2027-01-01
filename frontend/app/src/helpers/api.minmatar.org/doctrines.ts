import type { Doctrine, DoctrineBoard, DoctrineReadiness } from '@dtypes/api.minmatar.org'
import { api_request, type ApiToken } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/doctrines`

/** Every doctrine. With a token, its places include the ones only this pilot may see. */
export async function get_doctrines(token?: ApiToken) {
    return await api_request<Doctrine[]>(`${API_ENDPOINT}/`, {
        token,
        error: 'Error fetching sigs',
    })
}

/** One doctrine. With a token, its stagings include the ones only this pilot may see. */
export async function get_doctrine_by_id(id:number, token?: ApiToken) {
    return await api_request<Doctrine>(`${API_ENDPOINT}/${id}`, {
        token,
        error: 'Error fetching sigs',
    })
}

/** Every doctrine under the place it is flown from; signed in, with whether the pilot is ready for it. */
export const get_doctrine_board = (token?: ApiToken, signal?: AbortSignal) =>
    api_request<DoctrineBoard>(`${API_ENDPOINT}/board`, { token, signal })

/** Whether the signed-in pilot is ready for a doctrine, and what is missing. */
export const get_doctrine_readiness = (token: string, id: number, signal?: AbortSignal) =>
    api_request<DoctrineReadiness>(`${API_ENDPOINT}/${id}/readiness`, { token, signal })
