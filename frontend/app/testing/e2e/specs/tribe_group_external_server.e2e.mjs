// The Settings tab's second Discord server section (#3001), on the seeded
// Capitals / Dreadnoughts group, as the admin. The e2e data has no other
// server the bot is in, so this checks the empty state.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/tribes/901/902?section=external_guild#chiefs'

for (const width of ['desktop', 'phone']) {
    test(`the second server section says to add the bot first @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const section = page.locator('#tribe-group-external-guild')
        for (let tries = 0; tries < 40 && !(await section.isVisible()); tries++) {
            await page.mouse.wheel(0, 800)
            await page.waitForTimeout(250)
        }
        await section.waitFor()
        assert.match(await section.innerText(), /Add the bot to the server first/)
        const box = await section.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the section overflows the page')
    })
}
