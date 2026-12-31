import assert from 'node:assert/strict'

import { test } from '../harness.mjs'

// The path at the top starts on the title's left edge. Past 1440px the column is centred, which is where the two
// used to come apart, so the usual desktop width doesn't show it.

const WIDTHS = [1280, 1440, 1536, 1920, 2560]

test('the path starts on the edge of the title at every desktop width', async ({ visit }) => {
    const pages = [
        ['member', '/account/', 'main .page-layout__body'],
        ['member', '/ships/srp/', 'main h1'],
        ['admin', '/admin/', 'main h1'],
    ]
    for (const [who, path, edge] of pages) {
        const { page } = await visit(who, path, { expect_status: 200 })
        for (const width of WIDTHS) {
            await page.setViewportSize({ width, height: 900 })
            const left = (selector) => page.locator(selector).first().evaluate((node) => node.getBoundingClientRect().left)
            const [crumbs, content] = [await left('main .breadcrumbs'), await left(edge)]
            assert.ok(Math.abs(crumbs - content) <= 2, `${path} at ${width}px: the path starts at ${crumbs}, the content at ${content}`)
            if (process.env.E2E_SHOTS && path === '/account/') await page.screenshot({ path: `${process.env.E2E_SHOTS}/breadcrumb-${width}.png` })
        }
    }
})
