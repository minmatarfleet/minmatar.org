// Market seeding (#3886): what to bring to Amamake, seeding orders and the live report.
// seed_market_restock has the items, the fits and another pilot's order.

import { assert, test } from '../harness.mjs'

const PATH = '/market/ops/'

const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)
}
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/seeding-${name}.png` })
}
const drawer_settled = (page) => page.waitForFunction(() => {
    const drawer = document.querySelector('.dialog.open')
    return drawer?.getAnimations().length === 0 && Math.round(drawer.getBoundingClientRect().bottom) === innerHeight
}, null, { timeout: 5_000 })
/** The headless browser has no clipboard permission, so keep what the page copies. */
const catch_copies = (page) => page.evaluate(() => {
    window.copied_texts = []
    navigator.clipboard.writeText = async (text) => { window.copied_texts.push(text) }
})
const copied = (page) => page.evaluate(() => window.copied_texts.at(-1))
const rows = (page) => page.locator('[data-seeding-row]:visible')
/** The list filters itself a moment after the page changes, so wait for the number of rows. */
const has_rows = (page, count) =>
    page.waitForFunction(
        (wanted) => [...document.querySelectorAll('[data-seeding-row]')].filter((row) => row.checkVisibility()).length === wanted,
        count,
        { timeout: 10_000 },
    )
const row = (page, name) => rows(page).filter({ has: page.getByRole('button', { name, exact: true }) })
const pick = (page, name) => row(page, name).locator('.seeding-tick__box').click()

for (const width of ['desktop', 'phone']) {
    test(`Basic lists what to bring, and a row opens to the market now @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', PATH, { width, expect_status: 200 })
        await page.getByText('What Amamake is running out of.').waitFor()
        assert.equal(await page.getByRole('checkbox').count(), 0)
        assert.equal(await page.getByText('Seeding orders').count(), 0)
        assert.equal(await row(page, 'Sensor Booster II').count(), 0)
        await no_sideways_scroll(page)

        const name = page.getByRole('button', { name: 'Gyrostabilizer II' })
        await name.click()
        assert.equal(await name.getAttribute('aria-expanded'), 'true')
        const opened = row(page, 'Gyrostabilizer II')
        await opened.getByText('Amamake now').waitFor()
        await opened.getByText('Chance to sell').waitFor()
        await opened.getByRole('img', { name: /Sold each week for 12 weeks/ }).waitFor()
        if (width === 'phone')
            await opened.getByRole('button', { name: 'Used on 1 fit' }).click()
        await opened.getByRole('link', { name: 'Archon' }).waitFor()
        await no_sideways_scroll(page)
    })

    test(`Contracts lists the fits nobody has up @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `${PATH}contracts/`, { width, expect_status: 200 })
        await page.getByText('Nobody is selling these in Amamake.').waitFor()
        await has_rows(page, 2)
        await page.getByRole('button', { name: 'Show 1 more' }).click()
        await row(page, 'Bhaalgorn').waitFor()
        assert.equal(await row(page, 'Tackle Slasher').count(), 0)

        await page.getByRole('button', { name: 'AC Wolf' }).click()
        const link = row(page, 'AC Wolf').getByRole('link', { name: 'See the fit' })
        await link.waitFor()
        assert.match(await link.getAttribute('href'), /\/ships\/fittings\/normal\/\d+-ac-wolf\//)
        await no_sideways_scroll(page)
    })

    test(`See the fit opens it over the list @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `${PATH}contracts/`, { width, expect_status: 200 })
        await page.getByText('Nobody is selling these in Amamake.').waitFor()
        await page.getByRole('button', { name: 'AC Wolf' }).click()
        const link = row(page, 'AC Wolf').getByRole('link', { name: 'See the fit' })
        // The fit opens over the list, which stays as it was.
        await link.click()
        const fit = page.getByRole('dialog', { name: 'AC Wolf' })
        await fit.getByRole('tab', { name: 'Purchase' }).waitFor()
        await fit.getByRole('button', { name: 'Close' }).click()
        await fit.waitFor({ state: 'hidden' })
        assert.ok(await link.isVisible())
    }, { needs_sde: true })

    test(`Contracts are only for Alliance and Associate pilots @${width}`, async ({ visit }) => {
        const { page } = await visit('outsider', PATH, { width, expect_status: 200 })
        await page.getByRole('link', { name: 'Market Report' }).first().waitFor({ state: 'attached' })
        assert.equal(await page.locator('a[href*="/market/ops/contracts/"]').count(), 0)
        await visit('outsider', `${PATH}contracts/`, { width, expect_status: 403 })
    })

    test(`Market Report shows what sold in 30 days @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', `${PATH}report/`, { width, expect_status: 200 })
        await page.getByText('ISK sold in 30 days').waitFor()
        await page.getByRole('heading', { name: 'Top items sold' }).waitFor()
        await page.getByRole('link', { name: /November YC128/ }).waitFor()
        assert.equal(await page.getByRole('link', { name: 'Advanced' }).count(), 0)
        await no_sideways_scroll(page)
    })

    test(`Market Report keeps its place while it loads @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', PATH, { width, expect_status: 200 })
        let send_report
        const held = new Promise((resolve) => { send_report = resolve })
        await page.route('**/partials/seeding_report_component**', async (route) => {
            await held
            await route.continue()
        })
        await page.goto(new URL(`${PATH}report/`, page.url()).href)
        const slot = page.locator('#seeding-slot')
        /** Where each heading starts, down to the lists: how many rows those have depends on what sold. */
        const headings = () => slot.locator('h2').evaluateAll((all) => all.slice(0, 2).map((heading) => {
            const { left, top, height } = heading.getBoundingClientRect()
            return [heading.textContent, Math.round(left), Math.round(top + window.scrollY), Math.round(height)]
        }))

        await slot.getByText('Top items sold').waitFor()
        assert.equal(await slot.getByRole('heading').count(), 0, 'a screen reader hears only that it loads')
        const loading = await headings()
        await no_sideways_scroll(page)

        send_report()
        await slot.getByRole('heading', { name: 'Top items sold' }).waitFor()
        assert.deepEqual(await headings(), loading)
    })
}

test('a pilot picks items and a fit, makes one order, and marks it as listed', async ({ visit }) => {
    const { page } = await visit('member', PATH, { expect_status: 200 })
    await page.getByText("Pick what you'll bring to Amamake.").waitFor()
    const other = page.getByRole('button', { name: 'Fleet Commander' })
    await other.click()
    await page.getByText('2 days left').filter({ visible: true }).first().waitFor()
    await page.locator('.seeding-orders__detail').getByText('Magnetic Field Stabilizer II').waitFor()

    await pick(page, 'Gyrostabilizer II')
    await pick(page, 'Heat Sink II')
    await page.getByRole('status').filter({ hasText: '2 items' }).waitFor()

    // The picks stay when the tab changes.
    await page.getByRole('tab', { name: 'Contracts' }).or(page.getByRole('link', { name: 'Contracts', exact: true })).first().click()
    await page.waitForURL('**/market/ops/contracts/')
    await page.getByText('Nobody is selling these in Amamake.').waitFor()
    await pick(page, 'AC Wolf')
    await page.getByRole('status').filter({ hasText: '2 items, 1 fit' }).waitFor()

    await page.getByRole('button', { name: /^Set amounts/ }).click()
    const form = page.locator('form#seeding-order')
    const amount = form.getByRole('textbox', { name: 'Gyrostabilizer II' })
    await amount.waitFor()
    await amount.fill('7')
    const priced = page.waitForResponse((response) => response.url().includes('action=quote'))
    await amount.press('Tab')
    await priced
    await form.getByRole('button', { name: 'Remove Heat Sink II' }).click()
    await form.getByRole('textbox', { name: 'Heat Sink II' }).waitFor({ state: 'detached' })
    assert.equal(await form.getByRole('textbox', { name: 'Gyrostabilizer II' }).inputValue(), '7')
    await form.getByRole('button', { name: 'Create seeding order' }).click()

    const own = page.locator('.seeding-orders__detail--own')
    await own.getByText('Gyrostabilizer II').waitFor()
    const saved = page.getByRole('status').filter({ hasText: 'Order saved' })
    assert.equal(await saved.getByRole('link', { name: 'View' }).getAttribute('href'), '#seeding-orders')
    // The dark layer behind the form takes the presses until it has faded.
    await page.waitForFunction(() => ![...document.querySelectorAll('.dialog-dim')].some((layer) => getComputedStyle(layer).visibility === 'visible'))
    await own.getByRole('radio', { name: /Haul it yourself/ }).check({ force: true })
    await catch_copies(page)
    await own.getByRole('button', { name: 'Copy Jita list' }).click()
    assert.match(await copied(page), /^Gyrostabilizer II 7$/m)

    await page.goto(new URL(PATH, page.url()).href)
    await page.getByText('3 days left').filter({ visible: true }).waitFor()
    assert.equal(await row(page, 'Gyrostabilizer II').count(), 0)
    assert.equal(await own.getByRole('radio', { name: /Haul it yourself/ }).isChecked(), true)

    await own.getByRole('button', { name: 'Mark as listed' }).click()
    await own.waitFor({ state: 'detached' })
    await row(page, 'Gyrostabilizer II').waitFor()
})

test('Edit amounts opens the order, and Cancel order asks first', async ({ visit }) => {
    const { page } = await visit('member', PATH, { expect_status: 200 })
    await pick(page, 'Gyrostabilizer II')
    await page.getByRole('button', { name: /^Set amounts/ }).click()
    await page.getByRole('button', { name: 'Create seeding order' }).click()
    const own = page.locator('.seeding-orders__detail--own')
    await own.getByRole('button', { name: 'Edit amounts' }).click()
    await page.getByRole('button', { name: 'Save seeding order' }).waitFor()
    await page.keyboard.press('Escape')

    await own.getByRole('button', { name: 'Cancel order' }).click()
    await page.getByText('Other pilots see that nobody is bringing these.').waitFor()
    await page.locator('.confirm-dialog').getByRole('button', { name: 'Cancel order' }).click()
    await own.waitFor({ state: 'detached' })
})

test('Advanced filters, sorts and searches every item', async ({ visit }) => {
    const { page } = await visit('member', `${PATH}?view=advanced`, { expect_status: 200 })
    await row(page, 'Sensor Booster II').waitFor()
    await page.getByText('Stock checked at 03:00 EVE').waitFor()
    await row(page, 'Magnetic Field Stabilizer II').getByText('25 on the way').waitFor()

    await page.getByRole('radio', { name: /^Sold out/ }).check({ force: true })
    await has_rows(page, 2)
    await page.getByRole('radio', { name: /^All/ }).check({ force: true })

    await page.getByRole('button', { name: 'Days of supply' }).click()
    assert.match(await rows(page).first().innerText(), /Sold out/)

    const search = page.getByRole('searchbox', { name: 'Search items' })
    await search.fill('  LASER ')
    await has_rows(page, 2)
    await search.fill('rifterr')
    await page.getByText('No items match "rifterr".').waitFor()
    await page.getByRole('button', { name: 'Clear search' }).click()
    await row(page, 'Sensor Booster II').waitFor()

    // The view stays when the tab changes.
    await page.getByRole('tab', { name: 'Contracts' }).or(page.getByRole('link', { name: 'Contracts', exact: true })).first().click()
    await page.waitForURL('**/market/ops/contracts/?view=advanced')
    await row(page, 'Tackle Slasher').waitFor()
})

test('on a phone the filters open in a dialog, and a row is picked inside it @phone', async ({ visit }) => {
    const { page } = await visit('member', `${PATH}?view=advanced`, { width: 'phone', expect_status: 200 })
    await row(page, 'Sensor Booster II').waitFor()
    await page.getByRole('button', { name: 'Filters' }).click()
    const sheet = page.locator('.button-dialog.open')
    await sheet.getByText('Sold out', { exact: true }).click()
    await sheet.getByRole('button', { name: 'Show 2 items' }).click()
    await has_rows(page, 2)
    await rows(page).first().locator('.seeding-row__line').click()
    await page.getByRole('button', { name: 'Add to your order' }).click()
    const bar = page.getByRole('region', { name: 'Page actions' })
    await bar.getByText('1 item picked').waitFor()
    await bar.getByRole('button', { name: 'Set amounts' }).waitFor()
    await no_sideways_scroll(page)
})

const open_filters = async (page, size) => {
    await page.setViewportSize(size)
    await page.getByRole('button', { name: 'Filters' }).click()
    const sheet = page.locator('.button-dialog.open')
    // A button under the pointer grows.
    await page.mouse.move(0, 0)
    await drawer_settled(page)
    return sheet
}

test('on a small phone the title and the Show button stay put while the filters scroll @phone', async ({ visit }) => {
    const { page } = await visit('member', `${PATH}?view=advanced`, { width: 'phone', expect_status: 200 })
    await row(page, 'Sensor Booster II').waitFor()
    const sheet = await open_filters(page, { width: 360, height: 380 })
    const show = sheet.getByRole('button', { name: /^Show \d+ items$/ })
    const title = sheet.getByRole('heading', { name: 'Filters' })
    const places = async () => [await show.boundingBox(), await title.boundingBox()]

    const before = await places()
    assert.ok(before[0].y + before[0].height <= 380, 'the Show button is cut off')
    assert.equal(before[0].width, 360 - 32)
    assert.ok(await sheet.evaluate((el) => el.scrollHeight > el.clientHeight), 'nothing scrolls, so this shows nothing')
    await sheet.evaluate((el) => el.scrollTo(0, el.scrollHeight))
    assert.deepEqual(await places(), before)
    // Scrolled to the end, the last filter is above the button, not under it.
    const sort = await sheet.getByRole('combobox', { name: 'Sort by' }).boundingBox()
    assert.ok(sort.y + sort.height <= before[0].y, 'the button covers the last filter')
    await shot(page, 'filters-small')

    assert.ok(await sheet.evaluate((el) => el.scrollWidth <= el.clientWidth), 'the filters scroll sideways')
    for (const box of await sheet.locator('.filter-option').evaluateAll((labels) => labels.map((label) => label.getBoundingClientRect().height)))
        assert.ok(box >= 44, `a tick box row is ${box}px tall`)
})

test('on a phone several techs can be ticked, Clear shows only then, and no match turns the button off @phone', async ({ visit }) => {
    const { page } = await visit('member', `${PATH}?view=advanced`, { width: 'phone', expect_status: 200 })
    await row(page, 'Sensor Booster II').waitFor()
    const all = await rows(page).count()
    const sheet = await open_filters(page, { width: 390, height: 844 })
    const show = sheet.getByRole('button', { name: /^(Show \d+ items?|No items match)$/ })
    const count = async () => Number((await show.innerText()).match(/\d+/)?.[0] ?? 0)
    const clear = sheet.getByRole('button', { name: 'Clear' })
    assert.equal(await clear.count(), 0)
    await shot(page, 'filters')

    const techs = sheet.getByRole('group', { name: 'Tech' }).locator('label')
    assert.ok(await techs.count() >= 2, 'the seed has one tech only')
    await techs.nth(0).click()
    await clear.waitFor()
    const one = await count()
    await techs.nth(1).click()
    await page.waitForTimeout(100)
    const both = await count()
    assert.ok(one > 0 && both > one, `one tech shows ${one}, two show ${both}`)
    await shot(page, 'filters-picked')

    // Wider, as when the phone is turned, the menu says how many are ticked.
    await page.setViewportSize({ width: 1280, height: 800 })
    assert.match(await page.locator('.filter-menu__button:visible', { hasText: 'Tech' }).textContent(), /Tech\s*2/)
    await page.setViewportSize({ width: 390, height: 844 })

    await clear.click()
    await clear.waitFor({ state: 'hidden' })
    assert.equal(await count(), all)

    // The one ship here is Tech I.
    await sheet.getByText('Ships', { exact: true }).click()
    await sheet.getByText('Tech II', { exact: true }).click()
    await sheet.getByRole('button', { name: 'No items match' }).waitFor()
    assert.equal(await show.innerText(), 'No items match')
    assert.ok(await show.isDisabled())
    await shot(page, 'filters-none')
})

test('on a phone Contracts keeps its doctrine menu in the same drawer @phone', async ({ visit }) => {
    const { page } = await visit('member', `${PATH}contracts/?view=advanced`, { width: 'phone', expect_status: 200 })
    await row(page, 'Tackle Slasher').waitFor()
    const sheet = await open_filters(page, { width: 390, height: 844 })
    const doctrine = sheet.getByRole('combobox', { name: 'Doctrine' })
    await doctrine.selectOption({ index: 1 })
    await sheet.getByRole('button', { name: 'Clear' }).click()
    assert.equal(await doctrine.inputValue(), '')
    await shot(page, 'filters-contracts')
    await sheet.getByRole('button', { name: /^Show \d+ fits?$/ }).click()
    await sheet.waitFor({ state: 'detached' })
})

test('a link to an item finds and opens it', async ({ visit }) => {
    const { page } = await visit('anonymous', `${PATH}?view=advanced&item=1952`, { expect_status: 200 })
    await has_rows(page, 1)
    await row(page, 'Sensor Booster II').getByText('On sale here').waitFor()
})

test('an order that uses alliance freight fills in the calculator', async ({ visit }) => {
    const { page } = await visit('member', '/market/freight/calculator/?m3=1200&collateral=280000000', { expect_status: 200 })
    assert.equal(await page.locator('#freight-m3').inputValue(), '1,200')
    assert.equal(await page.locator('#freight-collateral').inputValue(), '280,000,000')
})

test('old links reach the right tab, and Stock history is under the report', async ({ visit }) => {
    for (const [from, to] of [
        ['/market/ops/sell_orders/', '/market/ops/'],
        ['/market/sell_orders/', '/market/ops/'],
        ['/market/ops/?location_id=1022167642188', '/market/ops/'],
        ['/market/ops/contracts/?location_name=amamake', '/market/ops/contracts/'],
        ['/market/contracts/', '/market/ops/contracts/'],
    ]) {
        const { page } = await visit('member', from, { expect_status: 200 })
        assert.equal(new URL(page.url()).pathname, to, from)
    }
    const { page } = await visit('anonymous', `${PATH}report/`, { expect_status: 200 })
    await page.getByRole('link', { name: 'Stock history' }).click()
    await page.waitForURL('**/market/ops/history/')
    await page.getByRole('heading', { name: 'Stock history' }).waitFor()
})

test('Edit targets is for a pilot who manages hubs', async ({ visit }) => {
    const { page } = await visit('admin', `${PATH}?view=advanced`, { expect_status: 200 })
    await page.getByRole('link', { name: 'Edit targets' }).waitFor()
    const { page: member_page } = await visit('member', `${PATH}?view=advanced`, { expect_status: 200 })
    await row(member_page, 'Sensor Booster II').waitFor()
    assert.equal(await member_page.getByRole('link', { name: 'Edit targets' }).count(), 0)
})

test('a member switches from Amamake to Assah, and sees how many are wanted @phone', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('member', `${PATH}contracts/`, { width, expect_status: 200 })
        const markets = page.locator('.seeding-switches .chip-group').first()
        assert.deepEqual((await markets.getByRole('link').allTextContents()).map((name) => name.trim()), ['Amamake', 'Assah'])
        await markets.getByRole('link', { name: 'Assah' }).click()
        await page.waitForURL('**/market/ops/contracts/?market=deployment')
        await page.getByText('Assah needs more of these on contract.').waitFor()
        await row(page, 'Arty Maelstrom').getByText('2 of 45 in stock').waitFor()
        await page.getByRole('link', { name: 'See every fit' }).waitFor()
        await row(page, 'Arty Maelstrom').getByText('1 differs from the fit: 57% match').waitFor()
        await no_sideways_scroll(page)

        await page.goto(page.url().replace('contracts/', ''))
        await row(page, 'Navy Cap Booster 3200').getByText('1,000 of 10,000 in stock').waitFor()
        await row(page, 'Navy Cap Booster 3200').locator('.seeding-row__line').click()
        await no_sideways_scroll(page)
    }
})

test('a manager sets how many of a fit to keep, and sees how many are up', async ({ visit }) => {
    const { page } = await visit('admin', `${PATH}hubs/?location_id=60015176`, { expect_status: 200 })
    const first = page.locator('#hub-stock .manage-row').first()
    // No amount for a fit that isn't kept.
    await first.getByRole('switch').or(first.getByRole('checkbox')).first().waitFor({ state: 'attached' })
    assert.equal(await first.getByRole('textbox').count(), 0)
    await first.locator('label').first().click()
    const amount = first.getByRole('textbox')
    await amount.waitFor()
    assert.equal(await amount.inputValue(), '1')
    await amount.fill('45')
    await amount.press('Tab')
    await first.getByText('0 of 45 on contract').waitFor({ state: 'attached' })
    assert.equal(await first.getByRole('textbox').inputValue(), '45')
    await first.locator('label').first().click()
    await first.getByText('Not tracked').first().waitFor({ state: 'attached' })
})

test('nobody outside the alliance learns of Assah', async ({ visit }) => {
    for (const persona of ['anonymous', 'outsider']) {
        const { page } = await visit(persona, `${PATH}?market=deployment`, { expect_status: 200 })
        await row(page, 'Heat Sink II').waitFor()
        assert.equal(await page.locator('.seeding-switches .chip-group').count(), 1, 'only Basic or Advanced')
        assert.doesNotMatch(await page.content(), /Assah/)
    }
})

test('a manager sets how many of an item to keep @phone', async ({ visit }) => {
    const { page } = await visit('admin', `${PATH}hubs/?location_id=60015176`, { width: 'phone', expect_status: 200 })
    const amount = page.getByRole('textbox', { name: 'How many Navy Cap Booster 3200 to keep' })
    await amount.fill('12,000')
    await amount.press('Tab')
    await page.getByRole('status').getByText(/^Assah saved$/).waitFor()
    assert.equal(await amount.inputValue(), '12,000')
    await amount.fill('lots')
    await amount.press('Tab')
    await page.getByText('Enter a whole number, 1 or more.').waitFor()
    assert.equal(await amount.inputValue(), '12,000')
    await amount.fill('10,000')
    await amount.press('Tab')
    await page.getByRole('status').getByText(/^Assah saved$/).waitFor()
})
