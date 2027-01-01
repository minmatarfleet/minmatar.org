/**
 * Literal-name tests for #3416 behaviours that are otherwise covered only by
 * Storybook play() tests or a generated test.each (the test-plan check runs
 * literal vitest names).
 */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'

import PageBreadcrumbs from '@components/page/PageBreadcrumbs.astro'
import Dialog from '@components/blocks/Dialog.astro'

test('a breadcrumb parent named like the current page is dropped', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(PageBreadcrumbs, {
        props: {
            breadcrumbs: [
                { accumulated_path: '/intel/', page_title: 'Tools' },
                { accumulated_path: '/intel/timers/', page_title: 'Structure timers history' },
                { accumulated_path: '/universe/timers/history/', page_title: 'Structure timers history' },
            ],
        },
        request: new Request('http://localhost:4321/universe/timers/history/'),
    })
    expect(html.match(/Structure timers history/g)).toHaveLength(1)
    expect(html).toContain('/universe/timers/history/')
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
