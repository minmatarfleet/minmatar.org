// The Members tab's Chiefs section on the seeded Capitals / Dreadnoughts
// group, which has no chiefs yet. The admin (a superuser, so a structure
// manager) gets an open seat per wanted chief with Appoint; a signed-out visitor
// sees no open seats and no notice.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/tribes/901/902#members'

for (const width of ['desktop', 'phone']) {
    test(`whoever seats chiefs sees every open seat @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const section = page.locator('#tribe-chief-seats')
        await section.waitFor()
        assert.equal(await section.getByRole('heading', { name: 'Chiefs' }).count(), 1)
        assert.equal(await section.getByRole('article').count(), 2)
        assert.equal(await section.getByRole('button', { name: /^Appoint a chief/ }).count(), 2)
        const box = await section.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the seats overflow the page')
        if (process.env.E2E_SHOTS) await section.screenshot({ path: `${process.env.E2E_SHOTS}/chief-seats-${width}.png` })
    })
}

test('a signed-out visitor sees no open seats or notice', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    await page.locator('#tribe-group-panel-members').waitFor({ state: 'attached' })
    assert.equal(await page.getByText('Open seat').count(), 0)
    assert.equal(await page.locator('.tribe-chief-notice').count(), 0)
    assert.equal(await page.getByText('Help wanted').count(), 0)
})

test('picking a pilot in the Appoint search seats them as chief', async ({ visit }) => {
    const { page } = await visit('admin', PATH, { expect_status: 200 })
    const section = page.locator('#tribe-chief-seats')
    await section.waitFor()
    await section.getByRole('button', { name: /^Appoint a chief/ }).first().click()
    const dialog = page.locator('.button-dialog.open')
    await dialog.getByRole('searchbox').fill('Member')
    const candidate = dialog.getByRole('button', { name: /Member Pilot/ })
    await candidate.waitFor()
    await candidate.click()
    const accept = page.locator('[data-dialog-base]').getByRole('button', { name: /Member Pilot/ })
    await accept.waitFor({ timeout: 5000 })
    await Promise.all([page.waitForEvent('load'), accept.click()])
    await page.locator('#tribe-chief-seats').waitFor()
    assert.match(await page.locator('#tribe-chief-seats').innerText(), /Member Pilot/)
})
