// The Fittings tab of an industry order (#3891): the fitting orders tool with the
// pilot's ships filled in. The member claimed 10 fitted Typhoons on order 3891; the
// admin is its contractor, with 12 navy Apocalypses to pick a fit for.
// Data: `seed_order_with_fittings` in backend/app/management/commands/_industry_order.py.

import { assert, test } from '../harness.mjs'

const ORDER = '/industry/orders/3891/'
const FITTINGS = `${ORDER}fittings/`

const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')
const tool_path = /\/industry\/orders\/3891\/fittings\/\d+\/$/

test('Fittings: a builder makes a purchase list for the ships they claimed, and deletes it', async ({ visit }) => {
    const { page } = await visit('member', FITTINGS, { width: 'phone', expect_status: 200 })
    await page.getByRole('heading', { name: 'You do all of this yourself' }).waitFor()
    await page.getByText('the fitted ships by contract').waitFor()
    await page.getByText('Torpedo Typhoon').waitFor()
    // The hull isn't counted: a damage module and two shield extenders.
    await page.getByText('4.5M ISK a ship').waitFor()
    await page.getByText('45.0M ISK').waitFor()
    assert.equal(await page.getByText('Apocalypse Navy Issue').count(), 0)
    await no_sideways_scroll(page)

    const ships = page.getByLabel('How many Typhoon, of 10')
    const make = page.getByRole('button', { name: 'Make purchase list' })
    await ships.fill('0')
    await page.waitForFunction(() => document.querySelector('#order-fittings button[type=submit]').disabled)
    await ships.fill('4')
    await page.getByText('18.0M ISK').waitFor()
    await Promise.all([page.waitForURL(tool_path), make.click()])

    await page.getByText('Nobody buys or moves these for you.').waitFor()
    await page.getByRole('link', { name: 'Create freight contract' }).waitFor()
    await page.getByRole('navigation', { name: 'Order steps' }).waitFor()
    await no_sideways_scroll(page)

    await page.getByRole('link', { name: 'All fittings' }).click()
    await page.getByRole('link', { name: /4 Typhoon\s*On-hand stock/ }).waitFor()
    await page.getByRole('button', { name: 'Make purchase list' }).click()
    await page.getByRole('heading', { name: 'You do all of this yourself' }).waitFor()

    await page.getByRole('link', { name: 'Fittings', exact: true }).first().click()
    await page.getByRole('link', { name: /4 Typhoon/ }).click()
    await page.getByRole('button', { name: 'Actions' }).click()
    await page.getByRole('button', { name: 'Delete order' }).click()
    await Promise.all([page.waitForURL((url) => url.pathname === FITTINGS), page.getByRole('button', { name: 'Delete this order?' }).click()])
    await page.getByRole('heading', { name: 'You do all of this yourself' }).waitFor()
})

test("Fittings: the order's owner picks a fit, and its price follows", async ({ visit }) => {
    const { page } = await visit('admin', FITTINGS, { expect_status: 200 })
    const fit = page.getByLabel('Fit for the Apocalypse Navy Issue')
    await page.getByText('2.5M ISK a ship').waitFor()
    await page.getByText('30.0M ISK').waitFor()
    assert.equal(await page.getByText('the fitted ships by contract').count(), 0)
    await fit.selectOption({ label: 'Pulse Apocalypse' })
    await page.getByText('78.0M ISK').waitFor()
    await no_sideways_scroll(page)
    await Promise.all([page.waitForURL(tool_path), page.getByRole('button', { name: 'Make purchase list' }).click()])
    await page.getByText('Nobody buys or moves these for you.').waitFor()
})

test('Fittings: pilots with nothing to fit have no tab, and its address opens Items', async ({ visit }) => {
    const { page } = await visit('fc', FITTINGS)
    assert.equal(new URL(page.url()).pathname, ORDER)
    await page.getByRole('heading', { name: 'Order #3891', level: 1 }).waitFor()
    assert.equal(await page.getByRole('link', { name: 'Fittings', exact: true }).count(), 0)
})
