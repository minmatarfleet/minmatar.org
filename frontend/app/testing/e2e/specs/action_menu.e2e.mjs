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

test('the first press of a two-step item focuses its confirm, and Escape cancels it', async ({ visit }) => {
    const { page } = await visit('admin', '/industry/loyalty/desk/', { expect_status: 200 })
    const trigger = page.locator('.action-menu > button').filter({ hasText: 'Actions', visible: true }).first()
    const first_step = page.locator('.action-menu-item__confirm > button:not(.is-confirm)').filter({ visible: true }).first()
    const confirm = page.locator('.action-menu-item.is-confirm').filter({ visible: true })

    await trigger.click()
    await first_step.waitFor()
    // A busy page draws its frames late: the button is shown well after Alpine's $nextTick, every time.
    await page.evaluate(() => {
        const draw = window.requestAnimationFrame.bind(window)
        window.requestAnimationFrame = (callback) => setTimeout(() => draw(callback), 100)
    })
    await first_step.click()
    await confirm.waitFor()
    // Two frames on, the first step is hidden too: focus is on the confirm button or lost to the page.
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
    assert.ok(await confirm.evaluate((button) => button === document.activeElement), 'the confirm button has focus')

    await page.keyboard.press('Escape')
    await confirm.waitFor({ state: 'hidden' })

    // Opened again, it starts from the first step.
    await trigger.click()
    await first_step.waitFor()
    assert.equal(await confirm.count(), 0)
})
