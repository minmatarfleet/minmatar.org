import { useTranslations } from '@i18n/utils';
import type { PostListUI, PostUI, Posts } from '@dtypes/layout_components'
import type { Post, PostRequest, PostStates, PostTag, RestrictedResponse } from '@dtypes/api.minmatar.org'
import { get_posts, get_post, get_post_access, get_posts_tags } from '@helpers/api.minmatar.org/posts'
import { host_group_ref_ui } from '@helpers/post_publishing'
import { create_memo_cache, ttl_ms_from_env } from '@helpers/memo_cache'

const t = useTranslations('en');

/** The group fields every post card needs: group posts only, alliance posts add nothing. */
export function post_host_fields(post:{ host_group?: Post['host_group'], members_only?: boolean }) {
    const host_group = host_group_ref_ui(post.host_group)

    return host_group
        ? { host_group: host_group, members_only: Boolean(post.members_only) }
        : {}
}

/** With a token, members-only group posts the viewer may see are included. */
export async function fetch_posts(post_request:PostRequest, access_token?:string | false | null) {
    const { total_posts, posts } = await get_posts(post_request, access_token)
    
    const posts_tags = await get_posts_tags()

    const chunk = posts.map(post => {
        const tags = post.tag_ids.map(tag_id => posts_tags.find(posts_tag => posts_tag.tag_id === tag_id)?.tag)

        return {
            post_id: post.post_id,
            title: post.title,
            date_posted: post.date_posted,
            slug: post.slug,
            tags: tags,
            user_id: post.user_id,
            state: post.state,
            author: {
                character_id: post.author_character_id ?? 0,
                character_name: post.author_character_name ?? t('index.page_title'),
            },
            // The API sends the first image in the post body as its cover.
            ...(post.image && { image: post.image }),
            ...(post.image_width && post.image_height && { image_width: post.image_width, image_height: post.image_height }),
            ...post_host_fields(post),
        } as PostListUI
    })
    
    return {
        total: total_posts,
        chunk: chunk,
    } as Posts
}

const latest_posts_cache = create_memo_cache<Posts>(10)
let latest_posts_ttl_ms: number | null = null

/** Tests: empty the latest-posts cache and set its TTL in ms (null re-reads the env). */
export function reset_latest_posts_cache(ttl_ms: number | null = null) {
    latest_posts_cache.clear()
    tagged_posts_cache.clear()
    latest_posts_ttl_ms = ttl_ms
}

/**
 * The newest published posts, as every visitor sees them (no token), shared
 * across requests for HOME_POSTS_CACHE_TTL_SECONDS (60 by default, 0 turns it
 * off). Failures are never cached. Each caller gets its own copy.
 */
export async function fetch_latest_published_posts(page_size:number):Promise<Posts> {
    if (latest_posts_ttl_ms === null)
        latest_posts_ttl_ms = ttl_ms_from_env('HOME_POSTS_CACHE_TTL_SECONDS', 60)

    const posts = await latest_posts_cache.get(`published:1:${page_size}`, latest_posts_ttl_ms, () =>
        fetch_posts({ page_num: 1, page_size: page_size, status: 'published' })
    )
    return structuredClone(posts)
}

const ALL_PUBLISHED = 'published:all'

/** Every published post, as every visitor sees them, cached like fetch_latest_published_posts. */
export async function fetch_all_published_posts():Promise<PostListUI[]> {
    if (latest_posts_ttl_ms === null)
        latest_posts_ttl_ms = ttl_ms_from_env('HOME_POSTS_CACHE_TTL_SECONDS', 60)

    const { chunk } = await latest_posts_cache.get(ALL_PUBLISHED, latest_posts_ttl_ms, () => fetch_posts({ status: 'published' }))
    return structuredClone(chunk)
}

/** The same posts when they are cached, or null: a page draws them at once instead of a skeleton. */
export function cached_published_posts():PostListUI[] | null {
    const posts = latest_posts_cache.peek(ALL_PUBLISHED)
    return posts ? structuredClone(posts.chunk) : null
}

const tagged_posts_cache = create_memo_cache<Posts>(10)

/**
 * The newest published posts under a tag, looked up by the tag's name (ids
 * differ between databases), cached like fetch_latest_published_posts. An
 * unknown tag is an empty list.
 */
export async function fetch_published_posts_tagged(tag_name:string, page_size:number):Promise<Posts> {
    if (latest_posts_ttl_ms === null)
        latest_posts_ttl_ms = ttl_ms_from_env('HOME_POSTS_CACHE_TTL_SECONDS', 60)

    const posts = await tagged_posts_cache.get(`published:${tag_name}:${page_size}`, latest_posts_ttl_ms, async () => {
        const tag = (await get_posts_tags()).find((candidate) => candidate.tag === tag_name)
        if (!tag) return { total: 0, chunk: [] } as Posts
        return fetch_posts({ tag_id: tag.tag_id, page_num: 1, page_size: page_size, status: 'published' })
    })
    return structuredClone(posts)
}

export async function fetch_post(post_id:number, access_token?:string | false | null) {
    let api_post = await get_post(post_id, access_token)

    if (!api_post) return null
    
    return await post_ui(api_post)
}

/**
 * A post, or the group that hosts it when it is a members-only group post the
 * viewer can't see (403 RestrictedResponse). Other errors throw.
 */
export async function fetch_post_access(post_id:number, access_token?:string | false | null):Promise<
    { post: PostUI, restricted: null } | { post: null, restricted: RestrictedResponse }
> {
    const { post: api_post, restricted } = await get_post_access(post_id, access_token)

    if (!api_post) return { post: null, restricted: restricted as RestrictedResponse }

    return { post: await post_ui(api_post), restricted: null }
}

async function post_ui(api_post:Post) {
    const posts_tags = await get_posts_tags()
    
    const tags = api_post.tag_ids.map(tag_id => posts_tags.find(posts_tag => posts_tag.tag_id === tag_id)?.tag)

    return {
        post_id: api_post.post_id,
        title: api_post.title,
        date_posted: api_post.date_posted,
        slug: api_post.slug,
        tags: tags,
        user_id: api_post.user_id,
        excerpt: api_post.seo_description,
        content: api_post.content,
        state: api_post.state,
        author: {
            character_id: api_post.author_character_id ?? 0,
            character_name: api_post.author_character_name ?? t('index.page_title'),
        },
        ...post_host_fields(api_post),
    } as PostUI
}

/** A pilot's own posts. Pass their token to include their members-only group posts. */
export async function fetch_user_posts(post_request:PostRequest, access_token?:string | false | null) {
    const { total_posts, posts } = await get_posts(post_request, access_token)
    
    const posts_tags = await get_posts_tags()

    return posts.map(post => {
        const tags = post.tag_ids.map(tag_id => posts_tags.find(posts_tag => posts_tag.tag_id === tag_id)?.tag)

        return {
            post_id: post.post_id,
            title: post.title,
            date_posted: post.date_posted,
            slug: post.slug,
            state: post.state,
            tags: tags,
            user_id: post.user_id,
            ...post_host_fields(post),
        } as PostListUI
    })
}

export async function fetch_user_post(post_id:number, access_token?:string | false | null) {
    let api_post = await get_post(post_id, access_token)
    
    const posts_tags = await get_posts_tags()

    const tags = api_post.tag_ids.map(tag_id => posts_tags.find(posts_tag => posts_tag.tag_id === tag_id)?.tag)

    return {
        post_id: api_post.post_id,
        title: api_post.title,
        date_posted: api_post.date_posted,
        slug: api_post.slug,
        state: api_post.state,
        tags: tags,
        user_id: api_post.user_id,
        ...post_host_fields(api_post),
    } as PostListUI
}

const VALID_TAGS = [
    'Metropolis',
    'Frontlines',
    'Propaganda',
    'Metro Daily News',
    'The Cope',
    'Videos',
    'Rust and Blood',
    'Waifu Wars',
    'Dispatches',
]

export async function fetch_posts_grouped_by_tags(post_request:PostRequest, filter_trash:boolean = false, access_token?:string | false | null) {
    let { total, chunk } = await fetch_posts(post_request, access_token)

    const posts_tags = await get_posts_tags()
    const tags_by_id: Record<string, string> = {}

    for (const post_tag of posts_tags)
        tags_by_id[post_tag.tag_id] = post_tag.tag

    const posts_by_tag: Record<string, PostListUI[]> = {}
    let total_post_count = 0

    if (filter_trash)
        chunk = chunk.filter(post => post.state !== 'trash')

    for (const post of chunk) {
        const tag_id = post.tags[0]
        if (!tag_id || !VALID_TAGS.includes(tag_id)) continue
        
        (posts_by_tag[tag_id] ??= []).push(post)
        total_post_count++
    }

    return {
        posts_by_tag: posts_by_tag,
        post_count: total_post_count,
    }
}

export async function fetch_posts_by_tags(tag_id:number, filter_trash:boolean = false) {
    let { total, chunk } = await fetch_posts({
        tag_id: tag_id
    })

    if (filter_trash)
        chunk = chunk.filter(post => post.state !== 'trash')

    return chunk
}
