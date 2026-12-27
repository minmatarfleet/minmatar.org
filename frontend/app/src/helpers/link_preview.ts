/** The words and picture a shared link shows, and the title Google shows (docs/link-previews.md). */
import { LINK_PREVIEWS, type LinkPreview } from '@/data/link_previews'
import { campaigns } from '@/data/campaigns'
import { guides } from '@/data/guides'
import { getGuideCoverImage } from '@/data/guides/covers'
import { getGuideCanonicalPath } from '@/data/guides/seo'
import { ui, defaultLang } from '@i18n/ui'
import { dynamic_key, t_key, type TranslationKey } from '@helpers/i18n'
import { normalize_pathname, site_title } from '@helpers/seo'

type Translate = (key: TranslationKey) => string

const PICTURES = '/images/link-previews'
const FLEET_PATH = /^\/fleets\/(?:upcoming|history)\/(\d+)\/$/
/** Discord shows 350 bytes of a description. */
const SENTENCE_MAX = 220

export interface ReadyMadePicture {
    path:       string
    /** In public/images/link-previews, without its extension. */
    file:       string
    name:       string
    line:       string
    /** Under public/images. */
    art:        string
    art_width?: number
}

const translated = (key: string, t: Translate): string | undefined =>
    Object.prototype.hasOwnProperty.call(ui[defaultLang], key) ? t(dynamic_key(key)) : undefined

const from_entry = (entry: LinkPreview, t: Translate): ReadyMadePicture => ({
    path: entry.path,
    file: entry.key,
    name: t(t_key('link_preview.', entry.key, '.name')),
    line: t(t_key('link_preview.', entry.key, '.line')),
    art: entry.art,
    art_width: entry.art_width,
})

/** The alliance cover's pilot loses their head in this shape: Amamake instead. */
const guide_art = (cover: string) => cover === '/images/alliance-cover.jpg'
    ? 'home-amamake-cover.jpg'
    : cover.replace(/^\/images\//, '')

/** Every picture that is a file: the pages', then one for each guide and each past campaign. */
export function ready_made_pictures(t: Translate): ReadyMadePicture[] {
    const pages = LINK_PREVIEWS.map((entry) => from_entry(entry, t))
    const taken = new Set(pages.map(({ path }) => path))
    return [
        ...pages,
        ...guides
            .filter((guide) => !guide.comingSoon && !taken.has(getGuideCanonicalPath(guide)))
            .map((guide) => ({
                path: getGuideCanonicalPath(guide),
                file: `guides/${guide.slug}`,
                name: guide.short_title ?? guide.title,
                line: t('link_preview.guide.line'),
                art: guide_art(getGuideCoverImage(guide)),
            })),
        ...campaigns
            .filter((campaign) => campaign.kind !== 'warzone')
            .map((campaign) => ({
                path: campaign.path,
                file: `campaigns/${campaign.slug}`,
                name: t(dynamic_key(campaign.nameKey)),
                line: t('link_preview.past_campaign.line'),
                art: campaign.coverImage.replace(/^\/images\//, ''),
            })),
    ]
}

/** The first sentence of a text, for the start of a description. Empty for an empty text. */
export function first_sentence(text: string | null | undefined): string {
    const plain = (text ?? '').replace(/\s+/g, ' ').trim()
    if (!plain) return ''
    const sentence = plain.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? plain
    if (sentence.length > SENTENCE_MAX) {
        const cut = sentence.slice(0, SENTENCE_MAX)
        return `${cut.slice(0, cut.lastIndexOf(' ') > 0 ? cut.lastIndexOf(' ') : SENTENCE_MAX).replace(/[\s,;:.–—-]+$/, '')}…`
    }
    return /[.!?…]$/.test(sentence) ? sentence : `${sentence}.`
}

/** A page's title without our name, which the line above it already says. */
export function title_without_site(title: string, site_name: string): string {
    const short = title.split(` | ${site_name}`)[0].trim()
    return short || title
}

export interface ShareTagsInput {
    /** The picture made for this one page, 1200 by 630: an address on this site. */
    share_picture?:     string
    /** The page's address; null when it isn't a page (404). */
    path:               string | null
    title:              string
    description:        string
    /** The page's own picture, any size. */
    meta_image?:        string
    /** The title in Discord, when it isn't the page's title. */
    share_title?:       string
    origin:             string
}

export interface ShareTags {
    /** The browser tab's title, which Google shows. */
    document_title:     string
    title:              string
    description:        string
    image:              string
    image_alt:          string
    /** The picture is 1200 by 630. */
    from_template:      boolean
}

/** The entry whose picture a page without one of its own borrows: the nearest page above it. */
function nearest_entry(path: string): LinkPreview {
    return LINK_PREVIEWS
        .filter((entry) => entry.path !== '/' && path.startsWith(entry.path))
        .sort((a, b) => b.path.length - a.path.length)[0]
        ?? LINK_PREVIEWS[0]
}

/** A guide's or a past campaign's picture, and the short name of a guide. */
function item_for_path(path: string): { file: string, title?: string } | undefined {
    const guide = guides.find((candidate) => !candidate.comingSoon && getGuideCanonicalPath(candidate) === path)
    if (guide) return { file: `guides/${guide.slug}`, title: guide.title }
    const campaign = campaigns.find((candidate) => candidate.kind !== 'warzone' && candidate.path === path)
    return campaign && { file: `campaigns/${campaign.slug}` }
}

export function share_tags(input: ShareTagsInput, t: Translate): ShareTags {
    const site_name = t('index.page_title')
    const path = input.path === null ? null : normalize_pathname(input.path)
    const entry = LINK_PREVIEWS.find((candidate) => candidate.path === path)
    const key = entry && `link_preview.${entry.key}`
    const item = path === null || entry ? undefined : item_for_path(path)
    const fleet = path?.match(FLEET_PATH)

    const title = input.share_title
        ?? (key && translated(`${key}.title`, t))
        ?? item?.title
        ?? (fleet ? `${t('fleet')} ${fleet[1]}` : title_without_site(input.title, site_name))
    const description = (key && translated(`${key}.description`, t))
        ?? (fleet ? t('link_preview.fleet_page.description') : input.description)
    const document_title = (key && translated(`${key}.google`, t)) ?? site_title(input.title, site_name)

    const nearest = nearest_entry(path ?? '/')
    const template = input.share_picture ?? (item ? `${PICTURES}/${item.file}.jpg` : undefined)
        ?? (entry || nearest.issues || !input.meta_image ? `${PICTURES}/${(entry ?? nearest).key}.jpg` : undefined)

    return {
        document_title,
        title,
        description,
        image: template ? new URL(template, input.origin).href : input.meta_image as string,
        image_alt: title,
        from_template: template !== undefined,
    }
}
