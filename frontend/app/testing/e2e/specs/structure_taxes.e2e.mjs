// Pilots suggest a structure's taxes, a manager approves them (#3531), on the
// seeded "Amamake - E2E Refinery", which starts with no taxes set.

import { assert, test } from '../harness.mjs'

const STRUCTURE = '/structures/1035000000003/'
const MANAGE = '/structures/manage/'

async function suggest(page, taxes) {
    for (const [field, value] of Object.entries(taxes)) await page.fill(`#structure-tax-${field}`, value)
    await page.getByRole('button', { name: 'Suggest change' }).click()
}

test('a pilot who is not signed in sees the taxes and is asked to log in', async ({ visit }) => {
    const { page } = await visit('anonymous', STRUCTURE, { expect_status: 200 })
    const section = page.locator('#structure-taxes')
    assert.equal(await section.locator('#structure-tax-facility_tax').isDisabled(), true)
    assert.equal(await section.getByRole('button', { name: 'Suggest change' }).count(), 0)
    await section.getByText('Sign in to suggest').waitFor()
})

test('a suggestion that is not a percentage says which box is wrong', async ({ visit }) => {
    const { page } = await visit('member', STRUCTURE, { expect_status: 200 })
    // The box itself refuses this; the server has to as well.
    await page.locator('#structure-tax-form').evaluate((form) => { form.noValidate = true })
    await suggest(page, { facility_tax: '150' })
    await page.getByRole('alert').getByText('Facility tax is a percentage from 0 to 100.').waitFor()
    assert.equal(await page.locator('#structure-tax-facility_tax').inputValue(), '150')
})

for (const [width, tax, action, outcome] of [
    ['phone', '3', 'Decline', /^Tax change for .* declined$/],
    ['desktop', '1.25', 'Approve', /taxes updated$/],
]) {
    test(`a suggested tax waits for a manager, who can ${action.toLowerCase()} it @${width}`, async ({ visit }) => {
        const pilot = await visit('member', `${STRUCTURE}#structure-taxes`, { width, expect_status: 200 })
        await suggest(pilot.page, { reprocessing_tax: tax, note: 'Seen in game' })
        await pilot.page.locator('#structure-taxes').getByText('Your tax change is waiting for approval.').waitFor()

        const manager = await visit('admin', MANAGE, { width, expect_status: 200 })
        const row = manager.page.locator('li[id^="structure-tax-"]')
        const text = await row.innerText()
        assert.match(text, /E2E Refinery/)
        assert.ok(text.includes(`Reprocessing tax: Not set → ${tax}%`), text)
        assert.match(text, /Seen in game/)
        const overflow = await manager.page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
        await row.getByRole('button', { name: action }).click()
        await manager.page.getByRole('status').getByText(outcome).waitFor()
        assert.equal(await row.count(), 0, 'the page lists what is left')

        const after = await visit('member', STRUCTURE, { width, expect_status: 200 })
        const shown = await after.page.locator('#structure-tax-reprocessing_tax').inputValue()
        assert.equal(shown, action === 'Approve' ? tax : '')
    })
}

for (const width of ['desktop', 'phone']) {
    test(`a structure sent for approval closes the pop-up, and a manager declines it @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/universe/locations/', { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Submit structure' }).filter({ visible: true }).first().click()
        const dialog = page.getByRole('dialog').filter({ visible: true })
        await dialog.locator('#structure-add-text').fill(`Kourmonen - Toast ${width}`)
        for (const step of ['Next', /^Next, send without an ID|^Next/, 'Skip, add it later', 'Next', 'Submit structure']) {
            await Promise.all([
                page.waitForResponse((response) => response.url().includes('/partials/structures_add_component')),
                dialog.getByRole('button', { name: step }).last().click(),
            ])
        }
        await page.getByRole('status').getByText('Sent for approval').waitFor()
        await dialog.waitFor({ state: 'hidden' })

        const manager = (await visit('admin', MANAGE, { width, expect_status: 200 })).page
        const row = manager.locator('li').filter({ hasText: `Toast ${width}` })
        await row.getByRole('button', { name: 'Decline' }).click()
        await manager.getByRole('status').getByText(/declined$/).waitFor()
        await row.waitFor({ state: 'detached' })
    })
}
