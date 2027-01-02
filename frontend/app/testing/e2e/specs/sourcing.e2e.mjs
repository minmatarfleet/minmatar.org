// Sourcing on Fitting orders (#3889) end to end: whoever runs it posts parts, and a
// pilot claims some and gives them back.
// Data: `seed_sourcing` in backend/app/management/commands/_sourcing.py.

import { assert, test } from '../harness.mjs'

const PATH = '/market/fitting_orders/sourcing/'
const PART = 'Large Thermal Armor Reinforcer I'

const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)
}
const open_dialog = (page) => page.locator('[role="dialog"].open')

for (const width of ['desktop', 'phone']) {
    test(`a pilot claims an item and gives it back @${width}`, async ({ visit }) => {
        const { page } = await visit('member', PATH, { expect_status: 200, width })
        const row = page.getByRole('group', { name: PART })
        await row.waitFor()
        await no_sideways_scroll(page)
        if (width === 'phone') await row.getByRole('button', { name: `Show ${PART}` }).click()
        await row.getByRole('button', { name: `Claim ${PART}` }).click()

        const dialog = open_dialog(page)
        await dialog.getByLabel('Amount').fill('12')
        await dialog.getByRole('button', { name: 'Claim 12' }).click()

        const mine = page.getByRole('region', { name: 'Your items' })
        await mine.getByText(/Buy order up by/).filter({ visible: true }).first().waitFor()
        await mine.getByRole('button', { name: 'Copy contract price' }).waitFor()
        await dialog.waitFor({ state: 'hidden' })
        await no_sideways_scroll(page)

        await mine.getByRole('button', { name: 'Give this item back' }).click()
        await open_dialog(page).getByRole('button', { name: 'Give this item back' }).click()
        await mine.waitFor({ state: 'detached' })
    })
}

test('a pilot outside the alliance sees what is needed, and is asked for access to claim', async ({ visit }) => {
    // Fitting orders is their way in; the orders themselves are for members.
    const { page } = await visit('outsider', '/market/fitting_orders/', { expect_status: 200 })
    await page.waitForURL(/\/sourcing\/$/)
    await page.getByRole('button', { name: `Claim ${PART}` }).click()
    await open_dialog(page).getByRole('link', { name: 'Give access' }).waitFor()
    assert.equal(await page.getByRole('heading', { name: 'Recommended' }).count(), 0)
})

test('whoever runs it posts the recommended parts', async ({ visit }) => {
    const { page } = await visit('admin', PATH, { expect_status: 200 })
    await page.getByRole('button', { name: 'Post to pilots' }).click({ timeout: 40_000 })
    const dialog = open_dialog(page)
    await dialog.getByRole('button', { name: /^Take off Republic Fleet EM/ }).click()
    await dialog.getByRole('button', { name: 'Post 1 item' }).click()
    const posted = page.getByRole('region', { name: 'Posted' })
    await page.getByRole('status').getByText('1 item posted').waitFor()
    await posted.getByText('Centum A-Type Kinetic Energized Membrane').waitFor()
    await no_sideways_scroll(page)
})
