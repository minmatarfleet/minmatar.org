// Freight › Ships (#3883) end to end: a Ships Tester books their doctrine ship
// on a capital's run; the hauler sees it, and the manager sees the run. Nobody
// else gets the tab.
// Data: `seed_ship_hauling` in backend/app/management/commands/_ship_hauling.py.

import { assert, test } from '../harness.mjs'

const SHIPS = '/market/freight/ships/'
const SETTINGS = '/market/freight/routes/?section=ships'

test('a tester books a haul and its hauler sees it', async ({ visit }) => {
    const closed = await visit('outsider', SHIPS, { expect_status: 200 })
    await closed.page.getByText('Ships is only open to a few pilots').waitFor()
    const calculator = await visit('outsider', '/market/freight/calculator/', { expect_status: 200 })
    assert.equal(await calculator.page.getByRole('link', { name: 'Ships', exact: true }).count(), 0)

    const { page: settings } = await visit('admin', SETTINGS, { expect_status: 200 })
    await settings.getByRole('heading', { name: 'Ship haulers' }).waitFor()
    await settings.getByText('No offers to check').waitFor()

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
