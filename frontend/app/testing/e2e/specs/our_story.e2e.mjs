// Our story (#4024): its front page, and chapters that start with the story. On phones a chapter shows one part at a time.

import { assert, test } from '../harness.mjs'

const FRONT = '/alliance/story/'
const heading = (page, name) => page.getByRole('heading', { name, exact: true })
const link = (page, name) => page.getByRole('link', { name, exact: true }).filter({ visible: true })
const bar = (page) => page.getByRole('region', { name: 'Page actions' })

async function no_sideways_scroll(page) {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

async function shoot(page, name) {
    if (!process.env.E2E_SHOTS) return
    // The covers load as they come into view.
    await page.evaluate(async () => {
        document.querySelectorAll('img[loading=lazy]').forEach((img) => { img.loading = 'eager' })
        await Promise.all([...document.images].map((img) => img.decode().catch(() => {})))
    })
    await page.screenshot({ path: `${process.env.E2E_SHOTS}/story-${name}.png`, fullPage: true })
}

for (const width of ['desktop', 'phone']) {
    test(`the front page has a cover for every chapter and one Start reading @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', FRONT, { width, expect_status: 200 })
        await heading(page, 'The Auga Era').waitFor()
        for (const name of ['1 Rat Genesis', '4 The Providence War', '9 Dronelands']) assert.equal(await page.getByRole('link', { name }).count(), 1, name)
        assert.equal(await page.locator('.story-era__cover').count(), 9)
        await heading(page, 'Be in the next chapter').waitFor()
        await no_sideways_scroll(page)
        await shoot(page, `front-${width}`)

        assert.equal(await link(page, 'Start reading').count(), 1)
        await link(page, 'Start reading').click()
        await page.waitForURL(/\/alliance\/story\/rat-genesis\/$/)
        await heading(page, 'Rat Genesis').waitFor()
    })
}

test('a visitor who has started goes on where they stopped', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/story/providence-war/', { width: 'desktop' })
    await page.waitForFunction(() => localStorage.getItem('minmatar.page_progress.v1')?.includes('providence-war-'))
    await page.goto(new URL(FRONT, page.url()).href)
    await link(page, 'Continue chapter 4').click()
    await page.waitForURL(/\/alliance\/story\/providence-war\/$/)
})

test('a pilot who has started goes on where they stopped, and is not asked to join', async ({ visit }) => {
    const { page } = await visit('member', '/alliance/story/sosala/', { width: 'desktop' })
    await page.waitForResponse((response) => /sections\/sosala-.*\/read$/.test(response.url()) && response.ok())
    await page.goto(new URL(FRONT, page.url()).href)
    await link(page, 'Continue chapter 5').waitFor()
    assert.equal(await heading(page, 'Be in the next chapter').count(), 0)
})

test('a chapter opens on the story, with its parts beside it, and ends with the next one @desktop', async ({ visit }) => {
    const { page } = await visit('member', '/alliance/story/the-waifu-wars/', { width: 'desktop', expect_status: 200 })
    await page.getByText('Chapter 7, June to August YC127').waitFor()
    const first = await page.locator('.chronicle__paragraph').first().boundingBox()
    assert.ok(first.y < page.viewportSize().height, `the story starts ${first.y}px down`)

    const parts = page.getByRole('navigation', { name: 'Parts' })
    await parts.getByRole('link', { name: 'The Accords' }).click()
    await page.waitForFunction(() => document.querySelector('.rat-chronicle__part-link[aria-current]')?.textContent === 'The Accords')
    assert.equal(await bar(page).isVisible(), false)

    await page.getByRole('link', { name: 'Waifu Wars E01: Invasion at Aldodan' }).getByRole('img').waitFor()
    await no_sideways_scroll(page)
    await shoot(page, 'chapter-desktop')
    await link(page, 'Read chapter 8').click()
    await page.waitForURL(/\/letting-them-go\/$/)
})

test('a chapter shows one part at a time, and the bar turns them @phone', async ({ visit }) => {
    const { page } = await visit('member', '/alliance/story/the-siege-of-auga/', { width: 'phone', expect_status: 200 })
    const shown = () => page.locator('.rat-chronicle__part').filter({ visible: true })
    const count = await page.locator('.rat-chronicle__part').count()
    await bar(page).getByRole('button', { name: `Part 1 of ${count}` }).waitFor()
    assert.equal(await shown().count(), 1)
    assert.equal(await page.locator('.rat-chronicle__verse').isVisible(), true)
    assert.equal(await page.locator('.rat-chronicle__end').isVisible(), false)
    await no_sideways_scroll(page)
    await shoot(page, 'part-1-phone')

    await page.evaluate(() => window.scrollTo(0, 900))
    await bar(page).getByRole('link', { name: 'Next part' }).click()
    await bar(page).getByRole('button', { name: `Part 2 of ${count}` }).waitFor()
    await page.waitForFunction(() => window.scrollY === 0)
    assert.equal(await shown().count(), 1)
    assert.equal(await page.locator('.rat-chronicle__verse').isVisible(), false)

    // The address keeps the place.
    await page.reload()
    await bar(page).getByRole('button', { name: `Part 2 of ${count}` }).click()
    const drawer = page.getByRole('dialog').filter({ visible: true })
    await drawer.getByRole('link', { name: 'All chapters' }).waitFor()
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/story-parts-phone.png` })
    await drawer.getByRole('button').filter({ hasText: new RegExp(`^\\s*${count}\\s`) }).click()

    await bar(page).getByRole('button', { name: `Part ${count} of ${count}` }).waitFor()
    await bar(page).getByRole('link', { name: 'Next part' }).waitFor({ state: 'hidden' })
    assert.equal(await page.locator('.rat-chronicle__end').isVisible(), true)
    await no_sideways_scroll(page)
    await shoot(page, 'end-phone')
    await bar(page).getByRole('link', { name: 'Read chapter 3' }).click()
    await page.waitForURL(/\/amarr-collapses\/$/)
})

test('the last chapter ends with an invitation for visitors, and no next chapter @phone', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/story/dronelands/', { width: 'phone' })
    const count = await page.locator('.rat-chronicle__part').count()
    for (let part = 1; part < count; part++) await bar(page).getByRole('link', { name: 'Next part' }).click()
    await heading(page, 'Be in the next chapter').waitFor()
    // Alpine hides it a moment after the part turns.
    await bar(page).getByRole('link').filter({ visible: true }).waitFor({ state: 'hidden' })
    await shoot(page, 'last-phone')
})

test('an old address moves to its chapter, and an unknown one to the front page', async ({ visit }) => {
    const { page } = await visit('anonymous', '/alliance/story/chapter-9/', { width: 'desktop' })
    assert.match(page.url(), /\/alliance\/story\/the-waifu-wars\/$/)
    await page.goto(new URL('/alliance/story/nothing-here/', page.url()).href)
    assert.match(page.url(), /\/alliance\/story\/$/)
})

for (const width of ['desktop', 'phone']) {
    test(`a chapter linked from something open in the viewer opens there, whole @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/newsletter/yc128-10/', { width })
        // What a click on a chapter's link inside the viewer does.
        await page.waitForFunction(() => window.htmx && window.Alpine && document.getElementById('content-viewer-body'))
        await page.evaluate(() => {
            window.dispatchEvent(new CustomEvent('content-viewer-open', { detail: { title: '', href: '/alliance/story/providence-war/' } }))
            window.htmx.ajax('GET', '/partials/content_viewer_component/?path=/alliance/story/providence-war/', { target: '#content-viewer-body', swap: 'innerHTML' })
        })
        const viewer = page.locator('#content-viewer-body')
        await viewer.getByText('Chapter 4, January to April YC126').waitFor()
        assert.ok(await viewer.locator('.rat-chronicle__part').filter({ visible: true }).count() >= 4)
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/story-viewer-${width}.png` })
        await viewer.getByRole('link', { name: 'Read chapter 5' }).click()
        await viewer.getByText('Chapter 5, May YC126 to March YC127').waitFor()
    })
}
