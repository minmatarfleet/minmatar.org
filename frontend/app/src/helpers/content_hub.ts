/**
 * The content hub (`/alliance/content/<tag>/`): its tab bar and the title and
 * description shown above each post tag's feed.
 *
 * Only some tabs are post tags. The others (Campaigns, Warzone Reports, Our
 * guides) are their own pages, so the tab links there, and an old
 * `/alliance/content/<tab>/` link redirects there. Any other slug that isn't a
 * post tag is a 404, never another tag's feed.
 */

import type { TranslationKey } from '@helpers/i18n'

export interface ContentHubTab {
    /** The slug after `/alliance/content/` that this tab used to link to. */
    id:         string;
    /** The post tag the tab shows, or null when the tab is its own page. */
    tag:        string | null;
    /** The page the tab links to (untranslated; pass it through `translatePath`). */
    path:       string;
    /** A literal label (tag names), or null to translate `label_key`. */
    label:      string | null;
    label_key:  TranslationKey | null;
    /** Leave the tab out until its tag has a published post. */
    hide_when_empty?: boolean;
}

export const CONTENT_HUB_TABS: ContentHubTab[] = [
    { id: 'Metropolis', tag: 'Metropolis', path: '/alliance/content/Metropolis', label: 'Metropolis', label_key: null },
    { id: 'Frontlines', tag: 'Frontlines', path: '/alliance/content/Frontlines', label: 'Frontlines', label_key: null },
    { id: 'Campaigns', tag: null, path: '/campaigns/', label: null, label_key: 'campaigns' },
    { id: 'Dispatches', tag: 'Dispatches', path: '/alliance/content/Dispatches', label: null, label_key: 'dispatches', hide_when_empty: true },
    { id: 'Warzone Reports', tag: null, path: '/warzone/', label: null, label_key: 'warzone_reports' },
    { id: 'Our guides', tag: null, path: '/guides/', label: null, label_key: 'our_guides' },
]

/** Post tags whose tab only shows once the tag has a published post. */
export const HIDE_WHEN_EMPTY_TAGS: string[] = CONTENT_HUB_TABS
    .filter(tab => tab.hide_when_empty && tab.tag !== null)
    .map(tab => tab.tag as string)

/**
 * The tabs to render. A `hide_when_empty` tab (Dispatches) is left out until
 * its tag has a published post, and shows as soon as one exists
 * (owner decision, 2026-12-07).
 */
export function visible_content_hub_tabs(published_tags: ReadonlySet<string>): ContentHubTab[] {
    return CONTENT_HUB_TABS.filter(tab =>
        !tab.hide_when_empty || (tab.tag !== null && published_tags.has(tab.tag))
    )
}

/**
 * Where an `/alliance/content/<slug>/` request for a tab that isn't a post tag
 * belongs, or null when the slug isn't one of those tabs.
 */
export function content_hub_redirect(slug: string | undefined | null): string | null {
    if (!slug)
        return null

    const tab = CONTENT_HUB_TABS.find(tab => tab.tag === null && tab.id === slug)
    return tab ? tab.path : null
}

/** The post tag named `slug`, or undefined (the page answers 404). Never falls back to another tag. */
export function find_content_tag<T extends { tag: string }>(tags: T[], slug: string | undefined | null): T | undefined {
    if (!slug)
        return undefined

    return tags.find(post_tag => post_tag.tag === slug)
}

export interface PropagandaMeta {
    title:              string;
    description_key:    TranslationKey | null;
    hash:               string;
}

/** Feed title, description and anchor for each post tag, keyed by the tag name. */
export const PROPAGANDA_META: Record<string, PropagandaMeta> = {
    'Propaganda': {
        title: 'Propaganda Poster',
        description_key: 'odd_bunch_description',
        hash: 'Propaganda_Poster',
    },
    'Metropolis': {
        title: 'Metropolis Daily News',
        description_key: 'metropolis_description',
        hash: 'Metropolis',
    },
    'Frontlines': {
        title: 'Frontlines',
        description_key: 'frontlines_description',
        hash: 'Frontlines',
    },
    'Dispatches': {
        title: 'Dispatches',
        description_key: 'dispatches_description',
        hash: 'Dispatches',
    },
    'Metro Daily News': {
        title: 'Metro Daily News',
        description_key: 'metro_dn_description',
        hash: 'Metro_Daily_News',
    },
    'The Cope': {
        title: 'The COPE',
        description_key: 'the_cope_description',
        hash: 'The_Cope',
    },
    'Videos': {
        title: 'Videos',
        description_key: 'videos_description',
        hash: 'Videos',
    },
    'Rust and Blood': {
        title: 'Rust and Blood',
        description_key: 'rust_description',
        hash: 'Rust_and_Blood',
    },
    'Waifu Wars': {
        title: 'The Waifu Wars',
        description_key: 'waifus_description',
        hash: 'Waifu_Wars',
    },
}

/** The feed heading for a post tag. A tag without an entry is titled by its name, with no description. */
export function propaganda_meta(tag: string): PropagandaMeta {
    return PROPAGANDA_META[tag] ?? {
        title: tag,
        description_key: null,
        hash: tag.replace(/\s+/g, '_'),
    }
}
