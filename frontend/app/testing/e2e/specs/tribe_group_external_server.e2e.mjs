// The Settings tab's second Discord server section (#3001), on the seeded
// Capitals / Dreadnoughts group, as the admin. The e2e data has no other
// server this group could use, so this checks the empty state.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/tribes/901/902?section=external_guild#chiefs'

for (const width of ['desktop', 'phone']) {
    test(`the second server section offers to add the bot @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const section = page.locator('#tribe-group-external-guild')
        for (let tries = 0; tries < 40 && !(await section.isVisible()); tries++) {
            await page.mouse.wheel(0, 800)
            await page.waitForTimeout(250)
        }
        await section.waitFor()
        await section.getByRole('button', { name: 'Add to Discord' }).waitFor()
        assert.ok(await section.getByRole('checkbox', { name: /Add members to the server/ }).isChecked())
        assert.ok(!await section.getByRole('checkbox', { name: /Remove people who leave/ }).isChecked())
        const box = await section.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the section overflows the page')
    })
}
