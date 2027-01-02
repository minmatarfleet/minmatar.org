// The corp Members tab's bar for ticked pilots (#3000, #4066): ticks open it,
// a button that fits nobody ticked is off, and the confirm names who changes.
// The change itself is answered here, so the seeded pilots keep their status.

import { assert, test } from '../harness.mjs'

const PAGE = '/alliance/corporations/megacorp/'

async function put_on_leave(page) {
    let sent = null
    await page.route('**/partials/corporation_members_bulk_status_component/**', (route) => {
        sent = { url: route.request().url(), body: new URLSearchParams(route.request().postData() ?? '') }
        return route.fulfill({ contentType: 'text/html', body: '<p>The answer</p>' })
    })
    const panel = page.locator('#corporation-panel-members')
    await panel.locator('.member .member-check').first().waitFor()
    await panel.locator('thead .member-check').check()

    const bar = page.getByRole('region', { name: 'Page actions' })
    await bar.getByText(/^\d+ selected$/).waitFor()
    await page.evaluate(() => { navigator.clipboard.writeText = async (text) => { window.copied = text } })
    await bar.getByRole('button', { name: 'Copy names' }).click()
    await page.getByText(/^\d+ names copied$/).waitFor()
    assert.match(await page.evaluate(() => window.copied), /Mira Aldis/)
    const button = bar.getByRole('button', { name: 'Put on leave' })
    // One seeded pilot is on leave (_recruits.py): with them ticked both buttons fit somebody.
    const back = bar.getByRole('button', { name: 'Take off leave' })
    assert.equal(await back.isDisabled(), false, 'a ticked pilot is on leave')
    await panel.locator('.member', { hasText: 'Mira Aldis' }).locator('.member-check').uncheck()
    assert.equal(await back.isDisabled(), true, 'nobody ticked is on leave')
    const box = await button.boundingBox()
    assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the bar overflows the page')

    await button.click()
    const confirm = page.getByRole('dialog').filter({ hasText: 'on leave?' })
    await confirm.getByRole('listitem').first().waitFor()
    const named = await confirm.getByRole('listitem').count()
    await confirm.getByRole('button', { name: 'Put on leave' }).click()
    await page.locator('#corporation-members-bulk-result', { hasText: 'The answer' }).waitFor()
    // The confirm closes once it has sent the change, and the ticks are gone.
    await confirm.waitFor({ state: 'hidden', timeout: 5000 })
    await bar.getByText(/selected$/).waitFor({ state: 'hidden' })
    assert.match(sent.url, /action=leave/)
    assert.equal(sent.body.get('character_ids').split(',').length, named)
}

test('ticked pilots are put on leave from the bottom bar', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}#members`, { expect_status: 200 })
    await put_on_leave(page)
})

test('the bar for ticked pilots works at 390px', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}#members`, { width: 'phone', expect_status: 200 })
    await put_on_leave(page)
})

test('the list fits the page, opens a pilot in place and follows the sort', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}#members`, { expect_status: 200 })
    const panel = page.locator('#corporation-panel-members')
    await panel.locator('.member__row').first().waitFor()
    const [table, tabs] = [await panel.locator('.member-table').boundingBox(), await page.locator('.section-tabs').first().boundingBox()]
    assert.ok(table.width <= tabs.width + 1, 'the list is wider than its page')

    await panel.locator('.member__name').first().click()
    await panel.locator('.member-detail').first().waitFor()

    await panel.locator('.filter-line__menus button').last().click()
    await page.locator('.filter-options:visible').getByText('Most voice', { exact: true }).click()
    await panel.locator('thead', { hasText: 'Voice' }).waitFor()
})
