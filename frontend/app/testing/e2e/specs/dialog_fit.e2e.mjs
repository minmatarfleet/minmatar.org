// Pop-ups that ask the right question (#4125) and fit their box (#4126).
// Nothing here is saved: every test only opens a dialog and reads it.

import { assert, test } from '../harness.mjs'

const PHONE_WIDTH = 390
const EDGE = 16
const FULL_WIDTH = PHONE_WIDTH - EDGE * 2
const GROUP = '/alliance/tribes/901/950/'

const open_dialog = (page) => page.locator('.dialog.open')
/** The open dialog has finished moving, and no button in it is still growing under the pointer. */
async function settled(page) {
    await open_dialog(page).waitFor({ state: 'visible' })
    await page.mouse.move(0, 0)
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
    await page.waitForFunction(() => {
        const dialog = document.querySelector('.dialog.open')
        return dialog && !dialog.getAnimations({ subtree: true }).some((animation) =>
            animation instanceof CSSTransition && animation.effect.target.matches('.dialog, .button, .button *'))
    }, null, { timeout: 5_000 })
}
const width_of = async (locator) => Math.round((await locator.boundingBox()).width)
/** The main button is full width, with Cancel or Close under it. */
async function assert_drawer_buttons(page, main, second) {
    const accept = open_dialog(page).getByRole('button', { name: main, exact: true })
    const close = open_dialog(page).locator('form').getByRole('button', { name: second, exact: true })
    assert.equal(await width_of(accept), FULL_WIDTH, `${main} is not full width`)
    const [top, bottom] = [await accept.boundingBox(), await close.boundingBox()]
    assert.ok(top.height >= 48, `${main} is ${top.height}px high`)
    assert.ok(bottom.y >= top.y + top.height, `${second} is not under ${main}`)
}

test('removing a campaign battle report asks for it by name once', async ({ visit }) => {
    const { page } = await visit('admin', '/campaigns/e2e-push/#battles', { expect_status: 200 })
    await page.locator('#campaign-battles .campaign-battle-list').waitFor({ timeout: 30_000 })
    await page.locator('#campaign-battles').getByRole('button', { name: /^Remove/ }).filter({ visible: true }).first().click()
    await settled(page)
    const dialog = open_dialog(page)
    await dialog.getByRole('heading', { name: 'Remove report', exact: true }).waitFor()
    assert.equal(await dialog.getByRole('button', { name: 'Remove report', exact: true }).count(), 1)
    const text = await dialog.innerText()
    assert.doesNotMatch(text, /~NAME/)
    assert.equal(text.match(/The report for \S+/g)?.length, 1)
})

test('cancelling an order offers Keep it and Cancel order', async ({ visit }) => {
    const { page } = await visit('admin', '/industry/orders/3817/settings/', { expect_status: 200 })
    await page.getByRole('button', { name: 'Cancel order' }).click()
    await settled(page)
    const form = open_dialog(page).locator('form')
    assert.deepEqual((await form.getByRole('button').allInnerTexts()).map((label) => label.trim()), ['Keep it', 'Cancel order'])
    await form.getByRole('button', { name: 'Keep it' }).click()
    await open_dialog(page).waitFor({ state: 'detached' })
    assert.equal(new URL(page.url()).pathname, '/industry/orders/3817/settings/')
})

for (const width of ['desktop', 'phone']) {
    test(`the freight route editor has space at its edges @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/market/freight/routes/', { width, expect_status: 200 })
        await page.getByText('Jita Depot').first().click()
        const editor = open_dialog(page).locator('#freight-route-editor')
        await editor.waitFor()
        await settled(page)
        const space = await editor.evaluate((form) => {
            const box = form.closest('.dialog').getBoundingClientRect()
            const fields = [...form.querySelectorAll('header, fieldset, .freight-route-preview, .manage-actions')]
                .map((field) => field.getBoundingClientRect())
            return {
                left: Math.min(...fields.map((field) => field.left)) - box.left,
                right: box.right - Math.max(...fields.map((field) => field.right)),
            }
        })
        for (const [side, pixels] of Object.entries(space))
            assert.ok(pixels >= EDGE && pixels <= 48, `${pixels}px of space on the ${side}`)
        if (width === 'desktop') {
            const title = await open_dialog(page).locator('.dialog-bar__title').evaluate((heading) => {
                const range = document.createRange()
                range.selectNodeContents(heading)
                return range.getBoundingClientRect().toJSON()
            })
            const close = await open_dialog(page).locator('.dialog-close svg').boundingBox()
            assert.ok(title.x + title.width <= close.x || title.y >= close.y + close.height, 'the X covers the title')
        }
    })
}

test('on a phone the step names of a structure report do not overlap', async ({ visit }) => {
    const { page } = await visit('admin', '/universe/locations/', { width: 'phone', expect_status: 200 })
    await page.getByRole('button', { name: 'Submit structure' }).filter({ visible: true }).first().click()
    await settled(page)
    const steps = open_dialog(page).locator('.structure-steps')
    await steps.waitFor()
    // Each step in turn as the current one: the longest name is the fourth.
    const count = await steps.locator('li').count()
    assert.ok(count >= 4)
    for (let current = 0; current < count; current++) {
        const { shown, clashes } = await steps.evaluate((list, now) => {
            const items = [...list.children]
            items.forEach((item, index) => {
                item.className = index < now ? 'done' : index === now ? 'now' : ''
            })
            const words = items
                .flatMap((item) => [...item.querySelectorAll('.structure-steps__t')])
                .map((label) => {
                    const range = document.createRange()
                    range.selectNodeContents(label)
                    const box = label.getBoundingClientRect()
                    const text = range.getBoundingClientRect()
                    return { name: label.textContent.trim(), left: text.left, right: text.right, top: text.top, bottom: text.bottom, seen: box.width > 1 }
                })
                .filter((word) => word.seen)
            const clashes = words.flatMap((a, i) => words.slice(i + 1)
                .filter((b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)
                .map((b) => `${a.name} / ${b.name}`))
            for (const word of words)
                if (word.left < 0 || word.right > innerWidth) clashes.push(`${word.name} / the screen's edge`)
            return { shown: words.map((word) => word.name), clashes }
        }, current)
        assert.deepEqual(clashes, [], `step ${current + 1}`)
        assert.ok(shown.length >= 1, `step ${current + 1} has no name`)
    }
    // A screen reader still hears every name.
    assert.match(await steps.ariaSnapshot(), /Reinforcement/)
})

test('on a phone denying a tribe applicant shows every wait, with full width buttons', async ({ visit }) => {
    const { page } = await visit('admin', `${GROUP}members/`, { width: 'phone', expect_status: 200 })
    const review = page.locator('#membership-review-requests')
    await review.getByRole('heading', { name: 'Teo Harrowind' }).waitFor()
    await review.getByRole('button', { name: 'Deny' }).click()
    await settled(page)
    const waits = open_dialog(page).locator('.membership-decision__cooldown .filter-chip')
    assert.equal(await waits.count(), 5)
    for (const wait of await waits.all()) {
        const { x, width } = await wait.boundingBox()
        assert.ok(x >= EDGE - 1 && x + width <= PHONE_WIDTH - EDGE + 1, `${await wait.innerText()} is cut off`)
    }
    await assert_drawer_buttons(page, 'Deny', 'Cancel')
})

test('on a phone approving a tribe applicant has full width buttons', async ({ visit }) => {
    const { page } = await visit('admin', `${GROUP}members/`, { width: 'phone', expect_status: 200 })
    const review = page.locator('#membership-review-requests')
    await review.getByRole('heading', { name: 'Teo Harrowind' }).waitFor()
    await review.getByRole('button', { name: 'Approve' }).click()
    await settled(page)
    await assert_drawer_buttons(page, 'Approve', 'Cancel')
})

test('on a phone applying to a tribe group has full width buttons', async ({ visit }) => {
    const { page } = await visit('member', '/alliance/tribes/901/902/', { width: 'phone', expect_status: 200 })
    await page.getByRole('button', { name: 'Submit application' }).filter({ visible: true }).first().click()
    await settled(page)
    await assert_drawer_buttons(page, 'Apply', 'Cancel')
})

for (const width of ['desktop', 'phone']) {
    test(`the open Rigs menu holds its options and stays on the page @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/universe/locations/', { width, expect_status: 200 })
        // On a phone the rigs are in the Filters drawer.
        await page.getByRole('button', { name: width === 'phone' ? 'Filters' : 'Rigs', exact: true }).click()
        const panel = page.locator(width === 'phone' ? '.dialog.open' : '.filter-panel').filter({ visible: true })
        await panel.locator('.filter-option').first().waitFor()
        if (width === 'phone') await settled(page)
        const { left, right, spill, page_width, window_width } = await panel.evaluate((menu) => {
            const box = menu.getBoundingClientRect()
            return {
                left: box.left,
                right: box.right,
                spill: menu.scrollWidth - menu.clientWidth,
                page_width: document.documentElement.scrollWidth,
                window_width: window.innerWidth,
            }
        })
        assert.equal(spill, 0, 'the options are wider than the menu')
        assert.ok(left >= 0 && right <= window_width, `the menu runs from ${left} to ${right} in ${window_width}px`)
        assert.ok(page_width <= window_width, 'the page scrolls sideways')
    })
}
