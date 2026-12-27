// The "Your tokens need updating" dialog: the seeded member's main has a token
// level but no token, so the site can't read it and the dialog opens on any page.

import { assert, test } from '../harness.mjs'

for (const width of ['desktop', 'phone']) {
    test(`member with an expired main sees the token dialog @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/fleets/upcoming/', { width, expect_status: 200, token_fix: true })
        const dialog = page.locator('.persistent-modal .token-fix')
        await dialog.waitFor({ timeout: 15_000 })
        // On a phone the heading is in the drawer's bar, beside the X.
        await page.locator('.persistent-modal .dialog').getByRole('heading', { name: 'Your tokens need updating' }).waitFor()
        const text = await dialog.innerText()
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

// A pilot with many characters: the seed has one, so the row is copied in the page.
// The dialog keeps its height and stays on screen, the list scrolls between the
// heading and the button, and nothing touches the dialog's edges.
for (const width of ['desktop', 'phone']) {
    test(`a long token list scrolls inside a fixed-size dialog @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/fleets/upcoming/', { width, expect_status: 200, token_fix: true })
        const dialog = page.locator('.persistent-modal .token-fix')
        await dialog.waitFor({ timeout: 15_000 })
        const before = await dialog.boundingBox()
        await page.evaluate(() => {
            const list = document.querySelector('.persistent-modal .token-fix__list')
            const row = list.querySelector('li')
            for (let i = 0; i < 12; i++) list.appendChild(row.cloneNode(true))
        })
        const box = await dialog.boundingBox()
        const viewport = page.viewportSize()
        assert.equal(Math.round(box.height), Math.round(before.height), 'the dialog grew with the list')
        assert.ok(box.y >= 0 && box.y + box.height <= viewport.height + 1, 'the dialog runs off the screen')

        const later = dialog.getByRole('button', { name: 'Remind me tomorrow' })
        const later_box = await later.boundingBox()
        assert.ok(later_box.y + later_box.height <= box.y + box.height + 1, 'Remind me tomorrow is out of view')

        const scrolls = await dialog.locator('.token-fix__body').evaluate((body) => body.scrollHeight > body.clientHeight)
        assert.ok(scrolls, 'the list does not scroll')

        const portrait = await dialog.locator('.token-fix__portrait').first().boundingBox()
        const fix = await dialog.getByRole('link', { name: 'Fix Member Pilot' }).first().boundingBox()
        const edge = await page.locator('.persistent-modal .dialog').boundingBox()
        assert.ok(portrait.x - edge.x >= 12, `the portrait sits ${portrait.x - edge.x}px from the dialog's left edge`)
        assert.ok(edge.x + edge.width - (fix.x + fix.width) >= 12, 'the Fix button touches the dialog\'s right edge')
    })
}
