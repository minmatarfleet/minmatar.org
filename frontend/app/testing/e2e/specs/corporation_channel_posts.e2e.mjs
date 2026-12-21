// Settings > Fleet pings: the schedule and start ping channel pickers
// (#3556), on the seeded "E2E Channel Posts" corporation, as the admin. The
// e2e backend never reaches Discord, so only the picked channel is listed.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/corporations/e2e-channel-posts/?section=fleet_pings#settings'

for (const width of ['desktop', 'phone']) {
    test(`the fleet pings settings offer a channel for the schedule and start pings @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const section = page.locator('#corporation-channel-posts')
        await section.waitFor()
        const schedule = section.locator('#corp-channel-fleet_schedule')
        assert.equal(await schedule.locator('option:checked').innerText(), '#fleet-times')
        assert.equal(await section.locator('#corp-channel-fleet_ping option:checked').count(), 1)
        const box = await section.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the section overflows the page')
    })
}
