// The Settings tab's Requirements section (#3001, #3276), on the seeded
// Capitals / Dreadnoughts group (backend/app/management/commands/seed_e2e.py),
// as the admin (a superuser, who manages every group).

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/tribes/901/902?section=requirements#chiefs'

for (const width of ['desktop', 'phone']) {
    test(`the requirements editor warns before removing the last requirement @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const panel = page.locator('#tribe-group-panel-chiefs')
        // Scoped: other Chiefs-tab sections have their own Remove buttons.
        const remove = panel.locator('#tribe-group-requirements').getByRole('button', { name: 'Remove', exact: true }).first()
        // The section loads when it scrolls into view.
        for (let tries = 0; tries < 20 && !(await remove.isVisible()); tries++) {
            await page.mouse.wheel(0, 800)
            await page.waitForTimeout(250)
        }
        await remove.waitFor()
        assert.match(await panel.innerText(), /Listed ships also feed capital reports\./)
        assert.equal(
            await remove.getAttribute('data-confirm-content'),
            'This is the last requirement. Without it, any eligible pilot can join.',
        )
        const box = await panel.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the Chiefs tab overflows the page')
    })
}
