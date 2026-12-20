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
    test(`a structure manager creates tribes from Tasks settings @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/tasks/settings/tribes/', { width, expect_status: 200 })
        const main = page.locator('main')
        await main.getByRole('button', { name: 'New tribe' }).click()
        await page.getByRole('dialog').getByRole('button', { name: 'Create' }).waitFor()
    })
}

test('a pilot without the gate is refused the Tribes settings page', async ({ visit }) => {
    await visit('member', '/tasks/settings/tribes/', { expect_status: 403 })
})
