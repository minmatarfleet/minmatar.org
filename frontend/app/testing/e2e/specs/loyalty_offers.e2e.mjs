// The LP store page (#3749): a pilot's LP turned into steps (Basic), every
// offer with its breakdown and filters (Advanced). seed_lp_store has the offers.

import { assert, test } from '../harness.mjs'

const PATH = '/industry/loyalty/offers/'

/** A newer change cancels the fetch before it; htmx logs that. */
const CANCELLED = /htmx:(sendAbort|afterRequest)/

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/loyalty-${name}.png`, fullPage: true })
}
const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)
}

for (const width of ['desktop', 'phone']) {
    test(`Basic turns the LP typed into steps @${width}`, async ({ visit, allow }) => {
        allow(CANCELLED)
        const { page } = await visit('anonymous', PATH, { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Make 76.1M ISK' }).waitFor()
        await page.getByRole('heading', { name: '2. Trade in Hek' }).waitFor()
        await page.getByText('2,000 Cap Booster 400', { exact: true }).waitFor()
        await no_sideways_scroll(page)
        await shot(page, `basic-${width}`)

        await page.getByLabel('Your LP').fill('5000000')
        assert.equal(await page.getByLabel('Your LP').inputValue(), '5,000,000')
        await page.getByRole('heading', { name: 'Make 3.68B ISK' }).waitFor()
        assert.equal(
            await page.locator('#loyalty-shopping-list').inputValue(),
            'Cap Booster 3200 7660\nCap Booster 800 14420\nCap Booster 400 9880',
        )
        await page.getByRole('link', { name: 'Sell 2,500,000 LP to us for 1.75B ISK' }).waitFor()
        await page.getByRole('button', { name: 'Copy shopping list' }).waitFor()
        await shot(page, `basic-blend-${width}`)
    })

    test(`Advanced opens an offer, and keeps it open for a new amount @${width}`, async ({ visit, allow }) => {
        allow(CANCELLED)
        const { page } = await visit('anonymous', `${PATH}#advanced`, { width, expect_status: 200 })
        const offer = page.getByRole('button', { name: 'Navy Cap Booster 400', exact: true })
        await offer.click()
        const detail = page.locator('.is-open')
        await detail.getByText('76.1M ISK').waitFor()
        await detail.getByText('330,931').waitFor()
        await no_sideways_scroll(page)
        await shot(page, `advanced-${width}`)

        await page.getByLabel('Your LP').fill('10000')
        await detail.getByText('7.61M ISK').waitFor()
        assert.equal(await offer.getAttribute('aria-expanded'), 'true')
    })
}

test('another militia has its own store', async ({ visit, allow }) => {
    allow(CANCELLED)
    const { page } = await visit('member', PATH, { expect_status: 200 })
    await page.getByRole('heading', { name: '2. Trade in Hek' }).waitFor()

    await page.getByRole('radio', { name: '24th Imperial Crusade' }).check({ force: true })
    await page.getByRole('heading', { name: '1. Trade in Mehatoor' }).waitFor()
    assert.equal(await page.getByRole('button', { name: 'Copy shopping list' }).count(), 0)
    await page.getByRole('radio', { name: 'State Protectorate' }).check({ force: true })
    await page.getByText('No Jita prices for this store yet').waitFor()

    // Advanced follows the choice made in Basic.
    await page.getByRole('tab', { name: 'Advanced' }).click()
    await page.getByRole('button', { name: 'Caldari Navy Wasp' }).click()
    await page.getByText('No Jita price for this item yet.').waitFor()
})

test('search, sort and filters narrow the offers together', async ({ visit, allow }) => {
    allow(CANCELLED)
    const { page } = await visit('anonymous', `${PATH}#advanced`, { expect_status: 200 })
    const names = page.locator('.loyalty-offer__name')
    const first_is = (name) => names.first().filter({ hasText: name }).waitFor()
    await first_is('High-grade Jackal Epsilon')

    await page.getByRole('button', { name: 'LP per week' }).click()
    await first_is('Navy Cap Booster 3200')

    // Offers that need tags are hidden until the filter is off.
    await page.getByRole('button', { name: 'Filters', exact: true }).click()
    const dialog = page.locator('.button-dialog.open')
    await dialog.getByText('Under 700 ISK per LP').waitFor()
    await page.waitForTimeout(500)
    await shot(page, 'filters')
    await dialog.getByText('Needs tags').click()
    await dialog.getByRole('button', { name: 'Show offers' }).click()
    await first_is('Steel Plates')
    await names.nth(1).filter({ hasText: 'Navy Cap Booster 3200' }).waitFor()

    await page.getByRole('searchbox', { name: 'Search items' }).fill('jackal')
    await first_is('High-grade Jackal Epsilon')
    assert.equal(await names.count(), 1)
    await page.getByRole('searchbox', { name: 'Search items' }).fill('zzz')
    await page.getByText('No offers match.').waitFor()
})

test('on a phone the filters keep Reset beside the X and the button in view @phone', async ({ visit, allow }) => {
    allow(CANCELLED)
    const { page } = await visit('anonymous', `${PATH}#advanced`, { width: 'phone', expect_status: 200 })
    await page.locator('.loyalty-offer__name').first().waitFor()
    await page.setViewportSize({ width: 360, height: 480 })
    await page.getByRole('button', { name: 'Filters', exact: true }).click()
    const sheet = page.locator('.button-dialog.open')
    await sheet.getByText('Under 700 ISK per LP').waitFor()
    await page.waitForTimeout(500)
    await shot(page, 'filters-small')

    const show = await sheet.getByRole('button', { name: 'Show offers' }).boundingBox()
    assert.ok(show.y + show.height <= 480, 'the button is cut off')
    assert.ok(await sheet.evaluate((el) => el.scrollWidth <= el.clientWidth), 'the filters scroll sideways')
    const sides = await sheet.getByRole('group', { name: 'Sell to' }).locator('label').evaluateAll((all) => all.map((one) => one.getBoundingClientRect().top))
    assert.equal(sides.length, 3)
    assert.equal(new Set(sides).size, 1, 'the choices wrap')

    // One Reset, on the X's line.
    const reset = sheet.getByRole('button', { name: 'Reset' })
    assert.equal(await reset.count(), 1)
    const middle = async (button) => button.boundingBox().then(({ y, height }) => y + height / 2)
    assert.ok(Math.abs(await middle(reset) - await middle(sheet.getByRole('button', { name: 'Close' }))) <= 2)
    await page.setViewportSize({ width: 390, height: 844 })
    await shot(page, 'filters-phone')
    const tags = sheet.getByRole('checkbox', { name: 'Needs tags' })
    await sheet.getByText('Needs tags').click()
    assert.equal(await tags.isChecked(), false)
    await reset.click()
    assert.equal(await tags.isChecked(), true)
})

test('the ? explains how we pick', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    await page.getByRole('heading', { name: /^Make/ }).waitFor()
    await page.getByRole('button', { name: 'How we pick' }).click()
    const dialog = page.locator('.button-dialog.open')
    await dialog.getByText(/^Jita prices from /).waitFor()
    await page.waitForTimeout(500)
    await shot(page, 'help')
    await dialog.getByRole('button', { name: 'Close' }).click()
    await dialog.waitFor({ state: 'detached' })
})
