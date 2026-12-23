// The Freight pages (#3784): one title with Calculator, Contracts and History
// tabs. Haulers (the admin sees every contract) open a row to its amounts;
// any other pilot gets no arrow and no amounts, in the page or from the API.
// Data: `seed_freight` in backend/app/management/commands/seed_e2e.py.

import { assert, test } from '../harness.mjs'

const CONTRACTS = '/market/freight/contracts/'
const HISTORY = '/market/freight/contracts/history/'

const tab_labels = async (page) =>
    (await page.locator('.page-heading .section-tab').allInnerTexts()).map((label) => label.trim().toLowerCase())
const rows = (page) => page.locator('.freight-contract').filter({ visible: true })
const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')

test('one press on a popular route fills in From and To', async ({ visit, allow }) => {
    // A changed field aborts the quote still in flight, and htmx logs it.
    allow(/htmx:(sendAbort|afterRequest)/)
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('member', '/market/freight/calculator/', { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Freight', exact: true }).waitFor()
        assert.deepEqual(await tab_labels(page), ['calculator', 'ships', 'contracts', 'history'])
        const popular = page.getByRole('group', { name: 'Popular routes' })
        assert.deepEqual(
            (await popular.getByRole('button').allTextContents()).map((label) => label.trim()),
            ['Jita → Amamake', 'Amamake → Jita'],
        )
        await popular.getByRole('button', { name: 'Amamake → Jita' }).click()
        await popular.locator('[aria-pressed="true"]').getByText('Amamake → Jita').waitFor()
        assert.equal(await page.locator('input[name="from_system"]').inputValue(), '30002537')
        assert.equal(await page.locator('input[name="to_system"]').inputValue(), '30000142')
        await no_sideways_scroll(page)
    }
})

test('a haul under the minimum fee says how much more fits for it', async ({ visit, allow }) => {
    allow(/htmx:(sendAbort|afterRequest)/)
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('member', '/market/freight/calculator/', { width, expect_status: 200 })
        const popular = page.getByRole('group', { name: 'Popular routes' })
        await popular.getByRole('button', { name: 'Jita → Amamake' }).click()
        await popular.locator('[aria-pressed="true"]').getByText('Jita → Amamake').waitFor()
        await page.locator('#freight-m3').fill('10000')
        await page.locator('#freight-collateral').fill('1b')

        // The seeded route: 20M at 500 ISK/m³ is 40,000 m³.
        const box = page.locator('#freight-volume').getByRole('status')
        await box.getByText('Paying the 40,000 m³ minimum').waitFor()
        await box.getByText('Add 30,000 m³ for the same fee.').waitFor()
        await page.locator('#freight-quote').getByRole('button', { name: 'Minimum fee, 40,000 m³' }).waitFor()
        assert.equal(await page.locator('#freight-m3-hint').isVisible(), false)
        // The field's border fades to the box's colour.
        await page.waitForFunction(() =>
            getComputedStyle(document.querySelector('#freight-m3')).borderTopColor
            === getComputedStyle(document.querySelector('#freight-volume .freight-minimum')).borderBottomColor)
        // Each sentence and each saving stays on one line.
        for (const line of await box.locator('p').all())
            assert.ok((await line.boundingBox()).height < 32, 'the box wraps')
        const savings = page.locator('.freight-summary__savings > div')
        for (const row of await savings.all())
            assert.ok((await row.boundingBox()).height < 40, 'a savings line wraps')
        await no_sideways_scroll(page)

        // At the minimum the box goes and the hint comes back.
        await page.locator('#freight-m3').fill('40000')
        await page.locator('#freight-quote').getByRole('button', { name: 'Cargo size' }).waitFor()
        assert.equal(await box.innerText(), '')
        await page.locator('#freight-m3-hint').getByText(/^Maximum of /).waitFor()
    }
})

test('a hauler opens a contract in the queue to its reward and collateral', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('admin', CONTRACTS, { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Current queue' }).waitFor()
        assert.deepEqual(await tab_labels(page), ['calculator', 'ships', 'contracts', 'history', 'freight settings'])
        await page.getByText(/^Last updated /).waitFor()
        assert.equal(await rows(page).count(), 2)
        const first = rows(page).first()
        assert.match(await first.innerText(), /not taken/i)
        assert.match(await first.innerText(), /Expires in \d+ hours/)
        assert.equal(await page.getByText('60,000,000 ISK').isVisible(), false)
        const arrow = first.getByRole('button', { name: /^Details of the contract from / })
        await arrow.click()
        await first.getByText('60,000,000 ISK').waitFor()
        await first.getByText('1,200,000,000 ISK').waitFor()
        await arrow.click()
        await first.getByText('60,000,000 ISK').waitFor({ state: 'hidden' })
        await no_sideways_scroll(page)
    }
})

test('a pilot sees their own contract with no amounts', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('member', CONTRACTS, { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Your contracts' }).waitFor()
        await page.getByText(/^All pilots · Last updated /).waitFor()
        assert.equal(await rows(page).count(), 1)
        assert.match(await rows(page).first().innerText(), /48,000 m³/)
        assert.equal(await page.getByRole('button', { name: /^Details of/ }).count(), 0)
        assert.doesNotMatch(await page.locator('main').innerHTML(), /24,000,000|480,000,000/)
        await no_sideways_scroll(page)
    }
})

test('signed out, one button logs in to see your contracts', async ({ visit }) => {
    const { page } = await visit('anonymous', CONTRACTS, { width: 'phone', expect_status: 200 })
    await page.getByRole('link', { name: 'Log in to see your contracts' }).waitFor()
    await page.getByText('Active contracts').waitFor()
    assert.equal(await page.getByRole('heading', { name: /contracts$/i, level: 2 }).count(), 0)
    assert.equal(await rows(page).count(), 0)
})

test('history opens to the details for a hauler, and search narrows it', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('admin', HISTORY, { width, expect_status: 200 })
        await rows(page).first().waitFor()
        assert.equal(await rows(page).count(), 50)
        await page.getByRole('link', { name: 'Download CSV' }).waitFor()
        const first = rows(page).first()
        await first.getByRole('button', { name: /^Details of/ }).click()
        const facts = (await first.locator('dl').innerText()).replace(/\s+/g, ' ')
        assert.match(facts, /Start .*End .*Reward 6,000,000 ISK .*Collateral 120,000,000 ISK .*Delivery time 13 hours .*Quote check Not checked/)

        await page.getByPlaceholder('Search').fill('member')
        await page.waitForFunction(() => [...document.querySelectorAll('.freight-contract')].filter((row) => row.offsetParent).length === 1)
        await page.getByPlaceholder('Search').fill('nobody')
        await page.getByText('No contracts match “nobody”.').waitFor()
        await page.getByRole('button', { name: 'Clear search' }).click()
        await page.getByText('No contracts match').waitFor({ state: 'hidden' })
        assert.equal(await page.getByPlaceholder('Search').inputValue(), '')
        assert.equal(await rows(page).count(), 50)
        // The same words again, pasted at once.
        await page.getByPlaceholder('Search').fill('nobody')
        await page.getByText('No contracts match “nobody”.').waitFor()
        await no_sideways_scroll(page)
    }
})

test('history comes in pages, and search looks through all of them', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('admin', HISTORY, { width, expect_status: 200 })
        await page.getByText('1–50 of 53').waitFor()
        await page.getByRole('button', { name: 'Next' }).click()
        await page.getByText('51–53 of 53').waitFor()
        assert.equal(await rows(page).count(), 3)
        await page.waitForFunction(() => window.scrollY === 0)
        await no_sideways_scroll(page)

        // On the last page, a search still finds the newest contract.
        await page.getByPlaceholder('Search').fill('member')
        await page.waitForFunction(() => document.querySelectorAll('.freight-contract').length === 1)
        await page.getByPlaceholder('Search').fill('bulk customer 1,049')
        await page.waitForFunction(() => document.querySelector('.freight-contract')?.textContent.includes('1,049 m³'))
        assert.equal(await rows(page).count(), 1)
        assert.equal(await page.getByRole('button', { name: 'Next' }).count(), 0)
    }
})

test('history has no arrows, routes or amounts for any other pilot', async ({ visit }) => {
    for (const [persona, width] of [['member', 'desktop'], ['member', 'phone'], ['anonymous', 'desktop']]) {
        const { page } = await visit(persona, HISTORY, { width, expect_status: 200 })
        await rows(page).first().waitFor()
        assert.equal(await rows(page).count(), 50)
        assert.equal(await page.getByRole('button', { name: /^Details of/ }).count(), 0)
        assert.equal(await page.getByRole('link', { name: 'Download CSV' }).count(), 0)
        assert.doesNotMatch(await page.locator('.freight-contracts-table').innerHTML(), /ISK|Jita|Amamake/)
    }
})

test('the gear opens Freight settings under the same tabs', async ({ visit }) => {
    const { page } = await visit('admin', CONTRACTS, { expect_status: 200 })
    await page.getByRole('link', { name: 'Freight settings' }).click()
    await page.waitForURL('**/market/freight/routes/')
    await page.locator('.section-tab[aria-current="page"]').getByText('Freight settings').waitFor({ state: 'attached' })
    await page.getByRole('link', { name: 'History' }).first().waitFor()
})
