// An empty page or tab shows one Sneak picture, with nothing to search; a search
// that finds nothing names what was typed and clears it (EmptyState, #4133).

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    test(`Corporation applications says it is empty, with no search @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/alliance/corporations/applications/', { width, expect_status: 200 })
        const empty = page.locator('.empty-state-pictured')
        await empty.getByText('No applications waiting.').waitFor()
        assert.equal(await empty.count(), 1)
        assert.ok(await empty.getByRole('link', { name: 'See records' }).isVisible())
        assert.equal(await page.getByPlaceholder('Search', { exact: true }).count(), 0)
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
