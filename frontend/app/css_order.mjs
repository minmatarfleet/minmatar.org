import { createHash } from 'node:crypto'
import { parse } from 'node:path'
import { isCSSRequest } from 'vite'

/**
 * Keeps the order in which a page loads its CSS as it was in Astro 5.
 *
 * Two rules as strong as each other are settled by which comes last, and pages rely on that (a list
 * inside a Flexblock setting its own margin, a guide restyling its headings). Two things in Astro 7
 * change the order:
 *
 * - Astro 5 put the CSS used by the same set of pages in one file. Astro 7 leaves the server build's
 *   grouping to the bundler, which mixes them. `css_group` is Astro 5's grouping.
 * - A component with a view transition now imports Astro's transition CSS before everything else, not
 *   after. It shares a file with the site-wide CSS, which then loads after a page's own.
 */
const PAGE_ENTRY = 'virtual:astro:page:'

const TRANSITION_CSS = /^import\s*["'][^"']*viewtransitions\.css["'];?[ \t]*/m

/** A compiled component with its transition CSS imported last. */
export function transitions_last(code) {
    const found = TRANSITION_CSS.exec(code)
    return found ? `${code.replace(TRANSITION_CSS, '')}\n${found[0]}` : code
}

/** Ids of the pages that use module `id`, directly or not. */
export function pages_using(id, get_info, seen = new Set(), pages = []) {
    seen.add(id)
    const info = get_info(id)
    if (!info) return pages
    if (info.importers[0]?.includes(PAGE_ENTRY) || info.dynamicImporters[0]?.includes(PAGE_ENTRY)) pages.push(id)
    for (const importer of [...info.importers, ...info.dynamicImporters])
        if (!seen.has(importer)) pages_using(importer, get_info, seen, pages)
    return pages
}

/** The stylesheet for a CSS module, or null for any other module. */
export function css_group(id, get_info) {
    if (!isCSSRequest(id) || /[?&](raw|url|inline)\b/.test(id)) return null
    const pages = pages_using(id, get_info)
    if (!pages.length) return null
    const hash = createHash('sha256').update([...pages].sort().join('\n')).digest('hex').slice(0, 8)
    return `${parse(pages[0]).name.replace(/[.[\]_]+/g, '_')}.${hash}`
}

/** @returns {import('vite').Plugin} */
export function css_order() {
    return {
        name: 'fl33t:css-order',
        apply: 'build',
        applyToEnvironment: (environment) => environment.name === 'ssr',
        transform(code, id) {
            if (!id.endsWith('.astro') || !TRANSITION_CSS.test(code)) return
            return { code: transitions_last(code), map: null }
        },
        outputOptions(options) {
            return {
                ...options,
                codeSplitting: {
                    ...(typeof options.codeSplitting === 'object' ? options.codeSplitting : {}),
                    groups: [
                        { name: (id, context) => css_group(id, (module) => context.getModuleInfo(module)), minSize: 0, priority: 100 },
                        ...(options.codeSplitting?.groups ?? []),
                    ],
                },
            }
        },
    }
}
