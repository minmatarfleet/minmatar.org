// Structure fits (#3652), on the seeded "[FL33T] Home Fortizar". The fitting
// pages read slot layouts from the SDE, so these need the snapshot.

const SDE = { needs_sde: true }

import { assert, test } from '../harness.mjs'

async function fortizar_path(page) {
    const link = page.locator('a[href*="/ships/fittings/normal/"]').getByText('Home Fortizar').locator('xpath=ancestor-or-self::a')
    return new URL(await link.first().getAttribute('href'), page.url()).pathname
}

test('the fitting list filters to structures', async ({ visit }) => {
    const { page } = await visit('member', '/ships/fittings/?ship_type=structures', { expect_status: 200 })
    await page.getByRole('heading', { name: 'Home Fortizar' }).waitFor()
    assert.equal(await page.locator('.fitting-card:visible').count(), 1)
}, SDE)

test('a structure fit shows its service rack on the fitting page', async ({ visit }) => {
    const list = await visit('member', '/ships/fittings/', { expect_status: 200 })
    const path = await fortizar_path(list.page)
    const { page } = await visit('member', path, { expect_status: 200 })
    await page.getByRole('button', { name: 'Standup Market Hub I, Service slot' }).waitFor()
    // A structure has no pilot, so no skill plan of one and no price.
    assert.equal(await page.locator('.fitting-over').count(), 0)
}, SDE)
