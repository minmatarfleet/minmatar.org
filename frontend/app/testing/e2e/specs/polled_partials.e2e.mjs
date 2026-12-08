// #3529: the fleet schedule refresh and the campaign orders refresh start
// their API requests before /api/users/me/gates answers. The gate still
// decides what is sent: an allowed pilot gets the fragment, everyone else a
// 403 with none of it. Requested with the pilot's session from a loaded
// page, as htmx does. The live fleet (123, FC "Test Pilot") and the campaign
// ("E2E Push") come from seed_e2e.

import { assert, test } from '../harness.mjs'

const SCHEDULE = '/partials/upcoming_fleets_component/'
const ORDERS = '/partials/campaign_orders_component?slug=e2e-push'
const LIVE_FLEET = /\/fleets\/upcoming\/123"/
// ErrorRefetch's markup; its class also appears in the global stylesheet, so match the attribute.
const ERROR_STATE = /class="[^"]*error-refetch-message/
const OBJECTIVES = /class="[^"]*campaign-objectives/

/** (status, body) of a partial, requested with the persona's cookies. */
async function partial(visit, persona, path) {
    const { page } = await visit(persona, '/', { expect_status: 200 })
    const response = await page.request.get(path)
    return { status: response.status(), body: await response.text() }
}

test('the schedule refresh sends a member the live fleet', async ({ visit }) => {
    const { status, body } = await partial(visit, 'member', SCHEDULE)
    assert.equal(status, 200)
    assert.match(body, LIVE_FLEET, 'no card links to the live fleet')
    assert.match(body, /Test Pilot/)
})

for (const persona of ['outsider', 'anonymous']) {
    test(`the schedule refresh refuses ${persona} and sends none of the schedule`, async ({ visit }) => {
        const { status, body } = await partial(visit, persona, SCHEDULE)
        assert.equal(status, 403)
        assert.doesNotMatch(body, LIVE_FLEET)
        assert.doesNotMatch(body, /Test Pilot/)
    })
}

test('the campaign orders refresh sends a member the objectives, not the error state', async ({ visit }) => {
    const { status, body } = await partial(visit, 'member', ORDERS)
    assert.equal(status, 200)
    assert.match(body, OBJECTIVES, 'no objectives block')
    assert.doesNotMatch(body, ERROR_STATE, 'the partial rendered its error state')
})

for (const persona of ['outsider', 'anonymous']) {
    test(`the campaign orders refresh refuses ${persona} and sends no objectives`, async ({ visit }) => {
        const { status, body } = await partial(visit, persona, ORDERS)
        assert.equal(status, 403)
        assert.doesNotMatch(body, OBJECTIVES)
    })
}
