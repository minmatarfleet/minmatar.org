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
        assert.equal(await filter.locator('[aria-current="page"]').innerText(), 'Buy')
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
        await signed_out.getByText('Log in to see your trades.').waitFor()
        const login = signed_out.locator('.empty-state').getByRole('link', { name: 'Log in' })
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
    await page.waitForURL(/done=cancel/)
    await page.getByText(/cancelled/i).first().waitFor()
})

test('the old addresses lead to the tabs and keep the order they name', async ({ visit }) => {
    for (const [from, to] of [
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
