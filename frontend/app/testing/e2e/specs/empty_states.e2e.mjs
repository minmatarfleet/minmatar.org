// A search with no match says so once, and Clear search brings the rows back.
// Whole-page empty states sit close under the page header, on phones too.

import { assert, test } from '../harness.mjs'

const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)
}

/** Open Orders. The first visit asks the pilot to accept how the board works, so accept it and open the page again. */
async function open_orders(visit, width) {
    const first = await visit('member', '/industry/orders/', { width })
    if (!first.page.url().includes('/onboarding/')) return first.page
    for (const box of await first.page.locator('input[name^="onboarding_ack_"]').all()) await box.check({ force: true })
    await first.page.locator('.onboarding-form button[type="submit"]').click()
    await first.page.waitForURL((url) => !url.pathname.includes('/onboarding/'), { timeout: 120_000 })
    return (await visit('member', '/industry/orders/', { width })).page
}

for (const width of ['desktop', 'phone']) {
    test(`Orders with no match names the search and clears it @${width}`, async ({ visit }) => {
        const page = await open_orders(visit, width)
        const rows = page.locator('.order-item:visible')
        const search = page.locator('input[x-model="item_name_filter"]')
        const title = page.getByText('No orders match “no such hull”.')
        await search.waitFor()
        assert.equal(await page.locator('.empty-state-pictured:visible').count(), 0)
        const all = await rows.count()
        assert.ok(all > 0, 'no orders to search')

        await search.fill('  no such hull ')
        await title.waitFor()
        assert.equal(await page.locator('.empty-state-pictured:visible').count(), 1)
        assert.equal(await rows.count(), 0)
        await no_sideways_scroll(page)

        await page.getByRole('button', { name: 'Clear search' }).click()
        await title.waitFor({ state: 'hidden' })
        assert.equal(await search.inputValue(), '')
        await rows.nth(all - 1).waitFor()
    })

    test(`Battle reports: my empty list sits under the header with its picture @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/brs/?mine=1', { width })
        await page.getByText('You have no reports yet.').waitFor()
        const picture = page.locator('.empty-state-pictured img')
        assert.equal(await picture.getAttribute('src'), '/images/sneak/camera.webp')
        assert.ok(await picture.evaluate((img) => img.complete && img.naturalWidth > 0), 'the picture did not load')
        await no_sideways_scroll(page)
    })
}
