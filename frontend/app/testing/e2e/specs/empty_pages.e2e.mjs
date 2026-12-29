// An empty page shows one Sneak picture (the applications list and its hidden
// search are in testing/pages/empty_pages.test.ts); a search that finds nothing
// names what was typed and clears it (EmptyState, #4133).

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    // No test sends media, so the page stays empty in a full run.
    test(`Your media submissions shows one picture and keeps the header's button @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/media/submissions/', { width, expect_status: 200 })
        const empty = page.locator('.empty-state-pictured')
        await empty.getByText('Nothing sent yet').waitFor()
        assert.equal(await empty.count(), 1)
        assert.ok(await empty.locator('img').isVisible())
        assert.equal(await empty.getByRole('link').count(), 0)
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth) <= 1, 'the page scrolls sideways')
    })

    test(`Alliance members names a search with no match and clears it @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/alliance/corporations/members/', { width, expect_status: 200 })
        const search = page.getByPlaceholder('Search').first()
        await search.fill('$& zzz')
        const none = page.getByText('No member matches “$& zzz”.')
        await none.waitFor()
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/no-match-${width}.png` })
        await page.getByRole('button', { name: 'Clear search' }).click()
        await none.waitFor({ state: 'hidden' })
        assert.equal(await search.inputValue(), '')
    })
}
