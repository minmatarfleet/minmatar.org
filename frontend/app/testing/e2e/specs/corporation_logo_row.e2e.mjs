// The logo row of Our corporations (#3760): it jumps between the slides, and on
// a corporation's page it links to the others. MegaCorp (23456) and the
// associates are always in the seeded data.

import { assert, test } from '../harness.mjs'

const LIST = '/alliance/corporations/'
const PAGE = '/alliance/corporations/megacorp/'

const row = (page) => page.getByRole('navigation', { name: 'Jump to a corporation' })
const heading = (page, name) => page.locator('.swiper-slide-active[data-hash]').getByRole('heading', { name })

async function no_sideways_scroll(page) {
    const { scroll, client } = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
    }))
    assert.ok(scroll <= client, `the page scrolls sideways: ${scroll} > ${client}`)
}

for (const width of ['desktop', 'phone'])
    test(`a logo jumps to its slide (${width})`, async ({ visit }) => {
        const { page } = await visit('member', LIST, { width, expect_status: 200 })
        await page.locator('.swiper-slide-active[data-hash]').waitFor()

        const associates = row(page).getByRole('button', { name: 'Associates' })
        await associates.click()
        await heading(page, 'Minmatar Fleet Associates').waitFor()
        await page.waitForURL(/#Minmatar_Fleet_Associates$/)
        assert.equal(await associates.getAttribute('aria-pressed'), 'true')

        const megacorp = row(page).getByRole('button', { name: 'MegaCorp' })
        await megacorp.click()
        await heading(page, 'MegaCorp').waitFor()
        assert.equal(await megacorp.getAttribute('aria-pressed'), 'true')
        assert.equal(await associates.getAttribute('aria-pressed'), 'false')
        await no_sideways_scroll(page)

        // On phones Learn more is under the row and follows the slide.
        await page.getByRole('link', { name: 'Learn more' }).filter({ visible: true }).click()
        await page.waitForURL(`**${PAGE}`)
    })

// #4064: a slide's words and buttons stop above the logos, and the Deployment
// Update has its own strip under them.
const WINDOWS = [[1280, 600], [1280, 700], [1024, 700], [1440, 900], [390, 844], [390, 667]]

function measure_slides() {
    const box = (element) => element.getBoundingClientRect()
    const row = box(document.querySelector('.corporation-logo-row'))
    const buttons = [...document.querySelectorAll('.dock .button')].filter((button) => button.checkVisibility())
    const tab = [...document.querySelectorAll('.deployment-update a')].find((link) => link.checkVisibility())
    return {
        logos: row.top,
        dock_end: Math.max(row.bottom, ...buttons.map((button) => box(button).bottom)),
        tab: tab && box(tab).top,
        window: window.innerHeight,
        page: document.documentElement.scrollHeight,
        slides: [...document.querySelectorAll('.corporation-slide')].map((slide) => {
            // The slides that aren't shown are laid out too, only invisible.
            const parts = [...slide.querySelectorAll('.words > *')].filter((part) => part.getClientRects().length > 0)
            const heading = slide.querySelector('h2')
            const links = [...slide.querySelectorAll('.learn-more .button')].filter((link) => link.getClientRects().length > 0)
            return {
                name: heading.textContent.trim(),
                start: Math.min(...parts.map((part) => box(part).top)),
                end: Math.max(...parts.map((part) => box(part).bottom)),
                name_lines: Math.round(box(heading).height / parseFloat(getComputedStyle(heading).lineHeight)),
                button_rows: new Set(links.map((link) => Math.round(box(link).top))).size,
                overflows: links.some((link) => box(link).right > box(slide).right + 1 || link.scrollWidth > link.clientWidth),
            }
        }),
    }
}

function check_slides(seen) {
    assert.ok(seen.slides.length >= 2, 'the seeded slides are there')
    for (const slide of seen.slides) {
        assert.ok(slide.end < seen.logos, `${slide.name} ends at ${slide.end}, the logos start at ${seen.logos}`)
        assert.ok(slide.start >= 0, `${slide.name} starts above the window, at ${slide.start}`)
        assert.ok(slide.name_lines <= 2, `${slide.name} takes ${slide.name_lines} lines`)
        assert.ok(slide.button_rows <= 1, `${slide.name} has its buttons on ${slide.button_rows} rows`)
        assert.ok(!slide.overflows, `${slide.name}'s buttons or their labels don't fit`)
    }
    assert.ok(seen.tab >= seen.dock_end, `the Deployment Update starts at ${seen.tab}, the logos and buttons end at ${seen.dock_end}`)
    assert.ok(seen.page <= seen.window, `the page scrolls: ${seen.page} > ${seen.window}`)
}

for (const [width, height] of WINDOWS)
    test(`every slide stops above the logos (${width} by ${height})`, async ({ visit }) => {
        const { page } = await visit('member', LIST, { width: width < 890 ? 'phone' : 'desktop', expect_status: 200 })
        await page.setViewportSize({ width, height })
        await page.reload({ waitUntil: 'networkidle' })
        await page.locator('.swiper-slide-active[data-hash]').waitFor()
        await page.locator('.deployment-update a').first().waitFor()

        // The buttons under the logos follow the slide, and the associates' one is the longest.
        for (const name of ['MegaCorp', 'Associates']) {
            await row(page).getByRole('button', { name }).click()
            await page.locator('.swiper-slide-active[data-hash]').filter({ hasText: name }).waitFor()
            await page.waitForTimeout(100)
            // The words slide in; the art goes on for longer and moves nothing.
            await page.evaluate(() => Promise.all([...document.querySelectorAll('.swiper-slide-active .words .animated')]
                .flatMap((part) => part.getAnimations()).map((animation) => animation.finished)))
            check_slides(await page.evaluate(measure_slides))
        }
    })

test('a slide shows the whole sentences that fit, of a headline from before the limit', async ({ visit }) => {
    const { page } = await visit('member', `${LIST}#MegaCorp`, { expect_status: 200 })
    await heading(page, 'MegaCorp').waitFor()
    const text = (await page.locator('.swiper-slide-active .words .text').textContent()).trim()
    assert.match(text, /^MegaCorp is a place .* see you succeed\.$/)
})

test('the arrows wrap around, and a shared link opens its slide', async ({ visit }) => {
    const { page } = await visit('anonymous', `${LIST}#Minmatar_Fleet_Associates`, { expect_status: 200 })
    await heading(page, 'Minmatar Fleet Associates').waitFor()
    await page.getByRole('button', { name: 'Next slide' }).click()
    assert.equal(await row(page).locator('[aria-pressed]').first().getAttribute('aria-pressed'), 'true')
    await page.getByRole('button', { name: 'Previous slide' }).click()
    await heading(page, 'Minmatar Fleet Associates').waitFor()
})

for (const width of ['desktop', 'phone'])
    test(`a corporation's page has the row, with itself marked (${width})`, async ({ visit }) => {
        const { page } = await visit('member', PAGE, { width, expect_status: 200 })
        const current = row(page).locator('[aria-current="page"]')
        assert.equal(await current.count(), 1)
        assert.match(await current.getAttribute('href'), /megacorp/)
        assert.ok(await current.isVisible())
        await no_sideways_scroll(page)
    })
