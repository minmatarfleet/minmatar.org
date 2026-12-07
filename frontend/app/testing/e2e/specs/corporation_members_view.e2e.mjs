// Settings › Members view (#3266): saving a view updates the Members tab
// without a reload. The seeded admin is CEO of MegaCorp (23456) and may see
// the mining and buyback figures.

import { assert, test } from '../harness.mjs'

const PAGE = '/alliance/corporations/megacorp/'

async function members_header(page) {
    const table = page.locator('#corporation-panel-members table thead')
    await table.waitFor()
    return table.innerText()
}

// A tab that doesn't fit the row (on a phone) is in the tab bar's More menu.
async function open_tab(page, id) {
    const tab = page.locator(`#corporation-tab-${id}`)
    if (await tab.isVisible()) return tab.click()
    await page.getByRole('button', { name: 'More sections' }).click()
    await page.locator(`.section-tabs-more-menu a[data-tab="${id}"]`).click()
    await page.locator(`#corporation-tab-${id}[aria-selected="true"]`).waitFor()
}

async function save_view(page, value) {
    await open_tab(page, 'settings')
    // Opening the section loads it again; pick the option in the fresh form.
    const loaded = page.waitForResponse((response) =>
        response.url().includes('/partials/corporation_activity_focus_component/') && response.request().method() === 'GET')
    await page.getByRole('link', { name: 'Members view' }).click()
    await loaded
    const form = page.locator('#corporation-activity-focus')
    await form.waitFor()
    await form.locator(`input[name="activity_focus"][value="${value}"]`).check()
    const saved = page.waitForResponse((response) =>
        response.url().includes('/partials/corporation_activity_focus_component/') && response.request().method() === 'POST')
    await form.getByRole('button', { name: 'Save' }).click()
    await saved
    await page.locator('#corporation-activity-focus', { hasText: 'Members view saved.' }).waitFor()
}

test('saving the Mining view swaps the Members tab to the mining columns without a reload', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}#members`, { expect_status: 200 })
    assert.doesNotMatch(await members_header(page), /Mined/)

    await save_view(page, 'mining')
    await open_tab(page, 'members')
    await page.locator('#corporation-panel-members table thead', { hasText: 'Mined' }).waitFor()
    // Every mining column sorts, Mining fleets included, and its header fits.
    const fleets_header = page.locator('#corporation-panel-members th', { hasText: 'Mining fleets' })
    assert.equal(await fleets_header.locator('button').count(), 1, 'Mining fleets is not sortable')
    const header_box = await fleets_header.boundingBox()
    const button_box = await fleets_header.locator('button').boundingBox()
    assert.ok(header_box && button_box && button_box.width <= header_box.width + 1, 'the Mining fleets header overflows its column')

    await save_view(page, 'pvp')
    await open_tab(page, 'members')
    await page.locator('#corporation-panel-members table thead', { hasText: 'Kills' }).waitFor()
    assert.doesNotMatch(await members_header(page), /Mined/)
})

test('the Mining view renders the Members tab at 390px', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}#members`, { width: 'phone', expect_status: 200 })
    await members_header(page)
    await save_view(page, 'mining')
    await open_tab(page, 'members')
    const panel = page.locator('#corporation-panel-members', { hasText: 'Mined' })
    await panel.waitFor()
    const box = await panel.boundingBox()
    assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the Members tab overflows the page')
    await save_view(page, 'pvp')
})
