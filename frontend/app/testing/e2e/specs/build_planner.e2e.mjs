// The build planner (#3783): what sells, and what a ship earns at each
// location. backend/app/management/commands/_build_planner.py seeds three ships,
// one to invent, two shipyards and
// someone who refines for others; the numbers themselves are covered by
// backend/industry/tests/test_build_profit.py.

import { assert, test } from '../harness.mjs'

const HURRICANE = 24702
const TYPHOON = 644
const SABRE = 22456
const STABBER = 622
const REGULATOR = 57478
const SDE = { needs_sde: true }

const fits = async (page) => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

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
        const profit = page.locator('.build-totals dd').first()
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

        await fits(page)
    })

    test(`buying a part instead of building it moves the profit and the plan @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}`, { width, expect_status: 200 })
        const at_best = await page.locator('.build-totals dd').first().textContent()
        await page.getByRole('link', { name: 'Build or buy' }).click()
        const regulator = page.getByRole('group', { name: 'Core Temperature Regulator' })
        assert.equal(await regulator.getByRole('radio', { name: 'Build' }).isChecked(), true)
        assert.match(await page.locator('.page-actions-slot a').first().getAttribute('href'), new RegExp(`build=${REGULATOR}`))
        await fits(page)

        await regulator.getByText('Buy', { exact: true }).click()
        await page.waitForURL(new RegExp(`buy=${REGULATOR}`))
        await page.waitForFunction((was) => document.querySelector('.build-totals dd')?.textContent !== was, at_best)
        assert.match(await page.locator('.page-actions-slot a').first().getAttribute('href'), /build=(&|$)/)

        // The choice stays when the location changes.
        await page.getByRole('link', { name: 'Where' }).click()
        await page.locator('.build-location').filter({ hasText: 'Huola' }).locator('label').click()
        await page.waitForURL(new RegExp(`location=huola.*buy=${REGULATOR}`))
    })

    test(`a decryptor or your own copies @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${SABRE}&quantity=10&tab=invention`, { width, expect_status: 200 })
        await page.getByRole('radio', { name: /Accelerant/ }).waitFor()
        await fits(page)
        await page.locator('tr').filter({ hasText: 'No decryptor' }).locator('label').click()
        await page.waitForURL(/blueprint=none/)
        await page.waitForFunction(() => document.querySelector('.page-actions-slot a')?.href.includes('decryptor=none'))

        await page.getByText('Use my copies').click()
        await page.waitForURL(/blueprint=me2-4/)
        const me = page.getByLabel('ME', { exact: true })
        await me.fill('4')
        await me.press('Tab')
        await page.waitForURL(/blueprint=me4-4/)
        await page.waitForFunction(() => document.querySelector('.page-actions-slot a')?.href.includes('me=4&te=4'))

        // Back to inventing, the planner picks again.
        await page.getByText('Invent', { exact: true }).click()
        await page.waitForURL((url) => !url.search.includes('blueprint'))
    })

    test(`settings count for everything planned after them @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}&location=huola`, { width, expect_status: 200 })
        const before = await page.locator('.build-totals dd').first().textContent()
        await page.getByRole('button', { name: 'Settings' }).click()
        const dialog = page.locator('.build-settings')
        await dialog.getByLabel('Freight').selectOption({ label: 'I haul it' })
        await dialog.getByLabel('Blueprint ME').fill('5')
        await fits(page)
        await dialog.getByRole('button', { name: 'Save' }).click()
        await page.waitForURL(/blueprint=me5-20/)
        await page.getByRole('button', { name: 'Settings (1)' }).waitFor()
        assert.match(page.url(), /location=huola/)
        assert.notEqual(await page.locator('.build-totals dd').first().textContent(), before)

        await page.goto(new URL(`/industry/planner/?type_id=${TYPHOON}`, page.url()).href)
        await page.getByRole('button', { name: 'Settings (1)' }).waitFor()
        assert.match(await page.locator('.page-actions-slot a').first().getAttribute('href'), /freight=0/)
    })

    test(`someone with better skills refines @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}`, { width, expect_status: 200 })
        const profit = page.locator('.build-totals dd').first()
        const alone = await profit.textContent()
        const hint = page.locator('a.build-hint')
        await hint.waitFor()
        assert.match(await hint.textContent(), /Get help refining/)
        await fits(page)
        await hint.click()

        await page.getByRole('heading', { name: 'People who can help' }).waitFor()
        assert.equal(await page.getByRole('radio', { name: /Member Pilot/ }).isChecked(), true)
        await page.getByRole('button', { name: 'Skills of Member Pilot' }).click()
        await page.getByText('Refine for others').waitFor()
        await fits(page)
        const saved = () => page.waitForResponse((response) => response.url().includes('refining_help_component'))
        for (const on of [true, false]) {
            await Promise.all([saved(), page.getByText('Refine for others').click()])
            await page.waitForFunction((is_on) => document.querySelector('[name=helps_others]')?.checked === is_on, on)
        }

        await page.getByRole('button', { name: 'Ask Fleet Commander' }).click()
        const message = page.getByRole('textbox', { name: 'Your message' })
        await message.waitFor()
        assert.match(await message.inputValue(), /10 Hurricane for me in Amamake\? All compressed: .*Veldspar/)
        await fits(page)
        // Nothing to send: it says so and keeps the dialog.
        const send = page.getByRole('button', { name: 'Send on Discord' })
        const words = await message.inputValue()
        await message.fill(' ')
        await send.click()
        await page.getByText('Write a message first').waitFor()
        await page.getByRole('button', { name: 'OK' }).click()
        await message.fill(words)
        await send.click()
        await page.getByText('Sent to Fleet Commander').waitFor()
        await page.getByRole('link', { name: /Plan with \d+% yield/ }).click()
        await page.waitForURL(/refiner=123460/)
        await page.waitForFunction((was) => document.querySelector('.build-totals dd')?.textContent !== was, alone)
        assert.match(await page.locator('.page-actions-slot a').first().getAttribute('href'), /refine=0\.\d+/)
    })

    test(`a batch that wastes less @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', `/industry/planner/?type_id=${STABBER}&quantity=10&location=amamake`, { width, expect_status: 200 })
        await page.getByRole('button', { name: /12 wastes less/ }).click()
        const sizes = page.locator('.build-sizes')
        await sizes.getByRole('radio', { name: '12', exact: true }).waitFor()
        assert.equal(await sizes.getByRole('radio', { name: '12', exact: true }).isChecked(), true)
        await fits(page)
        await sizes.locator('tr').filter({ has: page.locator('#build-size-10') }).locator('label').click()
        await sizes.getByRole('button', { name: 'Make 10' }).waitFor()
        await sizes.locator('tr').filter({ has: page.locator('#build-size-12') }).locator('label').click()
        await sizes.getByRole('button', { name: 'Make 12' }).click()
        await page.waitForURL(/location=amamake&quantity=12/)
        assert.equal(await page.getByLabel('Amount', { exact: true }).inputValue(), '12')
    })

    test(`a pasted list, cut to what the market takes @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/industry/planner/', { width, expect_status: 200 })
        const paste = (text) => page.getByRole('searchbox').evaluate((input, list) => {
            const clipboardData = new DataTransfer()
            clipboardData.setData('text', list)
            input.dispatchEvent(new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }))
        }, text)
        await paste('Typhoon x260\nHurricane x10\nNo Such Ship x3')
        await page.getByText('Left out: No Such Ship.').waitFor()
        await fits(page)
        await page.getByRole('link', { name: 'Build the rest' }).click()
        await page.getByLabel('Typhoon amount', { exact: true }).waitFor()
        await page.getByText('Sells in 8 months', { exact: true }).first().waitFor()
        await page.getByRole('button', { name: 'Plan it anyway' }).waitFor()
        await fits(page)

        await page.getByRole('link', { name: 'Cut to a month’s worth' }).click()
        await page.getByRole('button', { name: 'Plan it', exact: true }).waitFor()
        assert.equal(await page.getByLabel('Typhoon amount', { exact: true }).inputValue() !== '260', true)
        assert.equal(await page.getByLabel('Hurricane amount', { exact: true }).inputValue(), '10')

        // More of one item leaves the other as it is.
        const cut = await page.getByLabel('Typhoon amount', { exact: true }).inputValue()
        await page.getByRole('button', { name: 'More Hurricane amount' }).click()
        await page.waitForURL(/24702%3A11/)
        await page.getByRole('button', { name: 'More Typhoon amount' }).click()
        await page.waitForURL(new RegExp(`644%3A${Number(cut) + 1}`))

        // A list goes on top of the amounts as they are now.
        await paste('Stabber\t2\nHurricane\t3')
        await page.getByLabel('Stabber amount', { exact: true }).waitFor()
        assert.equal(await page.getByLabel('Typhoon amount', { exact: true }).inputValue(), String(Number(cut) + 1))
        assert.equal(await page.getByLabel('Hurricane amount', { exact: true }).inputValue(), '3')
        await page.getByRole('link', { name: 'Remove Stabber' }).click()
        await page.getByLabel('Stabber amount', { exact: true }).waitFor({ state: 'detached' })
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
