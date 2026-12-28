import sanitize from 'sanitize-html'
import { marked, type Renderer } from 'marked'

import {
    renderer as site_renderer,
    EXTERNAL_LINK_X_DATA,
    EXTERNAL_LINK_X_ON_CLICK,
} from '@helpers/marked'

/**
 * HTML a pilot wrote (Markdown output, query-string messages) goes through
 * here before `set:html`. marked passes raw HTML through untouched, so
 * without this a corp page, post or briefing could run script for everyone
 * who opens it. Only formatting survives: no script, no event handlers, no
 * javascript: links, and no Alpine attributes except the constant ones the
 * site's own link renderer adds to off-site links.
 */
// A YouTube video id is exactly 11 URL-safe characters; the embed builds its iframe URL from it.
export const YOUTUBE_VIDEO_ID = /^[A-Za-z0-9_-]{11}$/
const POSTER_QUALITIES = new Set(['default', 'mqdefault', 'hqdefault', 'sddefault', 'maxresdefault'])

const OPTIONS: sanitize.IOptions = {
    allowedTags: [
        ...sanitize.defaults.allowedTags,
        'img', 'del', 'details', 'summary', 'input',
        // YouTube embeds in posts (the editor's YT button), and Reddit
        // embeds, limited to the hosts below.
        'lite-youtube', 'iframe',
    ],
    allowedAttributes: {
        a: ['href', 'name', 'target', 'title', 'rel', 'x-data', 'x-on:click.prevent'],
        img: ['src', 'alt', 'title', 'width', 'height', 'loading', 'class', 'data-zoomable'],
        // No `params`, `title` or `playlabel`: the element writes them into markup it builds itself.
        'lite-youtube': ['videoid', 'posterquality', 'autoload'],
        iframe: ['src', 'width', 'height', 'title', 'allow', 'allowfullscreen', 'frameborder', 'scrolling', 'sandbox'],
        code: ['class'],
        div: ['class'],
        span: ['class'],
        p: ['class'],
        td: ['align'],
        th: ['align'],
        ol: ['start'],
        // GFM task list boxes.
        input: ['type', 'checked', 'disabled'],
    },
    allowedSchemes: ['http', 'https', 'mailto'],
    allowedIframeHostnames: ['embed.reddit.com', 'www.youtube.com', 'www.youtube-nocookie.com'],
    allowIframeRelativeUrls: false,
    // An iframe whose host isn't allowed loses its src: drop it whole.
    exclusiveFilter: (frame) =>
        (frame.tag === 'iframe' && !frame.attribs.src) ||
        (frame.tag === 'lite-youtube' && !YOUTUBE_VIDEO_ID.test(frame.attribs.videoid ?? '')),
    transformTags: {
        'lite-youtube': (tag_name, attribs) => ({
            tagName: tag_name,
            attribs: {
                ...attribs,
                ...(attribs.posterquality && !POSTER_QUALITIES.has(attribs.posterquality) ? { posterquality: 'hqdefault' } : {}),
            },
        }),
        a: (tag_name, attribs) => {
            const kept = { ...attribs }
            if (kept['x-data'] !== EXTERNAL_LINK_X_DATA) delete kept['x-data']
            if (kept['x-on:click.prevent'] !== EXTERNAL_LINK_X_ON_CLICK) delete kept['x-on:click.prevent']
            return { tagName: tag_name, attribs: kept }
        },
        input: (tag_name, attribs) => ({
            tagName: tag_name,
            attribs: { ...attribs, type: 'checkbox', disabled: '' },
        }),
    },
}

export function sanitize_html(html: string | null | undefined): string {
    return html ? sanitize(html, OPTIONS) : ''
}

const eve_font_to_span = (_tag_name: string, { color, size, face }: sanitize.Attributes) => {
    const style = [
        size && `font-size:${size}px`,
        // EVE writes #aarrggbb: drop the alpha.
        color && `color:#${color.substring(3)}`,
        face && `font-family:${face}`,
    ].filter(Boolean).join(';')

    return { tagName: 'span', attribs: (style ? { style } : {}) as sanitize.Attributes }
}

// EVE in-game bios: only the formatting EVE's bio editor makes, with the
// colour, size and font moved from <font> onto a <span> style. No images or
// embeds, so a bio can't load a third-party pixel for every pilot who opens it.
const EVE_HTML_OPTIONS: sanitize.IOptions = {
    ...OPTIONS,
    allowedTags: ['b', 'i', 'u', 'strong', 'em', 'br', 'p', 'span', 'a'],
    allowedAttributes: {
        a: ['href', 'title', 'target', 'rel'],
        span: ['style'],
    },
    allowedIframeHostnames: [],
    exclusiveFilter: undefined,
    transformTags: { ...OPTIONS.transformTags, font: eve_font_to_span },
    allowedStyles: {
        span: {
            'color': [/^#[0-9a-f]{3,8}$/i],
            'font-size': [/^\d{1,3}(\.\d+)?px$/],
            'font-family': [/^[\w\s,'"-]+$/],
        },
    },
}

/** HTML from an EVE bio (anyone in EVE writes one), safe to `set:html`. */
export function sanitize_eve_html(html: string | null | undefined): string {
    return html ? sanitize(html, EVE_HTML_OPTIONS) : ''
}

export interface RenderMarkdownOptions {
    inline?:    boolean;
    breaks?:    boolean;
    renderer?:  Renderer;
}

/** Markdown a pilot wrote, as HTML that is safe to `set:html`. */
export function render_markdown(markdown: string | null | undefined, options: RenderMarkdownOptions = {}): string {
    if (!markdown) return ''

    const { inline = false, breaks, renderer = site_renderer } = options
    const parse_options = { renderer, async: false as const, ...(breaks === undefined ? {} : { breaks }) }
    const html = inline
        ? marked.parseInline(markdown, parse_options) as string
        : marked.parse(markdown, parse_options) as string

    return sanitize_html(html)
}

/**
 * A URL a pilot typed, for an href: a site path (`/…`) or an http(s) link,
 * otherwise null so the caller renders no link. Stops `javascript:` and other
 * schemes that run script when the link is clicked.
 */
export function safe_href(url: string | null | undefined): string | null {
    const value = url?.trim()
    if (!value) return null
    if (value.startsWith('/')) return /^\/[\/\\]/.test(value) ? null : value

    try {
        const parsed = new URL(value)
        return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? value : null
    } catch {
        return null
    }
}
