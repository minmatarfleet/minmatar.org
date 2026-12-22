import type { AccountDeletionSummary, UserProfile, DiscordNickname, DiscordNicknamePatch } from '@dtypes/api.minmatar.org'
import { api_request, api_status_is } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT =  `${import.meta.env.API_URL}/api/users`

export async function get_user_by_id(user_id:number) {
    return await api_request<UserProfile>(`${API_ENDPOINT}/${user_id}/profile`, {
        error: 'Error fetching user profile',
    })
}

export async function get_users_by_id(user_ids:number[]) {
    return await api_request<UserProfile[]>(`${API_ENDPOINT}/profiles?ids=${user_ids.join(',')}`, {
        error: 'Error fetching user profile',
    })
}

export async function get_user_by_name(user_name:string) {
    return await api_request<UserProfile>(`${API_ENDPOINT}?username=${user_name}`, {
        error: 'Error fetching user profile',
    })
}

/** What deleting the account removes, and the name the pilot types (#3225); null on failure. */
export async function get_account_deletion_summary(access_token:string) {
    return await api_request<AccountDeletionSummary>(`${API_ENDPOINT}/me/deletion`, {
        token: access_token,
        error: 'Error fetching what deleting the account removes',
    })
}

/** Deletes the account at once. The backend checks `confirm_name` against the main's name. */
export async function delete_account(access_token:string, confirm_name:string) {
    return await api_status_is(`${API_ENDPOINT}/delete`, {
        method: 'DELETE',
        token: access_token,
        body: { confirm_name },
        error: 'Error deleting account',
    })
}

export async function sync_user_with_discord(access_token:string, user_id:number) {
    return await api_status_is(`${API_ENDPOINT}/${user_id}/sync`, {
        method: 'POST',
        token: access_token,
        error: 'Error syncing user roles with Discord',
    })
}

export async function get_discord_nickname(access_token:string) {
    return await api_request<DiscordNickname>(`${API_ENDPOINT}/me/discord-nickname`, {
        token: access_token,
        error: 'Error fetching Discord nickname',
    })
}

export async function set_discord_nickname(access_token:string, body:DiscordNicknamePatch) {
    return await api_request<DiscordNickname>(`${API_ENDPOINT}/me/discord-nickname`, {
        method: 'PATCH',
        token: access_token,
        body: body,
        error: 'Error setting Discord nickname',
    })
}

/** Ends every sign-in of this pilot, on every device, this one included. */
export async function sign_out_everywhere(access_token:string) {
    return await api_request<null>(`${API_ENDPOINT}/sign-out-everywhere`, {
        method: 'POST',
        token: access_token,
        error: 'Error signing out everywhere',
    })
}
