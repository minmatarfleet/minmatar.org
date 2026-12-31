// FittingView's history entry: the page router compares the address with the last one it saw, so a page
// that rewrote its own address (the fittings search) was loaded again and closed the fit.
// Opened with the event its links send, so it needs no ship data.

import { assert, test } from '../harness.mjs'

const PAGE = '/learning/guides/faction-warfare-isk-guide/'
const viewer = (page) => page.locator('dialog.fitting-view')

async function open_view(page) {
    await page.evaluate(() => window.dispatchEvent(new CustomEvent('fitting-view-open', { detail: { title: 'Rifter' } })))
    await viewer(page).getByRole('heading', { name: 'Rifter' }).waitFor()
}

/** The page with its address rewritten, and how often it was loaded since. */
async function rewritten_page(visit) {
    const { page } = await visit('member', PAGE, { expect_status: 200 })
    const loads = []
    page.on('request', (request) => { if (new URL(request.url()).pathname === PAGE) loads.push(request.url()) })
    await page.evaluate(() => history.replaceState(history.state, '', '?q=rifter'))
    return { page, loads }
}

test('a fit stays open on a page that rewrote its address', async ({ visit }) => {
    const { page, loads } = await rewritten_page(visit)
    await open_view(page)
    // Long enough for the page to load again.
    await page.waitForTimeout(1500)
    assert.ok(await viewer(page).isVisible(), 'the fit closed itself')
    assert.deepEqual(loads, [])
})

test('closing a fit, or Back, keeps the page as it was', async ({ visit }) => {
    const { page, loads } = await rewritten_page(visit)
    for (const leave of [() => viewer(page).getByRole('button', { name: 'Close' }).click(), () => page.goBack()]) {
        await open_view(page)
        assert.equal(new URL(page.url()).hash, '#fitting')
        await leave()
        await viewer(page).waitFor({ state: 'hidden' })
        await page.waitForURL((url) => url.hash === '' && url.search === '?q=rifter')
    }
    // Forward to the entry of the closed view does nothing.
    await page.goForward()
    await page.waitForTimeout(1000)
    assert.equal(await viewer(page).isVisible(), false)
    assert.deepEqual(loads, [])
})

test('Back from a page opened over a fit returns to the page it was on', async ({ visit }) => {
    const { page } = await rewritten_page(visit)
    await open_view(page)
    await page.evaluate(() => window.navigate('/learning/guides/'))
    await page.waitForURL(/\/learning\/guides\/$/)
    await page.goBack()
    await viewer(page).waitFor({ state: 'attached' })
    assert.equal(new URL(page.url()).pathname, PAGE)
    assert.equal(await viewer(page).isVisible(), false)
    // And it opens and closes there.
    await open_view(page)
    await viewer(page).getByRole('button', { name: 'Close' }).click()
    await viewer(page).waitFor({ state: 'hidden' })
})
