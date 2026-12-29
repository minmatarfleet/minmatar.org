// Freight, price adjustment and profit in the industry planner (#3531). The
// seeded stack has no prices or blueprints, so the plan itself is stubbed
// (backend/industry/tests/test_planner_endpoints.py covers its numbers); this
// checks what the page asks for and how it shows the answer.

import { assert, test } from '../harness.mjs'

const PLANNER = '/industry/orders/planner/?order_id=3531&item_id=3531'

function plan(asked) {
    const freight_mode = !asked.include_freight ? 'off' : asked.freight_isk === undefined ? 'alliance_route' : 'fixed'
    const freight_isk = { off: 0, alliance_route: 2_000_000, fixed: asked.freight_isk }[freight_mode]
    const total = 8_000_000 + freight_isk
    const row = (side, price) => {
        const unit = price * (1 + (asked.price_adjust_percent ?? 0) / 100)
        const profit = unit * 10 - total
        return { side, jita_price_isk: price, unit_price_isk: unit, revenue_isk: unit * 10, profit_isk: profit, margin_percent: profit / (unit * 10) * 100 }
    }
    return {
        jobs: [],
        step_savings: [],
        materials_tsv: 'Tritanium\t100',
        profit: [row('sell', 1_200_000), row('split', 1_000_000), { side: 'buy', jita_price_isk: null, unit_price_isk: null, revenue_isk: null, profit_isk: null, margin_percent: null }],
        cost_breakdown: {
            materials_jita_sell_isk: 7_000_000, total_job_costs_isk: 1_000_000, taxes_isk: 0, invention_isk: 0,
            freight_isk, freight_mode, freight_volume_m3: 4000, freight_route_id: freight_mode === 'alliance_route' ? 1 : null,
            grand_total_isk: total, line_items: [], warnings: [],
        },
    }
}

for (const width of ['desktop', 'phone']) {
    test(`the planner shows profit at Jita prices and replans for freight and price @${width}`, async ({ visit, allow }) => {
        // The page plans once on load, before the stub, and the seeded stack has no ESI.
        allow(/planner\/(facilities|plans)|Failed to load resource/)
        const { page } = await visit('member', PLANNER, { width, expect_status: 200 })
        const asked = []
        await page.route('**/api/industry/planner/plans', (route) => {
            asked.push(route.request().postDataJSON())
            return route.fulfill({ json: plan(asked.at(-1)) })
        })
        const profit = (side) => page.locator(`[data-profit="${side}"]`)
        const shows = (side, text) => page.waitForFunction(
            ([selector, wanted]) => document.querySelector(selector)?.textContent.includes(wanted),
            [`[data-profit="${side}"]`, text],
        )

        // 12M of Rifters against 8M of costs and 2M of alliance freight.
        await page.locator('#planner-price-adjust').fill('0')
        await shows('sell', '16.7%')
        assert.match(await profit('sell').getAttribute('class'), /planner-saving--gain/)
        await shows('split', '0.0%')
        await shows('buy', 'No Jita price')

        await page.locator('#planner-own-freight').fill('5000000')
        await shows('split', '−30.0%')
        assert.equal(asked.at(-1).freight_isk, 5_000_000)
        assert.match(await profit('split').getAttribute('class'), /planner-saving--loss/)

        await page.getByText('Include freight', { exact: true }).click()
        await shows('sell', '33.3%')
        assert.equal(asked.at(-1).include_freight, false)
        assert.equal(await page.locator('#planner-own-freight').isVisible(), false)
        await page.getByText('Left out', { exact: true }).waitFor()

        await page.locator('#planner-price-adjust').fill('-5')
        await shows('sell', '29.8%')
        assert.equal(asked.at(-1).price_adjust_percent, -5)

        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
    })
}

test('a structure with several scanned rigs lists each of them', async ({ visit, allow }) => {
    allow(/planner\/(facilities|plans)|Failed to load resource/)
    const { page } = await visit('member', PLANNER, { expect_status: 200 })
    // Scanned rigs carry no type id, so every one of them says 0.
    const rig = (name) => ({ name, type_id: 0, job_class: null, tier: 'T1', effects: [] })
    await page.route('**/api/industry/planner/facilities/*', async (route) => {
        const response = await route.fetch()
        const facility = await response.json()
        facility.structures = [{
            role: 'reaction', name: 'E2E Refinery', kind: 'tatara', type_id: 35836, location_id: 1035000000003,
            fitting_scanned_at: null, effects: [], rigs: [rig('Reprocessing Monitor'), rig('Reactor Efficiency')],
        }]
        return route.fulfill({ response, json: facility })
    })
    await page.reload()
    const names = page.locator('.planner-fitting-rigs .planner-fitting-piece small')
    await names.getByText('Reactor Efficiency').waitFor()
    assert.deepEqual(await names.allTextContents(), ['Reprocessing Monitor', 'Reactor Efficiency'])
})
