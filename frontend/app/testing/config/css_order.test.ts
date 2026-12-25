// The order a page loads its CSS in decides which of two equally strong rules wins.
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { compileString } from 'sass'
import { afterAll, expect, test } from 'vitest'
import { build, type Rolldown } from 'vite'
import config from '../../astro.config.mjs'
import { css_group, css_order, transitions_last } from '../../css_order.mjs'

type Info = { importers: string[]; dynamicImporters: string[] }
const by = (...importers: string[]): Info => ({ importers, dynamicImporters: [] })
const page = (name: string) => by(`\0virtual:astro:page:src/pages/${name}@_@astro`)

const GRAPH: Record<string, Info> = {
    '/src/pages/a.astro': page('a'),
    '/src/pages/[b].astro': page('[b]'),
    '/src/layout.astro': by('/src/pages/a.astro', '/src/pages/[b].astro'),
    '/src/card.astro': by('/src/pages/a.astro', '/src/list.astro'),
    '/src/list.astro': by('/src/card.astro', '/src/pages/a.astro'),
    '/src/base.scss': by('/src/layout.astro'),
    '/src/theme.css': by('/src/pages/a.astro', '/src/pages/[b].astro'),
    '/src/card.css': by('/src/card.astro'),
    '/src/list.css': by('/src/list.astro'),
    '/src/b.css': by('/src/pages/[b].astro'),
    '/src/unused.css': by(),
}
const group = (id: string) => css_group(id, (module: string) => GRAPH[module.split('?')[0]!] ?? null)

const folder = mkdtempSync(join(process.cwd(), 'node_modules/.css-order-'))
afterAll(() => rmSync(folder, { recursive: true, force: true }))

test('CSS used by the same pages shares a stylesheet, and other CSS has its own', () => {
    expect(group('/src/base.scss')).toBe(group('/src/theme.css'))
    expect(group('/src/card.css')).toBe(group('/src/list.css'))
    expect(new Set(['/src/base.scss', '/src/card.css', '/src/b.css'].map(group)).size).toBe(3)
})

test('a page name with brackets makes a plain file name', () => {
    expect(group('/src/b.css')).toMatch(/^_b_\.[0-9a-f]{8}$/)
})

test('only stylesheets are grouped', () => {
    for (const id of ['/src/layout.astro', '/src/base.scss?raw', '/src/base.scss?inline', '/src/base.scss?url', '/src/unused.css'])
        expect(group(id), id).toBeNull()
})

test("Astro's transition CSS is imported after a component's own", () => {
    const compiled = 'import "a";\nimport "/astro/components/viewtransitions.css";\nimport Card from "card";\nconst x = 1'
    const moved = transitions_last(compiled)
    expect(moved.match(/viewtransitions/g)).toHaveLength(1)
    expect(moved.indexOf('viewtransitions')).toBeGreaterThan(moved.indexOf('import Card'))
    expect(transitions_last('import "a"')).toBe('import "a"')
})

test('the site build uses it, and a build writes one stylesheet per group', async () => {
    expect((config.vite!.plugins as any[]).flat().some((plugin) => plugin?.name === 'fl33t:css-order')).toBe(true)
    mkdirSync(join(folder, 'src'))
    const write = (name: string, text: string) => writeFileSync(join(folder, 'src', name), text)
    write('one.js', 'import "./shared.css"; import "./also.css"; import "./one.css"; export const one = 1')
    write('two.js', 'import "./also.css"; import "./shared.css"; export const two = 2')
    write('shared.css', '.shared{color:red}')
    write('also.css', '.also{color:red}')
    write('one.css', '.one{color:red}')
    const ENTRY = 'virtual:astro:page:'
    const { outputOptions } = css_order() as unknown as { outputOptions: Rolldown.Plugin['outputOptions'] }
    const result = await build({
        root: folder,
        configFile: false,
        logLevel: 'silent',
        plugins: [{
            name: 'pages',
            resolveId: (id: string) => id.startsWith(ENTRY) ? `\0${id}` : undefined,
            load: (id: string) => id.startsWith(`\0${ENTRY}`) ? `export * from ${JSON.stringify(join(folder, 'src', id.split(':').pop()!))}` : undefined,
        }, { name: 'groups', outputOptions } as any],
        build: { write: false, ssr: true, cssCodeSplit: true, ssrEmitAssets: true, rollupOptions: { input: [`${ENTRY}one.js`, `${ENTRY}two.js`] } },
    } as any) as any
    const sheets = [result].flat().flatMap((r: any) => r.output)
        .filter((o: any) => o.fileName.endsWith('.css')).map((o: any) => String(o.source))
    const holding = (name: string) => sheets.findIndex((css) => css.includes(name))
    expect(sheets).toHaveLength(2)
    expect(holding('.shared')).toBe(holding('.also'))
    expect(holding('.one')).not.toBe(holding('.shared'))
})

test("the fittings list hides the outline label in any order: its rules are stronger than the label's own", () => {
    const source = readFileSync('src/components/blocks/FittingBrowser.astro', 'utf-8')
    const { css } = compileString(source.match(/<style[^>]*>([\s\S]*)<\/style>/)![1]!)
    const hiding = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
        .filter(([, , body]) => body!.includes('display: none'))
        .flatMap(([, selectors]) => selectors!.split(','))
        .filter((selector) => selector.trim().endsWith('.ship-outline-label'))
    expect(hiding).toHaveLength(2)
    // The label's own style is its class and Astro's scope attribute, so two.
    for (const selector of hiding) expect(selector.match(/\.[\w-]+/g)!.length, selector.trim()).toBeGreaterThan(2)
})
