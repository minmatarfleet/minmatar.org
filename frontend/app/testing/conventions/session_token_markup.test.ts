import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'

// The pilot's session token (the httpOnly auth_token cookie) stays on the server.
// Client scripts call the same-origin route src/pages/api/session/[...path].ts,
// which adds it; components pass a `signed_in` boolean instead of the token.

const COMPONENTS = join(__dirname, '../../src/components')
const PAGES = join(__dirname, '../../src/pages')
// The one place the token is shown on purpose: the account page asks for it
// with htmx only when the pilot presses Get token.
const SHOWS_THE_TOKEN = ['partials/auth_token_component.astro']

const PATTERNS: { name: string, pattern: RegExp, template_only?: boolean }[] = [
    { name: 'authToken/auth_token key in a client config object', pattern: /\b(?:authToken|auth_token)\s*:(?!\s*(?:string|boolean|number|false|true)\b)/ },
    { name: 'JSON.stringify of the token', pattern: /JSON\.stringify\(\s*(?:auth_token|authToken)\b/ },
    { name: 'token rendered as text', pattern: /(?<![=\w])\{\s*(?:auth_token|authToken)\s*\}/, template_only: true },
    { name: 'bearer header built in client code', pattern: /['"`]Bearer\s*['"`]\s*\+|`Bearer \$\{/ },
]

/** x-data / data-* / hx-* attribute expressions: `attr={...}` with balanced braces. */
function attribute_expressions(text: string): string[] {
    const found: string[] = []
    const start = /\b(?:x-data|x-init|data-[\w-]+|hx-[\w-]+|:[\w-]+|x-bind:[\w-]+)=\{/g
    for (const match of text.matchAll(start)) {
        let depth = 1
        let i = match.index! + match[0].length
        for (; i < text.length && depth > 0; i++) {
            if (text[i] === '{') depth++
            else if (text[i] === '}') depth--
        }
        found.push(text.slice(match.index!, i))
    }
    return found
}

/** Lines that only describe the token (comments) are not markup. */
function strip_comments(text: string): string {
    return text
        .replace(/\/\*[\s\S]*?\*\//g, '')
        .replace(/<!--[\s\S]*?-->/g, '')
        .replace(/^\s*\/\/.*$/gm, '')
}

/** An .astro file's template (after the frontmatter fence); a script module has none. */
function template(path: string, text: string): string {
    if (!path.endsWith('.astro')) return ''
    const match = text.match(/^\s*---[\s\S]*?\n---/)
    return match ? text.slice(match[0].length) : text
}

function component_files(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
        const path = join(dir, name)
        if (statSync(path).isDirectory()) return component_files(path)
        return /\.(astro|ts|js)$/.test(name) ? [path] : []
    })
}

export function token_markup_offenders(files: { path: string, text: string }[]): string[] {
    const offenders: string[] = []
    for (const { path, text } of files) {
        const code = strip_comments(text)
        const markup = template(path, code)
        for (const { name, pattern, template_only } of PATTERNS)
            if (pattern.test(template_only ? markup : code)) offenders.push(`${path}: ${name}`)
        for (const expression of attribute_expressions(code))
            if (/\b(?:auth_token|authToken)\b/.test(expression))
                offenders.push(`${path}: token inside ${expression.split('=')[0]}`)
    }
    return offenders
}

describe('session token stays out of page markup', () => {
    it('no page or partial renders auth_token, except the one that shows it on request', () => {
        const files = component_files(PAGES)
            .map((path) => ({ path: relative(PAGES, path), text: readFileSync(path, 'utf8') }))
            // Server-side routes (.ts) send the token to the API on purpose.
            .filter(({ path }) => path.endsWith('.astro') && !SHOWS_THE_TOKEN.includes(path))
        expect(files.length).toBeGreaterThan(0)
        expect(token_markup_offenders(files)).toEqual([])
    })

    it('no component renders auth_token into markup or client config', () => {
        const files = component_files(COMPONENTS).map((path) => ({
            path: relative(COMPONENTS, path),
            text: readFileSync(path, 'utf8'),
        }))
        expect(files.length).toBeGreaterThan(0)
        expect(token_markup_offenders(files)).toEqual([])
    })

    it('flags each way the token used to reach the page', () => {
        const cases = [
            "x-data={`prefs(${JSON.stringify(auth_token)})`}",
            "const config_json = JSON.stringify({ authToken: auth_token })",
            "<div data-config={auth_token}></div>",
            "<span>{auth_token}</span>",
            "headers: { Authorization: 'Bearer ' + token }",
        ]
        for (const text of cases)
            expect(token_markup_offenders([{ path: 'Example.astro', text }]), text).not.toEqual([])
    })

    it('allows server-side use and passing a signed_in flag', () => {
        const text = [
            'interface Props { auth_token: string }',
            'const signed_in = Boolean(get_request_user(Astro).auth_token)',
            'const data = await get_learning_me(auth_token)',
            '<Child auth_token={auth_token} signed_in={signed_in} />',
            "const config_json = JSON.stringify({ signedIn: signed_in })",
        ].join('\n')
        expect(token_markup_offenders([{ path: 'Example.astro', text }])).toEqual([])
    })
})
