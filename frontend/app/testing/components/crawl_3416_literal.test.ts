/**
 * Literal-name tests for #3416 behaviours that are otherwise covered only by
 * Storybook play() tests or a generated test.each (the test-plan check runs
 * literal vitest names).
 */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { expect, test } from 'vitest'

import PageBreadcrumbs from '@components/page/PageBreadcrumbs.astro'
import Dialog from '@components/blocks/Dialog.astro'

const PAGES = join(__dirname, '../../src/pages')

function astro_files(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
        const path = join(dir, name)
        return statSync(path).isDirectory() ? astro_files(path) : path.endsWith('.astro') ? [path] : []
    })
}

test('every industry and market page trail starts at its section root', () => {
    const roots = { industry: 'industry.page_title', market: 'market.page_title' } as const
    let checked = 0
    for (const [section, title_key] of Object.entries(roots)) {
        for (const file of astro_files(join(PAGES, section))) {
            const source = readFileSync(file, 'utf8')
            if (!source.includes('const breadcrumbs = [')) continue
            const first = source.split('const breadcrumbs = [')[1].split('\n').find((line) => line.trim().startsWith('{'))
            expect(first, file).toContain(`t('${title_key}')`)
            expect(first, file).toMatch(new RegExp(`accumulated_path: (translatePath\\()?'/${section}/'`))
            checked++
        }
    }
    expect(checked).toBeGreaterThan(0)
})

test('a breadcrumb parent named like the current page is dropped', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(PageBreadcrumbs, {
        props: {
            breadcrumbs: [
                { accumulated_path: '/intel/', page_title: 'Tools' },
                { accumulated_path: '/intel/timers/', page_title: 'Structure timers history' },
                { accumulated_path: '/intel/timers/history/', page_title: 'Structure timers history' },
            ],
        },
        request: new Request('http://localhost:4321/intel/timers/history/'),
    })
    expect(html.match(/Structure timers history/g)).toHaveLength(1)
    expect(html).toContain('/intel/timers/history/')
    expect(html).not.toContain('href="/intel/timers/"')
})

test('the dialog close button has an accessible name', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(Dialog, {
        props: { close_button: true },
        request: new Request('http://localhost:4321/'),
    })
    expect(html).toMatch(/class="[^"]*dialog-close[^"]*"[^>]*aria-label="Close"|aria-label="Close"[^>]*class="[^"]*dialog-close/)
})
