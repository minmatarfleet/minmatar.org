// The corp Members tab's bulk status buttons (#3000): picked rows reach the
// API through the confirm, and the answer names each member. The seeded pilot
// is not on leave, so nothing changes.

import { assert, test } from '../harness.mjs'

const PAGE = '/alliance/corporations/megacorp/'

async function take_off_leave(page) {
    const panel = page.locator('#corporation-panel-members')
    await panel.locator('table tbody input.cm-check').first().waitFor()
    await panel.locator('table thead input.cm-check').first().check()
    await panel.locator('.cm-bulk').getByRole('button', { name: 'Take off leave' }).click()
    const confirm = page.getByRole('dialog').filter({ hasText: 'members off leave?' })
    await confirm.getByRole('button', { name: 'Take off leave' }).click()
    const result = page.locator('#corporation-members-bulk-result', { hasText: 'Nothing changed.' })
    await result.waitFor()
    // The confirm closes once it has sent the change.
    await confirm.waitFor({ state: 'hidden', timeout: 5000 })
    return result.innerText()
}

test('taking picked members off leave answers for each of them', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}#members`, { expect_status: 200 })
    assert.match(await take_off_leave(page), /Nothing changed\.[\s\S]+: \S/)
})

test('the bulk status buttons work at 390px', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}#members`, { width: 'phone', expect_status: 200 })
    assert.match(await take_off_leave(page), /Nothing changed/)
    const box = await page.locator('#corporation-members-bulk-result').boundingBox()
    assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the answer overflows the page')
})
