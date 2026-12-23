// The build planner (#3783): what sells, and what a ship earns at each
// location. backend/app/management/commands/_build_planner.py seeds three ships
// and two shipyards; the numbers themselves are covered by
// backend/industry/tests/test_build_profit.py.

import { assert, test } from '../harness.mjs'

const HURRICANE = 24702
const SDE = { needs_sde: true }

for (const width of ['desktop', 'phone']) {
    test(`the planner opens on ships that sell in Amamake @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/industry/planner/', { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Selling in Amamake' }).waitFor()
        const cards = page.locator('.build-ideas a')
        assert.equal(await cards.count(), 3)
        assert.match(await cards.first().textContent(), /M each/)
        assert.match(await cards.filter({ hasText: 'Hurricane' }).textContent(), /39 sold in 4 weeks/)

        await cards.filter({ hasText: 'Hurricane' }).click()
        await page.getByRole('heading', { name: 'Hurricane' }).waitFor()
        await page.waitForURL(/type_id=24702/)
    })

    test(`picking a location or an amount moves the profit and the plan @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}`, { width, expect_status: 200 })
        const profit = page.locator('.build-header__totals dd').first()
        const plan = page.getByRole('link', { name: 'Plan it' })
        const rows = page.locator('.build-location')
        assert.equal(await rows.count(), 2)
        assert.equal(await page.locator('input[name="location"]:checked').getAttribute('value'), 'amamake')
        assert.match(await plan.getAttribute('href'), /quantity=10&facility=amamake/)
        const at_best = await profit.textContent()

        // Huola's costs, next to Amamake's.
        await page.getByRole('button', { name: 'Costs in Huola' }).click()
        await page.getByRole('columnheader', { name: 'vs Amamake' }).waitFor()

        // Picked, it moves the header and the address, and its costs stay open.
        await rows.filter({ hasText: 'Huola' }).locator('label').click()
        await page.waitForFunction(() => document.querySelector('.build-header a.button, .page-actions-slot a')?.href.includes('facility=huola'))
        assert.notEqual(await profit.textContent(), at_best)
        assert.match(page.url(), /location=huola/)
        assert.equal(await page.getByRole('columnheader', { name: 'vs Amamake' }).isVisible(), true)

        // Two quick presses ask once, for two more.
        const more = page.getByRole('button', { name: 'More Amount' })
        await more.click()
        await more.click()
        await page.waitForURL(/quantity=12/)
        await page.waitForFunction(() => document.querySelector('.page-actions-slot a')?.href.includes('quantity=12&facility=huola'))
        assert.equal(await page.getByLabel('Amount', { exact: true }).inputValue(), '12')

        await page.getByRole('button', { name: 'How we work it out' }).click()
        await page.getByText('Lowest in Amamake, less 5% fees').waitFor()

        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
    })
}

test('the old planner without an item sends pilots to the new page', async ({ visit }) => {
    const { page } = await visit('member', '/industry/orders/planner/?facility=huola', { expect_status: 200 })
    assert.match(page.url(), /\/industry\/planner\/\?location=huola/)
    assert.match(await page.locator('.build-ideas a').first().getAttribute('href'), /location=huola/)
})

test('Plan it builds the parts worth building and buys the rest', async ({ visit, allow }) => {
    allow(/planner\/(facilities|plans)|Failed to load resource/)
    const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}`, { expect_status: 200 })
    const asked = page.waitForRequest((request) => request.url().includes('/planner/plans') && (request.postDataJSON().exclude_type_ids ?? []).length === 0)
    await page.getByRole('link', { name: 'Plan it' }).click()
    const body = (await asked).postDataJSON()
    assert.equal(body.exclude_strictly, true)
    assert.equal(String(body.quantity), '10')
    assert.equal(body.facility_key, 'amamake')
    await page.getByText('Core Temperature Regulator').first().waitFor()
}, SDE)

test('searching finds what can be built, reactions too', async ({ visit }) => {
    const { page } = await visit('anonymous', '/industry/planner/?location=huola', { expect_status: 200 })
    await page.getByRole('searchbox', { name: 'What do you want to build?' }).fill('fernite carb')
    const found = page.getByRole('link', { name: 'Fernite Carbide', exact: true })
    assert.match(await found.getAttribute('href'), /type_id=\d+&location=huola/)
}, SDE)
