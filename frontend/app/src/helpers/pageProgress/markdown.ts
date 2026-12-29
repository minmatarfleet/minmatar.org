import { marked, Renderer } from 'marked'
import { renderer as baseRenderer } from '@helpers/marked'
import { extractMarkdownSections, slugifySectionId } from '@helpers/pageProgress/sections'

/**
 * Parse markdown so each `##` heading gets `id` + `data-section-id`
 * matching {@link extractMarkdownSections}.
 */
export function parseMarkdownWithSections(markdown: string): string {
    const sections = extractMarkdownSections(markdown)
    const idByRawTitle = new Map(sections.map((section) => [section.title, section.id]))
    const usedIds = new Set<string>()

    const progressRenderer = new Renderer()
    progressRenderer.link = baseRenderer.link.bind(baseRenderer)

    progressRenderer.heading = (text: string, level: number, raw: string) => {
        if (level !== 2) {
            return `<h${level}>${text}</h${level}>\n`
        }

        const title = (raw || text).replace(/<[^>]+>/g, '').trim()
        let id = idByRawTitle.get(title)
        if (!id) {
            id = slugifySectionId(title)
            if (usedIds.has(id)) {
                let n = 2
                while (usedIds.has(`${id}-${n}`)) n += 1
                id = `${id}-${n}`
            }
        }
        usedIds.add(id)
        return `<h2 id="${id}" data-section-id="${id}">${text}</h2>\n`
    }

    return marked.parse(markdown, { renderer: progressRenderer }) as string
}

/**
 * Wrap each tagged `##` block in a cruiser-guide-style panel section.
 * Moves `id` / `data-section-id` onto the `<section>` (matches ship guides).
 * With `folds`, each section is a closed row on phones (`_phone-fold.scss`).
 */
export function wrapMarkdownSectionsInPanels(html: string, { folds = false } = {}): string {
    const chunks = html.split(/(?=<h2\b[^>]*\bdata-section-id=)/i)
    const out: string[] = []

    for (const chunk of chunks) {
        const match = chunk.match(/^<h2\b([^>]*)>([\s\S]*?)<\/h2>([\s\S]*)$/i)
        if (!match) {
            if (chunk.trim()) {
                out.push(`<div class="guide-md-preamble">${chunk}</div>`)
            }
            continue
        }

        const attrs = match[1] ?? ''
        const title_html = match[2] ?? ''
        const body_html = match[3] ?? ''
        const id_match = attrs.match(/\bdata-section-id="([^"]+)"/i)
        const id = id_match?.[1] ?? ''
        if (!id) {
            out.push(chunk)
            continue
        }

        out.push(
            folds
                ? `<section id="${id}" data-section-id="${id}" data-fold class="guide-md-section guide-md-panel">` +
                    `<h2 class="guide-md-section__title" data-fold-title>${title_html}</h2>` +
                    `<h2 class="phone-fold__head"><button type="button" data-fold-button aria-expanded="false" aria-controls="fold-${id}">${title_html.replace(/<[^>]+>/g, '')}</button></h2>` +
                    `<div id="fold-${id}" data-fold-body>${body_html}</div>` +
                `</section>`
                : `<section id="${id}" data-section-id="${id}" class="guide-md-section guide-md-panel">` +
                    `<h2 class="guide-md-section__title">${title_html}</h2>` +
                    body_html +
                `</section>`,
        )
    }

    return out.join('\n')
}

export type GuideHtmlPart = {
    html: string
    /** Set when the part is a table: its name, from the heading above it. */
    table_label?: string
}

const HTML_ENTITIES: Record<string, string> = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'" }

/**
 * Split guide HTML at its tables, so GuideMarkdown can put each one in an
 * XFadeScroll: a wide table then scrolls in its own box, not with the page (#4118).
 */
export function split_guide_tables(html: string): GuideHtmlPart[] {
    let heading = ''

    return html.split(/(<table\b[\s\S]*?<\/table>)/i).filter(Boolean).map((part) => {
        if (/^<table\b/i.test(part)) return { html: part, table_label: heading ? `${heading} table` : 'Table' }

        const last = [...part.matchAll(/<h([1-6])\b[^>]*>([\s\S]*?)<\/h\1>/gi)].at(-1)
        if (last) heading = last[2].replace(/<[^>]+>/g, '').replace(/&(?:amp|lt|gt|quot|#39);/g, (entity) => HTML_ENTITIES[entity]).trim()
        return { html: part }
    })
}
