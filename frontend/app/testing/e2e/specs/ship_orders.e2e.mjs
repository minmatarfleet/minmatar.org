// Ship orders (#3882) end to end: a tester orders two ships and cancels them, and
// takes another tester's order through its steps. Nobody else gets the pages.
// Data: `seed_ship_orders` in backend/app/management/commands/_ship_orders.py.

import { assert, test } from '../harness.mjs'

const ORDER = '/market/ship-orders/'

test('only testers get Ship orders', async ({ visit }) => {
    await visit('outsider', ORDER, { expect_status: 403 })
    const market = await visit('outsider', '/market/', { expect_status: 200 })
    assert.equal(await market.page.locator(`a[href$="${ORDER}"]`).count(), 0)
    const tester = await visit('member', '/market/', { expect_status: 200 })
    await tester.page.locator(`a[href$="${ORDER}"]`).first().waitFor()
})

test('a tester orders ships and cancels them', async ({ visit }) => {
    const { page } = await visit('member', ORDER, { expect_status: 200 })
    await page.getByRole('button', { name: 'Add 10mn Exequror', exact: true }).click()
    // One cruiser doesn't cover the route's smallest contract.
    await page.getByRole('status').getByText(/Add about \d+ × 10mn Exequror/).waitFor()
    assert.equal(await page.locator('main').getByRole('button', { name: 'Order 1 ship' }).isDisabled(), true)

    await page.getByRole('button', { name: 'Add Torpedo Typhoon', exact: true }).click()
    await page.locator('main').getByRole('button', { name: 'Order 2 ships' }).click()

    await page.waitForURL(/\/yours\//)
    await page.getByRole('status').getByText('Order placed').waitFor()
    const order = page.getByRole('region', { name: /2 ships to/ }).filter({ hasText: 'Exequror' })
    await order.getByText('Buying parts').waitFor()
    await order.getByRole('button', { name: 'Cancel order' }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Cancel order' }).click()
    await order.waitFor({ state: 'detached' })
    await page.getByRole('status').getByText('Order cancelled').waitFor()
})

test('a tester supplies an order step by step', async ({ visit }) => {
    const { page } = await visit('member', '/market/ship-orders/supply/', { expect_status: 200 })
    await page.getByRole('button', { name: 'Take this order' }).click()
    await page.getByRole('heading', { name: /^Supplying/ }).waitFor()
    await page.getByRole('status').getByText('Order taken').waitFor()
    await page.getByRole('link', { name: 'Open fitting order' }).waitFor()
    await page.getByRole('button', { name: 'Mark as bought' }).click()
    await page.getByRole('link', { name: 'Open freight calculator' }).waitFor()
    await page.getByRole('button', { name: 'Mark as sent' }).click()
    await page.getByRole('status').getByText('Order marked as sent').waitFor()
    await page.getByText('Private to').waitFor()
    await page.getByRole('button', { name: 'Copy price' }).waitFor()

    const buyer = await visit('fc', '/market/ship-orders/yours/', { expect_status: 200 })
    await buyer.page.getByText('On the way').waitFor()
})
