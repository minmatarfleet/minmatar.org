import assert from 'node:assert/strict'

import { test } from '../harness.mjs'

// The last pages to take the one header (#4127, docs/design/page-layouts/): the title's place, one title for a
// section, only tabs under it, and share on every tab.

const near = (actual, expected, what) => assert.ok(Math.abs(actual - expected) <= 3, `${what}: ${actual}, not ${expected}`)
const rect = (locator) => locator.evaluate((node) => {
    const { left, top, bottom } = node.getBoundingClientRect()
    return { left, top, bottom, size: parseFloat(getComputedStyle(node).fontSize) }
})
const no_sideways_scroll = async (page) => {
    const [page_width, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(page_width <= screen, `${page.url()} is ${page_width}px wide on a ${screen}px screen`)
}
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png` })
}

for (const width of ['desktop', 'phone'])
    test(`Admin, its screens and AI assistants have the title every page has @${width}`, async ({ visit }) => {
        const standard = await rect((await visit('member', '/ships/srp/', { width })).page.locator('main h1'))
        const pages = [
            ['admin', '/admin/', 'Admin'],
            // On a phone a screen is its own page, so its name is the title.
            ['admin', '/universe/timers/manage/', width === 'phone' ? 'Structure timers' : 'Admin'],
            ['anonymous', '/mcp/', 'AI assistants'],
        ]
        for (const [who, path, name] of pages) {
            const { page } = await visit(who, path, { width, expect_status: 200 })
            const title = await rect(page.locator('main').getByRole('heading', { name, exact: true }).first())
            near(title.left, standard.left, `${path}: left edge of the title`)
            near(title.top, standard.top, `${path}: top of the title`)
            near(title.size, standard.size, `${path}: size of the title`)
            await no_sideways_scroll(page)
            await shot(page, `${path.replaceAll('/', '-')}${width}`)
        }
    })

test('a page not found keeps the edge other pages have @phone', async ({ visit }) => {
    const { page } = await visit('anonymous', '/no-such-page/', { width: 'phone', expect_status: 404 })
    near((await rect(page.locator('main h1'))).left, 16, 'left edge of the title')
    await shot(page, '404-phone')
})

test('only the tabs come under the title, at both widths', async ({ visit }) => {
    const pages = [
        ['anonymous', '/brs/e2ebradm/', '.brs-report__facts'],
        ['joiner', '/alliance/corporations/cinder-vanguard/', '.corporation-facts'],
        ['admin', '/alliance/tribes/901/950/members/', '#membership-workspace small'],
        ['member', '/alliance/tribes/901/950/', '.tribe-chief-notice'],
    ]
    for (const width of ['desktop', 'phone'])
        for (const [who, path, moved] of pages) {
            const { page } = await visit(who, path, { width, expect_status: 200 })
            const title = await rect(page.locator('main h1'))
            const tabs = await rect(page.locator('main .section-tabs-bar').first())
            const below = await rect(page.locator(moved).first())
            const gap = tabs.top - title.bottom
            assert.ok(gap >= 0 && gap <= 40, `${path} @${width}: ${gap}px between the title and the tabs`)
            assert.ok(below.top >= tabs.bottom, `${path} @${width}: ${moved} is over the tabs`)
            await no_sideways_scroll(page)
            await shot(page, `under-tabs-${path.replaceAll(/\W/g, '-')}${width}`)
        }
})

// The list names each hull from the ship data, which CI doesn't have; FittingBrowser.test.ts checks the order there.
test('on a phone the Fittings search is under the tabs, and stays there while typing @phone', async ({ visit }) => {
    const { page } = await visit('member', '/ships/fittings/?area=pve', { width: 'phone', expect_status: 200 })
    const search = page.getByRole('searchbox', { name: 'Search every fit' })
    const before = await rect(search)
    assert.ok(before.top >= (await rect(page.locator('main .section-tabs-bar').first())).bottom)
    await search.fill('no such ship')
    await page.getByText('No fits match “no such ship”.').waitFor()
    near((await rect(search)).top, before.top, 'top of the search')
}, { needs_sde: true })

test('a tab keeps the title and the share icon of its section', async ({ visit }) => {
    const tabs = [
        ['member', '/fleets/history/', 'Fleets', true],
        ['member', '/industry/orders/history/', 'Orders', true],
        ['member', '/industry/blueprints/copies/', 'Blueprints', true],
        ['member', '/industry/loyalty/buy/', 'Loyalty Points', true],
        ['member', '/ships/srp/losses/', 'Ship Reimbursement', true],
        ['admin', '/market/ship-orders/yours/', 'Ship orders', true],
        ['admin', '/industry/orders/3817/coordinators/', 'Order #', true],
        ['admin', '/posts/trash/', 'Posts', true],
        // Lists of your own posts, which are no tab: nothing to share.
        ['admin', '/alliance/propaganda/my_posts/', 'Our content', false],
        ['admin', '/alliance/propaganda/trash/', 'Our content', false],
    ]
    for (const [who, path, name, shared] of tabs) {
        const { page } = await visit(who, path, { expect_status: 200 })
        const title = (await page.locator('main h1').textContent()).trim()
        assert.ok(name.endsWith('#') ? title.startsWith(name) : title === name, `${path}: titled ${title}`)
        assert.equal(await page.locator('main .page-share').count(), shared ? 1 : 0, `${path}: share icon`)
    }
})

test('the path still ends with the open tab', async ({ visit }) => {
    for (const [path, last] of [['/fleets/history/', 'Fleet History'], ['/industry/orders/history/', 'History'], ['/industry/blueprints/copies/', 'Copies']]) {
        const { page } = await visit('member', path, { expect_status: 200 })
        assert.equal((await page.locator('.crumbs > li').last().locator('.crumb-link, a').first().innerText()).trim(), last, path)
    }
})
