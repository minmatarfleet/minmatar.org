// Selling LP to us and buying it from us (#3790).
// Data: backend/app/management/commands/_lp_purchases.py.

import { assert, test } from '../harness.mjs'

const SELL = '/industry/loyalty/'
const BUY = '/industry/loyalty/buy/'
const DESK = '/industry/loyalty/desk/'

/** For the pull request: `--shots <dir>`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(500)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/lp-${name}.png`, animations: 'disabled' })
    }
}
const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), 'the page scrolls sideways')
const heading = (page, name) => page.getByRole('heading', { name }).waitFor()
const confirm = (page, name) => page.getByRole('alertdialog').or(page.getByRole('dialog')).getByRole('button', { name }).click()

for (const width of ['desktop', 'phone']) {
    test(`signed out, both pages say our price and what an amount comes to (${width})`, async ({ visit }) => {
        const { page } = await visit('anonymous', SELL, { width, expect_status: 200 })
        await page.getByText('700,000,000').waitFor()
        await page.getByRole('button', { name: 'More LP' }).click()
        await page.getByText('770,000,000').waitFor()
        const sign_in = page.getByRole('link', { name: 'Sign in to sell' })
        const { height } = await sign_in.boundingBox()
        assert.ok(height <= 70, `the sign-in button is ${height}px high, so its words wrap (#4124)`)
        await no_sideways_scroll(page)
        await shot(page, `sell-signed-out-${width}`)

        await page.getByRole('link', { name: 'Buy LP' }).first().click()
        await page.waitForURL(`**${BUY}`)
        await page.getByText('You pay').waitFor()
        await page.getByText('750,000,000').waitFor()
        // From 5M LP the whole order is cheaper.
        await page.getByRole('textbox', { name: 'LP' }).fill('5000000')
        await page.getByRole('textbox', { name: 'LP' }).blur()
        await page.getByText('3,700,000,000').waitFor()
        await page.locator('.is-current', { hasText: '740' }).waitFor()
        await page.getByRole('link', { name: 'Sign in to buy' }).waitFor()
        await no_sideways_scroll(page)
        await shot(page, `buy-signed-out-${width}`)
    })

    test(`a pilot sells LP, sees the steps and withdraws (${width})`, async ({ visit }) => {
        const { page } = await visit('member', SELL, { width, expect_status: 200 })
        const amount = page.getByLabel('LP to sell')
        assert.ok(await page.locator('main').getByRole('button', { name: 'Sell LP', exact: true }).isDisabled())
        await page.getByRole('button', { name: '+1M' }).click()
        await page.getByRole('button', { name: '+500K' }).click()
        assert.equal(await amount.inputValue(), '1,500,000')
        // Sales come in lots of 100,000 LP, up to 2,500,000.
        await amount.fill('1876543')
        await page.getByText('1,260,000,000').waitFor()
        await amount.blur()
        assert.equal(await amount.inputValue(), '1,800,000')
        await page.getByRole('heading', { name: 'Your sales' }).waitFor()
        await no_sideways_scroll(page)
        await shot(page, `sell-form-${width}`)

        await page.locator('main').getByRole('button', { name: 'Sell 1,800,000 LP' }).click()
        await heading(page, 'Finding a buyer')
        assert.equal(await page.locator('[aria-current="step"]').innerText().then((text) => text.split('\n')[0].toLowerCase()), 'find a buyer')
        await no_sideways_scroll(page)
        await shot(page, `sell-finding-${width}`)

        // It is still there after leaving the page.
        await page.reload()
        await page.getByRole('button', { name: 'Withdraw' }).click()
        await confirm(page, 'Withdraw')
        await page.getByLabel('LP to sell').waitFor()
    })
}

test('a pilot sells LP from a corporation, and the LP desk says which', async ({ visit }) => {
    const { page } = await visit('member', SELL, { expect_status: 200 })
    await shot(page, 'sell-corporation-link-desktop')
    await page.getByRole('button', { name: 'Sell from a corporation' }).click()
    const row = page.locator('.sell-form__from-corporation .option-card').first()
    const name = await row.locator('.seller-rows__name').innerText()
    await row.click()
    await page.getByLabel('LP to sell').fill('2500000')
    await page.getByLabel('LP to sell').blur()
    await shot(page, 'sell-corporation-desktop')
    await page.setViewportSize({ width: 390, height: 844 })
    await no_sideways_scroll(page)
    await shot(page, 'sell-corporation-phone')
    await page.locator('main').getByRole('button', { name: 'Sell 2,500,000 LP' }).click()
    await heading(page, 'Finding a buyer')
    await shot(page, 'sell-corporation-finding-phone')

    const { page: desk } = await visit('admin', DESK, { expect_status: 200 })
    const card = desk.locator('.loyalty-lanes__card', { hasText: `From ${name}` })
    await card.scrollIntoViewIfNeeded()
    await shot(desk, 'desk-corporation-desktop')
    await card.locator('a', { hasText: '#' }).first().click()
    await desk.getByText(`LP from ${name}`).waitFor()
    await shot(desk, 'order-corporation-desktop')

    await page.getByRole('button', { name: 'Withdraw' }).click()
    await confirm(page, 'Withdraw')
    await page.getByLabel('LP to sell').waitFor()
})

test('a pilot with a buyer copies where to send the LP, then says it was sent', async ({ visit }) => {
    const { page } = await visit('fc', SELL, { expect_status: 200 })
    await heading(page, /Send your LP by/)
    await page.getByText('Boreal Foundry').first().waitFor()
    assert.equal(await page.getByRole('button', { name: /^Copy/ }).count(), 2)
    await shot(page, 'sell-send-desktop')
    await page.setViewportSize({ width: 390, height: 844 })
    await no_sideways_scroll(page)
    await shot(page, 'sell-send-phone')
    await page.getByRole('button', { name: "I've sent the LP" }).click()
    await heading(page, 'Your ISK is on its way')
})

test('a builder picks ships, sees LP and blueprint prices, and orders; the LP team fills it', async ({ visit }) => {
    const { page } = await visit('member', BUY, { expect_status: 200 })
    assert.ok(await page.locator('main').getByRole('button', { name: 'Buy LP', exact: true }).isDisabled())
    const more = (name) => page.getByRole('button', { name: `More ${name}` }).click()
    await more('Tempest Fleet Issue')
    await more('Tempest Fleet Issue')
    await more('Stabber Fleet Issue')
    // 218,000 LP at 750.
    const total = page.locator('.trade-panel__total')
    await total.getByText('163,500,000').waitFor()
    await page.locator('main').getByRole('button', { name: 'Buy 218,000 LP' }).waitFor()

    // Blueprints add the LP store's ISK and 10% of the LP's price.
    await page.getByRole('radio', { name: 'Blueprints' }).check()
    await page.locator('main').getByRole('button', { name: 'Buy 3 blueprints' }).waitFor()
    await page.getByText('45,000,000').waitFor()
    await page.getByText('16,350,000').waitFor()
    await total.getByText('224,850,000').waitFor()
    await shot(page, 'buy-blueprints-desktop')
    await page.setViewportSize({ width: 390, height: 844 })
    await no_sideways_scroll(page)
    await shot(page, 'buy-blueprints-phone')
    await page.setViewportSize({ width: 1440, height: 900 })

    // Ten million LP is the biggest discount, for all of it.
    await page.getByRole('radio', { name: 'LP', exact: true }).check()
    await page.getByRole('textbox', { name: 'LP', exact: true }).fill('10000000')
    await page.getByRole('textbox', { name: 'LP', exact: true }).blur()
    await page.locator('.is-current', { hasText: '725' }).waitFor()
    await total.getByText('7,250,000,000').waitFor()
    await shot(page, 'buy-lp-desktop')
    await page.locator('main').getByRole('button', { name: 'Buy 10,000,000 LP' }).click()
    await heading(page, 'Send the ISK in a contract')
    await page.locator('b', { hasText: 'Harbour Conversion Desk' }).waitFor()
    await page.locator('.copy-values b', { hasText: '7,250,000,000' }).waitFor()
    const reference = await page.locator('.copy-values b', { hasText: /^LP \d+$/ }).innerText()
    await no_sideways_scroll(page)
    await shot(page, 'buy-tracker-desktop')

    const { page: desk } = await visit('admin', DESK, { expect_status: 200 })
    const row = desk.getByRole('listitem').filter({ has: desk.getByText(reference, { exact: true }) })
    await shot(desk, 'desk-desktop')
    await row.getByRole('button', { name: 'ISK received' }).click()
    await confirm(desk, 'ISK received')
    await desk.getByRole('status').getByText('ISK marked received').waitFor()
    await row.getByRole('button', { name: 'ISK sent back' }).waitFor()
    await row.getByRole('button', { name: 'LP sent' }).click()
    await confirm(desk, 'LP sent')
    await desk.getByRole('status').getByText(/^LP sent to /).waitFor()
    await shot(desk, 'desk-sent-desktop')
    await row.waitFor({ state: 'detached' })

    await page.reload()
    await heading(page, /has your LP$/)
    await heading(page, 'Your orders')
    await shot(page, 'buy-done-desktop')
    await page.getByRole('button', { name: 'Buy more LP' }).click()
    await page.getByRole('button', { name: 'More Tempest Fleet Issue' }).waitFor()
})

for (const width of ['desktop', 'phone']) {
    test(`the LP desk posts an order, and says what is wrong in the form (${width})`, async ({ visit, allow }) => {
        allow(/Failed to load resource/)
        const { page } = await visit('admin', DESK, { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Purchase Loyalty Points' }).filter({ visible: true }).first().click()
        const dialog = page.locator('.loyalty-orders__post-dialog')
        await dialog.getByLabel('Quantity').fill('1000000')
        const post = dialog.getByRole('button', { name: 'Purchase Loyalty Points' })

        // Refused once: the reason is in the form, and what was typed is still there.
        await page.route('**/api/industry/loyalty/orders', (route) => route.fulfill({ status: 400, json: { detail: 'You have too many open orders' } }), { times: 1 })
        await post.click()
        await dialog.getByRole('alert').getByText('You have too many open orders').waitFor()
        assert.equal(await dialog.getByLabel('Quantity').inputValue(), '1,000,000')
        await shot(page, `desk-refused-${width}`)

        await post.click()
        await page.waitForURL(/\/industry\/loyalty\/orders\/\d+\/$/)
        await page.getByRole('status').getByText('Order placed').waitFor()
        await shot(page, `desk-placed-${width}`)
        await page.getByText("You'll get a ping when a converter claims it.").waitFor()
    })
}

test('a buyer from outside the alliance gets a ticket', async ({ visit }) => {
    const { page } = await visit('coordinator', BUY, { expect_status: 200 })
    await page.getByRole('button', { name: 'More Republic Fleet Firetail' }).click()
    await page.getByRole('radio', { name: 'Blueprints' }).check()
    await page.getByRole('button', { name: 'Open a ticket' }).click()
    await heading(page, 'Opening your ticket')
    await page.getByRole('button', { name: 'Withdraw' }).click()
    await confirm(page, 'Withdraw')
    await page.getByRole('button', { name: 'More Republic Fleet Firetail' }).waitFor()
})

for (const width of ['desktop', 'phone']) {
    test(`the gear opens the LP prices, and buyers see what was saved (${width})`, async ({ visit }) => {
        const { page } = await visit('admin', BUY, { width, expect_status: 200 })
        await page.getByRole('link', { name: 'Minmatar LP prices' }).click()
        const dialog = page.getByRole('dialog').filter({ has: page.getByRole('heading', { name: 'Minmatar LP prices' }) })
        await dialog.getByRole('button', { name: 'Save' }).waitFor()
        const from = dialog.getByRole('textbox', { name: 'LP or more' })
        assert.equal(await from.nth(1).inputValue(), '10,000,000')
        await no_sideways_scroll(page)
        await shot(page, `prices-${width}`)

        // A price below what we pay is refused, and what was typed is still there.
        await dialog.getByLabel('We sell at').fill('650')
        await dialog.getByRole('button', { name: 'Save' }).click()
        await dialog.getByRole('alert').getByText(/less than we pay/).waitFor()
        assert.equal(await dialog.getByLabel('We sell at').inputValue(), '650')
        await dialog.getByLabel('We sell at').fill('750')

        await dialog.getByRole('button', { name: 'Add a discount' }).click()
        await from.nth(2).fill('20000000')
        await from.nth(2).blur()
        assert.equal(await from.nth(2).inputValue(), '20,000,000')
        await dialog.getByRole('textbox', { name: 'ISK per LP' }).nth(2).fill('720')
        await dialog.getByRole('button', { name: 'Save' }).click()
        await page.waitForURL((url) => url.pathname === BUY && !url.search)
        await page.getByRole('status').getByText('Prices saved').waitFor()
        await page.getByText('20M+').waitFor()

        // And away again.
        await page.getByRole('link', { name: 'Minmatar LP prices' }).click()
        await dialog.getByRole('button', { name: 'Remove this discount' }).nth(2).click()
        await dialog.getByRole('button', { name: 'Save' }).click()
        await page.waitForURL((url) => url.pathname === BUY && !url.search)
        await page.getByText('10M+').waitFor()
        assert.equal(await page.getByText('20M+').count(), 0)
    })
}

test('only the LP team gets the prices, and the old settings page leads to them', async ({ visit }) => {
    const { page: pilot } = await visit('member', `${BUY}?prices=1`, { expect_status: 200 })
    await heading(pilot, 'Loyalty Points')
    assert.equal(await pilot.getByRole('heading', { name: 'Minmatar LP prices' }).count(), 0)
    assert.equal(await pilot.getByRole('link', { name: 'Minmatar LP prices' }).count(), 0)

    const { page } = await visit('admin', '/industry/loyalty/settings/', { expect_status: 200 })
    await page.getByRole('heading', { name: 'Minmatar LP prices' }).waitFor()
})
