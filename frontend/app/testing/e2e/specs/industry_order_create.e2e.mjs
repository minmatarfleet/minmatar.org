// The order form at /industry/orders/create, as the admin (a superuser, who
// may submit orders). `?type_id=` seeds one line, so the quantity box shows.

import { assert, test } from '../harness.mjs'

const TYPE_ID = 587 // Rifter: any type id seeds a line, catalog or not.

const iso_days_from_now = (days) => {
    const date = new Date()
    date.setDate(date.getDate() + days)
    return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-')
}

for (const width of ['desktop', 'phone']) {
    test(`the quantity box shows the number typed into it @${width}`, async ({ visit, allow }) => {
        // The line's pricing partial has no price data for the type in the seeded stack.
        allow(/order_line_pricing|Failed to load resource/)
        const { page } = await visit('admin', `/industry/orders/create?type_id=${TYPE_ID}`, { width, expect_status: 200 })
        const qty = page.locator(`input[name="quantity_${TYPE_ID}"]`)
        await qty.waitFor()
        await qty.fill('123456')
        const room = await qty.evaluate((input) => ({
            overflow: input.scrollWidth - input.clientWidth,
            appearance: getComputedStyle(input).appearance,
            group: input.parentElement.getBoundingClientRect().width,
            box: input.getBoundingClientRect().width,
        }))
        assert.ok(room.overflow <= 0, `"123456" overflows the box by ${room.overflow}px`)
        assert.ok(room.box <= room.group + 0.5, 'the box spills out of its field')
        assert.equal(room.appearance, 'textfield')
    })

    test(`needed by takes any date from today and warns under 2 weeks @${width}`, async ({ visit, allow }) => {
        allow(/order_line_pricing|Failed to load resource/)
        const { page } = await visit('admin', '/industry/orders/create', { width, expect_status: 200 })
        const needed_by = page.locator('#needed_by')
        const warning = page.locator('[data-needed-by-soon]')

        assert.equal(await needed_by.getAttribute('min'), iso_days_from_now(0))
        assert.equal(await needed_by.inputValue(), iso_days_from_now(14))
        assert.equal(await warning.isVisible(), false)

        await needed_by.fill(iso_days_from_now(3))
        await warning.waitFor({ state: 'visible' })
        assert.match(await warning.innerText(), /Under 2 weeks away/)

        await needed_by.fill(iso_days_from_now(21))
        await warning.waitFor({ state: 'hidden' })
    })
}
