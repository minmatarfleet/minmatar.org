// Settings › Discord server › Invite missing members (#3639), as the seeded
// admin, who is CEO of the member corporation (MegaCorp, 23456). The seed
// connects no bot, so the block offers to connect it; the other states
// (list, review, after sending, list unavailable) are rendered with a faked
// API in testing/pages/corporation_discord_invites_component.test.ts.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/corporations/megacorp/?section=discord#settings'

for (const width of ['desktop', 'phone']) {
    test(`CEO is offered the bot before inviting missing members @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const block = page.locator('#corporation-discord-invites')
        await block.waitFor()
        const text = await block.innerText()
        assert.match(text, /Bot not connected/i)
        assert.match(text, /Connect the bot/)
        const box = await block.boundingBox()
        const viewport = page.viewportSize()
        assert.ok(box && box.x + box.width <= viewport.width + 1, 'the block overflows the page')
    })
}
