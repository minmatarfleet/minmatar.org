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

test('the search icon is level with the steps, and each step tucks into the one before', async ({ visit }) => {
    // An order's tab has both kinds of step: ones that open a list, and plain links.
    const { page } = await visit('admin', '/industry/orders/3817/coordinators/', { expect_status: 200 })
    const icon = await page.locator('main .breadcrumbs svg').first().evaluate((node) => {
        const { top, height } = node.getBoundingClientRect()
        return { top, height }
    })
    const steps = await page.locator('main .crumbs > li > a, main .crumbs .hub-button').evaluateAll((nodes) => nodes.map((node) => {
        const { top, height, left, right } = node.getBoundingClientRect()
        return { top, height, left, right }
    }))
    assert.ok(steps.length > 2, `${steps.length} steps`)
    for (const [index, step] of steps.entries()) {
        assert.ok(Math.abs(step.top - icon.top) <= 0.5 && Math.abs(step.height - icon.height) <= 0.5, `step ${index + 1} is ${step.height}px high at ${step.top}, the icon ${icon.height}px at ${icon.top}`)
        if (index > 0) assert.ok(step.left < steps[index - 1].right, `step ${index + 1} starts at ${step.left}, after ${steps[index - 1].right}`)
    }
})
