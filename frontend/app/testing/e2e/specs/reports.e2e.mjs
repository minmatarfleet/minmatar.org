// The monthly reports (Amamake market, Warzone) on a desktop. Their phone
// layout is in phone_page_previews.e2e.mjs.

import { assert, test } from '../harness.mjs'

test('Amamake market: the economic report has no warzone versus switch', async ({ visit }) => {
    const { page } = await visit('anonymous', '/amamake-market/yc128-11/', { expect_status: 200 })
    assert.equal(await page.locator('.zone-swap').count(), 0)
})

// Each scoreboard stat row reads home value | label | away value. The away
// value is pinned to the right edge whichever militias the issue covers: when
// that depended on the Amarr class, the Caldari numbers sat left-aligned in
// their column, right beside the label.
for (const slug of ['yc128-10', 'gallente-caldari-yc128-10']) {
    test(`Warzone ${slug}: the away side of the scoreboard is right-aligned`, async ({ visit }) => {
        const { page } = await visit('anonymous', `/warzone/${slug}/`, { expect_status: 200 })
        const row = await page.locator('.wz-compare__row').first().evaluate((row) => {
            const [home, , away] = [...row.children]
            const box = row.getBoundingClientRect()
            const away_text = document.createRange()
            away_text.selectNodeContents(away)
            return {
                home: getComputedStyle(home).textAlign,
                away: getComputedStyle(away).textAlign,
                gap_right: Math.round(box.right - away_text.getBoundingClientRect().right),
            }
        })
        assert.equal(row.home, 'left')
        assert.equal(row.away, 'right')
        assert.ok(row.gap_right < 4, `the away value ends at the row's right edge: ${JSON.stringify(row)}`)
        const away_side = await page.locator('.wz-versus__side').last().evaluate((side) => getComputedStyle(side).flexDirection)
        assert.equal(away_side, 'row-reverse')
    })
}
