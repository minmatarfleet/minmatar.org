import type { PostTag } from '@dtypes/api.minmatar.org'

/**
 * The content hub tabs at /alliance/content/<tag>/.
 *
 * A tab is either backed by a post tag (the hub renders that tag's posts) or
 * it is a link to another page of the site. A link tab is never a post tag, so
 * /alliance/content/<link tab> must not render a tag feed: it redirects.
 */
export interface ContentHubTagTab {
    tag: string
    label_key?: string
}

export interface ContentHubLinkTab {
    slug: string
    label_key: string
    path: string
}

export const CONTENT_HUB_TAG_TABS: ContentHubTagTab[] = [
    { tag: 'Metropolis' },
    { tag: 'Frontlines' },
    { tag: 'Dispatches', label_key: 'dispatches' },
]

export const CONTENT_HUB_LINK_TABS: ContentHubLinkTab[] = [
    { slug: 'Campaigns', label_key: 'campaigns', path: '/campaigns/' },
    { slug: 'Warzone Reports', label_key: 'warzone_reports', path: '/warzone/' },
    { slug: 'Our guides', label_key: 'our_guides', path: '/guides/' },
]

/** Section title, description translation key and anchor hash of each post tag. */
export const PROPAGANDA_META: Record<string, { title: string; description_key: string; hash: string }> = {
    'Propaganda': { title: 'Propaganda Poster', description_key: 'odd_bunch_description', hash: 'Propaganda_Poster' },
    'Metropolis': { title: 'Metropolis Daily News', description_key: 'metropolis_description', hash: 'Metropolis' },
    'Frontlines': { title: 'Frontlines', description_key: 'frontlines_description', hash: 'Frontlines' },
    'Dispatches': { title: 'Dispatches', description_key: 'dispatches_description', hash: 'Dispatches' },
    'Metro': { title: 'Metro Daily News', description_key: 'metro_dn_description', hash: 'Metro_Daily_News' },
    'The Cope': { title: 'The COPE', description_key: 'the_cope_description', hash: 'The_Cope' },
    'Videos': { title: 'Videos', description_key: 'videos_description', hash: 'Videos' },
    'Rust and Blood': { title: 'Rust and Blood', description_key: 'rust_description', hash: 'Rust_and_Blood' },
    'Waifu Wars': { title: 'The Waifu Wars', description_key: 'waifus_description', hash: 'Waifu_Wars' },
}

export type ContentHubRoute =
    | { kind: 'tag'; tag: PostTag }
    | { kind: 'redirect'; path: string }
    | { kind: 'not_found' }

/** What /alliance/content/<tag_param>/ should do: render a tag, redirect to a link tab's page, or 404. */
export function resolve_content_hub_route(tag_param: string | undefined, posts_tags: PostTag[]): ContentHubRoute {
    const requested = (tag_param ?? '').trim().toLowerCase()

    const link_tab = CONTENT_HUB_LINK_TABS.find(tab => tab.slug.toLowerCase() === requested)
    if (link_tab) return { kind: 'redirect', path: link_tab.path }

    const tag = posts_tags.find(post_tag => post_tag.tag === tag_param)
    return tag ? { kind: 'tag', tag } : { kind: 'not_found' }
}

/** Title, description key and hash for a tag, with a generic fallback for tags that have no entry. */
export function content_hub_meta(tag_name: string | undefined) {
    const meta = tag_name ? PROPAGANDA_META[tag_name] : undefined
    if (meta) return meta
    return { title: tag_name ?? '', description_key: '', hash: (tag_name ?? '').replaceAll(' ', '_') }
}
