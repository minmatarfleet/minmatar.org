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

// #3393: a saved ship pick records fleet_signed_up. The save response's
// HX-Trigger header (fleet-ships-picked) reaches the Ships tab's picker form,
// whose hx-on handler calls window.capture_event. PostHog only loads in
// production builds, so the test stands a recorder in for it. The live fleet
// runs the AC Rifter (seed_e2e).
test('member picks a ship for the live fleet and fleet_signed_up is recorded', async ({ visit }) => {
    const { page } = await visit('member', '/fleets/upcoming/123#ships', { expect_status: 200 })
    await page.evaluate(() => {
        window.__captured = []
        window.posthog = { capture: (name, properties) => window.__captured.push({ name, properties }) }
    })

    const form = page.locator('#fleet-ships-picker form.pick-ships')
    await form.waitFor()
    await form.locator('.pick-ships__trigger:visible').first().click()
    await form.locator('[role="option"]:visible', { hasText: 'Rifter' }).first().click()

    const saved = page.waitForResponse((response) =>
        response.url().includes('action=pick_ships') && response.request().method() === 'POST')
    await form.locator('button[type="submit"]:visible').click()
    const response = await saved
    // Sent only after the backend stored at least one ship.
    assert.match(response.headers()['hx-trigger'] ?? '', /fleet-ships-picked/, 'the save sent no HX-Trigger header')

    await page.waitForFunction(() => window.__captured.some((event) => event.name === 'fleet_signed_up'), null, { timeout: 10_000 })
    const event = await page.evaluate(() => window.__captured.find((captured) => captured.name === 'fleet_signed_up'))
    assert.deepEqual(event.properties, { fleet_id: 123, ships: 1 })
}, SDE)
