import type { Assistants, AssistantKey, AssistantCall, NewAssistantKey } from '@dtypes/api.minmatar.org'
import { api_request, api_response, api_status_is, read_json, response_error_message } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/assistants`

/** The member's own connected AI apps and access keys (never anyone else's). */
export async function get_assistants(access_token:string) {
    return await api_request<Assistants>(API_ENDPOINT, {
        token: access_token,
        error: 'Error fetching AI assistants',
    })
}

/** Recent calls made by the member's own assistants; no arguments or addresses. */
export async function get_assistant_calls(access_token:string, limit:number = 10) {
    return await api_request<AssistantCall[]>(`${API_ENDPOINT}/calls?limit=${limit}`, {
        token: access_token,
        error: 'Error fetching assistant calls',
    })
}

/**
 * Makes a key. `created.key` is the raw key, shown once: only its hash is stored.
 * A refusal (name, expiry, five-key limit, no right to use the MCP) comes back as `error`, in words.
 */
export async function create_assistant_key(access_token:string, name:string, expires_in_days:number | null) {
    const response = await api_response(`${API_ENDPOINT}/keys`, {
        method: 'POST',
        token: access_token,
        body: { name, expires_in_days },
        error: 'Error creating access key',
        allow: [400, 403, 422],
    })

    if (response.status === 201)
        return { created: await read_json<NewAssistantKey>(response), error: null }

    return { created: null, error: await response_error_message(response) }
}

export async function revoke_assistant_key(access_token:string, key_id:number) {
    return await api_status_is(`${API_ENDPOINT}/keys/${key_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error revoking access key',
    })
}

export async function disconnect_assistant_app(access_token:string, app_id:number) {
    return await api_status_is(`${API_ENDPOINT}/apps/${app_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error disconnecting app',
    })
}

export type { AssistantKey }
