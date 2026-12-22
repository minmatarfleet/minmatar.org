// The Market, Ships, Industry and Alliance landing pages (#3762): every link on one screen.

import { assert, test } from '../harness.mjs'

const PAGES = [
    { path: '/market/', links: 5 },
    { path: '/ships/', links: 3 },
    { path: '/industry/', links: 3 },
    { path: '/alliance/', links: 5 },
]

for (const width of ['desktop', 'phone']) {
    for (const { path, links } of PAGES) {
        test(`${path} fits every card on one screen @${width}`, async ({ visit }) => {
            const { page } = await visit('member', path, { width, expect_status: 200 })
            const cards = page.locator('.landing-card')
            assert.equal(await cards.count(), links)

            const { bottom, extra } = await page.evaluate(() => ({
                bottom: [...document.querySelectorAll('.landing-card')].at(-1).getBoundingClientRect().bottom - window.innerHeight,
                extra: document.documentElement.scrollWidth - window.innerWidth,
            }))
            assert.ok(bottom <= 0, `the last card ends ${bottom}px below the screen`)
            assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)

            if (width === 'phone') {
                const heights = await cards.evaluateAll((all) => all.map((card) => Math.round(card.getBoundingClientRect().height)))
                assert.equal(new Set(heights).size, 1, `the rows are ${heights.join(', ')}px high`)
            }
        })
    }
}

test('the Market ops card counts what to restock, and its picture opens the page', async ({ visit }) => {
    const { page } = await visit('anonymous', '/market/', { expect_status: 200 })
    const card = page.getByRole('link', { name: /Market ops/ }).filter({ hasText: 'Restock 11 items and 2 ships.' })
    await card.click({ position: { x: 20, y: 20 } })
    await page.waitForURL('**/market/ops/')
})

test('a guest gets no SRP card', async ({ visit }) => {
    const { page } = await visit('anonymous', '/ships/', { expect_status: 200 })
    assert.equal(await page.locator('.landing-card').count(), 2)
})
