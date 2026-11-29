import type { Post, PostListItem, PostParams, PostTag, PostTagCount, PostTagMergePreview, PostRequest, RestrictedResponse } from '@dtypes/api.minmatar.org'
import { query_string } from '@helpers/string'
import { api_request, api_response, api_status_is } from '@helpers/api.minmatar.org/client'

const API_ENDPOINT =  `${import.meta.env.API_URL}/api/blog`

/** With a token, members-only tribe group posts the viewer may see are included. */
export async function get_posts(post_request:PostRequest, access_token?:string | false | null) {
    const { user_id, tag_id, tribe_group_id, campaign_id, page_size, page_num, status } = post_request

    const query_params = {
        ...(user_id && { user_id }),
        ...(tag_id && { tag_id }),
        ...(tribe_group_id && { tribe_group_id }),
        ...(campaign_id && { campaign_id }),
        ...(page_size && { page_size }),
        ...(page_num && { page_num }),
        ...(status && { status }),
    };

    const query = query_string(query_params)

    const ENDPOINT = `${API_ENDPOINT}/posts${query ? `?${query}` : ''}`

    try {
        const response = await api_response(ENDPOINT, { token: access_token })

        const total_posts = response.headers.get('x-total-count')

        return {
            total_posts: total_posts ? parseInt(total_posts) : 0,
            posts: await response.json() as PostListItem[]
        }
    } catch (error) {
        throw new Error(`Error fetching posts: ${error.message}`, { cause: error.cause });
    }
}

export async function get_post(post_id:number, access_token?:string | false | null) {
    return await api_request<Post>(`${API_ENDPOINT}/posts/${post_id}`, {
        token: access_token,
        error: 'Error fetching post',
    })
}

/**
 * A post, or the group that hosts it when it is a members-only tribe group
 * post the viewer can't see (403 RestrictedResponse).
 */
export async function get_post_access(post_id:number, access_token?:string | false | null):Promise<
    { post: Post, restricted: null } | { post: null, restricted: RestrictedResponse }
> {
    const response = await api_response(`${API_ENDPOINT}/posts/${post_id}`, {
        token: access_token,
        error: 'Error fetching post',
        allow: [403],
    })
    const body = await response.json()

    if (response.status === 403)
        return { post: null, restricted: body as RestrictedResponse }

    return { post: body as Post, restricted: null }
}

export async function create_post(access_token:string, post:PostParams) {
    return await api_request<Post>(`${API_ENDPOINT}/posts`, {
        method: 'POST',
        token: access_token,
        body: post,
        error: 'Error creating post',
    })
}

export async function update_post(access_token:string, post_id:number, post:PostParams) {
    return await api_request<Post>(`${API_ENDPOINT}/posts/${post_id}`, {
        method: 'PATCH',
        token: access_token,
        body: post,
        error: 'Error updating post',
    })
}

export async function delete_post(access_token:string, post_id:number) {
    return await api_status_is(`${API_ENDPOINT}/posts/${post_id}`, {
        method: 'DELETE',
        token: access_token,
        error: 'Error deleting post',
    })
}

export async function get_posts_tags() {
    return await api_request<PostTag[]>(`${API_ENDPOINT}/tags`, {
        error: 'Error fetching post tags',
    })
}

// Tag management answers 403 without the posts.tags.manage feature.
export async function get_post_tag_counts(access_token:string) {
    return await api_request<PostTagCount[]>(`${API_ENDPOINT}/tags/counts`, {
        token: access_token,
        error: 'Error fetching post tags',
    })
}

export async function get_post_tag_merge_preview(access_token:string, tag_id:number, into_tag_id:number) {
    return await api_request<PostTagMergePreview>(`${API_ENDPOINT}/tags/${tag_id}/merge-preview?into_tag_id=${into_tag_id}`, {
        token: access_token,
        error: 'Error previewing the merge',
    })
}

export async function create_post_tag(access_token:string, tag:string) {
    return await api_request<PostTag>(`${API_ENDPOINT}/tags`, {
        method: 'POST',
        token: access_token,
        body: { tag },
    })
}

export async function rename_post_tag(access_token:string, tag_id:number, tag:string) {
    return await api_request<PostTag>(`${API_ENDPOINT}/tags/${tag_id}`, {
        method: 'PATCH',
        token: access_token,
        body: { tag },
    })
}

export async function merge_post_tag(access_token:string, tag_id:number, into_tag_id:number) {
    return await api_request<PostTag>(`${API_ENDPOINT}/tags/${tag_id}/merge`, {
        method: 'POST',
        token: access_token,
        body: { into_tag_id },
    })
}
