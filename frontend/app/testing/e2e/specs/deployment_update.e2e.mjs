// The Deployment Update card (#4168, docs/design/deployment-update/): it comes
// in above the bottom bar, leaves by itself and stays away once dealt with.
// Data: the deployment without a campaign that seed_e2e stages at station 60015176.

import { assert, test } from '../harness.mjs'

const HOUR = 3_600_000
const card = (page) => page.getByRole('complementary', { name: 'Deployment Update' })
const box = (locator) => locator.evaluate((node) => {
    const { left, top, right, bottom } = node.getBoundingClientRect()
    return { left, top, right, bottom, window: window.innerHeight, width: window.innerWidth }
})
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png` })
}

/** As if the pilot never saw the card. The page being left may still bring it in: forget that too. */
const forget = (page) => page.evaluate(() => {
    localStorage.setItem('deployment_update_opened', '[]')
    window.addEventListener('pagehide', () => localStorage.removeItem('deployment_update_seen'))
})
/** A pilot who has not seen the card, on a clock the test moves. */
async function unseen(visit, path, options = {}) {
    const { page } = await visit('member', path, { expect_status: 200, ...options })
    await forget(page)
    await page.clock.install({ time: new Date('2027-01-05T12:00:00') })
    await load(page)
    return page
}
async function load(page) {
    await page.reload({ waitUntil: 'networkidle' })
    await page.locator('.deployment-update').waitFor({ state: 'attached' })
}
const later = (page, ms) => page.clock.runFor(ms)
/** The slide runs on the browser's own time, not on the test's clock: measure only once it is over. */
async function at_rest(page) {
    await card(page).waitFor()
    for (let tries = 0; tries < 50; tries++) {
        const moving = await card(page).evaluate((node) => node.matches('.is-moving, .is-away') || node.getAnimations().length > 0)
        if (!moving) return
        await later(page, 100)
        await new Promise((resolve) => { setTimeout(resolve, 50) })
    }
    assert.fail('the card never came to rest')
}

for (const width of ['desktop', 'phone'])
    test(`the Deployment Update comes in above the bar, and closing it is for good (${width})`, async ({ visit }) => {
        const page = await unseen(visit, '/fleets/', { width })
        await later(page, 1500)
        await at_rest(page)
        const seen = await box(card(page))
        const bar = await box(page.locator('.page-dock__dock'))
        const gap = bar.top - seen.bottom
        assert.ok(gap >= 14 && gap <= 32, `${gap}px between the card and the bar`)
        assert.ok(seen.width - seen.right >= 14 && seen.width - seen.right <= 32, `${seen.width - seen.right}px beside the card`)
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')
        assert.equal(await page.evaluate(() => document.activeElement === document.body), true, 'the card took the focus')
        for (const control of [card(page).getByRole('link', { name: 'See the station' }), card(page).getByRole('button', { name: 'Close' })]) {
            const { top, bottom } = await box(control)
            assert.ok(bottom - top >= 43.5, `${bottom - top}px to tap`)
        }
        await shot(page, `deployment-${width}`)

        await card(page).getByRole('button', { name: 'Close' }).click()
        await later(page, 500)
        await card(page).waitFor({ state: 'hidden' })
        await page.clock.fastForward(24 * HOUR)
        await load(page)
        await later(page, 2000)
        assert.equal(await card(page).count(), 0)
    })

test('the Deployment Update leaves by itself, and comes back on two more days', async ({ visit }) => {
    const page = await unseen(visit, '/market/')
    await later(page, 1500)
    await card(page).waitFor()

    // Pointed at, it waits; then it leaves 3 seconds after the pointer does.
    await card(page).hover()
    await later(page, 20_000)
    assert.equal(await card(page).count(), 1)
    await page.mouse.move(5, 5)
    await later(page, 2000)
    assert.equal(await card(page).count(), 1)
    await later(page, 2000)
    await card(page).waitFor({ state: 'hidden' })

    await load(page)
    await later(page, 2000)
    assert.equal(await card(page).count(), 0, 'it came back the same day')

    for (const day of [2, 3]) {
        await page.clock.fastForward(24 * HOUR)
        await load(page)
        await later(page, 1500)
        await card(page).waitFor()
        await later(page, 8000)
        assert.equal(await card(page).count(), 1, `day ${day}: it left early`)
        await later(page, 3000)
        await card(page).waitFor({ state: 'hidden' })
    }
    await page.clock.fastForward(24 * HOUR)
    await load(page)
    await later(page, 2000)
    assert.equal(await card(page).count(), 0, 'it came a fourth time')
})

test('the Deployment Update waits while it has the focus', async ({ visit }) => {
    const page = await unseen(visit, '/market/')
    await later(page, 1500)
    await card(page).getByRole('link').focus()
    await later(page, 20_000)
    assert.equal(await card(page).count(), 1)
    await page.evaluate(() => document.activeElement.blur())
    await later(page, 4000)
    await card(page).waitFor({ state: 'hidden' })
})

test('the Deployment Update opens its page, and is done with', async ({ visit }) => {
    const page = await unseen(visit, '/market/')
    await later(page, 1500)
    await card(page).getByRole('link', { name: 'See the station' }).click()
    await page.waitForURL('**/structures/60015176/')
    await later(page, 2000)
    assert.equal(await card(page).count(), 0, 'it is on its own page')
    await page.clock.fastForward(24 * HOUR)
    await page.goto(new URL('/market/', page.url()).href, { waitUntil: 'networkidle' })
    await later(page, 2000)
    assert.equal(await card(page).count(), 0)
})

test('the Deployment Update stays while the pilot moves to another page', async ({ visit }) => {
    const page = await unseen(visit, '/market/')
    await later(page, 1500)
    await card(page).waitFor()
    await page.evaluate(() => { window.same_document = true })
    await page.locator('.neocom a[href="/fleets/upcoming/"]').first().click()
    await page.waitForURL('**/fleets/upcoming/')
    await later(page, 2000)
    assert.equal(await page.evaluate(() => window.same_document), true, 'the page was loaded anew')
    assert.equal(await card(page).count(), 1)
    const { right, left } = await box(card(page))
    assert.ok(right - left > 300, 'it lost its style')
    await later(page, 10_000)
    await card(page).waitFor({ state: 'hidden' })
})

test('the Deployment Update waits for the analytics question', async ({ visit }) => {
    const { page } = await visit('member', '/market/', { expect_status: 200 })
    await page.addInitScript(() => {
        const real = Intl.DateTimeFormat.prototype.resolvedOptions
        Intl.DateTimeFormat.prototype.resolvedOptions = function () { return { ...real.call(this), timeZone: 'Europe/Paris' } }
    })
    await forget(page)
    await page.clock.install()
    await load(page)
    const question = page.getByRole('region', { name: 'Count your visit?' })
    await question.waitFor()
    await later(page, 5000)
    assert.equal(await card(page).count(), 0)
    await question.getByRole('button', { name: 'No thanks' }).click()
    await later(page, 1500)
    await card(page).waitFor()
})

for (const [path, strip, width] of [
    ['/industry/loyalty/offers/', '.loyalty-convert__copy', 'phone'],
    ['/alliance/corporations/', '.dock', 'phone'],
    ['/alliance/corporations/', '.dock', 'desktop'],
])
    test(`the Deployment Update leaves the buttons pinned on ${path} free (${width})`, async ({ visit }) => {
        const page = await unseen(visit, path, { width })
        await page.locator(strip).waitFor()
        await later(page, 1500)
        await at_rest(page)
        const seen = await box(card(page))
        const pinned = await box(page.locator(strip))
        assert.ok(seen.bottom <= pinned.top, `the card ends at ${seen.bottom}, the strip starts at ${pinned.top}`)
        assert.ok(seen.top >= 0)
        await shot(page, `deployment-strip-${width}-${path.split('/')[2]}`)
    })
