// A plain ActionMenu's arrow stays beside its label, however short (a pilot
// called "Bear" on an opened fit). Needs a real browser: jsdom has no layout.
// Data: the LP desk's seeded orders, in _lp_purchases.py.

import { assert, test } from '../harness.mjs'

test('a short menu label keeps its arrow beside it', async ({ visit }) => {
    const { page } = await visit('admin', '/industry/loyalty/desk/', { expect_status: 200 })
    const trigger = await page.locator('.action-menu > button[data-appearance="plain"]:has(.action-menu__label)').filter({ hasText: 'Actions', visible: true }).first().elementHandle()
    for (const label of ['Bear', 'Al', 'A long pilot name']) {
        const boxes = await trigger.evaluate((button, text) => {
            const span = button.querySelector('.action-menu__label')
            span.textContent = text
            const [words, arrow] = [span, button.querySelector('svg')].map((part) => part.getBoundingClientRect())
            return { same_line: arrow.top < words.bottom && arrow.bottom > words.top, after: arrow.left >= words.right }
        }, label)
        assert.deepEqual(boxes, { same_line: true, after: true }, label)
    }
})
