import assert from 'node:assert/strict'

import { test } from '../harness.mjs'

// The shared layouts, the one header and the one bottom bar (docs/design/page-layouts/).
// Data: the deployment without a campaign that seed_e2e stages at station 60015176.

const TIMERS = '/universe/#timers'
const REPORT = '/brs/new/'

const bar = (page) => page.getByRole('region', { name: 'Page actions' })
const visible_buttons = (page, name) => page.getByRole('button', { name, exact: true }).filter({ visible: true })
const box = (locator) => locator.evaluate((node) => {
    const { left, top, width, height } = node.getBoundingClientRect()
    return { left, top, width, height }
})
const no_sideways_scroll = async (page) => {
    const [page_width, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(page_width <= screen, `${page.url()} is ${page_width}px wide on a ${screen}px screen`)
}
const near = (actual, expected, what) => assert.ok(Math.abs(actual - expected) <= 3, `${what}: ${actual}, not ${expected}`)

test('the five layouts share one header: same title, same tabs, same left edge @desktop', async ({ visit }) => {
    const tops = []
    for (const [who, path] of [['admin', TIMERS], ['admin', '/industry/orders/3817/'], ['admin', REPORT], ['anonymous', '/market/']]) {
        const { page } = await visit(who, path, { expect_status: 200 })
        const title = await box(page.getByRole('heading', { level: 1 }))
        tops.push(title.top)
        near(title.top, tops[0], `${path}: top of the title`)
        const tab = page.locator('.page-heading .section-tab').first()
        if (await tab.count()) {
            near((await box(tab)).left, title.left, `${path}: the first tab on the title's left edge`)
            near((await box(tab)).height, 48, `${path}: height of a tab`)
        }
        await no_sideways_scroll(page)
    }
})

// One page of each kind from the sections that moved on (#4007).
const MOVED = [
    ['admin', '/industry/orders/'], ['member', '/industry/blueprints/'], ['member', '/industry/loyalty/'],
    ['member', '/market/ops/'], ['member', '/market/freight/calculator/'], ['member', '/market/fitting_orders/'],
    ['admin', '/ships/doctrines/mine/'], ['member', '/ships/fittings/'], ['member', '/ships/srp/'],
    ['admin', '/alliance/corporations/members/'], ['admin', '/alliance/corporations/applications/'],
    ['member', '/alliance/tribes/'], ['member', '/alliance/tribes/901/'],
]
for (const width of ['desktop', 'phone'])
    test(`the title of every moved section is in the same place @${width}`, async ({ visit }) => {
        const [left, top] = width === 'desktop' ? [168, 92] : [16, 76]
        for (const [who, path] of MOVED) {
            const { page } = await visit(who, path, { width, expect_status: 200 })
            const titles = page.locator('main h1')
            assert.equal(await titles.count(), 1, `${path}: more than one title`)
            const title = await box(titles)
            near(title.left, left, `${path}: left edge of the title`)
            near(title.top, top, `${path}: top of the title`)
            await no_sideways_scroll(page)
        }
    })

test('the front of Freight is its calculator', async ({ visit }) => {
    const { page } = await visit('member', '/market/freight/')
    await page.waitForURL('**/market/freight/calculator/')
})

test('on desktop the bar appears once the button beside the title has scrolled away @desktop', async ({ visit }) => {
    const { page } = await visit('admin', TIMERS, { expect_status: 200 })
    await page.setViewportSize({ width: 1280, height: 420 })
    await visible_buttons(page, 'Add timer').waitFor()
    assert.equal(await bar(page).isVisible(), false)

    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
    await bar(page).getByRole('button', { name: 'Add timer' }).waitFor()
    await bar(page).getByText('Universe').waitFor()
    assert.equal(await visible_buttons(page, 'Add timer').count(), 1)

    // The same button, so it still opens the same dialog.
    await bar(page).getByRole('button', { name: 'Add timer' }).click()
    await page.getByRole('dialog').filter({ visible: true }).first().waitFor()
    await page.keyboard.press('Escape')

    await page.evaluate(() => window.scrollTo(0, 0))
    await bar(page).waitFor({ state: 'hidden' })
    await visible_buttons(page, 'Add timer').waitFor()
})

test('on a phone the bar always holds the button, and the title has none beside it @phone', async ({ visit }) => {
    const { page } = await visit('admin', TIMERS, { width: 'phone', expect_status: 200 })
    await bar(page).getByRole('button', { name: 'Add timer' }).waitFor()
    assert.equal(await visible_buttons(page, 'Add timer').count(), 1)
    const height = await page.evaluate(() => window.innerHeight)
    const { top, height: bar_height } = await box(bar(page))
    near(top + bar_height, height, 'the bar is at the foot of the screen')
    await no_sideways_scroll(page)
})

test('a page with no action has no bar', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('anonymous', '/market/', { width, expect_status: 200 })
        await page.getByRole('heading', { level: 1, name: 'Market' }).waitFor()
        assert.equal(await bar(page).isVisible(), false)
    }
})

test("a form's button is in the bar until the form's own is on the screen @phone", async ({ visit }) => {
    const { page } = await visit('admin', REPORT, { width: 'phone', expect_status: 200 })
    await page.setViewportSize({ width: 390, height: 420 })
    await bar(page).getByRole('button', { name: 'Create report' }).waitFor()
    await page.locator('.page-form-button').scrollIntoViewIfNeeded()
    await bar(page).waitFor({ state: 'hidden' })
    assert.equal(await visible_buttons(page, 'Create report').count(), 1)
    const button = await box(visible_buttons(page, 'Create report'))
    near(button.width, (await box(page.locator('main form').first().locator('.page-form-button'))).width, "the button is the form's full width")
})

test('moving to another page leaves no button of the last one behind @phone', async ({ visit }) => {
    const { page } = await visit('admin', TIMERS, { width: 'phone', expect_status: 200 })
    await bar(page).getByRole('button', { name: 'Add timer' }).waitFor()
    await page.getByRole('link', { name: 'Past timers', exact: true }).filter({ visible: true }).first().click()
    await page.waitForURL('**/intel/timers/history/')
    await page.getByRole('heading', { level: 1 }).waitFor()
    assert.ok(await visible_buttons(page, 'Add timer').count() <= 1)
    await page.goBack()
    await page.waitForURL(`**${TIMERS}`)
    await bar(page).getByRole('button', { name: 'Add timer' }).waitFor()
    assert.equal(await page.getByRole('button', { name: 'Add timer', exact: true }).count(), 1)
})

test('the Deployment Update tab is lit until opened, and stays plain after', async ({ visit }) => {
    const { page } = await visit('member', '/market/', { expect_status: 200 })
    await page.evaluate(() => localStorage.setItem('deployment_update_opened', '[]'))
    await page.reload()
    const tab = page.getByRole('link', { name: /^Deployment Update/ })
    await tab.waitFor()
    await page.locator('.deployment-update__tab.is-lit').waitFor()

    // Its station's own page doesn't show it.
    await tab.click()
    await page.waitForURL('**/structures/60015176/')
    await tab.waitFor({ state: 'hidden' })

    await page.goto(new URL('/market/', page.url()).href)
    await tab.waitFor()
    assert.equal(await page.locator('.deployment-update__tab.is-lit').count(), 0)
})

test('with two deployments, the tab opens the one it names', async ({ visit }) => {
    const { page } = await visit('member', '/market/', { expect_status: 200 })
    // A second one beside the seeded station, in the partial's own state.
    await page.route('**/partials/deployment_update_component*', async (route) => {
        const response = await route.fetch()
        const body = (await response.text()).replace(/deployments: \[/,
            'deployments: [{&#34;key&#34;:&#34;:900&#34;,&#34;name&#34;:&#34;The first one&#34;,&#34;href&#34;:&#34;/market/buyback/&#34;},')
        await route.fulfill({ response, body })
    })
    await page.evaluate(() => localStorage.setItem('deployment_update_opened', '[]'))
    await page.reload()
    const tab = page.getByRole('link', { name: /^Deployment Update/ })
    await tab.filter({ hasText: 'The first one' }).waitFor()
    await tab.click()
    await page.waitForURL('**/market/buyback/')
    assert.equal(await page.evaluate(() => localStorage.getItem('deployment_update_opened')), '[":900"]')
})

test('posts, learning, tasks and account pages have the shared header at both widths', async ({ visit }) => {
    const pages = [
        ['admin', '/posts/', 'Posts'],
        ['admin', '/alliance/propaganda/my_posts/', 'Our content'],
        ['anonymous', '/learning/', 'Learning Center'],
        ['member', '/learning/fleet-roles/', 'Learning Center'],
        ['anonymous', '/learning/guides/navy-frigate-guide/', 'Faction Warfare Frigate Guide'],
        ['member', '/learning/guides/mumble-guide/', 'Mumble guide'],
        ['anonymous', '/legal/privacy/', 'Privacy Policy'],
        ['admin', '/tasks/', 'Tasks'],
        ['admin', '/media/submissions/', 'Your media submissions'],
        ['admin', '/account/', 'Test Pilot'],
        ['anonymous', '/voice/', 'Fleet voice'],
    ]
    for (const width of ['desktop', 'phone']) {
        let top
        for (const [who, path, title] of pages) {
            const { page } = await visit(who, path, { width, expect_status: 200 })
            const heading = page.locator('.page-heading').getByRole('heading', { level: 1, name: title })
            await heading.waitFor()
            assert.equal(await page.getByRole('heading', { level: 1 }).count(), 1, `${path}: one title`)
            const { top: actual } = await box(heading)
            top ??= actual
            near(actual, top, `${path} @${width}: top of the title`)
            await no_sideways_scroll(page)
        }
    }
})

test('the post editor opens at its title, not down in the text @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/posts/new/', { width: 'phone', expect_status: 200 })
    await page.locator('#editor .toastui-editor-md-container').waitFor()
    assert.equal(await page.evaluate(() => window.scrollY), 0)
})

test('publishing setup fits a phone @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/media/setup/', { width: 'phone', expect_status: 200 })
    await page.locator('.media-setup__checks').first().waitFor()
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
})

test("a new post is published from the form's button, and edited from the foot of the post @desktop", async ({ visit }) => {
    const { page } = await visit('admin', '/posts/new/', { expect_status: 200 })
    await page.getByRole('heading', { level: 1, name: 'Create post' }).waitFor()
    const publish = page.locator('.page-form-button').getByRole('button', { name: 'Create post', exact: true })
    assert.equal(await publish.isDisabled(), true)

    await page.getByRole('textbox', { name: 'Add title' }).pressSequentially('A layout test post')
    await page.getByPlaceholder('Add excerpt').pressSequentially('What it is about')
    await page.keyboard.press('End')
    // The bar presses the form's button.
    await bar(page).getByRole('button', { name: 'Create post', exact: true }).click()
    await page.waitForURL(/\/posts\/\d+/)
    await page.getByRole('heading', { level: 1, name: 'Edit post' }).waitFor()
    await page.locator('.page-form-button').getByRole('button', { name: 'Save', exact: true }).waitFor()

    const foot = page.locator('.page-foot')
    await foot.getByRole('link', { name: 'View', exact: true }).click()
    await page.waitForURL(/\/alliance\/propaganda\//)
    await page.locator('.page-heading').getByRole('heading', { level: 1, name: 'A layout test post' }).waitFor()
    await foot.getByRole('link', { name: 'Edit post' }).waitFor()
})

test('on Tasks, Settings is the gear beside the tabs @desktop', async ({ visit }) => {
    const { page } = await visit('admin', '/tasks/', { expect_status: 200 })
    const gear = page.getByRole('tab', { name: 'Settings' })
    assert.ok(await gear.locator('svg').isVisible())
    await gear.click()
    await page.waitForURL('**#settings')
    await page.getByRole('heading', { name: 'Your settings' }).waitFor()
})
