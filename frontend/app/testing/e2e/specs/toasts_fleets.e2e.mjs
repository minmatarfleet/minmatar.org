// What a fleet's page says when something is done or fails (#4243).

import { assert, test } from '../harness.mjs'

const toast = (page) => page.locator('.toasts__toast')
const FAILED = { text: "The fleet wasn't cancelled", tone: 'failed', action: { label: 'Try again', repeat: true } }

for (const width of ['desktop', 'phone']) {
    test(`cancelling and restoring a fleet is said on the page that opens, and a failed try can be tried again @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/fleets/history/124#settings', { width, expect_status: 200 })
        const settings = page.locator('#fleet-settings-content')
        await settings.getByRole('button', { name: 'Copy this fleet' }).click()
        await page.getByRole('button', { name: 'Copy fleet', exact: true }).click()
        await page.waitForURL(/\/fleets\/upcoming\/\d+$/)
        // The seeded staging is gone, so the copy names what was left off, in a pop-up.
        const dialog = page.getByRole('alertdialog').or(page.getByRole('dialog')).filter({ visible: true })
        await dialog.getByText('Left off because it no longer applies:').waitFor()
        assert.equal(await toast(page).count(), 0)
        await page.keyboard.press('Escape')
        await page.locator('.modal-backdrop.open').waitFor({ state: 'detached' })

        // The first try doesn't get through: Try again sends the same request.
        const asked = []
        await page.route('**/partials/fleet_state_button_component*', (route) => {
            asked.push(`${route.request().method()} ${new URL(route.request().url()).search}`)
            if (asked.length > 1) return route.continue()
            return route.fulfill({ status: 200, contentType: 'text/html', body: '', headers: { 'HX-Trigger': JSON.stringify({ 'toast:show': FAILED }) } })
        })
        await page.evaluate(() => { location.hash = 'settings' })
        await settings.getByRole('button', { name: 'Cancel fleet' }).click()
        await dialog.getByRole('button', { name: 'Cancel fleet' }).click()
        await page.getByRole('alert').getByText("The fleet wasn't cancelled").waitFor()
        await toast(page).getByRole('button', { name: 'Try again' }).click()
        await toast(page).getByText('Fleet cancelled').waitFor()
        assert.equal(asked.length, 2)
        assert.equal(asked[0], asked[1])
        assert.equal(await page.getByRole('alert').filter({ hasText: "wasn't cancelled" }).count(), 0)

        await settings.getByRole('button', { name: 'Restore fleet' }).click()
        await dialog.getByRole('button', { name: 'Restore fleet' }).click()
        await toast(page).getByText('Fleet restored').waitFor()
    }, { needs_sde: true })
}
