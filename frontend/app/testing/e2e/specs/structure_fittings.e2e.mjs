// Structure fits (#3652), on the seeded "[FL33T] Home Fortizar". The fitting
// pages read slot layouts from the SDE, so these need the snapshot.

const SDE = { needs_sde: true }

import { assert, test } from '../harness.mjs'

async function fortizar_path(page) {
    const link = page.locator('a[href*="/ships/fittings/normal/"]').filter({ hasText: 'Home Fortizar' })
    return new URL(await link.first().getAttribute('href'), page.url()).pathname
}

test('the fitting list filters to structures', async ({ visit }) => {
    const { page } = await visit('member', '/ships/fittings/?ship_type=structures', { expect_status: 200 })
    assert.equal(await page.locator('.fitting-card-container:visible').count(), 1)
    assert.equal(await page.locator('.fitting-card-container:visible[data-structure="true"]').count(), 1)
    await page.getByText('Showing 1 structure', { exact: true }).waitFor()
}, SDE)

test('a structure fit shows its service rack on the fitting page', async ({ visit }) => {
    const list = await visit('member', '/ships/fittings/?card_size=sm', { expect_status: 200 })
    const path = await fortizar_path(list.page)
    const { page } = await visit('member', path, { expect_status: 200 })
    const text = await page.locator('main').innerText()
    assert.match(text, /Service Slots/i)
    assert.match(text, /Standup Market Hub I/)
}, SDE)
