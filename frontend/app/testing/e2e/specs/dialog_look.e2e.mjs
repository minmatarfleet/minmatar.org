// Every pop-up looks the same on desktop (#4129): one title size, three widths,
// the action on the right in red with a plain Cancel to its left, only the X
// when it just informs, and the page behind it dimmed
// (components/blocks/Dialog.astro, styles/components/_dialog.scss). Phones:
// phone_drawers.e2e.mjs.

import { assert, test } from '../harness.mjs'

const GROUP = '/alliance/tribes/901/950/'
const RED = 'rgb(181, 54, 32)'
const CLEAR = 'rgba(0, 0, 0, 0)'
const WIDTHS = { small: 512, medium: 704, large: 960 }

const open_dialog = (page) => page.locator('.dialog.open')

/** Open a pop-up with a button's words and wait until nothing in it moves. */
async function open(page, name, scope = page) {
    await scope.getByRole('button', { name, exact: true }).filter({ visible: true }).first().click()
    await settled(page)
    return open_dialog(page)
}
async function settled(page) {
    await open_dialog(page).waitFor({ state: 'visible' })
    await page.mouse.move(0, 0) // A button under the pointer grows.
    await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))))
    await page.waitForFunction(() => {
        const dialog = document.querySelector('.dialog.open')
        // The page behind it fades a little longer than the dialog.
        return dialog && getComputedStyle(dialog).opacity === '1'
            && !document.getAnimations().some((animation) => animation instanceof CSSTransition
                && animation.effect.target.matches('.dialog, .dialog *, .dialog-dim, .dialog-base-backdrop'))
    }, null, { timeout: 5_000 })
}

/** The parts every pop-up shares, whatever is in it. */
async function look(page) {
    return page.evaluate(() => {
        const box = (element) => element.getBoundingClientRect().toJSON()
        const style = (element, name) => getComputedStyle(element).getPropertyValue(name)
        const dialog = document.querySelector('.dialog.open')
        const title = dialog.querySelector('.dialog-bar__title')
        const buttons = [...dialog.querySelectorAll('.button')].filter((button) => button.offsetParent)
        const dim = [...document.querySelectorAll('.dialog-dim, .dialog-base-backdrop')]
            .some((layer) => style(layer, 'opacity') === '1' && style(layer, 'visibility') === 'visible' && box(layer).width === innerWidth)
        return {
            width: Math.round(box(dialog).width),
            background: style(dialog, 'background-color'),
            sideways: dialog.scrollWidth - dialog.clientWidth,
            title: { words: title.textContent, size: style(title, 'font-size'), box: box(title) },
            close: box(dialog.querySelector('.dialog-close')),
            right: box(dialog.querySelector('.wrapper > *')).right,
            headings: [...dialog.querySelectorAll('h1, h2, h3')].filter((heading) => heading.offsetParent && heading.textContent.trim() === title.textContent).length,
            buttons: buttons.map((button) => ({ words: button.innerText.trim(), background: style(button, 'background-color'), ...box(button) })),
            dim,
        }
    })
}

async function assert_shared(page, title, width) {
    const seen = await look(page)
    assert.equal(seen.title.words, title)
    assert.equal(seen.headings, 1, 'the title is there twice')
    assert.equal(seen.width, WIDTHS[width], `${title} is ${seen.width}px wide`)
    assert.notEqual(seen.background, CLEAR)
    assert.equal(seen.sideways, 0, `${title} scrolls sideways`)
    assert.ok(seen.close.width >= 44 && seen.close.height >= 44, `the X is ${seen.close.width} x ${seen.close.height}`)
    assert.ok(seen.title.box.right <= seen.close.left, 'the X covers the title')
    assert.ok(seen.title.box.top < seen.close.bottom && seen.close.top < seen.title.box.bottom, 'the X is on another line than the title')
    assert.ok(seen.dim, 'the page behind it is not dimmed')
    return seen
}

/** The last two buttons are the plain way out, then the action in red at the right edge. */
function assert_actions({ buttons, right }, cancel, action) {
    const [out, main] = buttons.slice(-2)
    assert.deepEqual([out?.words, main?.words], [cancel, action])
    assert.equal(main.background, RED, `${action} is not red`)
    assert.equal(out.background, CLEAR, `${cancel} is not plain`)
    assert.ok(out.right <= main.left && Math.abs(out.top - main.top) <= 1, `${cancel} is not to the left of ${action}`)
    assert.ok(Math.abs(main.right - right) <= 1, `${action} is not at the right edge`)
    assert.ok(main.height >= 48, `${action} is ${main.height}px high`)
}

test('on desktop every pop-up has one title size and one of three widths', async ({ visit }) => {
    const sizes = new Set()
    const small = (await visit('admin', '/alliance/propaganda/tags/', { expect_status: 200 })).page
    await open(small, 'Add tag')
    let seen = await assert_shared(small, 'Add tag', 'small')
    sizes.add(seen.title.size)
    assert_actions(seen, 'Cancel', 'Add tag')

    const medium = (await visit('admin', '/tasks/', { expect_status: 200 })).page
    await open(medium, 'Create task')
    seen = await assert_shared(medium, 'Create task', 'medium')
    sizes.add(seen.title.size)
    assert_actions(seen, 'Cancel', 'Create task')

    const large = (await visit('admin', '/universe/locations/', { expect_status: 200 })).page
    await open(large, 'Submit structure')
    seen = await assert_shared(large, 'Submit structure', 'large')
    sizes.add(seen.title.size)
    assert_actions(seen, 'Cancel', 'Next')

    assert.equal(sizes.size, 1, `title sizes: ${[...sizes].join(', ')}`)
})

test('on desktop a confirmation has the way out on the left and the action in red', async ({ visit }) => {
    const { page } = await visit('admin', '/campaigns/e2e-push/#battles', { expect_status: 200 })
    await page.locator('#campaign-battles .campaign-battle-list').waitFor({ timeout: 30_000 })
    await page.locator('#campaign-battles').getByRole('button', { name: /^Remove/ }).filter({ visible: true }).first().click()
    await settled(page)
    assert_actions(await assert_shared(page, 'Remove report', 'small'), 'Keep report', 'Remove report')
    const outline = await open_dialog(page).getByRole('button', { name: 'Keep report', exact: true }).evaluate((button) => getComputedStyle(button).outlineColor)
    assert.equal(outline, 'rgba(0, 0, 0, 0)', 'the way out has no border')

    // Keeping it sends nothing and closes it.
    await open_dialog(page).getByRole('button', { name: 'Keep report', exact: true }).click()
    await open_dialog(page).waitFor({ state: 'detached' })
})

test('on desktop a pop-up that only informs has just the X', async ({ visit }) => {
    const { page } = await visit('admin', '/campaigns/e2e-push/', { expect_status: 200 })
    await open(page, 'How this is calculated')
    const seen = await assert_shared(page, 'How this is calculated', 'medium')
    assert.deepEqual(seen.buttons, [])
    await open_dialog(page).getByRole('button', { name: 'Close' }).click()
    await open_dialog(page).waitFor({ state: 'detached' })
})

test('on desktop an alert that only informs has just the X, and one that asks keeps its buttons', async ({ visit }) => {
    const { page } = await visit('member', '/industry/planner/', { expect_status: 200 })
    // Its promise settles when the alert closes: don't return it from the page.
    const alert = (options) => page.evaluate((given) => {
        window.alert_answer = 'open'
        Alpine.$data(document.querySelector('.alert-dialog')).show_alert_dialog(given).then((answer) => { window.alert_answer = answer })
    }, options)
    await alert({ title: 'Mail not sent', content: 'Log in with EVE again first.' })
    await settled(page)
    assert.deepEqual((await assert_shared(page, 'Mail not sent', 'small')).buttons, [])
    await open_dialog(page).getByRole('button', { name: 'Close' }).click()
    await open_dialog(page).waitFor({ state: 'detached' })
    // Whoever waits for the answer carries on.
    await page.waitForFunction(() => window.alert_answer !== 'open')

    await alert({ title: 'Log in with EVE again?', content: 'We need one more permission.', accept_label: 'Continue', show_cancel: true })
    await settled(page)
    assert_actions(await assert_shared(page, 'Log in with EVE again?', 'small'), 'Cancel', 'Continue')
})

test('Cancel in a tribe group rename leaves the name alone', async ({ visit }) => {
    const { page } = await visit('admin', GROUP, { expect_status: 200 })
    await page.locator('.dialog').first().waitFor({ state: 'attached' })
    const before = await page.getByRole('heading', { level: 1 }).innerText()
    await page.evaluate(() => {
        const dialog = [...document.querySelectorAll('.dialog')].find((each) => /^\s*Rename/m.test(each.textContent))
        Alpine.$data(dialog).open_dialog()
    })
    await settled(page)
    assert_actions(await assert_shared(page, 'Rename Dreads', 'small'), 'Cancel', 'Rename')
    await open_dialog(page).getByRole('button', { name: 'Cancel', exact: true }).click()
    await open_dialog(page).waitFor({ state: 'detached' })
    assert.equal(await page.getByRole('heading', { level: 1 }).innerText(), before)
})

test('a finder opens with the cursor in its search box', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('member', '/', { width, expect_status: 200 })
        await page.evaluate(() => { void window.Alpine.$data(document.querySelector('.page-finder-list')).show_pages_finder() })
        await settled(page)
        assert.equal(await page.evaluate(() => document.activeElement?.tagName), 'INPUT', width)
        await page.keyboard.type('fleets')
        assert.equal(await page.evaluate(() => document.activeElement?.value), 'fleets', width)
    }
})
