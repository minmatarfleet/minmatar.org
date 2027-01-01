// Settings › Discord server › Invite missing members (#3639), as the seeded
// admin, who is CEO of the member corporation (MegaCorp, 23456). The seed
// connects no bot, so the section offers to add it instead; the block's states
// (list, review, after sending, list unavailable) are rendered with a faked
// API in testing/pages/corporation_discord_invites_component.test.ts.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/corporations/megacorp/?section=discord#settings'

for (const width of ['desktop', 'phone']) {
    test(`CEO is offered the bot instead of inviting missing members @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const block = page.locator('.discord-bot-abilities')
        await block.waitFor()
        await block.getByRole('button', { name: 'Add to Discord' }).waitFor()
        assert.equal(await page.locator('#corporation-discord-invites').count(), 0)
        const box = await block.boundingBox()
        const viewport = page.viewportSize()
        assert.ok(box && box.x + box.width <= viewport.width + 1, 'the block overflows the page')
    })
}
