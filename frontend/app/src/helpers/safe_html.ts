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
const OPTIONS: sanitize.IOptions = {
    allowedTags: [
        ...sanitize.defaults.allowedTags,
        'img', 'del', 'details', 'summary', 'input',
        // YouTube embeds in posts (the editor's YT button).
        'lite-youtube',
    ],
    allowedAttributes: {
        a: ['href', 'name', 'target', 'title', 'rel', 'x-data', 'x-on:click.prevent'],
        img: ['src', 'alt', 'title', 'width', 'height', 'loading', 'class', 'data-zoomable'],
        'lite-youtube': ['videoid', 'posterquality', 'autoload', 'title', 'params', 'playlabel'],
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
    transformTags: {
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
