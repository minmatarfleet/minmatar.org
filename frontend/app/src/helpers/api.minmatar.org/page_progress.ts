import type { ApiResponse } from '@dtypes/api.minmatar.org'
import { api_request } from '@helpers/api.minmatar.org/client'
import { query_string } from '@helpers/string'

const API_ENDPOINT = `${import.meta.env.API_URL}/api/page-progress`

export type MyPageProgress = ApiResponse<'MyPageProgressResponse'>

/** What the pilot has read on every page whose key starts with `prefix`, newest first. */
export async function get_my_page_progress(access_token: string, prefix: string): Promise<MyPageProgress[]> {
    return await api_request<MyPageProgress[]>(`${API_ENDPOINT}/mine?${query_string({ prefix })}`, {
        token: access_token,
    })
}
