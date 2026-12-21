// The Fleet Commanders group's Members tab (#3702): the commanders in rank
// tiers. The seed puts the admin in it as
// Strategic FC and the fc persona unranked; nobody holds a chief seat. Only the
// admin holds tribes.roster.view in the seed, which every group's roster needs.

import { assert, test } from '../harness.mjs'

const PATH = '/alliance/tribes/960/961#members'
const OTHER_GROUP = '/alliance/tribes/901/902#members'

const tier_titles = async (panel) =>
    (await panel.locator('.fleet-commanders__tier-title').allTextContents())
        .map((text) => text.replace(/\s+/g, '').trim())

for (const width of ['desktop', 'phone']) {
    test(`the commanders show in rank tiers @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PATH, { width, expect_status: 200 })
        const panel = page.locator('#tribe-group-panel-members')
        await panel.locator('.fleet-commanders').waitFor()
        assert.deepEqual(await tier_titles(panel), ['StrategicFC1', 'FC1'])
        assert.equal(await panel.locator('article.fleet-commanders__card').count(), 2)
        // The open seats still show, so they can be filled from here.
        assert.equal(await panel.locator('#tribe-chief-seats').count(), 1)
        const box = await panel.locator('.fleet-commanders').boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the tiers overflow the page')
        if (process.env.E2E_SHOTS) await panel.screenshot({ path: `${process.env.E2E_SHOTS}/fc-members-${width}.png` })
    })
}

test('Change ranks opens the rank editor, and Done shows the new tiers', async ({ visit }) => {
    const { page } = await visit('admin', PATH, { expect_status: 200 })
    const panel = page.locator('#tribe-group-panel-members')
    await panel.locator('.fleet-commanders').waitFor()
    await panel.getByRole('button', { name: 'Change ranks' }).click()
    const picker = panel.getByRole('combobox', { name: 'Rank of Fleet Commander' })
    await picker.waitFor()
    assert.equal(await panel.locator('.fleet-commanders').isVisible(), false)
    await Promise.all([
        page.waitForResponse((response) => response.url().includes('tribe_group_members_component') && response.request().method() === 'POST'),
        picker.selectOption({ label: 'Strategic FC' }),
    ])
    const done = panel.getByRole('button', { name: 'Done' })
    await done.waitFor()
    await Promise.all([page.waitForEvent('load'), done.click()])
    await page.locator('#tribe-group-panel-members .fleet-commanders').waitFor()
    assert.deepEqual(await tier_titles(page.locator('#tribe-group-panel-members')), ['StrategicFC2'])
})

test('other groups keep the plain roster', async ({ visit }) => {
    const { page } = await visit('admin', OTHER_GROUP, { expect_status: 200 })
    const panel = page.locator('#tribe-group-panel-members')
    await panel.locator('#tribe-group-members').waitFor({ state: 'attached' })
    assert.equal(await panel.locator('.fleet-commanders').count(), 0)
})

test('the old Fleets Commanders address lands on the Members tab', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/commanders/', { expect_status: 200 })
    assert.equal(new URL(page.url()).pathname.replace(/\/$/, ''), '/alliance/tribes/960/961')
    await page.locator('#tribe-group-panel-members .fleet-commanders').waitFor()
    assert.equal(await page.locator('#fleets-hub-tab-commanders').count(), 0)
})
