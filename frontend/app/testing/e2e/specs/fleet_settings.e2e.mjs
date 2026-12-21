// A fleet's gear on the settings standard (#3701), with the seeded live
// fleet (123) and finished fleet (124) from backend/tech/testdata.py, led by
// the admin. Mail moved under the gear; old #mail links still open it.

import { assert, test } from '../harness.mjs'

const SDE = { needs_sde: true }

test('the live fleet has no Mail tab; the gear lists General and Mail', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/upcoming/123#settings', { expect_status: 200 })
    const nav = page.getByRole('navigation', { name: 'Fleet settings' })
    await nav.waitFor()
    assert.match(await nav.innerText(), /General[\s\S]*Mail/)
    assert.equal(await page.getByRole('tab', { name: 'Mail', exact: true }).count(), 0)
    // General on a live fleet: hide names and Refresh MOTD; a started fleet
    // can't be cancelled, so there is no danger group.
    await page.locator('#fleet-settings-hide-names').waitFor({ state: 'attached' })
    await page.locator('#fleet-settings-content').getByRole('button', { name: 'Refresh MOTD' }).waitFor()
    assert.equal(await page.locator('#fleet-settings-content .settings-group--danger').count(), 0)
}, SDE)

for (const width of ['desktop', 'phone']) {
    test(`an old #mail link opens the gear on Mail @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/fleets/upcoming/123#mail', { width, expect_status: 200 })
        const nav = page.getByRole('navigation', { name: 'Fleet settings' })
        await nav.waitFor()
        await nav.getByRole('link', { name: 'Mail' }).click()
        await page.locator('#fleet-mail').waitFor()
        assert.match(page.url(), /section=mail/)
        const box = await page.locator('#fleet-settings').boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the gear overflows the page')
        await page.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/fleet-settings-mail-${width}.png`, fullPage: true })
    }, SDE)
}

test('the finished fleet opens Mail straight from ?section=mail', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/history/124?section=mail#settings', { expect_status: 200 })
    await page.locator('#fleet-mail').waitFor()
    assert.equal(await page.getByRole('tab', { name: 'Mail', exact: true }).count(), 0)
}, SDE)
