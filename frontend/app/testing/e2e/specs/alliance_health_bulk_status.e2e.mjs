// Putting pasted pilots on leave from the Leave tab (#3000), as the seeded
// admin (a superuser). A name nobody has, so nothing is queued: the e2e
// backend runs Celery inline with the network blocked, so a queued change
// would call Discord inside the request.

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    test(`the Put pilots on leave form answers for each pasted name @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/alliance/health/#leave', { width, expect_status: 200 })
        await page.getByText('Put pilots on leave').click()
        const form = page.locator('#alliance-health-bulk-add-leave')
        await form.locator('textarea[name="names"]').fill('Nobody Here')
        await form.locator('input[name="reason"]').fill('Gone quiet')
        await form.getByRole('button', { name: 'Put on leave' }).click()

        const result = page.locator('#alliance-health-bulk-add-leave-result')
        await result.getByText('0 queued').waitFor()
        assert.match(await result.innerText(), /Nobody Here/)
        assert.match(await result.innerText(), /not found/)
        const box = await form.boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the form overflows the page')
        await page.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/health-add-leave-${width}.png` })
    })
}
