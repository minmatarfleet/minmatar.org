// The Market, Ships, Industry and Alliance landing pages (#3762): every link on one screen.

import { assert, test } from '../harness.mjs'

const PAGES = [
    // Six: the seeded member is a Ship Orders Tester.
    { path: '/market/', links: 6 },
    { path: '/ships/', links: 3 },
    { path: '/industry/', links: 4 },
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

test('the Market seeding card counts the rows Basic lists, and its picture opens them', async ({ visit }) => {
    const { page } = await visit('anonymous', '/market/', { expect_status: 200 })
    const card = page.getByRole('link', { name: /Market seeding/ }).filter({ hasText: /Restock \d+ items and 2 ships\./ })
    const [, items] = /Restock (\d+) items/.exec(await card.textContent())
    await card.click({ position: { x: 20, y: 20 } })
    await page.waitForURL('**/market/ops/')
    await page.locator('[data-seeding-row]').first().waitFor()
    assert.equal(await page.locator('[data-seeding-row]:visible').count(), Number(items))
})

test('a guest gets no SRP card', async ({ visit }) => {
    const { page } = await visit('anonymous', '/ships/', { expect_status: 200 })
    assert.equal(await page.locator('.landing-card').count(), 2)
})
