// Other corporations in a corporation's Discord setup (#4236), as the admin,
// who is CEO of MegaCorp. "E2E Shared Discord" has a server with three roles
// and added "E2E Channel Posts", which hasn't answered. Discord is never reached.

import { assert, test } from '../harness.mjs'

const SHARED = '/alliance/corporations/e2e-shared-discord/?section=discord#settings'
const OFFERED = '/alliance/corporations/e2e-channel-posts/?section=discord#settings'

// Pictures to look at, only when asked for: E2E_SHOTS=dir.
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png` })
}
const visible = (locator) => locator.filter({ visible: true })
const no_sideways_scroll = async (page) => {
    const { scroll, client } = await page.evaluate(() => ({ scroll: document.documentElement.scrollWidth, client: document.documentElement.clientWidth }))
    assert.ok(scroll <= client, `the page scrolls sideways: ${scroll} > ${client}`)
}

for (const width of ['desktop', 'phone'])
    test(`a corporation is added as a row, and taken off with Save @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', SHARED, { width, expect_status: 200 })
        const section = page.locator('#corporation-discord')
        await section.getByText('Waiting for them to accept').waitFor()
        await section.getByText('Pilots in your corporation').waitFor()
        await no_sideways_scroll(page)

        // The pop-up: MegaCorp is theirs, so it is picked and nobody is asked.
        await section.getByRole('button', { name: '+ Add' }).click()
        await visible(page.getByText('Another corporation')).waitFor()
        await shot(page, `menu-${width}`)
        await visible(page.getByText('Another corporation')).click()
        const which = page.getByRole('combobox', { name: 'Corporation', exact: true })
        await which.waitFor()
        assert.equal(await which.locator('option:checked').innerText(), 'MegaCorp')
        assert.equal(await page.getByText('Its CEO or a director has to accept.').isVisible(), false)
        const role = page.getByRole('combobox', { name: 'Discord role for its members' })
        assert.deepEqual((await role.locator('option').allInnerTexts()).map((text) => text.trim()), ['Don’t set', 'Ours', 'Haulers'])
        await role.selectOption({ label: 'Haulers' })
        await no_sideways_scroll(page)
        await shot(page, `pop-up-${width}`)
        await visible(page.getByRole('button', { name: 'Add corporation' })).click()

        // The new row counts at once.
        await page.getByText('MegaCorp added').waitFor()
        const row = section.getByRole('combobox', { name: /MegaCorp/ })
        await row.waitFor()
        assert.equal(await row.locator('option:checked').innerText(), 'Haulers')
        await section.getByText('Pilots in the corporations below').waitFor()
        await which.waitFor({ state: 'hidden' })
        await no_sideways_scroll(page)
        await shot(page, `added-${width}`)

        // Taken off: nothing is added over unsaved changes, and Save does it.
        await section.getByRole('button', { name: 'Take MegaCorp off this Discord' }).click()
        await row.waitFor({ state: 'hidden' })
        await section.getByRole('button', { name: '+ Add' }).click()
        await visible(page.getByText('Save your changes first')).waitFor()
        await page.keyboard.press('Escape')
        await visible(page.getByRole('button', { name: 'Save changes' })).click()
        await section.page().getByText('Access saved. Roles update in a few minutes', { exact: true }).waitFor()
        assert.equal(await section.getByRole('combobox', { name: /MegaCorp/ }).count(), 0)
        await section.getByText('Waiting for them to accept').waitFor()
    })

test('the added corporation accepts above its own settings', async ({ visit }) => {
    const { page } = await visit('admin', OFFERED, { width: 'phone', expect_status: 200 })
    const section = page.locator('#corporation-discord')
    await section.getByRole('heading', { name: 'E2E Shared Discord added you to its Discord' }).waitFor()
    await section.getByText('Your pilots get the Friends role there.').waitFor()
    await section.getByText('Needs attention').waitFor()
    await no_sideways_scroll(page)
    await shot(page, 'offer-phone')
    await section.getByRole('button', { name: 'Accept' }).click()
    await page.getByText('Accepted', { exact: true }).waitFor()
    assert.equal(await section.getByRole('button', { name: 'Accept' }).count(), 0)
    await section.getByText('E2E Channel Server').first().waitFor()

    await page.goto(new URL(SHARED, page.url()).href)
    // The seeded one isn't in the alliance, so its row says it doesn't count.
    await page.locator('#corporation-discord').getByText('Left the alliance').waitFor()
    assert.equal(await page.locator('#corporation-discord').getByText('Waiting for them to accept').count(), 0)
})
