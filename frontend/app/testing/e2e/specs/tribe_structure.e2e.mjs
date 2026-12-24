// Tribe structure controls (New tribe, Archived tribes) live under
// Tasks > Settings > Tribes, not on the public tribes catalog.
// The "admin" persona is a superuser, so it holds tribes.structure.manage.

import { assert, test } from '../harness.mjs'

test('the tribes catalog has no structure controls', async ({ visit }) => {
    const { page } = await visit('admin', '/alliance/tribes/', { expect_status: 200 })
    const main = page.locator('main')
    assert.equal(await main.getByRole('button', { name: 'New tribe' }).count(), 0, 'New tribe still on the catalog')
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
        assert.ok(cog_middle > title.y && cog_middle < title.y + title.height, 'the cog is not beside the title')

        const filters = await main.getByRole('button', { name: /^All/ }).first().boundingBox()
        const gap = filters.y - (title.y + title.height)
        assert.ok(gap < 160, `${gap}px between the title and the filters`)

        await cog.click()
        await page.waitForURL(/\/alliance\/tribes\/admin\//)
    })

    test(`a structure manager creates tribes from Tasks settings @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/tasks/settings/tribes/', { width, expect_status: 200 })
        const main = page.locator('main')
        await main.getByRole('button', { name: 'New tribe' }).click()
        await page.getByRole('dialog').getByRole('button', { name: 'Create' }).waitFor()
    })
}

test('a pilot who cannot configure tribes sees no cog', async ({ visit }) => {
    const { page } = await visit('member', '/alliance/tribes/', { expect_status: 200 })
    assert.equal(await page.locator('main').getByRole('link', { name: 'Manage tribes' }).count(), 0)
})

test('a pilot without the gate is refused the Tribes settings page', async ({ visit }) => {
    await visit('member', '/tasks/settings/tribes/', { expect_status: 403 })
})
