// Every guide's headings use the site's heading font at the approved sizes (#4130).

import { assert, test } from '../harness.mjs'

const PHONE = 390
// One guide per layout: markdown, capital class and ship guide panels. Fleet role guides already look like this.
const GUIDES = [
    { slug: 'bookmarks', title: '.guide-md-section__title' },
    { slug: 'faction-warfare-battlefields', title: '.guide-md-section__title' },
    { slug: 'capital-ship-basics', title: '.guide-md-section__title' },
    { slug: 'dreadnought-guide', title: '.cap-section__title' },
    { slug: 'navy-frigate-guide', title: '.ship-guide h2' },
]

async function read_headings(visit, slug, title, width) {
    const { page } = await visit('anonymous', `/learning/guides/${slug}/`, { width, expect_status: 200 })
    await page.evaluate(() => document.fonts.ready)
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/heading-${slug}-${width}.png` })
    return await page.evaluate((selector) => {
        const headings = [...document.querySelectorAll(selector)].filter((node) => node.checkVisibility())
        return {
            page_width: document.documentElement.scrollWidth,
            loaded: [...document.fonts].map((face) => face.family.replace(/["']/g, '')),
            headings: headings.map((node) => {
                const style = getComputedStyle(node)
                return {
                    text: node.textContent.trim(),
                    family: style.fontFamily.split(',')[0].replace(/["']/g, ''),
                    size: parseFloat(style.fontSize),
                    spacing: parseFloat(style.letterSpacing) / parseFloat(style.fontSize),
                    weight: style.fontWeight,
                    cut: node.scrollWidth > node.clientWidth + 1,
                }
            }),
        }
    }, title)
}

function check(slug, found, size) {
    assert.ok(found.headings.length > 0, `${slug} has no section headings`)
    assert.ok(!found.loaded.includes('Orbitron'), `${slug} still brings the old guide font`)
    for (const heading of found.headings) {
        const where = `${slug}: "${heading.text}"`
        assert.equal(heading.family, 'Norwester', `${where} is in ${heading.family}`)
        assert.equal(heading.weight, '400', `${where} has a made-up bold`)
        assert.ok(Math.abs(heading.size - size) <= 1, `${where} is ${heading.size}px, not about ${size}px`)
        assert.ok(Math.abs(heading.spacing - 0.04) < 0.005, `${where} is spaced ${heading.spacing}em`)
        assert.ok(!heading.cut, `${where} is wider than its box`)
    }
}

test('guide headings share one font and size on a desktop', async ({ visit }) => {
    for (const { slug, title } of GUIDES)
        check(slug, await read_headings(visit, slug, title, 'desktop'), 35.5)
})

test('guide headings share one font and size and fit a phone @phone', async ({ visit }) => {
    for (const { slug, title } of GUIDES) {
        const found = await read_headings(visit, slug, title, 'phone')
        check(slug, found, 26.7)
        assert.ok(found.page_width <= PHONE, `${slug} is ${found.page_width}px wide on a ${PHONE}px phone`)
    }
})
