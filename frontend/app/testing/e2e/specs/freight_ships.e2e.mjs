// Freight › Ships (#3883) end to end: a manager adds a pilot to "Who can see
// Ships", who books their doctrine ship on a capital's run; the hauler sees
// it, and the manager sees the run. Nobody else gets the tab.
// Data: `seed_ship_hauling` in backend/app/management/commands/_ship_hauling.py.

import { assert, test } from '../harness.mjs'

const SHIPS = '/market/freight/ships/'
const SETTINGS = '/market/freight/routes/?section=ships'

test('a pilot on the list books a haul and its hauler sees it', async ({ visit }) => {
    const before = await visit('member', '/market/freight/calculator/', { expect_status: 200 })
    assert.equal(await before.page.getByRole('link', { name: 'Ships', exact: true }).count(), 0)
    const closed = await visit('member', SHIPS, { expect_status: 200 })
    await closed.page.getByText('Ships is only open to a few pilots').waitFor()

    const { page: settings } = await visit('admin', SETTINGS, { expect_status: 200 })
    await settings.getByRole('heading', { name: 'Ship haulers' }).waitFor()
    await settings.getByText('No offers to check').waitFor()
    const audience = settings.locator('.feature-audience')
    await audience.waitFor()
    for (const name of ['Member Pilot', 'Fleet Commander']) {
        await settings.getByRole('combobox', { name: 'Add a pilot' }).fill(name)
        await settings.getByRole('option', { name }).click()
        await settings.getByRole('button', { name: `Remove ${name}` }).waitFor()
    }

    const { page } = await visit('member', SHIPS, { expect_status: 200 })
    await page.getByRole('checkbox', { name: /Brutix Navy Issue/ }).check({ force: true })
    const book = page.getByRole('button', { name: 'Book this haul' })
    await page.getByText('If the capital dies, who pays isn’t decided yet.').waitFor()
    await book.click()
    await page.getByRole('heading', { name: 'Send your contract' }).waitFor()
    await page.getByRole('button', { name: 'Show the contract' }).click()
    await page.getByText('Item exchange').waitFor()

    const hauler = await visit('fc', SHIPS, { expect_status: 200 })
    await hauler.page.getByRole('heading', { name: 'Your run to Kourmonen' }).waitFor()
    await hauler.page.getByText('No contract yet').waitFor()

    await settings.reload()
    await settings.getByText('Haulers', { exact: true }).waitFor()
    await settings.getByRole('button', { name: 'Limits and fee' }).click()
    await settings.getByLabel('Most on the way at once').fill('8B')
    await settings.getByRole('button', { name: 'Save' }).last().click()
    await settings.getByText('of 8B').waitFor()
})
