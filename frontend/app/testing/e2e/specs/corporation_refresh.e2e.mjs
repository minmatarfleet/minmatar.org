// The corporation Settings tab's ESI refresh section (#3013), as the seeded
// admin, who is CEO of the member corporation (MegaCorp, 23456).

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/corporations/megacorp/?section=refresh#settings'

for (const width of ['desktop', 'phone']) {
    test(`CEO sees when ESI last read the corporation @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const section = page.locator('#corporation-refresh')
        await section.waitFor()
        const text = await section.innerText()
        assert.match(text, /Last read from ESI/)
        assert.match(text, /Not read from ESI yet\./)
        const box = await section.boundingBox()
        const viewport = page.viewportSize()
        assert.ok(box && box.x + box.width <= viewport.width + 1, 'the section overflows the page')
    })
}

// Clicking Refresh now isn't tested here: the e2e backend runs Celery inline
// with the network blocked, so the queued refresh (update_corporation) would call ESI
// inside the request. The queued line is covered by
// testing/pages/corporation_refresh_component.test.ts.
