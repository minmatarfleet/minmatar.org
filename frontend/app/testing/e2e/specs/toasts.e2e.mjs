// The shared toast (#4243, docs/design/toasts/): over an open fit, on the next page, Try again and Undo.

import { assert, test } from '../harness.mjs'

const PAGE = '/learning/guides/faction-warfare-isk-guide/'
const toast = (page) => page.locator('.toasts__toast')
const say = (page, message) => page.evaluate((detail) => window.dispatchEvent(new CustomEvent('toast:show', { detail })), message)
const viewer = (page) => page.locator('dialog.fitting-view')
const open_view = async (page) => {
    await page.evaluate(() => window.dispatchEvent(new CustomEvent('fitting-view-open', { detail: { title: 'Rifter' } })))
    await viewer(page).getByRole('heading', { name: 'Rifter' }).waitFor()
}
/** Whether a press on its middle reaches it: nothing covers it, and it isn't inert. */
const in_reach = (page) => toast(page).last().evaluate(async (box) => {
    await Promise.all(box.getAnimations().map((animation) => animation.finished))
    const { left, top, width, height } = box.getBoundingClientRect()
    return box.contains(document.elementFromPoint(left + width / 2, top + height / 2))
})

for (const width of ['desktop', 'phone']) {
    test(`a toast stands over an open fit, and stays when the fit closes @${width}`, async ({ visit }) => {
        const { page } = await visit('member', PAGE, { width, expect_status: 200 })
        await open_view(page)
        await say(page, { text: 'AC Wolf copied' })
        await toast(page).getByText('AC Wolf copied').waitFor()
        assert.ok(await in_reach(page), 'the fit covers the toast')

        await say(page, { text: 'Nothing was copied', tone: 'failed' })
        await viewer(page).getByRole('button', { name: 'Close' }).first().click()
        await viewer(page).waitFor({ state: 'hidden' })
        await toast(page).getByText('Nothing was copied').waitFor()
        await page.waitForFunction(() => document.querySelector('.toasts').parentElement === document.body)
        assert.ok(await in_reach(page), 'the toast is not back on the page')
    })

    test(`a dialog taken out of the page leaves its toast behind @${width}`, async ({ visit }) => {
        const { page } = await visit('member', PAGE, { width, expect_status: 200 })
        await page.evaluate(() => {
            const dialog = document.createElement('dialog')
            dialog.id = 'gone-soon'
            document.body.append(dialog)
            dialog.showModal()
        })
        await say(page, { text: 'AC Wolf copied' })
        await page.locator('#gone-soon .toasts__toast').waitFor()
        await page.evaluate(() => document.getElementById('gone-soon').remove())
        await toast(page).getByText('AC Wolf copied').waitFor()
        assert.equal(await page.locator('.toasts').count(), 1)
        await toast(page).waitFor({ state: 'detached', timeout: 7000 })
    })

    test(`it is in the middle of the page beside the menu, and big enough to press @${width}`, async ({ visit }) => {
        const { page } = await visit('member', PAGE, { width, expect_status: 200 })
        await say(page, { text: 'Pricing saved' })
        const close = await toast(page).getByRole('button', { name: 'Close' }).boundingBox()
        assert.ok(close.width >= 43.9 && close.height >= 43.9, `${close.width} by ${close.height}`)
        const off = await page.evaluate(() => {
            const { left, right } = document.querySelector('.toasts__toast').getBoundingClientRect()
            const menu = window.innerWidth > 890 ? 48 : 0
            return Math.abs((left + right) / 2 - (menu + document.documentElement.clientWidth) / 2)
        })
        assert.ok(off < 2, `${off}px off the middle`)
    })
}

test('above the buttons of a phone drawer @phone', async ({ visit }) => {
    const { page } = await visit('member', PAGE, { width: 'phone', expect_status: 200 })
    await open_view(page)
    await page.evaluate(() => {
        const body = document.getElementById('fitting-view-body')
        body.innerHTML = '<div style="height: 200vh"></div>'
            + '<div class="dialog-actions" style="position: sticky; bottom: 0; height: 80px">Copy fit</div>'
        body.dispatchEvent(new CustomEvent('htmx:afterSwap'))
    })
    await say(page, { text: 'AC Wolf copied' })
    await toast(page).waitFor()
    await page.waitForFunction(() => {
        const buttons = document.querySelector('.fitting-view .dialog-actions').getBoundingClientRect()
        const { bottom } = document.querySelector('.toasts__toast').getBoundingClientRect()
        return bottom <= buttons.top && buttons.top - bottom < 48
    })
})

test('an action that opens a page is confirmed on that page, in the time that was left', async ({ visit }) => {
    const { page } = await visit('member', PAGE, { expect_status: 200 })
    // Within the site, then loaded in full.
    await page.evaluate(() => {
        window.dispatchEvent(new CustomEvent('toast:show', { detail: { text: 'Fleet copied' } }))
        window.navigate('/learning/guides/')
    })
    await page.waitForURL(/\/learning\/guides\/$/)
    await toast(page).getByText('Fleet copied').waitFor()
    assert.equal(await toast(page).count(), 1)
    await page.evaluate((path) => {
        window.dispatchEvent(new CustomEvent('toast:show', { detail: { text: 'Fleet deleted', key: 'fleet' } }))
        window.location.href = path
    }, PAGE)
    await page.waitForURL((url) => url.pathname === PAGE)
    await toast(page).getByText('Fleet deleted').waitFor()
    await page.waitForFunction(() => !document.querySelector('.toasts__toast'), undefined, { timeout: 7000 })
    await page.reload()
    await page.waitForTimeout(500)
    assert.equal(await toast(page).count(), 0)
})

test('a copy that fails says so, and Try again copies it', async ({ visit }) => {
    const { page } = await visit('member', PAGE, { expect_status: 200 })
    await page.evaluate(() => {
        navigator.clipboard.writeText = async (text) => {
            window.tries = (window.tries ?? 0) + 1
            if (window.tries === 1) throw new Error('denied')
            window.copied = text
        }
        window.copy_text('[Wolf, AC Wolf]', 'AC Wolf copied')
    })
    await page.getByRole('alert').getByText('Nothing was copied').waitFor()
    await toast(page).getByRole('button', { name: 'Try again' }).click()
    await toast(page).getByText('AC Wolf copied').waitFor()
    assert.equal(await toast(page).count(), 1)
    assert.equal(await page.evaluate(() => window.copied), '[Wolf, AC Wolf]')
})

test('Undo posts once; when that fails it says so, and can be tried again', async ({ visit, allow }) => {
    const { page } = await visit('member', PAGE, { expect_status: 200 })
    allow(/undo-test|500/)
    const posts = []
    await page.route('**/partials/undo-test/', async (route) => {
        posts.push(route.request().postData())
        await new Promise((resolve) => setTimeout(resolve, 200))
        if (posts.length === 1) return route.fulfill({ status: 500, body: '' })
        return route.fulfill({ status: 200, body: '', headers: { 'HX-Trigger': JSON.stringify({ 'toast:show': { text: 'Tackle Slasher is back' } }) } })
    })
    await say(page, {
        text: 'Tackle Slasher retired',
        action: { label: 'Undo', url: '/partials/undo-test/', values: { action: 'restore' }, failed: 'Tackle Slasher is still retired' },
    })
    await toast(page).getByRole('button', { name: 'Undo' }).dblclick()
    await page.getByRole('alert').getByText('Tackle Slasher is still retired').waitFor()
    assert.equal(posts.length, 1)
    assert.match(posts[0], /restore/)
    await toast(page).getByRole('button', { name: 'Try again' }).click()
    await toast(page).getByText('Tackle Slasher is back').waitFor()
    await page.waitForFunction(() => document.querySelectorAll('.toasts__toast').length === 1)
})
