// The Market, Ships, Industry and Alliance landing pages (#3762): every link on one screen.

import { assert, test } from '../harness.mjs'

const PAGES = [
    // Six: the seeded member is a Ship Orders Tester.
    { path: '/market/', links: 6 },
    { path: '/ships/', links: 3 },
    { path: '/industry/', links: 4 },
    { path: '/alliance/', links: 5 },
]

/** The last card of six starts on a phone's first screen, so pilots see there is more. */
const CUT_ON_A_PHONE = 6

for (const width of ['desktop', 'phone']) {
    for (const { path, links } of PAGES) {
        test(`${path} shows every card on one screen @${width}`, async ({ visit }) => {
            const { page } = await visit('member', path, { width, expect_status: 200 })
            const cards = page.locator('.landing-card')
            assert.equal(await cards.count(), links)

            const { last, extra } = await page.evaluate(() => {
                const { top, bottom } = [...document.querySelectorAll('.landing-card')].at(-1).getBoundingClientRect()
                return { last: { top, bottom }, extra: document.documentElement.scrollWidth - window.innerWidth }
            })
            const edge = width === 'phone' && links >= CUT_ON_A_PHONE ? last.top + 44 : last.bottom
            const { height } = page.viewportSize()
            assert.ok(edge <= height, `the last card ends ${edge - height}px below the screen`)
            assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)

            if (width === 'phone') {
                const heights = await cards.evaluateAll((all) => all.map((card) => Math.round(card.getBoundingClientRect().height)))
                assert.equal(new Set(heights).size, 1, `the rows are ${heights.join(', ')}px high`)
            }
        })

        test(`${path} fills every card with its picture @${width}`, async ({ visit }) => {
            const { page } = await visit('member', path, { width, expect_status: 200 })
            const cards = await page.locator('.landing-card').evaluateAll((all) => all.map((card) => {
                const box = card.getBoundingClientRect()
                const picture = card.querySelector('img').getBoundingClientRect()
                return { card: [box.width, box.height], picture: [picture.width, picture.height] }
            }))
            for (const { card, picture } of cards) {
                assert.ok(Math.abs(card[0] - picture[0]) <= 2, `the picture is ${picture[0]}px wide in a card of ${card[0]}px`)
                assert.ok(Math.abs(card[1] - picture[1]) <= 2, `the picture is ${picture[1]}px high in a card of ${card[1]}px`)
            }
        })
    }
}

test('the Market seeding card counts the rows Basic lists, and its picture opens them', async ({ visit }) => {
    const { page } = await visit('member', '/market/', { expect_status: 200 })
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
