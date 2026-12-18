// The "Your tokens need updating" dialog: the seeded member's main has a token
// level but no token, so the site can't read it and the dialog opens on any page.

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    test(`member with an expired main sees the token dialog @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/fleets/upcoming/', { width, expect_status: 200, token_fix: true })
        const dialog = page.locator('.persistent-modal .token-fix')
        await dialog.waitFor({ timeout: 15_000 })
        const text = await dialog.innerText()
        assert.match(text, /Your tokens need updating/i)
        assert.match(text, /Member Pilot/)
        assert.match(text, /Turn on 2FA for your EVE accounts/i)
        const fix = dialog.getByRole('link', { name: 'Fix Member Pilot' })
        assert.match(await fix.getAttribute('href'), /\/api\/eveonline\/characters\/add\?redirect_url=.*\/fleets\/upcoming\/\?token_fix=1/)
        const box = await dialog.boundingBox()
        const viewport = page.viewportSize()
        assert.ok(box && box.x + box.width <= viewport.width + 1, 'the dialog overflows the page')

        await dialog.getByRole('button', { name: 'Remind me tomorrow' }).click()
        await page.waitForFunction(() => document.cookie.includes('token_fix_snoozed=1'))
    })
}

test('a snoozed pilot is not asked again', async ({ visit }) => {
    const { page } = await visit('member', '/fleets/upcoming/', { expect_status: 200 })
    assert.equal(await page.locator('#token-fix').count(), 0)
})
