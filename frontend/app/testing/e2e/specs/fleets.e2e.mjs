// Fleet pages, with the seeded live fleet (123, "Whelp fleet") and finished
// fleet (124, "Whelped fleet") from backend/tech/testdata.py. The fleet
// page reads the staging system from the SDE, so it needs the snapshot.

const SDE = { needs_sde: true }

import { assert, test } from '../harness.mjs'

test('member sees the live fleet on the schedule, with its FC and a link to it', async ({ visit }) => {
    const { page } = await visit('member', '/fleets/upcoming/', { expect_status: 200 })
    const card = page.locator('main').filter({ has: page.locator('a[href$="/fleets/upcoming/123"]') })
    assert.equal(await card.count(), 1, 'no card links to the live fleet')
    assert.match(await card.innerText(), /Test Pilot/)
})

test('member opens the live fleet', async ({ visit }) => {
    const { page } = await visit('member', '/fleets/upcoming/123', { expect_status: 200 })
    assert.match(await page.locator('main').innerText(), /Whelp fleet/)
}, SDE)

test('a pilot with no character is refused the live fleet', async ({ visit }) => {
    const { page } = await visit('outsider', '/fleets/upcoming/123', { expect_status: 403 })
    assert.doesNotMatch(await page.locator('body').innerText(), /Whelp fleet/)
}, SDE)

test('signed out, the live fleet page asks to log in and hides the fleet', async ({ visit }) => {
    const { page } = await visit('anonymous', '/fleets/upcoming/123', { expect_status: 200 })
    assert.doesNotMatch(await page.locator('body').innerText(), /Whelp fleet/)
}, SDE)

/** Saving closes the dialog: its backdrop is no longer open (the content stays, faded out). */
const dialog_closed = (page) => page.locator('.modal-backdrop.open').waitFor({ state: 'detached' })

// #3787: one press signs up, the page follows without a reload, and I can't
// make it takes it back. #3393: the press records fleet_signed_up, from the
// answer's HX-Trigger header. PostHog only loads in production builds, so the
// test stands a recorder in for it. The live fleet runs the AC Rifter (seed_e2e).
for (const width of ['desktop', 'phone']) {
    test(`a pilot signs up in one press, changes ship and takes it back (${width})`, async ({ visit }) => {
        const { page } = await visit('member', '/fleets/upcoming/123', { expect_status: 200, width })
        await page.evaluate(() => {
            window.__captured = []
            window.posthog = { capture: (name, properties) => window.__captured.push({ name, properties }) }
        })
        const button = (name) => page.getByRole('button', { name, exact: true }).filter({ visible: true }).first()

        await page.getByRole('heading', { name: 'Pick your role' }).waitFor()
        await button("I'm coming").click()
        const card = page.locator('#fleet-coming')
        await card.getByRole('heading', { name: "You're coming" }).waitFor()
        assert.match(await card.innerText(), /Rifter/)
        await page.getByRole('heading', { name: 'Roles', exact: true }).waitFor()
        await page.waitForFunction(() => window.__captured.some((event) => event.name === 'fleet_signed_up'), null, { timeout: 10_000 })
        const event = await page.evaluate(() => window.__captured.find((captured) => captured.name === 'fleet_signed_up'))
        assert.deepEqual(event.properties, { fleet_id: 123, ships: 1 })
        // The roles that just swapped in are closed, and still open.
        const role = page.locator('.fleet-bring__role').first()
        assert.equal(await page.locator('.fleet-bring__ship').filter({ visible: true }).count(), 0)
        await role.click()
        await page.locator('.fleet-bring__ship').filter({ visible: true }).first().waitFor()

        await button('Change ship').click()
        const dialog = page.locator('.fleet-flying')
        await dialog.waitFor()
        assert.equal(await dialog.getByRole('radio').first().isChecked(), true)
        await dialog.getByRole('button', { name: 'Save' }).click()
        await dialog_closed(page)

        await button("I can't make it").click()
        await button("I'm coming").waitFor()
        await page.getByRole('heading', { name: 'Pick your role' }).waitFor()
    }, SDE)
}

test('the FC sets how many of a ship to bring', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/upcoming/123#overview', { expect_status: 200 })
    await page.getByRole('button', { name: 'Change ships' }).click()
    const dialog = page.locator('.fleet-wanted')
    await dialog.getByRole('spinbutton').first().fill('12')
    await dialog.getByRole('button', { name: 'Save' }).click()
    await dialog_closed(page)
    await page.locator('.fleet-bring__count', { hasText: 'of 12' }).waitFor()
}, SDE)
