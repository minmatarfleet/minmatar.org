// Modals on phones (#3987): every one is a drawer from the bottom edge
// (components/blocks/Dialog.astro, styles/components/_drawer.scss). Desktop
// keeps its dialog.

import { assert, test } from '../harness.mjs'

const PHONE = { width: 390, height: 844 }
const open_drawer = (page) => page.locator('.dialog.open')
/** Every open drawer has finished sliding, and no button in it is still growing or shrinking. */
const settled = (page) => page.waitForFunction(() => {
    const drawers = [...document.querySelectorAll('.dialog.open')]
    return drawers.length > 0 && drawers.every((drawer) =>
        drawer.getAnimations().length === 0
        && !drawer.getAnimations({ subtree: true }).some((animation) => animation instanceof CSSTransition)
        && Math.round(drawer.getBoundingClientRect().bottom) === innerHeight)
}, null, { timeout: 5_000 })

const box_of = async (locator) => {
    const { x, y, width, height } = await locator.boundingBox()
    const [left, top, right, bottom] = [x, y, x + width, y + height].map(Math.round)
    return { x: left, y: top, width: right - left, height: bottom - top, right, bottom, middle: (top + bottom) / 2 }
}

async function open_new_task(visit, width) {
    const { page } = await visit('admin', '/tasks/', { width, expect_status: 200 })
    await page.getByRole('button', { name: 'Create task' }).click()
    await open_drawer(page).waitFor({ state: 'visible' })
    return page
}

test('on a phone a modal fills the width at the bottom, with its title beside the X', async ({ visit }) => {
    const page = await open_new_task(visit, 'phone')
    await settled(page)
    const drawer = await box_of(open_drawer(page))
    assert.equal(drawer.x, 0)
    assert.equal(drawer.width, PHONE.width)
    assert.ok(drawer.y >= 48, `the page shows only ${drawer.y}px above the drawer`)

    // One title: the form's own heading moved into the bar.
    const title = open_drawer(page).getByRole('heading', { name: 'Create task' })
    assert.equal(await title.count(), 1)
    const close = await box_of(open_drawer(page).getByRole('button', { name: 'Close' }))
    assert.ok(Math.abs((await box_of(title)).middle - close.middle) <= 2, 'the title and the X are on different lines')
    assert.ok(close.width >= 44 && close.height >= 44, `the X is ${close.width} x ${close.height}`)

    await page.mouse.move(0, 0) // A button under the pointer grows.
    // The browser takes the hover off in the next frame.
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
    await settled(page)
    const save = await box_of(open_drawer(page).getByRole('button', { name: 'Create task' }))
    const cancel = await box_of(open_drawer(page).getByRole('button', { name: 'Cancel' }))
    assert.equal(save.width, PHONE.width - 32, 'the main button is not full width')
    assert.ok(save.height >= 48)
    assert.ok(cancel.y >= save.bottom, 'the second button is not under the main one')
})

test('on a phone the page behind a modal stays put, and tapping it closes the modal', async ({ visit }) => {
    const page = await open_new_task(visit, 'phone')
    await settled(page)
    const url = page.url()
    assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).overflow), 'hidden')
    await page.mouse.click(60, 24) // where Menu is
    await open_drawer(page).waitFor({ state: 'detached' })
    assert.equal(await page.locator('dialog.phone-menu').isVisible(), false, 'the tap reached the page')
    assert.equal(page.url(), url)
    assert.notEqual(await page.evaluate(() => getComputedStyle(document.documentElement).overflow), 'hidden')
})

test('on a phone a long form stops under the top of the page, and its title stays while it scrolls', async ({ visit }) => {
    const { page } = await visit('admin', '/universe/', { width: 'phone', expect_status: 200 })
    await page.getByRole('button', { name: 'Submit structure' }).filter({ visible: true }).first().click()
    await settled(page)
    const title = open_drawer(page).getByRole('heading', { name: 'Submit structure' })
    const before = await box_of(title)
    assert.equal((await box_of(open_drawer(page))).y, 48)
    const scrolled = await open_drawer(page).evaluate((drawer) => { drawer.scrollTop = drawer.scrollHeight; return drawer.scrollTop })
    assert.ok(scrolled > 0, 'the form does not scroll')
    assert.equal((await box_of(title)).y, before.y)
    const next = await box_of(open_drawer(page).getByRole('button', { name: 'Next' }))
    assert.ok(next.bottom <= PHONE.height, 'the button is out of reach at the end of the form')
})

test('on a phone the keyboard pushes the drawer up', async ({ visit }) => {
    const page = await open_new_task(visit, 'phone')
    await settled(page)
    // Chromium has no on-screen keyboard here: shrink the visible part of the window as one does.
    await page.evaluate(() => {
        Object.defineProperty(window.visualViewport, 'height', { configurable: true, value: innerHeight - 300 })
        window.visualViewport.dispatchEvent(new Event('resize'))
    })
    const drawer = await box_of(open_drawer(page))
    assert.equal(drawer.bottom, PHONE.height - 300)
    assert.ok(drawer.y >= 48)
})

test('on a phone a modal loaded from the server gets its title, and shows over its dark page', async ({ visit }) => {
    const { page } = await visit('admin', '/market/freight/routes/', { width: 'phone', expect_status: 200 })
    await page.getByText('Jita Depot').first().click()
    await settled(page)
    const title = open_drawer(page).locator('.dialog-bar__title')
    await title.filter({ hasText: /Amamake Freeport.*Jita Depot/ }).waitFor()
    assert.doesNotMatch(await title.innerText(), /security status/i, 'the title reads out a screen reader label')
    // Once the partial's swap transition ends, the drawer is what a tap lands on.
    await page.waitForFunction(() => document.querySelector('.dialog.open')?.contains(document.elementFromPoint(195, 700)), null, { timeout: 5_000 })
})

test('on a phone a confirmation covers the drawer it was opened from, and leaves it open', async ({ visit }) => {
    const page = await open_new_task(visit, 'phone')
    await settled(page)
    await page.evaluate(() => {
        void window.Alpine.$data(document.body).show_destructive_confirm({ action_label: 'Cancel fleet', target: 'Fleet #123', consequence: 'It comes off the schedule.' })
    })
    const confirm = page.locator('.confirm-dialog .dialog.open')
    await page.waitForFunction(() => document.querySelector('.confirm-dialog .dialog.open')?.contains(document.elementFromPoint(195, innerHeight - 40)), null, { timeout: 5_000 })
    await confirm.getByRole('heading', { name: 'Cancel fleet' }).waitFor()
    await settled(page)
    assert.equal(await confirm.locator('.destructive-confirm').evaluate((text) => getComputedStyle(text).borderInlineStartWidth), '0px')
    const [accept, keep] = [await box_of(confirm.locator('[data-accept]')), await box_of(confirm.locator('[data-cancel]'))]
    assert.equal(accept.width, PHONE.width - 32)
    assert.ok(keep.y >= accept.bottom)

    // The dark area above it closes the confirmation alone.
    await page.mouse.click(195, 100)
    await confirm.waitFor({ state: 'detached' })
    assert.equal(await page.locator('.button-dialog.open').count(), 1, 'the drawer under it closed too')
})

test('on a phone the page finder has a title too', async ({ visit }) => {
    const { page } = await visit('member', '/', { width: 'phone', expect_status: 200 })
    await page.evaluate(() => { void window.Alpine.$data(document.querySelector('.page-finder-list')).show_pages_finder() })
    await settled(page)
    await open_drawer(page).getByRole('heading', { name: 'Quick navigation' }).waitFor()
})

test('on a phone a post opens in a tall drawer, with its page behind an icon', async ({ visit }) => {
    const { page } = await visit('anonymous', '/', { width: 'phone', expect_status: 200 })
    await page.evaluate(() => window.dispatchEvent(new CustomEvent('content-viewer-open', {
        detail: { title: 'Economic report from Amamake, covering everything sold in November', href: '/amamake-market/' },
    })))
    const viewer = page.locator('dialog.content-viewer')
    await viewer.waitFor({ state: 'visible' })
    await page.waitForFunction(() => Math.round(document.querySelector('dialog.content-viewer').getBoundingClientRect().top) === 48)
    assert.equal((await box_of(viewer)).bottom, PHONE.height)
    const link = viewer.getByRole('link', { name: 'Open full page' })
    const close = await box_of(viewer.getByRole('button', { name: 'Close' }))
    const icon = await box_of(link)
    assert.equal((await link.innerText()).trim(), '')
    assert.ok(icon.width >= 44 && Math.abs(icon.middle - close.middle) <= 1 && icon.right <= close.x)
    const title = await viewer.getByRole('heading', { name: /Economic report/ }).evaluate((h) => ({ cut: h.scrollWidth > h.clientWidth, lines: h.clientHeight / parseFloat(getComputedStyle(h).lineHeight) }))
    assert.equal(title.cut, false)
    assert.equal(Math.round(title.lines), 2)
})

test('on desktop a modal stays a panel near the top, with its own heading', async ({ visit }) => {
    const page = await open_new_task(visit, 'desktop')
    await page.waitForFunction(() => Math.round(document.querySelector('.dialog.open').getBoundingClientRect().top) === 75)
    const drawer = await box_of(open_drawer(page))
    assert.ok(drawer.width < 800)
    assert.equal(await open_drawer(page).locator('.dialog-bar__title').isVisible(), false)
    assert.equal(await open_drawer(page).getByRole('heading', { name: 'Create task' }).count(), 1)
    assert.equal(await page.locator('.dialog.open + .dialog-dim').isVisible(), false)
})
