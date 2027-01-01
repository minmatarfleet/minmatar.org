// Column headings look the same on every table (#4135): muted sentence-case text over a line, white on the sorted column.

import { assert, test } from '../harness.mjs'

const MUTED = 'rgba(255, 255, 255, 0.5)'
const WHITE = 'rgb(255, 255, 255)'

// One page for each way the site draws a table.
const PAGES = [
    { what: 'a plain table', path: '/brand/', phone: true },
    { what: 'a report', path: '/universe/affiliations/alliance/99000901/#capitals', phone: true },
    { what: 'an Admin list', path: '/universe/timers/manage/', sorted: true, phone: true },
    { what: 'a corporation\'s members', path: '/alliance/corporations/megacorp/#members', sorted: true, phone: true },
    { what: 'a grid of contracts', path: '/market/freight/contracts/' },
    { what: 'a list of assets', path: '/assets/', phone: true },
    { what: 'a grid that sorts', path: '/industry/products/', sorted: true, phone: true },
    { what: 'a written guide', path: '/learning/guides/faction-warfare-plexing/', phone: true },
    { what: 'a capital guide', path: '/learning/guides/carrier-guide/' },
    { what: 'a ship guide\'s match-ups', path: '/learning/guides/navy-frigate-guide/' },
    { what: 'the build planner', path: '/industry/planner/?type_id=24702&location=amamake', phone: true },
]

/** The look of each heading on screen, from its sort button when it has one. */
async function heading_looks(page) {
    const selector = 'thead th, [role="columnheader"]'
    const first = page.locator(selector).filter({ visible: true }).first()
    await first.waitFor()
    await first.scrollIntoViewIfNeeded()
    return page.locator(selector).evaluateAll((headings) => headings
        .filter((heading) => heading.offsetParent && heading.innerText.trim() && !heading.querySelector(':scope > .visually-hidden:only-child'))
        .map((heading) => {
            const style = getComputedStyle(heading.querySelector('button') ?? heading)
            const row = heading.closest('.data-grid-head')
            const box = getComputedStyle(row ?? heading)
            return {
                text: heading.innerText.trim(),
                sorted: ['ascending', 'descending'].includes(heading.getAttribute('aria-sort')),
                color: style.color,
                look: [style.fontSize, style.fontWeight, style.textTransform, style.letterSpacing, style.fontFamily.includes('Montserrat')].join(' '),
                top: box.borderTopWidth,
                line: box.borderBottomWidth,
            }
        }))
}

for (const { what, path, sorted, phone } of PAGES) {
    for (const width of phone ? ['desktop', 'phone'] : ['desktop']) {
        test(`${what} has the site's column headings @${width}`, async ({ visit }) => {
            const { page } = await visit('admin', path, { width, expect_status: 200 })
            const headings = await heading_looks(page)
            assert.ok(headings.length > 0)
            for (const heading of headings) {
                assert.equal(heading.look, '15px 600 none normal true', `${heading.text}: ${heading.look}`)
                assert.equal(heading.color, heading.sorted ? WHITE : MUTED, heading.text)
                assert.equal(heading.top, '0px', heading.text)
                assert.equal(heading.line, '1px', heading.text)
            }
            if (sorted && width === 'desktop') assert.ok(headings.some((heading) => heading.sorted), 'no sorted column')
        })
    }
}
