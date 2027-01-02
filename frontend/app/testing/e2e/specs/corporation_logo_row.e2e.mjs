// The logo row of Our corporations (#3760): it jumps between the slides, and in
// the bottom bar of a corporation's page it links to the others, for a pilot
// who came from Our corporations. MegaCorp (23456) and the
// associates are always in the seeded data.

import { assert, test } from '../harness.mjs'

const LIST = '/alliance/corporations/'
const PAGE = '/alliance/corporations/megacorp/'

const row = (page) => page.getByRole('navigation', { name: 'Jump to a corporation' })
const switcher = (page) => page.locator('#page-bar').getByRole('navigation', { name: 'Jump to a corporation' })
const heading = (page, name) => page.locator('.swiper-slide-active[data-hash]').getByRole('heading', { name })

/** Opens a slide by its logo, after as many arrow presses as it takes to bring the logo on show. */
async function open_slide(page, name) {
    const logo = row(page).getByRole('button', { name })
    for (let presses = 0; presses < 30 && !(await logo.isVisible()); presses++) {
        await page.getByRole('button', { name: 'Next slide' }).click()
        await page.waitForTimeout(50)
    }
    await logo.click()
    return logo
}

/** The names of the logos on show, left to right, and which of them is open. */
const shown_logos = (page) => row(page).evaluate((nav) => {
    const logos = [...nav.querySelectorAll('.corporation-logo')].filter((logo) => logo.checkVisibility())
        .sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left)
    return { names: logos.map((logo) => logo.querySelector('img').alt), open: logos.findIndex((logo) => logo.matches('.is-selected')) }
})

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

        const associates = await open_slide(page, 'Associates')
        await heading(page, 'Minmatar Fleet Associates').waitFor()
        await page.waitForURL(/#Minmatar_Fleet_Associates$/)
        assert.equal(await associates.getAttribute('aria-pressed'), 'true')

        const megacorp = await open_slide(page, 'MegaCorp')
        await heading(page, 'MegaCorp').waitFor()
        assert.equal(await megacorp.getAttribute('aria-pressed'), 'true')
        await no_sideways_scroll(page)

        // On phones Learn more is under the row and follows the slide.
        await page.getByRole('link', { name: 'Learn more' }).filter({ visible: true }).click()
        await page.waitForURL(`**${PAGE}?browse=corporations`)
        await switcher(page).waitFor()
    })

// #4064: a slide's words and buttons stop above the logos, which end at the foot of the window.
const WINDOWS = [[1280, 600], [1280, 700], [1024, 700], [900, 700], [1440, 900], [390, 844], [390, 667]]

function measure_slides() {
    const box = (element) => element.getBoundingClientRect()
    const row = box(document.querySelector('.corporation-logo-row'))
    const buttons = [...document.querySelectorAll('.dock .button')].filter((button) => button.checkVisibility())
    return {
        logos: row.top,
        dock_end: Math.max(row.bottom, ...buttons.map((button) => box(button).bottom)),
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
    assert.ok(seen.window >= seen.dock_end && seen.window - seen.dock_end <= 24, `the logos and buttons end at ${seen.dock_end} of ${seen.window}`)
    assert.ok(seen.page <= seen.window, `the page scrolls: ${seen.page} > ${seen.window}`)
}

for (const [width, height] of WINDOWS)
    test(`every slide stops above the logos (${width} by ${height})`, async ({ visit }) => {
        const { page } = await visit('member', LIST, { width: width < 890 ? 'phone' : 'desktop', expect_status: 200 })
        await page.setViewportSize({ width, height })
        await page.reload({ waitUntil: 'networkidle' })
        await page.locator('.swiper-slide-active[data-hash]').waitFor()

        // The buttons under the logos follow the slide, and the associates' one is the longest.
        for (const name of ['MegaCorp', 'Associates']) {
            await open_slide(page, name)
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
    const before = await shown_logos(page)
    assert.equal(before.names[before.open], 'Associates')
    await page.getByRole('button', { name: 'Next slide' }).click()
    await page.waitForFunction(() => document.querySelector('.corporation-logo-row [role="status"]').textContent)
    const after = await shown_logos(page)
    // The one after the last is the first, and the arrow says its name.
    assert.equal(after.names[after.open], before.names[before.open + 1])
    assert.equal(await row(page).getByRole('status').textContent(), after.names[after.open])
    await page.getByRole('button', { name: 'Previous slide' }).click()
    await heading(page, 'Minmatar Fleet Associates').waitFor()
})

for (const width of ['desktop', 'phone'])
    test(`five logos stay on show with the open one in the middle (${width})`, async ({ visit }) => {
        const { page } = await visit('member', LIST, { width, expect_status: 200 })
        await page.locator('.swiper-slide-active[data-hash]').waitFor()
        const total = await row(page).locator('.corporation-logo').count()
        assert.ok(total >= 5, `the seeded data has only ${total} logos`)
        for (let press = 0; press <= total; press++) {
            const { names, open } = await shown_logos(page)
            assert.equal(names.length, 5)
            assert.equal(open, 2)
            await page.getByRole('button', { name: 'Next slide' }).click()
            await page.waitForFunction((name) => document.querySelector('.corporation-logo.is-selected img').alt === name, names[3])
        }
        // A pressed logo moves to the middle and keeps the focus, and Tab goes on to the one beside it.
        for (const position of [0, 4]) {
            const { names } = await shown_logos(page)
            await row(page).getByRole('button', { name: names[position], exact: true }).click()
            await page.waitForFunction((name) => document.querySelector('.corporation-logo.is-selected img').alt === name, names[position])
            const now = await shown_logos(page)
            assert.equal(now.names[2], names[position])
            assert.equal(await page.evaluate(() => document.activeElement.querySelector('img')?.alt), names[position])
            await page.keyboard.press('Tab')
            assert.equal(await page.evaluate(() => document.activeElement.querySelector('img')?.alt), now.names[3])
        }
    })

for (const width of ['desktop', 'phone'])
    test(`members can bring a corporation, and visitors only get the quiz (${width})`, async ({ visit }) => {
        const bring = (page) => page.getByRole('link', { name: 'Bring your corporation' })
        const quiz = (page) => page.getByRole('link', { name: 'Take the quiz' })
        // The slides again, after a failed load.
        const reloaded = async (page) => (await page.request.get(new URL('/partials/corporations_slider_component/', page.url()).href)).text()

        const visitor = await visit('anonymous', LIST, { width, expect_status: 200 })
        assert.equal(await quiz(visitor.page).count(), 1)
        assert.equal(await bring(visitor.page).count(), 0)
        const for_visitor = await reloaded(visitor.page)
        assert.match(for_visitor, /Take the quiz/)
        assert.doesNotMatch(for_visitor, /Bring your corporation/)

        const member = await visit('member', LIST, { width, expect_status: 200 })
        assert.equal(await quiz(member.page).count(), 1)
        assert.match(await bring(member.page).getAttribute('href'), /\/associates\/bring\/$/)
        assert.match(await reloaded(member.page), /Bring your corporation/)
    })

for (const width of ['desktop', 'phone'])
    test(`the switcher is in the bottom bar and stays while browsing (${width})`, async ({ visit }) => {
        const { page } = await visit('member', `${PAGE}?browse=corporations`, { width, expect_status: 200 })
        const current = switcher(page).locator('[aria-current="page"]')
        assert.match(await current.getAttribute('href'), /megacorp/)
        assert.ok(await current.isVisible())
        assert.equal(await row(page).count(), 1)
        await no_sideways_scroll(page)

        // Down the page it is still there, on the screen's edge with nothing between.
        await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
        const gap = await page.locator('#page-bar').evaluate((bar) => window.innerHeight - bar.getBoundingClientRect().bottom)
        assert.equal(Math.round(gap), 0)
        assert.ok(await current.isVisible())

        await switcher(page).getByRole('link', { name: 'Cinder Vanguard', exact: true }).click()
        await page.waitForURL('**/cinder-vanguard/?browse=corporations')
        assert.match(await switcher(page).locator('[aria-current="page"]').getAttribute('href'), /cinder-vanguard/)
    })

test('My corporation and a plain link have no switcher', async ({ visit }) => {
    const { page } = await visit('admin', `${PAGE}?browse=corporations`, { expect_status: 200 })
    await switcher(page).waitFor()
    await page.locator(`a[href="${PAGE}"]`).filter({ visible: true }).first().click()
    await page.waitForURL(`**${PAGE}`)
    await page.getByRole('heading', { level: 1, name: 'MegaCorp' }).waitFor()
    assert.equal(await row(page).count(), 0)
})

test('sharing the page while browsing leaves the switcher out of the link', async ({ visit }) => {
    const { page } = await visit('member', `${PAGE}?browse=corporations`, { expect_status: 200 })
    await page.evaluate(() => {
        navigator.clipboard.writeText = async (text) => { window.copied = text }
    })
    await page.getByRole('button', { name: 'Share this page' }).click()
    await page.waitForFunction(() => window.copied)
    assert.doesNotMatch(await page.evaluate(() => window.copied), /browse/)
})

for (const width of ['desktop', 'phone'])
    test(`ticked members take the bar over from the switcher (${width})`, async ({ visit }) => {
        const { page } = await visit('admin', `${PAGE}?browse=corporations#members`, { width, expect_status: 200 })
        await switcher(page).waitFor()
        const tick = page.locator('#corporation-panel-members .member .member-check').first()
        await tick.check()
        const bar = page.getByRole('region', { name: 'Page actions' })
        await bar.getByText('1 selected').waitFor()
        assert.equal(await switcher(page).isVisible(), false)
        await tick.uncheck()
        await switcher(page).waitFor()
        assert.equal(await bar.getByText('1 selected').isVisible(), false)
    })
