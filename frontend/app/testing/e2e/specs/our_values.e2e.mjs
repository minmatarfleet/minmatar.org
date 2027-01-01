// Our values (#4029, docs/design/our-values/): seven cards with Sneak, on the
// page and in the pop-up, which both render components/blocks/AllianceValues.astro.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/values/'
const PROGRESS_KEY = 'alliance/values'

/** The cards inside `root`: their place, their picture and whether anything spills out. */
const measure = (root) => root.locator('.value-card').evaluateAll((cards) => cards.map((card) => {
    const box = card.getBoundingClientRect()
    const picture = card.querySelector('img')
    const drawn = picture.getBoundingClientRect()
    const text = card.querySelector('.value-card__text').getBoundingClientRect()
    const beside = drawn.left >= text.right - 1
    return {
        title: card.querySelector('h2').innerText.replace(/\s+/g, ' ').toLowerCase(),
        left: Math.round(box.left),
        top: Math.round(box.top),
        width: Math.round(box.width),
        ground: getComputedStyle(card).backgroundColor,
        loaded: picture.naturalWidth > 0,
        on_the_edge: Math.abs(drawn.bottom - box.bottom) <= 1,
        inside: drawn.left >= box.left && drawn.right <= box.right && drawn.top >= box.top - 1 && text.bottom <= box.bottom + 1,
        clear_of_text: beside || drawn.top >= text.bottom - 1,
    }
}))

const rows_of = (cards) => [...new Set(cards.map((card) => card.top))].map((top) => cards.filter((card) => card.top === top).length)

function check_cards(cards, rows) {
    assert.deepEqual(cards.map((card) => card.title), [
        'we like the game', 'we respect everyone', 'we support ourselves', 'we support each other',
        'we keep it cool', 'we adapt fast', 'we create content',
    ])
    assert.deepEqual(rows_of(cards), rows)
    for (const [index, card] of cards.entries()) {
        assert.ok(card.loaded, `${card.title}: the drawing didn't load`)
        assert.ok(card.on_the_edge, `${card.title}: Sneak doesn't stand on the card's edge`)
        assert.ok(card.inside, `${card.title}: something is outside the card`)
        assert.ok(card.clear_of_text, `${card.title}: the drawing covers the text`)
        assert.equal(card.ground, cards[index % 2].ground, `${card.title}: the grounds don't alternate`)
    }
    assert.notEqual(cards[0].ground, cards[1].ground)
}

const no_sideways_scroll = async (page) => {
    const [page_width, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(page_width <= screen, `the page is ${page_width}px wide on a ${screen}px screen`)
}

async function open_viewer(page) {
    await page.evaluate((path) => window.dispatchEvent(new CustomEvent('content-viewer-open', {
        detail: { title: 'Our values', href: path },
    })), PATH)
    await page.evaluate(() => { window.htmx.ajax('GET', '/partials/content_viewer_component/?source=values&id=', { target: '#content-viewer-body', swap: 'innerHTML' }) })
    const viewer = page.locator('dialog.content-viewer')
    await viewer.locator('.value-card').first().waitFor()
    await page.waitForLoadState('networkidle')
    return viewer
}

test('Our values: one wide card, then three across @desktop', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    await page.setViewportSize({ width: 1440, height: 900 })
    check_cards(await measure(page), [1, 3, 3])
    assert.equal((await measure(page))[0].width, 1152)

    // The rules and the closing line, and no reading percentage.
    await page.getByRole('heading', { name: "We don't tolerate" }).waitFor()
    assert.equal(await page.locator('main li').filter({ hasText: /offensive behaviour|against our own|one-way ticket out/ }).count(), 3)
    await page.getByText("Don't just bring a ship to grid, bring class.").waitFor()
    assert.equal(await page.getByText('Read:').filter({ visible: true }).count(), 0)

    // The hidden link.
    assert.equal(await page.getByRole('link', { name: 'cool', exact: true }).getAttribute('href'), 'https://www.youtube.com/watch?v=0-iRW1SjKTc')
    await no_sideways_scroll(page)
})

test('Our values: two across between a phone and a desktop @desktop', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    for (const [width, rows] of [[1000, [1, 2, 2, 2]], [768, [1, 2, 2, 2]], [700, [1, 1, 1, 1, 1, 1, 1]]]) {
        await page.setViewportSize({ width, height: 900 })
        check_cards(await measure(page), rows)
        await no_sideways_scroll(page)
    }
})

test('Our values: the text is dark on the orange cards in colour-blind mode @desktop', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    const text = page.locator('#we-keep-it-cool .value-card__line')
    const colour = () => text.evaluate((node) => getComputedStyle(node).color)
    assert.equal(await colour(), 'rgb(255, 255, 255)')
    await page.evaluate(() => document.body.classList.add('color-blind-mode'))
    assert.equal(await colour(), 'rgb(13, 13, 13)')
})

test('Our values: one card a row, the drawing beside the text @phone', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { width: 'phone', expect_status: 200 })
    for (const width of [390, 320]) {
        await page.setViewportSize({ width, height: 844 })
        const cards = await measure(page)
        check_cards(cards, [1, 1, 1, 1, 1, 1, 1])
        assert.equal(cards[0].left, 16)
        assert.equal(cards[0].width, width - 32)
        await no_sideways_scroll(page)
    }
})

test('Our values: what was read is still kept @desktop', async ({ visit }) => {
    const { page } = await visit('anonymous', PATH, { expect_status: 200 })
    for (const id of ['we-like-the-game', 'we-create-content', 'we-dont-tolerate']) {
        await page.locator(`#${id}`).evaluate((section) => section.scrollIntoView({ block: 'center' }))
        await page.waitForFunction(([key, section]) => Object.values(localStorage)
            .some((value) => value.includes(key) && value.includes(section)), [PROGRESS_KEY, id], { timeout: 10_000 })
    }
})

test('Our values in the pop-up: two across @desktop', async ({ visit }) => {
    const { page } = await visit('anonymous', '/', { expect_status: 200 })
    const viewer = await open_viewer(page)
    check_cards(await measure(viewer), [1, 2, 2, 2])

    // The drawings are decoration: clicking one doesn't open the zoom.
    await viewer.locator('.value-card').first().click({ position: { x: 700, y: 200 } })
    assert.equal(await page.locator('.content-viewer__zoom').isVisible(), false)
})

test('Our values in the pop-up: one card a row in the drawer @phone', async ({ visit }) => {
    const { page } = await visit('anonymous', '/', { width: 'phone', expect_status: 200 })
    const viewer = await open_viewer(page)
    const cards = await measure(viewer)
    check_cards(cards, [1, 1, 1, 1, 1, 1, 1])
    assert.equal(cards[0].width, 358)
})
