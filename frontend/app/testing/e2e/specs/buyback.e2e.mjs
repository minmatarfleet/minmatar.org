// Buyback (#3817): one title with Sell, Buy and History tabs. History holds
// sales and purchases in one list; a pilot completes nothing and can cancel
// only their own purchase.
// Data: `seed_buyback` in backend/app/management/commands/_buyback.py.

import { assert, test } from '../harness.mjs'

const SELL = '/market/buyback/'
const BUY = '/market/buyback/buy/'
const HISTORY = '/market/buyback/history/'

const tab_labels = async (page) =>
    (await page.locator('.page-heading .section-tab').allInnerTexts()).map((label) => label.trim().toLowerCase())
const rows = (page) => page.locator('.buyback-row').filter({ visible: true })
const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')

test('Sell, Buy and History are tabs, with the settings gear for managers', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        for (const path of [SELL, BUY, HISTORY]) {
            const { page } = await visit('member', path, { width, expect_status: 200 })
            await page.getByRole('heading', { name: 'Buyback', exact: true, level: 1 }).waitFor()
            assert.deepEqual(await tab_labels(page), ['sell', 'buy', 'history'])
            await no_sideways_scroll(page)
        }
    }
    const { page } = await visit('admin', HISTORY, { expect_status: 200 })
    assert.deepEqual(await tab_labels(page), ['sell', 'buy', 'history', 'settings'])
})

test('Buy shows the paste box first on desktop, and names the place from the settings', async ({ visit }) => {
    const { page } = await visit('member', BUY, { expect_status: 200 })
    await page.getByText('You pick it up in Amo.').waitFor()
    const stock = page.getByRole('heading', { name: 'Available stock in Amo' })
    const paste = await page.getByLabel('Paste your items').boundingBox()
    assert.ok(paste.y < (await stock.boundingBox()).y, 'the stock comes before the paste box')
    await page.getByRole('group', { name: 'Refining' }).getByLabel('Refine in').waitFor()
    // Both kinds of Veldspar add up on one row, which opens in place.
    await page.getByText('1,350,000').waitFor()
})

test('on a phone the stock comes first, and Buy from stock opens the form', async ({ visit }) => {
    const { page } = await visit('member', BUY, { width: 'phone', expect_status: 200 })
    await page.getByRole('heading', { name: 'Available stock in Amo' }).waitFor()
    const paste = page.getByLabel('Paste your items')
    assert.equal(await paste.isVisible(), false)
    await page.getByRole('button', { name: 'Buy from stock' }).click()
    await paste.waitFor()
    assert.equal(await page.getByLabel('Refine in').isVisible(), false)
    await page.getByRole('button', { name: /^Refine in .+, max skills$/ }).click()
    await page.getByLabel('Refine in').waitFor()
    await no_sideways_scroll(page)
})

test('History puts sales and purchases in one list, and the filter narrows it', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('admin', HISTORY, { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Outstanding' }).waitFor()
        await page.getByRole('heading', { name: 'Finished' }).waitFor()
        assert.ok(await rows(page).filter({ hasText: 'Sell' }).count() > 0)
        assert.ok(await rows(page).filter({ hasText: 'Buy' }).count() > 0)
        assert.equal(await page.getByText('Average processing time').isVisible(), width === 'desktop')

        const filter = page.getByRole('navigation', { name: 'Show' })
        await filter.getByRole('link', { name: 'Buy' }).click()
        await page.waitForURL(/type=buy/)
        await rows(page).first().waitFor()
        assert.equal(await rows(page).filter({ hasText: 'Jorn Vask' }).count(), 0)
        assert.equal((await filter.locator('[aria-current="page"]').textContent()).trim(), 'Buy')
        await no_sideways_scroll(page)
    }
})

test('History turns to an older page of finished ones', async ({ visit }) => {
    const { page } = await visit('member', HISTORY, { expect_status: 200 })
    const finished = page.locator('#buyback-history-finished')
    await finished.locator('.buyback-row').first().waitFor()
    assert.equal(await finished.locator('.buyback-row').count(), 50)
    await finished.getByRole('button', { name: 'Page 2' }).click()
    await page.waitForFunction(() => document.querySelectorAll('#buyback-history-finished .buyback-row').length < 50)
    assert.equal(await finished.locator('.buyback-row').count(), 3)
    await page.getByRole('heading', { name: 'Outstanding' }).waitFor()
})

test('the buyback team can complete a purchase from its menu', async ({ visit }) => {
    const { page } = await visit('admin', HISTORY, { expect_status: 200 })
    const order = rows(page).filter({ hasText: '184,200,000 ISK' })
    await order.getByRole('button', { name: /^Actions for order/ }).click()
    for (const name of ['Complete order', 'Cancel order'])
        await page.getByRole('navigation', { name: 'Actions' }).getByRole('button', { name }).filter({ visible: true }).waitFor()
})

test('a purchase is private to its pilot and the buyback team', async ({ visit }) => {
    const { page } = await visit('fc', HISTORY, { expect_status: 200 })
    await page.getByText('412,431,200 ISK').filter({ visible: true }).waitFor()
    assert.equal(await page.getByText('184,200,000 ISK').count(), 0)
    assert.equal(await page.getByRole('button', { name: /^Actions/ }).count(), 0)
})

test('only members see who traded with buyback', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const signed_out = (await visit('anonymous', HISTORY, { width, expect_status: 200 })).page
        await signed_out.getByText('Sign in to see your trades.').waitFor()
        const login = signed_out.locator('.empty-state').getByRole('link', { name: 'Sign in' })
        assert.match(await login.getAttribute('href'), /redirect_url=.*buyback.*history/)
        assert.equal(await signed_out.locator('.buyback-row').count(), 0)
        assert.equal(await signed_out.getByRole('heading', { name: 'Finished' }).count(), 0)
        await no_sideways_scroll(signed_out)

        const outsider = (await visit('outsider', HISTORY, { width, expect_status: 200 })).page
        await outsider.getByText('Only your own trades show here.').waitFor()
        await outsider.getByText('Nothing has finished yet.').waitFor()
        assert.equal(await outsider.locator('.buyback-row').count(), 0)
        await no_sideways_scroll(outsider)
    }
})

test('on a phone a pilot opens their purchase and cancels it', async ({ visit }) => {
    const { page } = await visit('member', HISTORY, { width: 'phone', expect_status: 200 })
    const order = page.locator('.buyback-row').filter({ hasText: '92,100,000 ISK' })
    assert.equal(await order.getByText('Nobody yet').isVisible(), false)
    await order.getByRole('button', { name: /^Buy, / }).click()
    await order.getByText('Nobody yet').waitFor()
    assert.equal(await order.getByRole('button', { name: /complete/i }).filter({ visible: true }).count(), 0)
    await order.getByRole('button', { name: 'Cancel order' }).filter({ visible: true }).click()
    await order.getByRole('button', { name: /^Yes, cancel order #\d+$/ }).filter({ visible: true }).click()
    await page.waitForURL(/order=\d+$/)
    await page.getByRole('status').getByText('Order cancelled').waitFor()
})

test('the old addresses lead to the tabs and keep the order they name', async ({ visit }) => {
    for (const [from, to] of [
        ['/market/buyback/appraisal/', SELL],
        ['/market/buyback/contract/', SELL],
        ['/market/buyback/stocks/', BUY],
        ['/market/buyback/contracts/', HISTORY],
        ['/market/buyback/contracts/history/', HISTORY],
        ['/market/buyback/orders/?order=1', `${HISTORY}?order=1`],
    ]) {
        const { page } = await visit('member', from, { expect_status: 200 })
        const url = new URL(page.url())
        assert.equal(url.pathname + url.search, to)
    }
})

// Jita prices are set in `seed_buyback`: 6,000,000 for the bacteria (surplus) and 32,000,000 for the nanites (in demand).
const PASTE = 'Bacteria\t12000\nTritanium\t250000\nNanites\t3200\nCompresed Scordite\t12'
const isk = (value) => value.toLocaleString('en-US')
/** The rates the page shows (admin.e2e.mjs changes them), and what they make of PASTE. */
const priced = async (page) => {
    const [demand, surplus] = (await page.locator('.buyback-card__rates strong').allTextContents()).map(parseFloat)
    const [nanites, bacteria] = [320_000 * demand, 60_000 * surplus]
    return { demand, surplus, nanites: isk(nanites), bacteria: isk(bacteria), offer: isk(nanites + bacteria) }
}
const paste_into = async (box, text) => {
    await box.fill(text)
    await box.dispatchEvent('paste')
}

test('a paste gets its offer on the same page, signed out too', async ({ visit }) => {
    const { page } = await visit('anonymous', SELL, { expect_status: 200 })
    const box = page.locator('#buyback-paste-text')
    const card = page.locator('.buyback-card')
    const form = await page.locator('#buyback-paste').boundingBox()
    const rates = await card.boundingBox()
    const { nanites, bacteria, offer } = await priced(page)
    assert.ok(Math.abs(form.y + form.height - rates.y - rates.height) < 2, 'the paste box and the rates end at different heights')

    await paste_into(box, PASTE)
    await page.getByRole('heading', { name: 'What we pay' }).waitFor()
    assert.equal(new URL(page.url()).pathname, SELL)
    assert.equal(await box.inputValue(), PASTE)
    await card.getByText(offer, { exact: true }).waitFor()
    await card.getByRole('definition').getByText(`${offer} ISK`, { exact: true }).waitFor()
    await card.getByRole('button', { name: 'Copy price' }).waitFor()
    await card.getByText('Item Exchange, Private').waitFor()

    // The largest total is first, and only what we buy is priced.
    const lines = await page.locator('.buyback-lines tbody tr').allInnerTexts()
    assert.equal(lines.length, 2)
    assert.ok(lines[0].includes('Nanites') && lines[0].includes(nanites), lines[0])
    assert.ok(lines[1].includes('Bacteria') && lines[1].includes(bacteria), lines[1])
    const left_out = page.getByRole('region', { name: 'Leave out of the contract' })
    assert.match(await left_out.innerText(), /Tritanium\s*250,000/)
    assert.match(await page.getByRole('region', { name: /know these names/ }).innerText(), /Compresed Scordite\s*12/)
    assert.ok((await left_out.boundingBox()).y < (await page.locator('.buyback-lines').boundingBox()).y)

    // The offer stays in view beside a list longer than the screen.
    await page.setViewportSize({ width: 1280, height: 500 })
    await page.evaluate(() => window.scrollTo(0, 250))
    await page.waitForTimeout(300)
    assert.ok((await card.getByText(offer, { exact: true }).boundingBox()).y >= 0, 'the offer scrolled away')
    await no_sideways_scroll(page)
})

test('a paste with nothing we buy says so and keeps the rates', async ({ visit }) => {
    const { page } = await visit('anonymous', SELL, { expect_status: 200 })
    await page.locator('#buyback-paste-text').fill('Tritanium\t250000')
    await page.locator('#buyback-paste').getByRole('button', { name: 'Appraise' }).click()
    await page.getByRole('region', { name: /buy these/ }).getByText('Tritanium').waitFor()
    await page.locator('.buyback-card').getByText('Share of Jita buy we pay').waitFor()
    await page.getByRole('heading', { name: 'What we buy' }).waitFor()
    assert.equal(await page.locator('.buyback-lines').count(), 0)
    assert.equal(await page.getByRole('button', { name: 'Copy price' }).filter({ visible: true }).count(), 0)
})

test('when the offer fails the pasted text stays', async ({ visit, allow }) => {
    allow(/htmx:|ERR_FAILED/)
    const { page } = await visit('anonymous', SELL, { expect_status: 200 })
    const box = page.locator('#buyback-paste-text')
    await box.fill('\n')
    await page.evaluate(() => { document.querySelector('#buyback-paste').noValidate = true })
    await page.locator('#buyback-paste').getByRole('button', { name: 'Appraise' }).click()
    await page.waitForFunction(() => document.querySelector('#buyback-paste-error').textContent.trim() !== '')

    await page.route('**/partials/buyback_offer_component/**', (route) => route.abort())
    await paste_into(box, PASTE)
    await page.locator('#buyback-paste').getByRole('alert').filter({ hasText: /try again/i }).waitFor()
    assert.equal(await box.inputValue(), PASTE)
    await page.locator('.buyback-card').getByText('Share of Jita buy we pay').waitFor()
})

test('an item in demand opens to what was ordered, and surplus opens nothing', async ({ visit }) => {
    const { page } = await visit('anonymous', SELL, { expect_status: 200 })
    const item = (name) => page.locator('.buyback-sell__items').getByRole('button', { name })
    await item(/Veldspar/).click()
    const open = page.locator('.buyback-item-grid__items > div').filter({ hasText: 'Grades we buy' }).filter({ hasText: 'Veldspar' })
    for (const name of ['For ships ordered in the last 90 days', 'Maelstrom', 'Typhoon', 'Hurricane', 'Compressed Veldspar II-Grade'])
        await open.getByText(name, { exact: true }).filter({ visible: true }).waitFor()
    assert.equal(await open.getByText('Rifter', { exact: true }).filter({ visible: true }).count(), 0)
    await open.getByRole('button', { name: '2 more' }).click()
    await page.getByRole('dialog').getByText('Rifter', { exact: true }).filter({ visible: true }).waitFor()
    await page.keyboard.press('Escape')

    // Nanites also went into modules, so the words don't say ships.
    await item(/Nanites/).click()
    await page.getByText('For items ordered in the last 90 days').filter({ visible: true }).waitFor()
    assert.equal(await item(/Bacteria/).count(), 0)
})

test('on a phone the bar opens the paste drawer, then copies the price', async ({ visit }) => {
    const { page } = await visit('anonymous', SELL, { width: 'phone', expect_status: 200 })
    const { offer } = await priced(page)
    assert.equal(await page.getByText('Bacteria', { exact: true }).filter({ visible: true }).count(), 0)
    await page.locator('.buyback-sell__items').getByRole('button', { name: /^P1/ }).click()
    await page.getByText('Bacteria', { exact: true }).filter({ visible: true }).waitFor()

    const button = (name) => page.getByRole('button', { name, exact: true }).filter({ visible: true })
    await button('Paste items').click()
    await paste_into(page.locator('#buyback-paste-drawer-text'), PASTE)
    await page.getByText(offer, { exact: true }).filter({ visible: true }).waitFor()
    await button('Paste again').waitFor()
    // The headless browser has no clipboard permission, so keep what the page copies.
    await page.evaluate(() => { navigator.clipboard.writeText = async (text) => { window.copied = text } })
    await button('Copy price').click()
    await page.locator('.toasts').getByText('Price copied').waitFor()
    assert.equal(await page.evaluate(() => window.copied), offer.replaceAll(',', ''))
    assert.equal(await button('Paste items').count(), 0)
    await no_sideways_scroll(page)

    await button('Paste again').click()
    assert.equal(await page.locator('#buyback-paste-drawer-text').inputValue(), PASTE)
})

test('the help says how we set the price, with the rates from the settings', async ({ visit }) => {
    const { page } = await visit('anonymous', SELL, { expect_status: 200 })
    const { demand, surplus } = await priced(page)
    await page.getByRole('button', { name: 'How we set the price' }).click()
    const help = page.getByRole('dialog').filter({ hasText: 'How we set the price' })
    await help.getByText(`${demand}%`).first().waitFor()
    await help.getByText(`${surplus}%`).first().waitFor()
})
