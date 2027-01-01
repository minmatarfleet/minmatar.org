// The Settings tab's Ranks section (#3001), on the seeded Capitals /
// Dreadnoughts group, as the admin (a superuser, so also structure manager).
// No Discord role is given: the e2e backend has no network.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/tribes/901/902?section=ranks#chiefs'

for (const width of ['desktop', 'phone']) {
    test(`a chief adds a rank and sees the role fields @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const section = page.locator('#tribe-group-ranks')
        // The section loads when it scrolls into view.
        for (let tries = 0; tries < 30 && !(await section.isVisible()); tries++) {
            await page.mouse.wheel(0, 800)
            await page.waitForTimeout(250)
        }
        await section.waitFor()
        await section.locator('#rank-new-name').fill(`Anchor ${width}`)
        await section.getByRole('button', { name: 'Add rank' }).click()
        await page.locator('.toasts__toast').getByText('Rank saved').waitFor()
        assert.match(await section.innerText(), /Role name/)
        const box = await section.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the ranks overflow the page')
        await section.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/ranks-${width}.png` })
    })
}
