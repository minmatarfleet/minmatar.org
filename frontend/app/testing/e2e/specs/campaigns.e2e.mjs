// The seeded live, disclosed campaign ("E2E Push", backend seed_e2e).
// Signed out or without the campaigns feature, a pilot reads its Overview
// and Activity tabs and nothing else. A coordinator invited from another
// alliance reads those too, with the parts shared with them added.

import { assert, test } from '../harness.mjs'

const PATH = '/campaigns/e2e-push/'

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
