// Settings › Applications: closing a corporation takes its apply button away,
// and opening it brings the button back. The seeded admin is CEO of MegaCorp.

import { assert, test } from '../harness.mjs'

const PAGE = '/alliance/corporations/megacorp/'
const PARTIAL = '/partials/corporation_takes_applications_component/'

async function set_open(page, open) {
    const loaded = page.waitForResponse((response) => response.url().includes(PARTIAL) && response.request().method() === 'GET')
    // The section, not the link to the corporation's applications at the foot of the page.
    await page.locator('.settings-layout__nav').getByRole('link', { name: 'Applications', exact: true }).click()
    await loaded
    const form = page.locator('#corporation-takes-applications')
    const input = form.locator('input[name="takes_applications"]')
    if (await input.isChecked() !== open) await form.locator('label.switch').click()
    assert.equal(await input.isChecked(), open)
    await form.getByRole('button', { name: 'Save' }).click()
    await page.locator('#corporation-takes-applications', { hasText: open ? 'Pilots can apply.' : 'Nobody new can apply.' }).waitFor()
}

for (const width of ['desktop', 'phone']) {
    test(`closing a corporation says so on its page, and opening it again undoes that (${width})`, async ({ visit }) => {
        const { page } = await visit('admin', `${PAGE}#settings`, { width, expect_status: 200 })
        await set_open(page, false)
        try {
            await page.goto(new URL(PAGE, page.url()).href)
            await page.locator('.corporation-facts', { hasText: 'Not taking applications' }).waitFor()
            assert.equal(await page.locator('main a[href*="/apply/"]').count(), 0, 'a closed corporation still offers to apply')
        } finally {
            await page.goto(new URL(`${PAGE}#settings`, page.url()).href)
            await page.reload()
            await set_open(page, true)
        }
        await page.goto(new URL(PAGE, page.url()).href)
        assert.equal(await page.locator('.corporation-facts', { hasText: 'Not taking applications' }).count(), 0)
    })
}
