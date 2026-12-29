// Guides fit a phone (#4118): wide tables scroll in their own box and long links wrap.

import { assert, test } from '../harness.mjs'

const PHONE = 390
// The guides that were wider than a phone, and what is wide in each.
const TABLES = ['isk-ladder', 'faction-warfare-plexing', 'selling-loyalty-points', 'capital-ship-basics']
const LONG_LINKS = 'bookmarks'

async function open_guide(visit, slug) {
    const { page } = await visit('anonymous', `/learning/guides/${slug}/`, { width: 'phone', expect_status: 200 })
    const width = await page.evaluate(() => document.documentElement.scrollWidth)
    assert.ok(width <= PHONE, `${slug} is ${width}px wide on a ${PHONE}px phone`)
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/guide-${slug}.png`, fullPage: true })
    return page
}

test('a wide table scrolls in its own box, and the guide fits the screen @phone', async ({ visit }) => {
    for (const slug of TABLES) {
        const page = await open_guide(visit, slug)
        await page.locator('.guide-md-table.fade-end').first().waitFor()
        const boxes = await page.locator('.guide-md-table').evaluateAll((nodes) => nodes.map((node) => {
            node.scrollLeft = node.scrollWidth
            const last = node.querySelector('tr > :last-child').getBoundingClientRect()
            return { wide: node.scrollWidth > node.clientWidth, right: last.right, edge: node.getBoundingClientRect().right }
        }))
        assert.ok(boxes.some((box) => box.wide), `${slug}: no table is wider than its box`)
        for (const box of boxes) {
            assert.ok(box.edge <= PHONE, `${slug}: a table's box ends at ${box.edge}px`)
            assert.ok(box.right <= box.edge + 1, `${slug}: the last column can't be scrolled into view`)
        }
    }
})

test('a long link wraps inside the guide @phone', async ({ visit }) => {
    const page = await open_guide(visit, LONG_LINKS)
    const rights = await page.locator('.guide-md a').evaluateAll((links) => links.map((link) => link.getBoundingClientRect().right))
    assert.ok(rights.length > 0, 'the guide has no links')
    assert.ok(Math.max(...rights) <= PHONE, `a link ends at ${Math.max(...rights)}px`)
})
