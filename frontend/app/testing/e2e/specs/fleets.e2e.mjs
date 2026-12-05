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
