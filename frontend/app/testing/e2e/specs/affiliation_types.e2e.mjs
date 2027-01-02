// The affiliation types page (#3004): add a corporation through the counted
// confirm dialog, then take it off again, as the seeded admin.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/affiliation-types/'

for (const width of ['desktop', 'phone']) {
    test(`add and take off a corporation, counted first @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const section = page.locator('[id^="affiliation-type-"]')
        await section.waitFor()
        const rows = section.getByRole('button', { name: 'Take off', exact: true })
        assert.equal(await rows.count(), 0)

        await section.getByRole('searchbox').fill('MegaCorp')
        await section.getByRole('button', { name: /^Add to / }).first().click()
        const dialog = page.locator('.button-dialog.open')
        await dialog.getByText('Registered pilots').waitFor()
        await page.waitForTimeout(800)
        assert.doesNotMatch(await page.locator('main').innerText(), /slot missing/)
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/types-confirm-${width}.png` })
        await dialog.getByRole('button', { name: /^Add to / }).click()
        await rows.first().waitFor()
        await section.getByText('Corporations (1)').waitFor()
        await page.getByText(/^MegaCorp.* added$/).waitFor()
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/types-${width}.png`, fullPage: true })
        const box = await section.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the section overflows the page')

        await rows.first().click()
        await dialog.getByText('Registered pilots').waitFor()
        await dialog.getByRole('button', { name: /^Take off / }).click()
        await section.getByText('No corporations listed').waitFor()
        await page.getByText(/^MegaCorp.* removed$/).waitFor()
    })
}
