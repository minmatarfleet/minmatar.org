// The picture behind a page (#4177): as wide as the page, with a loop on two menu pages.

import { assert, test } from '../harness.mjs'

const art_of = (page) => page.locator('.viewport-cover__art')
const loop_of = (page) => page.locator('.viewport-cover video')
const animation_of = (page) => art_of(page).evaluate((art) => getComputedStyle(art).animationName)

for (const [width, height] of [['desktop', 656], ['phone', 384]]) {
    test(`a cover is as wide as the page @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/fleets/', { width, expect_status: 200 })
        const frame = await page.locator('.viewport-cover__frame').evaluate((node) => [node.offsetWidth, node.offsetHeight, node.offsetLeft])
        const screen = page.viewportSize()
        assert.deepEqual(frame, [screen.width, height, 0])
    })
}

for (const path of ['/market/', '/alliance/']) {
    test(`${path} plays its loop on a large screen`, async ({ visit }) => {
        const { page } = await visit('member', path, { expect_status: 200, cover_drift: true })
        await page.locator('.viewport-cover__loop--playing').waitFor()
        assert.match(await loop_of(page).getAttribute('src'), /-loop\.webm$/)
        assert.equal(await animation_of(page), 'cover-drift')
    })

    test(`${path} shows a still picture on a phone`, async ({ visit }) => {
        const { page } = await visit('member', path, { width: 'phone', expect_status: 200, cover_drift: true })
        await page.locator('.viewport-cover img').waitFor()
        assert.equal(await loop_of(page).getAttribute('src'), null)
        assert.equal(await animation_of(page), 'none')
    })
}

test('nothing moves for a pilot who asked for reduced motion', async ({ visit }) => {
    const { page } = await visit('member', '/market/', { expect_status: 200, cover_drift: true })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.reload()
    await page.locator('.viewport-cover img').waitFor()
    assert.equal(await loop_of(page).getAttribute('src'), null)
    assert.equal(await animation_of(page), 'none')

    const card = page.locator('.landing-card').first()
    await card.hover()
    assert.equal(await card.locator('img').evaluate((picture) => getComputedStyle(picture).transform), 'none')
})

test('a menu card grows its picture under the pointer', async ({ visit }) => {
    const { page } = await visit('member', '/ships/', { expect_status: 200 })
    const card = page.locator('.landing-card').first()
    const width = () => card.locator('img').evaluate((picture) => picture.getBoundingClientRect().width)
    const before = await width()
    await card.hover()
    await page.waitForFunction((start) => document.querySelector('.landing-card img').getBoundingClientRect().width > start * 1.05, before)
})

for (const width of ['desktop', 'phone']) {
    test(`the grey button beside a title hides the cover behind it @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', '/fleets/', { width, expect_status: 200 })
        const button = page.locator('[data-page-heading-buttons] .button[data-variant="secondary"]').first()
        await button.waitFor()
        const alpha = await button.evaluate((node) => {
            const canvas = document.createElement('canvas').getContext('2d')
            canvas.fillStyle = getComputedStyle(node).backgroundColor
            canvas.fillRect(0, 0, 1, 1)
            return canvas.getImageData(0, 0, 1, 1).data[3]
        })
        assert.equal(alpha, 255, 'the fill is see-through')
    })
}
