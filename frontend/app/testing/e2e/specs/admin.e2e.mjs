// Admin (#3844): one page for every setting a person manages, opened from the gear.

import { assert, test } from '../harness.mjs'

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/admin-${name}.png`, fullPage: true })
}
const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')

test('the gear opens Admin with the ten areas, and a screen opens beside the list', async ({ visit }) => {
    const { page } = await visit('admin', '/tasks/')
    await page.locator('.neocom a[href="/admin/"]').click()
    await page.waitForURL('**/admin/')
    const nav = page.getByRole('navigation', { name: 'What you manage' })
    const areas = (await nav.locator('.admin-nav__area').allInnerTexts()).map((text) => text.trim())
    assert.deepEqual(areas, ['Corporations', 'Tribes', 'Fleets', 'Ships', 'Market', 'Industry', 'Learning', 'Content', 'Pilots', 'Site'])
    await shot(page, 'index-desktop')

    await nav.getByText('Market', { exact: true }).click()
    await nav.getByRole('link', { name: 'Freight' }).click()
    await page.waitForURL('**/market/freight/routes/')
    await page.getByRole('heading', { name: 'Freight', exact: true }).waitFor()
    assert.equal(await nav.getByRole('link', { name: 'Freight' }).getAttribute('aria-current'), 'page')
    // Only the gear is lit, not Market too.
    assert.equal(await page.locator('.neocom .neocom-button.active').count(), 1)
    await page.getByRole('button', { name: 'Add route' }).waitFor()
    await shot(page, 'freight-desktop')
})

test('/manage/ leads to Admin, and the old learning tabs open their screen', async ({ visit }) => {
    const { page } = await visit('admin', '/manage/')
    assert.equal(new URL(page.url()).pathname, '/admin/')
    await page.goto(new URL('/learning/manage/#certificates', page.url()).href)
    await page.waitForURL('**/learning/manage/?screen=certificates')
    await page.getByRole('heading', { name: 'Certificates', level: 2 }).first().waitFor()
})

test('a pilot who manages nothing has no gear', async ({ visit }) => {
    const { page } = await visit('member', '/tasks/')
    await page.locator('.neocom a[href="/tasks/"]').waitFor()
    assert.equal(await page.locator('a[href="/admin/"]').count(), 0)
})

test('a director who is also a chief gets those two, with their sections', async ({ visit }) => {
    const { page } = await visit('leader', '/admin/')
    const nav = page.getByRole('navigation', { name: 'What you manage' })
    const areas = (await nav.locator('.admin-nav__area').allInnerTexts()).map((text) => text.trim())
    assert.deepEqual(areas, ['MegaCorp', 'Carriers'])
    await nav.getByText('MegaCorp', { exact: true }).click()
    await nav.getByRole('link', { name: 'Requirements' }).click()
    await page.waitForURL('**/admin/corporations/*/?section=requirements')
    await page.getByRole('heading', { name: 'Requirements', exact: true }).waitFor()
    await shot(page, 'leader-desktop')
    await nav.getByText('Carriers', { exact: true }).click()
    await nav.getByRole('link', { name: 'About page' }).click()
    await page.waitForURL('**/admin/tribes/*/*/?section=about')
    await page.getByRole('heading', { name: 'About page', exact: true }).waitFor()
    await shot(page, 'leader-group-desktop')
})

test('a leader cannot open a group or corporation they do not run', async ({ visit }) => {
    await visit('member', '/admin/tribes/1/3844/', { expect_status: 404 })
})

test('on a phone the list is a page, and a screen has the way back @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/admin/', { width: 'phone' })
    await page.getByText('Market', { exact: true }).locator('visible=true').click()
    await no_sideways_scroll(page)
    await shot(page, 'index-phone')
    await page.getByRole('link', { name: 'Buyback', exact: true }).click()
    await page.waitForURL('**/market/buyback/settings/')
    await page.getByRole('heading', { name: 'Buyback', exact: true }).waitFor()
    await no_sideways_scroll(page)
    await shot(page, 'buyback-phone')
    await page.locator('.admin__back').click()
    await page.waitForURL('**/admin/')
})

test('the button that adds something says whether its form is open', async ({ visit }) => {
    const { page } = await visit('admin', '/ships/srp/programs/')
    const add = page.locator('button[aria-controls="srp-add"]')
    await page.locator('button[aria-controls="srp-add"][aria-expanded="false"]').waitFor()
    await add.click()
    await page.locator('button[aria-controls="srp-add"][aria-expanded="true"]').waitFor()
    await page.locator('#srp-add').waitFor()
})

test('ESI health has the place its message buttons answer in', async ({ visit }) => {
    const { page } = await visit('admin', '/manage/esi-health/')
    assert.equal(await page.locator('#esi-health-message-result').count(), 1)
})

test('the way back sits between Menu and the logo @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/market/buyback/settings/', { width: 'phone' })
    const back = await page.locator('.admin__back').boundingBox()
    const menu = await page.locator('.phone-bar button').first().boundingBox()
    const logo = await page.locator('.phone-bar__logo').first().boundingBox()
    await shot(page, 'back-phone')
    assert.ok(back.x >= menu.x + menu.width, 'the way back is under Menu')
    assert.ok(back.x + back.width <= logo.x, 'the way back is under the logo')
})
