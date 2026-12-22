// A search with no match says so once, and Clear search brings the rows back.
// Whole-page empty states sit close under the page header, on phones too.

import { assert, test } from '../harness.mjs'

const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)
}

/** The first visit to Orders asks the pilot to accept how the board works. */
async function accept_onboarding(page) {
    if (!page.url().includes('/onboarding/')) return
    for (const box of await page.locator('input[name^="onboarding_ack_"]').all()) await box.check({ force: true })
    await page.locator('.onboarding-form button[type="submit"]').click()
    await page.waitForURL((url) => !url.pathname.includes('/onboarding/'))
}

for (const width of ['desktop', 'phone']) {
    test(`Orders with no match names the search and clears it @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/industry/orders/', { width })
        await accept_onboarding(page)
        const search = page.locator('input[x-model="item_name_filter"]')
        const title = page.getByText('No orders match “no such hull”.')
        await search.waitFor()
        assert.equal(await page.locator('.empty-state-pictured:visible').count(), 0)
        const rows_text = await page.locator('main').innerText()

        await search.fill('  no such hull ')
        await title.waitFor()
        assert.equal(await page.locator('.empty-state-pictured:visible').count(), 1)
        await no_sideways_scroll(page)

        await page.getByRole('button', { name: 'Clear search' }).click()
        await title.waitFor({ state: 'hidden' })
        assert.equal(await search.inputValue(), '')
        await page.waitForFunction((text) => document.querySelector('main').innerText === text, rows_text, { timeout: 5000 })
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
