// Tribe structure controls (Create tribe, Archived tribes) live under
// Tasks > Settings > Tribes, not on the public tribes catalog.
// The "admin" persona is a superuser, so it holds tribes.structure.manage.

import { assert, test } from '../harness.mjs'

test('the tribes catalog has no structure controls', async ({ visit }) => {
    const { page } = await visit('admin', '/alliance/tribes/', { expect_status: 200 })
    const main = page.locator('main')
    assert.equal(await main.getByRole('button', { name: 'Create tribe' }).count(), 0, 'Create tribe still on the catalog')
    assert.ok(!(await main.textContent()).includes('Archived tribes'), 'Archived tribes still on the catalog')
})

for (const width of ['desktop', 'phone']) {
    test(`the tribes catalog header is compact, with admin behind a cog @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/alliance/tribes/', { width, expect_status: 200 })
        const main = page.locator('main')
        const cog = main.getByRole('link', { name: 'Manage tribes' })
        assert.equal((await cog.textContent()).trim(), '', 'Manage tribes is still written out')

        const title = await main.getByRole('heading', { level: 1 }).boundingBox()
        const cog_box = await cog.boundingBox()
        const cog_middle = cog_box.y + cog_box.height / 2
        const all = await main.getByRole('link', { name: 'All', exact: true }).boundingBox()
        assert.ok(cog_middle > all.y && cog_middle < all.y + all.height, 'the cog is not on the row of tribes')
        assert.ok(all.y - (title.y + title.height) < 60, 'the tribes are not right under the title')

        await cog.click()
        await page.waitForURL(/\/alliance\/tribes\/admin\//)
    })

    test(`a structure manager creates tribes from Tasks settings @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/tasks/settings/tribes/', { width, expect_status: 200 })
        const main = page.locator('main')
        await main.getByRole('button', { name: 'Create tribe' }).click()
        await page.getByRole('dialog').getByRole('button', { name: 'Create' }).waitFor()
    })
}

for (const width of ['desktop', 'phone'])
    test(`each tribe is a tab, and the search stays within it @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/alliance/tribes/?tribe=capitals', { width, expect_status: 200 })
        const main = page.locator('main')
        const groups = main.locator('.tribes-groups-catalog__item').filter({ visible: true })
        assert.match(await main.locator('.page-heading__tabs [aria-current="page"]').first().getAttribute('href'), /tribe=capitals/)
        await main.getByRole('link', { name: /^About / }).waitFor()
        const all = await groups.count()
        assert.ok(all > 0, 'no groups on the tab')
        await main.getByRole('searchbox').fill('no such group')
        await page.waitForFunction(() => ![...document.querySelectorAll('.tribes-groups-catalog__item')].some((item) => item.offsetParent))
        await main.getByRole('searchbox').fill('')
        await groups.first().waitFor()
        assert.equal(await groups.count(), all)
    })

test('a pilot who cannot configure tribes sees no cog', async ({ visit }) => {
    const { page } = await visit('member', '/alliance/tribes/', { expect_status: 200 })
    assert.equal(await page.locator('main').getByRole('link', { name: 'Manage tribes' }).count(), 0)
})

test('a pilot without the gate is refused the Tribes settings page', async ({ visit }) => {
    await visit('member', '/tasks/settings/tribes/', { expect_status: 403 })
})
