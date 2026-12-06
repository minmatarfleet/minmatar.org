// The monthly reports (Amamake market, Warzone) turn their board tables into
// cards on phones. Each card is a CSS grid laid out by the report's own styles;
// when those styles don't reach the rows, every cell lands in the same grid
// cell and the hull names, numbers and bars print over one another.

import { assert, test } from '../harness.mjs'

/** The first body row's grid and where each of its cells sits. */
const first_row = (page, table) =>
    page.locator(`${table} tbody tr`).first().evaluate((row) => {
        const style = getComputedStyle(row)
        return {
            areas: style.gridTemplateAreas,
            columns: style.gridTemplateColumns.split(' ').length,
            cells: [...row.children].map((cell) => {
                const box = cell.getBoundingClientRect()
                return { top: Math.round(box.top), left: Math.round(box.left) }
            }),
        }
    })

test('Amamake market: sold vs lost cards do not overlap on a phone', async ({ visit }) => {
    const { page } = await visit('anonymous', '/amamake-market/yc128-11/', { width: 'phone', expect_status: 200 })
    const row = await first_row(page, '.mk-table--hulls')
    assert.equal(row.areas, '"hull ratio" "sold sold" "lost lost"')
    const [hull, sold, lost, ratio] = row.cells
    assert.ok(sold.top > hull.top, `sold sits below the hull: ${JSON.stringify(row.cells)}`)
    assert.ok(lost.top > sold.top, `lost sits below sold: ${JSON.stringify(row.cells)}`)
    assert.ok(ratio.left > hull.left, `the ratio sits beside the hull: ${JSON.stringify(row.cells)}`)
})

test('Warzone: groups cards keep a narrow rank column on a phone', async ({ visit }) => {
    const { page } = await visit('anonymous', '/warzone/yc128-10/', { width: 'phone', expect_status: 200 })
    const row = await first_row(page, '.wz-table--groups')
    assert.equal(row.columns, 3)
    const [rank, group] = row.cells
    assert.ok(group.left - rank.left < 60, `the rank column is narrow: ${JSON.stringify(row.cells)}`)
})

test('Amamake market: the economic report has no warzone versus switch', async ({ visit }) => {
    const { page } = await visit('anonymous', '/amamake-market/yc128-11/', { expect_status: 200 })
    assert.equal(await page.locator('.zone-swap').count(), 0)
})
