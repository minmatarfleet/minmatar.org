import type { Assistants, AssistantAsk, AssistantCall } from '@dtypes/api.minmatar.org'
import { api_request, api_status_is } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/assistants`

/** The member's own connected AI apps (never anyone else's). */
export async function get_assistants(access_token:string) {
    return await api_request<Assistants>(API_ENDPOINT, {
        token: access_token,
        error: 'Error fetching AI assistants',
    })
}

/** Whether the member's assistant may use this tool now, and whether Claude is connected. A page waits a second for it at most. */
export async function get_assistant_ask(access_token:string, tool:string) {
    return await api_request<AssistantAsk>(`${API_ENDPOINT}/ask/${tool}`, {
        token: access_token,
        error: 'Error fetching what an assistant may do',
        signal: AbortSignal.timeout(1000),
    })
}

/** Recent calls made by the member's own assistants; no arguments or addresses. */
export async function get_assistant_calls(access_token:string, limit:number = 10) {
    return await api_request<AssistantCall[]>(`${API_ENDPOINT}/calls?limit=${limit}`, {
        token: access_token,
        error: 'Error fetching assistant calls',
    })
}

export async function disconnect_assistant_app(access_token:string, app_id:number) {
    return await api_status_is(`${API_ENDPOINT}/apps/${app_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error disconnecting app',
    }, 204)
}
