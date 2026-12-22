// Market ops (#3759): what to bring to Amamake. seed_market_restock has the items and fits.

import { assert, test } from '../harness.mjs'

const PATH = '/market/ops/'

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/market-ops-${name}.png`, fullPage: true })
}
const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    const wide = await page.evaluate(() => [...document.querySelectorAll('body *')].filter((e) => e.getBoundingClientRect().right > window.innerWidth + 1).map((e) => e.tagName + '.' + e.className).slice(0, 15).join(' | '))
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways ${wide}`)
}
/** The headless browser has no clipboard permission, so keep what the page copies. */
const catch_copies = (page) => page.evaluate(() => {
    window.copied_texts = []
    navigator.clipboard.writeText = async (text) => { window.copied_texts.push(text) }
})
const copied = (page) => page.evaluate(() => window.copied_texts.at(-1))
/** The list filters itself a moment after the page changes, so wait for the number of rows. */
const has_rows = (page, count) =>
    page.waitForFunction(
        (wanted) => [...document.querySelectorAll('[data-restock-row]')].filter((row) => row.checkVisibility()).length === wanted,
        count,
        { timeout: 10_000 },
    )
const rows = (page) => page.locator('[data-restock-row]:visible')

for (const width of ['desktop', 'phone']) {
    test(`Sell orders lists what to bring and how many @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', PATH, { width, expect_status: 200 })
        await page.getByText('Amamake is running low on 11 items. Bring what sells in a slow week.').waitFor()
        await page.getByText('Stock checked at 03:00 EVE').waitFor()
        await has_rows(page, 10)

        const first = rows(page).first()
        assert.match(await first.innerText(), /Damage Control II[\s\S]*742/)
        await no_sideways_scroll(page)
        await shot(page, `items-${width}`)

        const booster = rows(page).filter({ hasText: 'Navy Cap Booster 3200' })
        assert.match(await booster.innerText(), /297/)
        assert.match(await booster.innerText(), width === 'phone' ? /961 to 5,302 a week · 3 days left/ : /961 to 5,302\s+3 days\s+1\.2x Jita/)
        const name = booster.getByRole('button', { name: 'Navy Cap Booster 3200' })
        await name.click()
        assert.equal(await name.getAttribute('aria-expanded'), 'true')
        await booster.getByText('282M ISK').waitFor()
        await booster.getByText('Archon').waitFor()
        await no_sideways_scroll(page)
        await shot(page, `opened-${width}`)

        await page.getByRole('button', { name: 'Show 1 more' }).click()
        await rows(page).filter({ hasText: 'Multispectrum Coating II' }).getByText('sold out').filter({ visible: true }).waitFor()
        await has_rows(page, 11)
    })

    test(`Contracts lists the fits nobody has up @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', `${PATH}contracts/`, { width, expect_status: 200 })
        await page.getByText("Pilots can't buy these in Amamake. Fit one and put it on contract.").waitFor()
        await has_rows(page, 2)
        assert.match(await rows(page).first().innerText(), /Pointrunner Vexor[\s\S]*22/)
        await no_sideways_scroll(page)
        await shot(page, `contracts-${width}`)

        await page.getByRole('button', { name: "Show 1 more that didn't sell this month" }).click()
        await page.getByRole('link', { name: 'Bhaalgorn' }).waitFor()
        assert.equal(await page.getByRole('link', { name: 'Tackle Slasher' }).count(), 0)
        assert.match(await page.getByRole('link', { name: 'AC Wolf' }).getAttribute('href'), /\/ships\/fittings\/normal\/\d+-ac-wolf\//)
    })
}

test('Copy Jita list copies every item and amount for Multibuy', async ({ visit }) => {
    const { page } = await visit('member', PATH, { expect_status: 200 })
    await catch_copies(page)
    await page.getByRole('button', { name: 'Copy Jita list' }).click()
    await page.getByRole('button', { name: 'Copied 11 items' }).waitFor()
    await page.getByText('Copied. Paste it into Multibuy in EVE.').waitFor()
    await shot(page, 'copied')
    const lines = (await copied(page)).split('\n')
    assert.equal(lines.length, 11)
    assert.equal(lines[0], 'Damage Control II 742')
    assert.ok(lines.includes('Navy Cap Booster 3200 297'))
    assert.ok(lines.includes('Multispectrum Coating II 5'))

    const booster = rows(page).filter({ hasText: 'Navy Cap Booster 3200' })
    await booster.getByRole('button', { name: 'Navy Cap Booster 3200' }).click()
    await booster.getByRole('button', { name: 'Copy name' }).click()
    assert.equal(await copied(page), 'Navy Cap Booster 3200')
})

test('the search and the type filter narrow the list and the copy', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    await page.getByText(/running low on 11 items/).waitFor()
    await catch_copies(page)
    const search = page.getByRole('searchbox', { name: 'Search items' })
    await search.fill('  LASER ')
    await has_rows(page, 2)
    await page.getByRole('button', { name: 'Copy Jita list' }).click()
    assert.equal(await copied(page), 'Heavy Pulse Laser II 83\nSmall Focused Beam Laser II 81')

    await search.fill('zzz')
    await page.getByText('No items match.').waitFor()
    assert.equal(await page.getByRole('button', { name: /Copy Jita list|Copied/ }).count(), 0)

    await search.fill('')
    await has_rows(page, 10)
    await page.getByRole('combobox', { name: 'Item type' }).selectOption('hull')
    await page.getByText('No items match.').waitFor()
})

test('the ? explains how this works', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    await page.getByRole('button', { name: 'How this works' }).click()
    const dialog = page.locator('.button-dialog.open')
    await dialog.getByText('What sold in the slowest of the last 12 weeks. Less when Amamake already has plenty.').waitFor()
    await page.waitForTimeout(500)
    await shot(page, 'help')
})

test('old links reach the right tab, and the charts moved to Stock history', async ({ visit }) => {
    for (const [from, to] of [
        ['/market/ops/sell_orders/', '/market/ops/'],
        ['/market/sell_orders/', '/market/ops/'],
        ['/market/ops/?location_id=1022167642188', '/market/ops/'],
        ['/market/ops/contracts/?location_name=amamake', '/market/ops/contracts/'],
        ['/market/contracts/', '/market/ops/contracts/'],
    ]) {
        const { page } = await visit('anonymous', from, { expect_status: 200 })
        assert.equal(new URL(page.url()).pathname, to, from)
    }
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    assert.equal(await page.getByRole('link', { name: 'Edit targets' }).count(), 0)
    await page.getByRole('link', { name: 'Stock history' }).click()
    await page.waitForURL('**/market/ops/history/')
    await page.getByRole('heading', { name: 'Stock history' }).waitFor()
})

test('a pilot who manages hubs gets Edit targets at the bottom', async ({ visit }) => {
    const { page } = await visit('admin', PATH, { expect_status: 200 })
    await page.getByRole('link', { name: 'Edit targets' }).waitFor()
})

test('a partial for every item lists the well stocked ones too', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    await page.getByText(/running low on 11 items/).waitFor()
    await page.evaluate(() => window.htmx.ajax('GET', '/partials/restock_items_component?every_item=1', { target: '#restock-slot', swap: 'innerHTML' }))
    await page.getByText('Everything our fits use.').waitFor()
    await page.getByRole('searchbox', { name: 'Search items' }).fill('sensor')
    assert.match(await rows(page).first().innerText(), /Sensor Booster II[\s\S]*0/)
    assert.equal(await page.getByRole('button', { name: 'Copy Jita list' }).count(), 0)
})
