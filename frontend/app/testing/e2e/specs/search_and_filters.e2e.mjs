// One line for search, filters, menus and sort on every list (#4196, docs/design/search-and-filters/README.md).

import { assert, test } from '../harness.mjs'

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/line-${name}.png` })
}

const LISTS = {
    Universe: '/universe/',
    'Supply Chain': '/industry/products/',
    'Market seeding': '/market/ops/?view=advanced',
}

const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)
}
/** Every part of the line that shows, read at once. */
const parts = (page) => page.locator('.filter-line').first().evaluate((line) =>
    [...line.querySelectorAll('.search-field input, .filter-chip, .filter-line__button')]
        .filter((el) => el.checkVisibility())
        .map((el) => ({ name: el.textContent.trim().replace(/\s+/g, ' ') || el.placeholder, ...el.getBoundingClientRect().toJSON() })))
const cards = (page) => page.locator('[data-structure-name]:visible')
const has_cards = (page, count) =>
    page.waitForFunction((wanted) => [...document.querySelectorAll('[data-structure-name]')].filter((el) => el.checkVisibility()).length === wanted, count)
const menu = (page, name) => page.locator('.filter-menu__button:visible', { hasText: name })
const panel = (page) => page.locator('.filter-panel:visible')

for (const [list, path] of Object.entries(LISTS)) {
    for (const width of ['desktop', 'phone']) {
        test(`${list}: search, filters and menus are one 44px line, 8px apart @${width}`, async ({ visit }) => {
            const { page } = await visit('member', path, { width, expect_status: 200 })
            await page.locator('.filter-line').first().waitFor()
            const line = await parts(page)
            assert.equal(line[0].name, 'Search')
            assert.ok(line.length >= 2, 'there is only a search')
            assert.deepEqual([...new Set(line.map(({ height }) => Math.round(height)))], [44], JSON.stringify(line))
            assert.equal(new Set(line.map(({ top }) => Math.round(top))).size, 1, `more than one line: ${JSON.stringify(line)}`)
            assert.equal(Math.round(line[1].left - line[0].right), 8)
            if (width === 'phone') assert.deepEqual(line.map(({ name }) => name), ['Search', 'Filters'])
            await no_sideways_scroll(page)
            await shot(page, `${list.toLowerCase().replace(' ', '-')}-${width}`)
        })
    }
}

test('Universe: rigs filter as they are ticked, the numbers follow, and the address keeps them', async ({ visit }) => {
    const { page } = await visit('member', '/universe/', { expect_status: 200 })
    await cards(page).first().waitFor()
    const all = await cards(page).count()
    const rigs = menu(page, 'Rigs')
    await rigs.click()
    const open = panel(page)
    await open.waitFor()
    // Only rigs that something has.
    assert.deepEqual(await open.locator('.filter-option__label').allTextContents(), ['Subcapitals', 'Composite', 'Reprocessing'])
    assert.equal(await open.getByRole('button', { name: 'Clear' }).isVisible(), false)
    const [button, box] = await page.evaluate(() => ['.filter-line__menus .filter-chip', '.filter-panel:not([style*="none"])'].map((name) => document.querySelector(name).getBoundingClientRect().toJSON()))
    assert.ok(Math.abs(button.right - box.right) <= 1, `the menu ends at ${box.right}, its button at ${button.right}`)
    assert.equal(Math.round(box.top - button.bottom), 8)

    await open.getByText('Subcapitals').click()
    await has_cards(page, 1)
    await open.getByText('Composite').click()
    await has_cards(page, 2)
    assert.match(await rigs.textContent(), /Rigs\s*2/)
    const chip = (name) => page.locator('.filter-line__row .filter-chip', { hasText: name })
    assert.match(await chip('All').textContent(), /All\s*2/)
    assert.match(await chip('Production').textContent(), /Production\s*1/)
    await shot(page, 'universe-rigs')

    const address = new URL(page.url())
    assert.equal(address.searchParams.get('rigs'), 'subcap_production,composite_reactions')
    await page.goto(address.href)
    await has_cards(page, 2)
    await menu(page, 'Rigs').click()
    await panel(page).getByRole('button', { name: 'Clear' }).click()
    await has_cards(page, all)
    await page.keyboard.press('Escape')
    await panel(page).waitFor({ state: 'hidden' })
    assert.equal(new URL(page.url()).searchParams.has('rigs'), false)
})

test('Universe: search has an X, and nothing found offers a way back', async ({ visit }) => {
    const { page } = await visit('member', '/universe/', { expect_status: 200 })
    await cards(page).first().waitFor()
    const all = await cards(page).count()
    const search = page.getByRole('searchbox', { name: 'Search a structure, system or rig' })
    const clear = page.getByRole('button', { name: 'Clear text' })
    assert.equal(await clear.isVisible(), false)
    await search.fill('drydock')
    await has_cards(page, 1)
    await clear.click()
    await has_cards(page, all)
    await search.fill('no such place')
    await page.getByText('No locations match.').waitFor()
    await page.getByRole('button', { name: 'Clear filters' }).click()
    await has_cards(page, all)
    assert.equal(await search.inputValue(), '')
})

test('Universe: filters that do not fit become a menu that says what is picked', async ({ visit }) => {
    const { page } = await visit('member', '/universe/', { expect_status: 200 })
    await cards(page).first().waitFor()
    await page.setViewportSize({ width: 900, height: 800 })
    await menu(page, 'All locations').click()
    assert.equal(await page.locator('.filter-line__row').isVisible(), false)
    await panel(page).getByText('Production').click()
    await panel(page).waitFor({ state: 'hidden' })
    await menu(page, 'Production').waitFor()
    // The button's number is the length of the list.
    await has_cards(page, Number((await menu(page, 'Production').textContent()).match(/\d+/)[0]))
    assert.equal(new URL(page.url()).searchParams.get('view'), 'production')
    await no_sideways_scroll(page)
    await shot(page, 'universe-tight')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.locator('.filter-line__row').waitFor()
})

test('Universe: a menu opens from the keyboard, and Escape goes back to its button', async ({ visit }) => {
    const { page } = await visit('member', '/universe/', { expect_status: 200 })
    await cards(page).first().waitFor()
    await menu(page, 'Rigs').focus()
    await page.keyboard.press('Enter')
    await page.waitForFunction(() => document.activeElement.closest('.filter-panel'))
    await page.keyboard.press('Space')
    await has_cards(page, 1)
    await page.keyboard.press('Escape')
    await panel(page).waitFor({ state: 'hidden' })
    assert.match(await page.evaluate(() => document.activeElement.textContent), /Rigs/)
})

test('Universe: on a phone everything is in one drawer @phone', async ({ visit }) => {
    const { page } = await visit('member', '/universe/', { width: 'phone', expect_status: 200 })
    await cards(page).first().waitFor()
    const all = await cards(page).count()
    await page.getByRole('button', { name: 'Filters' }).click()
    const sheet = page.locator('.button-dialog.open')
    await sheet.getByRole('button', { name: `Show ${all} locations` }).waitFor()
    await sheet.getByText('Refining rigs').waitFor()
    await sheet.getByText('Subcapitals').click()
    await sheet.getByText('Composite').click()
    await shot(page, 'universe-drawer')
    await sheet.getByRole('button', { name: 'Show 2 locations' }).click()
    await has_cards(page, 2)
    assert.match(await page.locator('.filter-line__button').textContent(), /Filters\s*2/)
})

test('Market seeding: an open menu covers the headings of the table', async ({ visit }) => {
    const { page } = await visit('member', LISTS['Market seeding'], { expect_status: 200 })
    await menu(page, 'Type').click()
    const on_top = await panel(page).evaluate(async (el) => {
        await new Promise((done) => setTimeout(done, 300))
        const { left, top, width, height } = el.getBoundingClientRect()
        return [0.1, 0.5, 0.9].every((down) => el.contains(document.elementFromPoint(left + width / 2, top + height * down)))
    })
    assert.ok(on_top, 'something covers the menu')
    await shot(page, 'seeding-type')
})

for (const width of ['desktop', 'phone']) {
    test(`Fittings: the search is the line, and the page keeps its width @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/ships/fittings/?area=small_gang', { width, expect_status: 200 })
        await page.locator('.filter-line').waitFor()
        const line = await parts(page)
        assert.deepEqual([...new Set(line.map(({ height }) => Math.round(height)))], [44], JSON.stringify(line))
        await shot(page, `fittings-${width}`)
        await page.getByRole('searchbox', { name: 'Search every fit' }).fill('rifter')
        await page.locator('.fitting-card:visible').first().waitFor()
        await no_sideways_scroll(page)
    }, { needs_sde: true })
}
