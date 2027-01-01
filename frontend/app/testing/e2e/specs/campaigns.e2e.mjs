// The seeded live, disclosed campaign ("E2E Push", backend seed_e2e).
// Signed out or without the campaigns feature, a pilot reads its Overview
// and Activity tabs and nothing else. A coordinator invited from another
// alliance reads those too, with the parts shared with them added.

import { assert, test } from '../harness.mjs'

const PATH = '/campaigns/e2e-push/'
const PORTRAIT = '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect width="64" height="64" fill="gray"/></svg>'

// The tab bar is upper-cased by CSS; read the labels as written.
const tab_labels = async (page) =>
    (await page.locator('.section-tabs-list [role="tab"]').allTextContents()).map((label) => label.trim())

for (const persona of ['anonymous', 'outsider']) {
    test(`${persona} reads the public campaign: Overview and Activity only`, async ({ visit }) => {
        const { page } = await visit(persona, PATH, { expect_status: 200 })
        const main = await page.locator('main').innerText()
        assert.match(main, /E2E Push/)
        assert.match(main, /Take the fight to them\./, 'the briefing is missing')
        assert.match(main, /Curatores Veritatis Alliance/, 'the sides are missing')
        assert.doesNotMatch(main, /Alliance members only/)
        assert.deepEqual(await tab_labels(page), ['Overview', 'Activity'])
    })
}

test('anonymous opens the Activity tab', async ({ visit }) => {
    const { page } = await visit('anonymous', `${PATH}#battles`, { expect_status: 200 })
    await page.locator('#campaign-battles').waitFor({ timeout: 30_000 })
    assert.doesNotMatch(await page.locator('#campaign-battles').innerText(), /Add battle report/i)
})

test('member still gets every tab', async ({ visit }) => {
    const { page } = await visit('member', PATH, { expect_status: 200 })
    const tabs = await tab_labels(page)
    assert.ok(tabs.includes('People'), `member tabs: ${tabs.join(', ')}`)
})

test('an invited coordinator from outside the alliance keeps Overview and Activity', async ({ visit }) => {
    const { page } = await visit('coordinator', PATH, { expect_status: 200 })
    const tabs = await tab_labels(page)
    assert.equal(tabs[0], 'Overview', `coordinator tabs: ${tabs.join(', ')}`)
    assert.ok(tabs.includes('Activity'), `coordinator tabs: ${tabs.join(', ')}`)
    // Fleets is shared with coordinators by default; the member-only tabs are not.
    assert.ok(tabs.includes('Fleets'), `coordinator tabs: ${tabs.join(', ')}`)
    assert.ok(!tabs.includes('People'), `coordinator tabs: ${tabs.join(', ')}`)
})

test('an invited coordinator opens the Activity tab on a phone', async ({ visit }) => {
    const { page } = await visit('coordinator', `${PATH}#battles`, { width: 'phone', expect_status: 200 })
    await page.locator('#campaign-battles').waitFor({ timeout: 30_000 })
})

// Settings > Coordinators: the rows are as wide as the panel beside the
// settings menu, not as the window, and the name was squeezed under its picture.
for (const [label, window_width] of [['desktop', 1440], ['small desktop', 1100], ['phone', 390]]) {
    test(`a coordinator's name fits beside their picture on ${label}`, async ({ visit }) => {
        const { page } = await visit('admin', `${PATH}?section=coordinators#settings`, { width: window_width < 500 ? 'phone' : 'desktop', expect_status: 200 })
        await page.setViewportSize({ width: window_width, height: 900 })
        // Portraits aren't loaded here, and a missing picture takes the size of its alt text.
        await page.route('https://images.evetech.net/**', (route) => route.fulfill({ contentType: 'image/svg+xml', body: PORTRAIT }))
        await page.reload()
        const row = page.locator('.campaign-coordinators [role=listitem][data-role]').filter({ hasText: 'Front Coordinator' }).first()
        await row.waitFor()
        await row.scrollIntoViewIfNeeded()
        const at = await row.evaluate((el) => {
            const box = (node) => node.getBoundingClientRect().toJSON()
            const who = el.firstElementChild
            return { row: box(el), who: box(who), picture: box(who.firstElementChild), text: box(who.lastElementChild), actions: box(el.lastElementChild) }
        })
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/coordinators-${window_width}.png` })
        assert.ok(at.text.left >= at.picture.right - 1, `the name is beside the picture: ${JSON.stringify(at)}`)
        assert.ok(at.text.width >= 180, `the name has room: ${at.text.width}px`)
        assert.ok(at.picture.width <= 40, `the picture keeps its size: ${at.picture.width}px`)
        assert.ok(at.actions.right <= at.row.right + 1, 'the actions stay inside the row')
    })
}

test('the EVE mail switch on an invite is on by default and stays off once switched off', async ({ visit }) => {
    const { page } = await visit('admin', `${PATH}?section=coordinators#settings`, { expect_status: 200 })
    const toggle = page.locator('input[name=send_mail]')
    await toggle.waitFor({ state: 'attached' })
    assert.ok(await toggle.isChecked(), 'on by default')
    await page.locator('label.switch', { has: toggle }).click()
    // No role picked: refused, so nobody is invited.
    const answered = page.waitForResponse((response) => response.request().method() === 'POST' && response.url().includes('campaign_settings_component'))
    await page.locator('.campaign-coordinators button[value=invite]').click()
    await answered
    await page.locator('.campaign-coordinators [role=alert]').waitFor()
    assert.ok(!(await page.locator('input[name=send_mail]').isChecked()), 'still off')
})
