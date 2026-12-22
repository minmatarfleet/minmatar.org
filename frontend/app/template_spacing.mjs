import { parseAst } from 'vite'

/**
 * Keeps the spacing between inline elements as it was in Astro 5.
 *
 * Astro 5's compiler dropped the whitespace between tags in a component whose template starts with
 * an expression (`{rows.length > 0 && <div>…</div>}`), all the way down. Astro 7's keeps it, which
 * puts a space between inline items: a few pixels each, enough to push a tab into its "More" menu.
 * Only whitespace on its own goes: a space next to text stays, and so does everything in a `<pre>`.
 */
const WHITESPACE = /^[ \t\r\n\f]+$/
const RAW = new Set(['pre', 'textarea', 'script', 'style', 'listing', 'iframe', 'noembed', 'noframes', 'plaintext', 'xmp', 'math'])
const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'])
// Before any of the page's own elements the old compiler was still looking for the document's start.
const HEAD = new Set(['link', 'meta', 'base', 'style', 'script', 'title', 'noscript', 'template'])
// Calls the compiler writes inside a template that aren't content.
const SILENT = new Set(['$$maybeRenderHead', '$$renderHead', '$$renderScript', '$$defineScriptVars', '$$templateEnter', '$$templateExit'])

// Components the rule below gets wrong, where it would show: all their whitespace stayed, or all went.
const KEPT = [
    '/src/components/blocks/CampaignStatBar.astro',
    '/src/components/blocks/ErrorRefetch.astro',
    '/src/components/blocks/FleetFeed.astro',
    '/src/components/blocks/HtmxPager.astro',
    '/src/components/blocks/TribeInvitationList.astro',
    '/src/components/blocks/isk-guide/IskDeeper.astro',
    '/src/components/blocks/newsletter/NewsletterIssue.astro',
    '/src/pages/partials/affiliation_impact_component.astro',
    '/src/pages/partials/doctrine_details_component.astro',
    '/src/pages/partials/industry_orders_component.astro',
    '/src/pages/partials/products_component.astro',
    '/src/pages/partials/propaganda_posts_list_component.astro',
    '/src/pages/partials/srp_initial_form_component.astro',
    '/src/pages/partials/tasks_assignees_component.astro',
]
const DROPPED = [
    '/src/pages/fleets/upcoming.astro',
    '/src/pages/partials/corporation_application_activity_component.astro',
    '/src/pages/partials/refresh_discord_roles_component.astro',
]

const is_render = (node) => node?.type === 'TaggedTemplateExpression' && node.tag.name === '$$render'
const called = (node) => (node?.type === 'CallExpression' ? node.callee.name : undefined)
const is_fragment = (node) => called(node) === '$$renderComponent' && node.arguments[2]?.name === 'Fragment'

const is_plain_expression = (token) =>
    token?.type === 'expression' && !['$$renderComponent', '$$renderSlot'].includes(called(token.expression))

/** Every `$$render` template inside `node`, outermost first. */
function templates(node, found = []) {
    if (!node || typeof node !== 'object') return found
    if (Array.isArray(node)) {
        for (const item of node) templates(item, found)
        return found
    }
    if (is_render(node)) {
        found.push(node.quasi)
        return found
    }
    for (const key in node) if (key !== 'type' && key !== 'start' && key !== 'end') templates(node[key], found)
    return found
}

/** A template as a flat list of tags, comments, text and expressions, with where each is in the code. */
function* tokens(quasi, code) {
    let tag = null
    for (let index = 0; index < quasi.quasis.length; index++) {
        const { start, end } = text_range(quasi, index, code)
        let at = start
        while (at < end) {
            if (tag) {
                // Inside a tag: skip quoted attributes to its closing bracket.
                const character = code[at++]
                if (tag.quote) tag.quote = character === tag.quote ? '' : tag.quote
                else if (character === '"' || character === "'") tag.quote = character
                else if (character === '>') {
                    yield { type: tag.closing ? 'close' : 'open', name: tag.name, empty: VOID.has(tag.name) || code[at - 2] === '/' }
                    tag = null
                }
                continue
            }
            const rest = code.slice(at, end)
            if (rest.startsWith('<!--')) {
                const close = rest.indexOf('-->')
                at = close < 0 ? end : at + close + 3
                yield { type: 'comment' }
                continue
            }
            const name = /^<(\/?)([a-zA-Z][^\s/>]*)/.exec(rest)
            if (name) {
                tag = { closing: !!name[1], name: name[2].toLowerCase(), quote: '' }
                at += name[0].length
                continue
            }
            const next = rest.slice(1).search(/<(?=[a-zA-Z/!])/)
            const stop = next < 0 ? end : at + 1 + next
            yield { type: 'text', start: at, end: stop }
            at = stop
        }
        const expression = quasi.expressions[index]
        if (expression && !tag) yield { type: 'expression', expression }
    }
}

/** The text of one part of a template, whether or not the parser counts the ` ${ } around it. */
function text_range(quasi, index, code) {
    const { start, end } = quasi.quasis[index]
    if (quasi.quasis[0].start !== quasi.start) return { start, end }
    return { start: start + 1, end: end - (index === quasi.quasis.length - 1 ? 1 : 2) }
}

/** A call's slots (a component's children) and any other templates in an expression, in order. */
function inner_templates(expression) {
    const slots = called(expression) === '$$renderComponent' ? expression.arguments[4] : undefined
    return {
        slots: slots ? templates(slots) : [],
        others: slots ? templates(expression.arguments.slice(0, 4)) : templates(expression),
    }
}

/**
 * Adds to `cuts` the whitespace Astro 5 left out of a template and everything inside it.
 * `all`: all of it. `fragment`: the template is a fragment's children, where the whitespace after an
 * expression goes, and before one that comes first.
 */
function find_cuts(quasi, code, cuts, { all, fragment = false }) {
    let raw = 0
    let depth = 0
    let after_expression = false
    const parts = [...tokens(quasi, code)].filter((token) => !SILENT.has(called(token.expression)))
    for (const [index, token] of parts.entries()) {
        if (token.type === 'text') {
            const loose = WHITESPACE.test(code.slice(token.start, token.end))
            const beside_expression = after_expression || (index === 0 && is_plain_expression(parts[1]))
            if (loose && !raw && (all || (fragment && depth === 0 && beside_expression))) cuts.push(token)
            if (!loose) after_expression = false
            continue
        }
        if (token.type === 'expression') {
            after_expression = is_plain_expression(token)
            const { slots, others } = inner_templates(token.expression)
            for (const inner of slots) find_cuts(inner, code, cuts, { all: all && !raw, fragment: is_fragment(token.expression) })
            for (const inner of others) find_cuts(inner, code, cuts, { all: all && !raw })
            continue
        }
        after_expression = false
        if (token.type === 'open' && !token.empty) {
            depth++
            if (RAW.has(token.name)) raw++
        } else if (token.type === 'close') {
            depth--
            if (RAW.has(token.name)) raw--
        }
    }
}

/** A compiled component with the whitespace Astro 5 gave it. */
export function astro_5_spacing(code, id = '') {
    if (!code.includes('$$createComponent(')) return code
    const root = templates(parseAst(code).body).at(-1)
    if (!root) return code
    const cuts = []
    let depth = 0
    // null until the page's first own element, component or expression says which.
    let expression_first = KEPT.some((file) => id.endsWith(file)) ? false : null
    const dropped = DROPPED.some((file) => id.endsWith(file))
    const has_style = code.includes('?astro&type=style')
    for (const token of tokens(root, code)) {
        if (token.type === 'open') {
            if (!HEAD.has(token.name)) expression_first ??= false
            if (!token.empty) depth++
        } else if (token.type === 'close') depth--
        else if (token.type === 'text') {
            if (depth === 0 && expression_first && WHITESPACE.test(code.slice(token.start, token.end))) cuts.push(token)
        } else if (token.type === 'expression') {
            const name = called(token.expression)
            if (SILENT.has(name) || name === '$$renderSlot') continue
            if (depth === 0) expression_first ??= name !== '$$renderComponent' || is_fragment(token.expression)
            const all = dropped || (depth === 0 && expression_first && (name !== '$$renderComponent' || is_fragment(token.expression)))
            const { slots, others } = inner_templates(token.expression)
            for (const inner of slots) find_cuts(inner, code, cuts, { all, fragment: is_fragment(token.expression) })
            for (const inner of others) find_cuts(inner, code, cuts, { all })
        }
    }
    let result = ''
    let from = 0
    for (const { start, end } of cuts.sort((a, b) => a.start - b.start)) {
        result += code.slice(from, start)
        from = end
    }
    const { end } = text_range(root, root.quasis.length - 1, code)
    result += code.slice(from, end)
    // The space before a component's <style>.
    if (!expression_first && has_style && !/\s$/.test(result)) result += ' '
    return result + code.slice(end)
}

/** @returns {import('vite').Plugin} */
export function template_spacing() {
    return {
        name: 'fl33t:template-spacing',
        transform(code, id) {
            if (!id.endsWith('.astro')) return
            const result = astro_5_spacing(code, id)
            return result === code ? undefined : { code: result, map: null }
        },
    }
}
