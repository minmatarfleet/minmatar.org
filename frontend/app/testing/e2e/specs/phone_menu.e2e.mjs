// The phone menu (components/blocks/PhoneMenu.astro): a top bar that scrolls
// away and comes back, and a full-screen menu that names every section.

import { assert, test } from '../harness.mjs'

const menu_button = (page) => page.locator('.phone-bar').getByRole('button', { name: 'Menu' })
const menu = (page) => page.locator('dialog.phone-menu')

async function open_menu(page) {
    await menu_button(page).click()
    await menu(page).waitFor({ state: 'visible' })
}

const names = (page) => page.locator('.phone-menu__section').allInnerTexts().then((all) => all.map((name) => name.trim().toLowerCase()))

const bar_top = (page) => page.locator('.phone-bar').evaluate((bar) => Math.round(bar.getBoundingClientRect().top))

/** Scroll, then wait for the bar to settle where it should. */
async function scroll_and_expect(page, y, visible) {
    await page.evaluate((top) => window.scrollTo(0, top), y)
    await page.waitForFunction((shown) => {
        const top = document.querySelector('.phone-bar').getBoundingClientRect().bottom
        return shown ? top > 40 : top <= 0
    }, visible, { timeout: 5_000 })
}

test('signed out, the phone menu names every section and offers Sign in', async ({ visit }) => {
    const { page } = await visit('anonymous', '/market/', { width: 'phone', expect_status: 200 })
    assert.equal(await page.locator('.neocom nav').isVisible(), false, 'the icon strip still shows')
    await open_menu(page)
    assert.deepEqual(await names(page), ['alliance', 'ships', 'learning', 'market', 'industry', 'universe'])
    assert.equal((await page.locator('.phone-menu__section[aria-current="page"]').innerText()).trim().toLowerCase(), 'market')
    assert.equal(await menu(page).getByRole('link', { name: 'Tasks' }).count(), 0)
    assert.equal(await menu(page).getByRole('link', { name: 'Your account' }).count(), 0)
    const sign_in = await menu(page).getByRole('link', { name: 'Sign in' }).getAttribute('href')
    assert.match(sign_in, /auth_init\?redirect_url=.*market/)
})

test('signed in, the phone menu has Tasks and Your account, and a leader has Your corporation', async ({ visit }) => {
    const { page } = await visit('admin', '/ships/', { width: 'phone', expect_status: 200 })
    await open_menu(page)
    assert.deepEqual(await names(page), ['alliance', 'your corporation', 'fleets', 'ships', 'learning', 'market', 'industry', 'universe'])
    assert.equal(await menu(page).getByRole('link', { name: 'Tasks' }).count(), 1)
    assert.match(await menu(page).getByRole('link', { name: 'Your account' }).getAttribute('href'), /\/account\/$/)
    assert.equal(await menu(page).getByRole('link', { name: 'Sign in' }).count(), 0)
})

/** The count beside Tasks arrives after the menu opens, and widens its row. */
const tasks_count_loaded = (page) => menu(page).locator('.neocom-badge-slot[hx-trigger^="tasks-count-changed"]').waitFor({ state: 'attached' })

/** The sections list: whether it scrolls, and how much of the row at its bottom edge shows (0 to 1). */
const sections_view = (page) => page.locator('.phone-menu__sections').evaluate((list) => {
    const edge = list.getBoundingClientRect().bottom
    const rows = [...list.querySelectorAll('.phone-menu__section')].map((row) => row.getBoundingClientRect())
    const cut = rows.find((row) => row.top < edge - 1 && row.bottom > edge + 1)
    return {
        scrolls: list.scrollHeight > list.clientHeight + 1,
        smallest: Math.min(...rows.map((row) => row.height)),
        cut_showing: cut ? (edge - cut.top) / cut.height : null,
    }
})

// 393x745: the iPhone of the report, in Safari with its bars showing. 375x553: an iPhone SE in Safari.
for (const [width, height] of [[393, 745], [375, 553]]) test(`every section of a leader's phone menu fits at ${width}x${height}`, async ({ visit }) => {
    const { page } = await visit('admin', '/ships/', { width: 'phone', expect_status: 200 })
    await page.setViewportSize({ width, height })
    await open_menu(page)
    await tasks_count_loaded(page)
    // A two-digit count beside Tasks, whatever the seeded data gives.
    await menu(page).locator('.neocom-badge-slot').evaluate((slot) => { slot.innerHTML = '<span class="neocom-badge">12</span>' })
    const view = await sections_view(page)
    assert.equal(view.scrolls, false, 'Universe is out of sight')
    assert.ok(view.smallest >= 43.9, `a section is ${view.smallest}px high`)
    const tops = await page.locator('.phone-menu__row > *').evaluateAll((items) => items.map((item) => Math.round(item.getBoundingClientRect().top)))
    assert.equal(new Set(tops).size, 1, 'Help, Tasks and Admin are not on one row')
})

test('when the phone menu has to scroll, the section at its bottom edge is cut in half', async ({ visit }) => {
    const { page } = await visit('admin', '/ships/', { width: 'phone', expect_status: 200 })
    await open_menu(page)
    await tasks_count_loaded(page)
    for (const height of [535, 510, 480, 460, 430, 400, 370]) {
        await page.setViewportSize({ width: 390, height })
        const view = await sections_view(page)
        assert.equal(view.scrolls, true, `nothing to scroll at ${height}px`)
        assert.ok(view.smallest >= 43.9, `a section is ${view.smallest}px high at ${height}px`)
        assert.ok(view.cut_showing > 0.3 && view.cut_showing < 0.7, `${view.cut_showing} of the last row shows at ${height}px`)
    }
    await page.locator('.phone-menu__section').last().scrollIntoViewIfNeeded()
    assert.ok(await menu(page).getByRole('link', { name: 'Universe' }).isVisible())
})

test('the phone menu is a dialog: focus moves in and back, Escape closes it, the page does not scroll', async ({ visit }) => {
    const { page } = await visit('member', '/ships/', { width: 'phone', expect_status: 200 })
    await open_menu(page)
    assert.ok(await menu(page).evaluate((dialog) => dialog.contains(document.activeElement)), 'focus stayed on the page')
    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY), 'hidden')
    await page.keyboard.press('Escape')
    await menu(page).waitFor({ state: 'hidden' })
    assert.ok(await menu_button(page).evaluate((button) => button === document.activeElement), 'focus did not return to Menu')
    assert.notEqual(await page.evaluate(() => getComputedStyle(document.documentElement).overflowY), 'hidden')

    await open_menu(page)
    await menu(page).getByRole('button', { name: 'Close' }).click()
    await menu(page).waitFor({ state: 'hidden' })
})

test('the close button sits at the top left, its X centred, and touch draws no focus ring on it', async ({ visit }) => {
    const { page } = await visit('member', '/ships/', { width: 'phone', expect_status: 200 })
    const opener = await menu_button(page).boundingBox()
    assert.ok(opener.x < 40, `Menu starts at ${opener.x}px`)
    await open_menu(page)
    const close = menu(page).getByRole('button', { name: 'Close' })
    assert.equal(await close.evaluate((button) => button === document.activeElement), false, 'the close button took the focus')
    const box = await close.boundingBox()
    const cross = await close.locator('svg').boundingBox()
    assert.ok(box.x >= 0 && box.y >= 0 && box.x < 40, `the close button starts at ${box.x}, ${box.y}`)
    assert.ok(box.width >= 44 && box.height >= 44, `the close button is ${box.width} by ${box.height}`)
    assert.ok(Math.abs((cross.x + cross.width / 2) - (box.x + box.width / 2)) <= 1, 'the X is off centre')

    await page.keyboard.press('Tab')
    const ring = await close.evaluate((button) => {
        const style = getComputedStyle(button)
        return { focused: button === document.activeElement, style: style.outlineStyle, offset: parseFloat(style.outlineOffset) }
    })
    assert.deepEqual(ring, { focused: true, style: 'solid', offset: -2 }, 'the keyboard ring is missing or cut off')
})

test('a section in the phone menu opens its page with the menu closed', async ({ visit }) => {
    const { page } = await visit('member', '/ships/', { width: 'phone', expect_status: 200 })
    await open_menu(page)
    await menu(page).getByRole('link', { name: 'Industry' }).click()
    await page.waitForURL('**/industry/')
    await menu(page).waitFor({ state: 'hidden' })
    await open_menu(page)
    assert.equal((await page.locator('.phone-menu__section[aria-current="page"]').innerText()).trim().toLowerCase(), 'industry')
})

test('Help in the phone menu closes it and opens the help dialog', async ({ visit }) => {
    const { page } = await visit('member', '/ships/', { width: 'phone', expect_status: 200 })
    await open_menu(page)
    await menu(page).getByRole('button', { name: 'Help' }).click()
    await menu(page).waitFor({ state: 'hidden' })
    await page.locator('.modal .dialog.open').waitFor({ state: 'visible' })
})

test('the phone bar scrolls away going down and comes back solid going up', async ({ visit }) => {
    const { page } = await visit('member', '/ships/', { width: 'phone', expect_status: 200 })
    const background = () => page.locator('.phone-bar').evaluate((bar) => getComputedStyle(bar).backgroundColor)
    // Room to scroll, whatever the seeded page holds.
    await page.evaluate(() => { document.querySelector('main').style.minHeight = '4000px' })
    assert.equal(await bar_top(page), 0)
    assert.equal(await background(), 'rgba(0, 0, 0, 0)')
    await scroll_and_expect(page, 900, false)
    await scroll_and_expect(page, 700, true)
    assert.equal(await background(), 'rgb(13, 13, 13)')
    await scroll_and_expect(page, 0, true)
    await page.waitForFunction(() => getComputedStyle(document.querySelector('.phone-bar')).backgroundColor === 'rgba(0, 0, 0, 0)')
})

// Buyback lays them out above its header; Tasks inside its landing wrapper.
for (const path of ['/market/buyback/', '/tasks/']) test(`breadcrumbs sit between Menu and the logo on ${path} @390px`, async ({ visit }) => {
    const { page } = await visit('member', path, { width: 'phone', expect_status: 200 })
    const crumbs = await page.locator('.breadcrumbs').first().boundingBox()
    const scroller = await page.locator('.component .mobile-padding > *').first().boundingBox()
    const logo = await page.locator('.phone-bar__logo').first().boundingBox()
    const button = await menu_button(page).boundingBox()
    assert.ok(crumbs.x >= button.x + button.width, 'the breadcrumbs run under Menu')
    assert.ok(logo.x + logo.width >= 370, `the logo ends at ${logo.x + logo.width}px, not at the right edge`)
    assert.ok(scroller.x + scroller.width <= logo.x, 'the breadcrumbs run under the logo')
    const middle = (box) => box.y + box.height / 2
    assert.ok(Math.abs(middle(crumbs) - middle(logo)) <= 2, `the breadcrumbs sit ${middle(crumbs) - middle(logo)}px off the logo's centre`)
})

test('the campaign tabs stick below the phone bar, not under it', async ({ visit }) => {
    const { page } = await visit('member', '/campaigns/e2e-push/', { width: 'phone', expect_status: 200 })
    await page.evaluate(() => { document.querySelector('.campaign-detail > .section-tabs').style.minHeight = '4000px' })
    await scroll_and_expect(page, 2000, false)
    await scroll_and_expect(page, 1800, true)
    const tabs = await page.locator('.campaign-detail > .section-tabs > .section-tabs-bar').boundingBox()
    const bar = await page.locator('.phone-bar').boundingBox()
    assert.ok(tabs.y >= bar.height - 2, `the tabs stick at ${tabs.y}px, under a ${bar.height}px bar`)
})

test('the desktop sidebar stays and the phone bar does not show', async ({ visit }) => {
    const { page } = await visit('member', '/ships/', { expect_status: 200 })
    assert.equal(await page.locator('.phone-bar').isVisible(), false)
    assert.equal(await page.locator('.neocom nav').isVisible(), true)
    assert.equal(await page.locator('.neocom nav a[href$="/market/"]').isVisible(), true)
})
