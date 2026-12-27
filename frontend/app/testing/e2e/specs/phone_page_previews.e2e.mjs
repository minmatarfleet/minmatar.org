// Reports, the newsletter and guides on phones (#3991): tabs and rows made for
// 390px, in the drawer over a page and on their own pages. Desktop keeps the
// long page. Design: docs/design/phone-page-previews/README.md.

import { assert, test } from '../harness.mjs'

const FRONTLINE = '/warzone/yc128-11/'
const ECONOMIC = '/amamake-market/yc128-11/'
const NEWSLETTER = '/newsletter/yc128-12/'
const GUIDE = '/learning/guides/faction-warfare-plexing/'
const SMALL_PHONE = { width: 360, height: 560 }

/** Opens a page in the drawer the way a link to it does, and returns the drawer. */
async function open_preview(page, href) {
    await page.evaluate((href) => {
        window.captured = []
        window.capture_event = (name, properties) => window.captured.push([name, properties])
        window.dispatchEvent(new CustomEvent('content-viewer-open', { detail: { title: 'Opening', href } }))
        htmx.ajax('GET', `/partials/content_viewer_component/?path=${encodeURIComponent(new URL(href, location.href).pathname)}`, { target: '#content-viewer-body', swap: 'innerHTML' })
    }, href)
    const viewer = page.locator('dialog.content-viewer')
    await viewer.locator('.content-viewer-content').waitFor()
    return viewer
}

const phone_preview = async (visit, href) => {
    const { page } = await visit('anonymous', '/', { width: 'phone', expect_status: 200 })
    return { page, viewer: await open_preview(page, href) }
}

const hidden_width = (locator) => locator.evaluate((element) => element.scrollWidth - element.clientWidth)
const tab_names = (root) => root.getByRole('tab').allInnerTexts().then((names) => names.map((name) => name.trim().toLowerCase()))
const top_of = (locator) => locator.evaluate((element) => Math.round(element.getBoundingClientRect().top))
/** The element is what a tap at its middle lands on: nothing is drawn over it. */
const is_uncovered = (locator) => locator.evaluate((element) => {
    const box = element.getBoundingClientRect()
    const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2)
    return element.contains(hit) || !!hit?.contains(element)
})

/** The page scrolls smoothly to a section; this waits until it has stopped. */
const scroll_ended = (page) => page.evaluate(() => new Promise((resolve) => {
    let [last, still] = [scrollY, 0]
    const look = () => {
        still = scrollY === last ? still + 1 : 0
        last = scrollY
        if (still < 15) requestAnimationFrame(look); else resolve()
    }
    look()
}))

test('the frontline report opens on a phone as five tabs, with the month in one line', async ({ visit }) => {
    const { page, viewer } = await phone_preview(visit, FRONTLINE)
    assert.deepEqual(await tab_names(viewer), ['overview', 'systems', 'pilots', 'ships', 'groups'])
    await viewer.getByText('Minmatar took three systems.').waitFor()
    assert.equal(await viewer.locator('.report-desktop').isVisible(), false)

    for (const size of [null, SMALL_PHONE]) {
        if (size) await page.setViewportSize(size)
        for (const name of ['Overview', 'Systems', 'Pilots', 'Ships', 'Groups']) {
            await viewer.getByRole('tab', { name }).click()
            await viewer.getByRole('tabpanel', { name }).waitFor()
            assert.equal(await viewer.getByRole('tabpanel').count(), 1, `one tab shows at a time, on ${name}`)
            assert.equal(await hidden_width(viewer.locator('.content-viewer__body')), 0, `${name} scrolls sideways`)
        }
    }
})

test('a link to a report section opens the tab it is in', async ({ visit }) => {
    const { viewer } = await phone_preview(visit, `${FRONTLINE}#ships`)
    await viewer.getByRole('tabpanel', { name: 'Ships' }).waitFor()

    const { page } = await visit('anonymous', `${FRONTLINE}#groups`, { width: 'phone', expect_status: 200 })
    await page.getByRole('tabpanel', { name: 'Groups' }).waitFor()
    // A tall tab, so the page can scroll to it: its first title isn't behind the pinned tabs.
    const { page: pilots } = await visit('anonymous', `${FRONTLINE}#pilots`, { width: 'phone', expect_status: 200 })
    await pilots.waitForFunction(() => scrollY > 100)
    await scroll_ended(pilots)
    assert.equal(await is_uncovered(pilots.getByRole('tabpanel', { name: 'Pilots' }).getByRole('heading').first()), true, 'the tabs cover the first title')
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
})

test('the economic report lists what sold, by class or by name', async ({ visit }) => {
    const { viewer } = await phone_preview(visit, ECONOMIC)
    assert.deepEqual(await tab_names(viewer), ['overview', 'items sold', 'sold vs lost'])
    await viewer.getByRole('tab', { name: 'Items sold' }).click()
    const panel = viewer.getByRole('tabpanel', { name: 'Items sold' })
    const rows = panel.locator('li')
    await rows.first().waitFor()
    const first_page = await rows.count()

    await panel.getByRole('button', { name: 'Show more' }).click()
    await rows.nth(first_page).waitFor()

    await panel.getByRole('searchbox').fill('gyro')
    await panel.getByText('Gyrostabilizer II').waitFor()
    await rows.nth(1).waitFor({ state: 'detached' })

    await panel.getByRole('searchbox').fill('no such item')
    await rows.first().waitFor({ state: 'detached' })
    assert.equal(await hidden_width(viewer.locator('.content-viewer__body')), 0)

    await viewer.getByRole('tab', { name: 'Sold vs lost' }).click()
    await viewer.getByRole('tabpanel', { name: 'Sold vs lost' }).getByText('Thrasher Fleet Issue').waitFor()
})

test('the newsletter opens with its first story, and one row at a time after it', async ({ visit }) => {
    const { page, viewer } = await phone_preview(visit, NEWSLETTER)
    await viewer.getByText('We’re at war in Providence!').waitFor()
    const rows = viewer.locator('[data-fold-button]')
    const open_rows = viewer.locator('[data-fold-button][aria-expanded="true"]')
    assert.equal(await open_rows.count(), 0)
    assert.ok((await rows.first().boundingBox()).height >= 44)

    const site = viewer.getByRole('button', { name: 'New on the site' })
    await viewer.getByRole('button', { name: 'Tribe shuffling' }).click()
    await viewer.getByText('These tribes are looking for chiefs!').waitFor()
    // The row above closes as this one opens, and this one stays under the finger.
    await site.scrollIntoViewIfNeeded()
    const before = await top_of(site)
    await site.click()
    assert.equal(await open_rows.count(), 1)
    assert.ok(Math.abs(await top_of(site) - before) <= 1, 'the opened row moved')

    // Its title stays at the top while the section scrolls.
    const body = viewer.locator('.content-viewer__body')
    await body.evaluate((element) => { element.scrollTop += element.querySelector('.is-open').getBoundingClientRect().top - element.getBoundingClientRect().top + 300 })
    assert.equal(await top_of(site), await top_of(body))
    assert.equal(await is_uncovered(site), true)

    await page.setViewportSize(SMALL_PHONE)
    assert.equal(await hidden_width(body), 0)
    await site.click()
    assert.equal(await open_rows.count(), 0)
})

test('the newsletter page on a phone opens the row its address names', async ({ visit }) => {
    const { page } = await visit('anonymous', NEWSLETTER, { width: 'phone', expect_status: 200 })
    const row = page.locator('[data-fold]').nth(1)
    const id = await row.getAttribute('id')
    await page.evaluate((id) => { location.hash = id }, id)
    const button = row.locator('[data-fold-button]')
    // The page scrolls smoothly to it. It lands at the top, or under the phone's bar if that was showing.
    await page.waitForFunction((id) => {
        const top = document.getElementById(id).getBoundingClientRect().top
        return document.getElementById(id).classList.contains('is-open') && top >= -1 && top <= 60
    }, id)
    await scroll_ended(page)
    assert.equal(await is_uncovered(button), true, 'the page covers the title the link opened')

    // Further down the title stays at the top; back up, it moves under the bar that returns.
    const title_is_pinned = () => page.waitForFunction((id) => {
        const head = document.querySelector(`#${CSS.escape(id)} .phone-fold__head`)
        return Math.abs(head.getBoundingClientRect().top - parseFloat(getComputedStyle(head).top)) <= 2
    }, id)
    for (const distance of [300, -80]) {
        await page.evaluate((top) => window.scrollBy({ top, behavior: 'instant' }), distance)
        await scroll_ended(page)
        await title_is_pinned()
        assert.equal(await is_uncovered(button), true, `the page covers the open title after scrolling ${distance}px`)
    }
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390)
})

test('a guide opens as its introduction and closed rows, with tables that fit', async ({ visit }) => {
    const { page, viewer } = await phone_preview(visit, `${GUIDE}#site-rewards`)
    // The link named a section: its row is open, and only that one.
    const rewards = viewer.getByRole('button', { name: 'Site rewards' })
    await viewer.getByText('Scout NVY-1').waitFor()
    assert.equal(await rewards.getAttribute('aria-expanded'), 'true')
    assert.equal(await viewer.locator('[aria-expanded="true"][data-fold-button]').count(), 1)

    for (const size of [{ width: 390, height: 844 }, SMALL_PHONE]) {
        await page.setViewportSize(size)
        const wide = await viewer.locator('table:visible').evaluateAll((tables) => tables.filter((table) => table.getBoundingClientRect().right > innerWidth - 15).length)
        assert.equal(wide, 0, `a table is wider than the ${size.width}px screen`)
        assert.equal(await hidden_width(viewer.locator('.content-viewer__body')), 0)
    }
})

test('opening a preview is counted once, with what was opened', async ({ visit }) => {
    const { page } = await phone_preview(visit, GUIDE)
    await page.waitForFunction(() => window.captured.length > 0)
    assert.deepEqual(await page.evaluate(() => window.captured), [['page_preview_opened', { source: 'guide', path: GUIDE }]])
})

test('on a desktop the previews keep every section open, without tabs or rows', async ({ visit }) => {
    const { page } = await visit('anonymous', '/', { expect_status: 200 })
    const viewer = await open_preview(page, NEWSLETTER)
    assert.equal(await viewer.locator('[data-fold-button]:visible').count(), 0)
    await viewer.getByText('These tribes are looking for chiefs!').waitFor()

    const { page: report } = await visit('anonymous', FRONTLINE, { expect_status: 200 })
    assert.equal(await report.getByRole('tab').count(), 0)
    await report.getByRole('heading', { name: 'Top ships' }).first().waitFor()
})
