// The build planner (#3783): what sells, and what a ship earns at each
// location. backend/app/management/commands/_build_planner.py seeds three ships,
// one to invent, two shipyards and
// someone who refines for others and has copies and stock; the numbers themselves are covered by
// backend/industry/tests/test_build_profit.py.

import { assert, test } from '../harness.mjs'

const HURRICANE = 24702
const TYPHOON = 644
const SABRE = 22456
const STABBER = 622
const REGULATOR = 57478
const SDE = { needs_sde: true }

/** What "Plan it" saves, as the planner's address has it. */
const planned = async (page) => {
    const sent = await page.locator('.build-actions button[hx-post*="build_plan_component"]').first().getAttribute('hx-vals')
    return JSON.parse(sent).query
}
const planned_has = (page, text) => page.waitForFunction((wanted) =>
    [...document.querySelectorAll('.build-actions button[hx-vals]')].some((button) => button.getAttribute('hx-vals').includes(wanted)), text)

const fits = async (page) => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

for (const width of ['desktop', 'phone']) {
    test(`the planner opens on ships that sell in Amamake @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/industry/planner/', { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Selling in Amamake' }).waitFor()
        const cards = page.locator('.build-cards a')
        assert.equal(await cards.count(), 3)
        assert.match(await cards.first().textContent(), /M\sISK each/)
        assert.match(await cards.filter({ hasText: 'Hurricane' }).textContent(), /39 sold in 4 weeks/)

        await cards.filter({ hasText: 'Hurricane' }).click()
        await page.getByRole('heading', { name: 'Hurricane' }).waitFor()
        await page.waitForURL(/type_id=24702/)
    })

    test(`picking a location or an amount moves the profit and the plan @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}`, { width, expect_status: 200 })
        const profit = page.locator('.build-figures dd').first()
        const rows = page.locator('.build-location')
        assert.equal(await rows.count(), 2)
        assert.equal(await page.locator('input[name="location"]:checked').getAttribute('value'), 'amamake')
        assert.match(await planned(page), /quantity=10&location=amamake/)
        const at_best = await profit.textContent()

        // Huola's costs, next to Amamake's.
        await page.getByRole('button', { name: 'Costs in Huola' }).click()
        await page.getByRole('columnheader', { name: 'vs Amamake' }).waitFor()

        // Picked, it moves the header and the address, and its costs stay open.
        await rows.filter({ hasText: 'Huola' }).locator('label').click()
        await planned_has(page, 'location=huola')
        assert.notEqual(await profit.textContent(), at_best)
        assert.match(page.url(), /location=huola/)
        assert.equal(await page.getByRole('columnheader', { name: 'vs Amamake' }).isVisible(), true)

        // Two quick presses ask once, for two more.
        const more = page.getByRole('button', { name: 'More Amount' })
        await more.click()
        await more.click()
        await page.waitForURL(/quantity=12/)
        await planned_has(page, 'quantity=12&location=huola')
        assert.equal(await page.getByLabel('Amount', { exact: true }).inputValue(), '12')

        await page.getByRole('button', { name: 'How we work it out' }).click()
        await page.getByText('Lowest in Amamake, less 5% fees').waitFor()

        await fits(page)
    })

    test(`buying a part instead of building it moves the profit and the plan @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}`, { width, expect_status: 200 })
        const at_best = await page.locator('.build-figures dd').first().textContent()
        await page.getByRole('link', { name: 'Build or buy' }).click()
        const regulator = page.getByRole('group', { name: 'Core Temperature Regulator' })
        assert.equal(await regulator.getByRole('radio', { name: 'Build' }).isChecked(), true)
        await fits(page)

        await regulator.getByText('Buy', { exact: true }).click()
        await page.waitForURL(new RegExp(`buy=${REGULATOR}`))
        await page.waitForFunction((was) => document.querySelector('.build-figures dd')?.textContent !== was, at_best)
        await planned_has(page, `buy=${REGULATOR}`)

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
        await planned_has(page, 'blueprint=none')

        await page.getByText('Use your copies').click()
        await page.waitForURL(/blueprint=me2-4/)
        const me = page.getByLabel('ME', { exact: true })
        await me.fill('4')
        await me.press('Tab')
        await page.waitForURL(/blueprint=me4-4/)
        await planned_has(page, 'blueprint=me4-4')

        // Back to inventing, the planner picks again.
        await page.getByText('Invent', { exact: true }).click()
        await page.waitForURL((url) => !url.search.includes('blueprint'))
    })

    test(`your own copies and stock @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', `/industry/planner/?type_id=${SABRE}&quantity=10&tab=invention`, { width, expect_status: 200 })
        const source = (name) => page.getByRole('radio', { name, exact: true })
        const pick = (name) => page.locator('.build-invention').getByText(name, { exact: true }).click()
        assert.equal(await source('Use your copies').isChecked(), true)
        assert.equal(await page.getByLabel('ME', { exact: true }).inputValue(), '5')
        await fits(page)
        await pick('Invent')
        await page.waitForURL(/blueprint=invent/)
        await page.getByRole('radio', { name: /Accelerant/ }).waitFor()
        await pick('Use your copies')
        await page.waitForURL((url) => !url.search.includes('blueprint'))
        assert.equal(await page.getByLabel('ME', { exact: true }).inputValue(), '5')

        // What they have at the location comes off the materials.
        await page.goto(new URL(`/industry/planner/?type_id=${HURRICANE}&location=amamake&open=amamake`, page.url()).href)
        const profit = page.locator('.build-figures dd').first()
        const with_stock = await profit.textContent()
        await page.getByRole('row', { name: /Your stock/ }).waitFor()
        await page.getByRole('button', { name: 'How we work it out' }).click()
        await page.getByText('Your blueprints, skills and stock, Fleet Commander refining').waitFor()
        await page.keyboard.press('Escape')

        const settings = page.locator('.build-settings')
        await page.getByRole('button', { name: 'Settings' }).click()
        await settings.getByText('Use your stock').click()
        await fits(page)
        await settings.getByRole('button', { name: 'Save' }).click()
        await page.getByRole('button', { name: 'Settings (1)' }).waitFor()
        assert.notEqual(await profit.textContent(), with_stock)

        // A pasted list counts instead, and switches the stock on again.
        const paste = page.getByRole('textbox', { name: 'Your stock' })
        const open_paste = async () => {
            // Before the page has loaded, the button does nothing yet.
            await page.waitForLoadState()
            await page.getByRole('button', { name: /^Settings/ }).click()
            await settings.getByRole('button', { name: 'Paste stock' }).click()
            await paste.waitFor()
        }
        await open_paste()
        await fits(page)
        await paste.fill('Pyerite\t500000\nNo Such Thing\t5')
        await page.locator('.build-stock').getByRole('button', { name: 'Save' }).click()
        await page.getByText('Left out: No Such Thing.').waitFor()
        await page.getByRole('link', { name: 'Go on' }).click()
        await page.getByRole('button', { name: 'Settings', exact: true }).waitFor()

        await page.getByRole('button', { name: 'Plan it' }).click()
        await page.waitForURL(/\/plans\/\d+\/$/)
        await page.getByRole('button', { name: '1 from your stock' }).click()
        await page.getByRole('rowheader', { name: 'Pyerite' }).waitFor()
        await fits(page)
        await page.keyboard.press('Escape')

        // Emptied, it is their characters' again.
        await page.goto(new URL(`/industry/planner/?type_id=${HURRICANE}&location=amamake`, page.url()).href)
        await open_paste()
        assert.equal(await paste.inputValue(), 'Pyerite 500000')
        await paste.fill('')
        await Promise.all([
            page.waitForEvent('load'),
            page.locator('.build-stock').getByRole('button', { name: 'Save' }).click(),
        ])
        assert.equal(await profit.textContent(), with_stock)
    })

    test(`picking where to sell and who hauls it moves the profit @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}&location=huola`, { width, expect_status: 200 })
        const market = (name) => page.getByRole('radio', { name })
        const card = (name) => page.locator('.option-card').filter({ hasText: name })
        const profit = page.locator('.build-figures dd').first()
        const reloaded = (action) => Promise.all([
            page.waitForResponse((response) => response.url().includes('build_profit_component')), action(),
        ])
        const shows = (text) => page.waitForFunction((wanted) => document.querySelector('.build-figures dd')?.textContent.trim() === wanted, text)
        assert.equal(await market(/Amamake .*each/).isChecked(), true)
        await fits(page)

        const in_jita = (await card('Jita sell').locator('.profit-amount').textContent()).trim()
        assert.notEqual(in_jita, (await profit.textContent()).trim())
        await reloaded(() => card('Jita sell').click())
        await shows(in_jita)
        assert.equal(await market(/Jita sell/).isChecked(), true)

        await reloaded(() => page.locator('.filter-chip').getByText('Me', { exact: true }).click())
        await page.waitForFunction((alliance) => document.querySelector('.build-figures dd').textContent.trim() !== alliance, in_jita)
        assert.equal(await market('Me').isChecked(), true)
        await fits(page)

        // They count for the next ship too, and changing its amount keeps them.
        await page.goto(new URL(`/industry/planner/?type_id=${TYPHOON}`, page.url()).href)
        assert.equal(await market(/Jita sell/).isChecked(), true)
        assert.equal(await market('Me').isChecked(), true)
        await reloaded(() => page.getByRole('button', { name: 'More Amount' }).click())
        assert.equal(await market(/Jita sell/).isChecked(), true)
        await reloaded(() => card('Amamake').click())
        assert.equal(await market(/Amamake .*each/).isChecked(), true)
    })

    test(`settings count for everything planned after them @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}&location=huola`, { width, expect_status: 200 })
        const before = await page.locator('.build-figures dd').first().textContent()
        await page.getByRole('button', { name: 'Settings' }).click()
        const dialog = page.locator('.build-settings')
        await dialog.getByLabel('Blueprint ME').fill('5')
        await dialog.getByLabel('Longest job, hours').fill('700')
        await fits(page)
        await dialog.getByRole('button', { name: 'Save' }).click()
        await page.waitForURL(/blueprint=me5-20/)
        await page.getByRole('button', { name: 'Settings (1)' }).waitFor()
        assert.match(page.url(), /location=huola/)
        assert.notEqual(await page.locator('.build-figures dd').first().textContent(), before)

        await page.goto(new URL(`/industry/planner/?type_id=${TYPHOON}`, page.url()).href)
        await page.getByRole('button', { name: 'Settings (1)' }).waitFor()
    })

    test(`someone with better skills refines @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}`, { width, expect_status: 200 })
        const profit = page.locator('.build-figures dd').first()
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
        await page.locator('.toasts__toast').getByRole('button', { name: 'Close' }).click()
        await message.fill(words)
        await send.click()
        await page.getByRole('status').getByText('Sent to Fleet Commander').waitFor()
        await page.getByRole('heading', { name: /answer you on Discord/ }).waitFor()
        await page.getByRole('link', { name: /Plan with \d+% yield/ }).click()
        await page.waitForURL(/refiner=123460/)
        await page.waitForFunction((was) => document.querySelector('.build-figures dd')?.textContent !== was, alone)
        assert.match(await planned(page), /refiner=123460/)
    })

    test(`a batch that wastes less @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', `/industry/planner/?type_id=${STABBER}&location=amamake`, { width, expect_status: 200 })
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

for (const width of ['desktop', 'phone']) {
    test(`a plan, one step at a time @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${TYPHOON}&quantity=3&location=amamake`, { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Plan it' }).click()
        await page.waitForURL(/\/industry\/planner\/plans\/\d+\/$/)
        await page.getByRole('heading', { name: '3 Typhoon' }).waitFor()
        await page.getByRole('heading', { name: /^Buy \d+ items? in Jita$/ }).waitFor()
        await page.getByRole('button', { name: 'Copy Multibuy' }).waitFor()
        await page.getByRole('button', { name: 'All items' }).click()
        await page.getByRole('cell', { name: 'Compressed Veldspar' }).or(page.getByRole('rowheader', { name: 'Compressed Veldspar' })).waitFor()
        await page.keyboard.press('Escape')
        await fits(page)

        await page.getByRole('button', { name: 'I’ve bought it' }).click()
        await page.getByRole('heading', { name: 'Ship to Amamake' }).waitFor()
        await page.getByText('Collateral').waitFor()
        await fits(page)
        await page.getByRole('button', { name: 'I’ve shipped it' }).click()

        // A better refiner changes nothing that was bought.
        await page.getByRole('heading', { name: 'Refine 1 ore' }).waitFor()
        await page.getByText('Compressed Veldspar').waitFor()
        await fits(page)
        await page.getByRole('button', { name: 'I’ve refined it' }).click()

        // The regulators first, then the ships that take them.
        await page.getByRole('heading', { name: /^Start \d+ builds?$/ }).waitFor()
        await page.getByText('Core Temperature Regulator').waitFor()
        await page.getByRole('button', { name: 'I’ve started them' }).click()
        await page.getByRole('heading', { name: /^Ready \d\d:\d\d/ }).waitFor()
        const ping = page.getByRole('checkbox', { name: 'Ping me on Discord' })
        assert.equal(await ping.isChecked(), true)
        await Promise.all([
            page.waitForResponse((response) => response.url().includes('build_plan_step_component')),
            page.getByText('Ping me on Discord').click(),
        ])
        await page.waitForFunction(() => document.querySelector('[name=ping]')?.checked === false)
        await fits(page)

        // Looking back at the shopping list moves nothing.
        await page.getByRole('link', { name: 'Buy, done' }).click()
        await page.getByRole('button', { name: 'I’m at this step' }).waitFor()
        await page.goto(page.url().split('?')[0])
        await page.getByRole('button', { name: 'Not started yet' }).click()
        await page.getByRole('button', { name: 'I’ve started them' }).click()
        await page.getByRole('button', { name: 'They’re done' }).click()
        await page.getByRole('button', { name: 'I’ve started them' }).click()
        await page.getByText('Your jobs').or(page.getByText('Member Pilot')).first().waitFor()

        // The planner lists it, and a change keeps the step.
        const plan_url = page.url()
        await page.goto(new URL('/industry/planner/', plan_url).href)
        await page.getByRole('heading', { name: 'Your plans' }).waitFor()
        await fits(page)
        await page.getByRole('link', { name: /3 Typhoon/ }).first().click()
        await page.getByRole('link', { name: 'Where', exact: true }).click()
        await page.getByRole('button', { name: 'More Amount' }).click()
        await planned_has(page, 'quantity=4')
        await page.getByRole('button', { name: 'Update the plan' }).click()
        await page.waitForURL(plan_url)
        await page.getByRole('heading', { name: '4 Typhoon' }).waitFor()

        await page.getByRole('link', { name: 'Sell', exact: true }).click()
        await page.getByRole('button', { name: 'I’m at this step' }).click()
        await page.getByText('After fees').waitFor()
        await fits(page)
        await page.getByRole('button', { name: 'Finish' }).click()
        await page.waitForURL(/\/industry\/planner\/$/)
        await page.getByRole('status').getByText('Plan finished').waitFor()
        await page.goto(plan_url)
        await page.getByText('This plan is finished or deleted').waitFor()
    })

    test(`someone refines for you, and a deleted plan @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/industry/planner/?type_id=${HURRICANE}&location=amamake&refiner=123460`, { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Plan it' }).click()
        await page.waitForURL(/\/plans\/\d+\/$/)
        await page.getByRole('link', { name: 'Refine', exact: true }).click()
        await page.getByRole('heading', { name: 'Send your ore to Fleet Commander' }).waitFor()
        await page.getByRole('button', { name: 'Copy ore' }).waitFor()
        await page.getByText('You get back').first().waitFor()
        await fits(page)

        await page.getByRole('button', { name: 'Delete plan' }).click()
        await page.getByText('Its steps are gone. Nothing in EVE changes.').waitFor()
        await page.getByRole('dialog').getByRole('button', { name: 'Delete plan' }).or(page.locator('[data-accept]')).first().click()
        await page.waitForURL(/\/industry\/planner\/$/)
        await page.getByRole('status').getByText('Plan deleted').waitFor()
    })
}

test('someone else’s plan, and no login', async ({ visit }) => {
    const { page } = await visit('member', '/industry/planner/plans/999999/', { expect_status: 200 })
    await page.getByText('This plan is finished or deleted').waitFor()
    const { page: signed_out } = await visit('anonymous', '/industry/planner/plans/1/')
    await signed_out.getByRole('link', { name: 'Sign in with EVE Online' }).or(signed_out.getByRole('button', { name: /EVE/ })).first().waitFor()
})

test('the old planner without an item sends pilots to the new page', async ({ visit }) => {
    const { page } = await visit('anonymous', '/industry/orders/planner/?facility=huola', { expect_status: 200 })
    assert.match(page.url(), /\/industry\/planner\/\?location=huola/)
    assert.match(await page.locator('.build-cards a').first().getAttribute('href'), /location=huola/)
})

test('a click just as the portrait’s warning count comes in', async ({ visit }) => {
    const { page } = await visit('member', '/industry/planner/', { expect_status: 200 })
    let let_count_in
    const ready = new Promise((resolve) => { let_count_in = resolve })
    await page.route('**/partials/init_character_error_count_component', async (route) => {
        await ready
        await route.continue()
    })
    await page.reload()
    // htmx runs a partial's scripts when it settles, normally 20ms after the swap: long enough here to click in between.
    await page.evaluate(() => {
        const of_count = (event) => event.detail.pathInfo.requestPath.includes('init_character_error_count')
        const once = (name) => new Promise((resolve) => document.addEventListener(name, (event) => of_count(event) && resolve()))
        window.htmx.config.defaultSettleDelay = 3000
        window.count_swapped = once('htmx:afterSwap')
        window.count_settled = once('htmx:afterSettle')
    })
    let_count_in()
    await page.evaluate(() => window.count_swapped)
    await page.locator('.build-cards a').filter({ hasText: 'Hurricane' }).click()
    await page.getByRole('heading', { name: 'Hurricane' }).waitFor()
    // An error in settling is logged to the console, which fails the test (harness.mjs).
    await page.evaluate(() => window.count_settled)
})

test('without a login, Plan it builds the parts worth building and buys the rest', async ({ visit, allow }) => {
    allow(/planner\/(facilities|plans)|Failed to load resource/)
    const { page } = await visit('anonymous', `/industry/planner/?type_id=${HURRICANE}`, { expect_status: 200 })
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
