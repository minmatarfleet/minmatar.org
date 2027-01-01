// The tribe group Settings tab on the settings standard (#3701): one section
// at a time from a grouped list, on the seeded Capitals / Dreadnoughts group.
// The admin is a superuser, so it also sees the Superuser sections.

import { assert, test } from '../harness.mjs'

const GROUP = '/alliance/tribes/901/902'
const page_bar = (page) => page.getByRole('region', { name: 'Page actions' })

for (const width of ['desktop', 'phone']) {
    test(`an old #chiefs link opens the section list, grouped, superuser sections last @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', `${GROUP}#chiefs`, { width, expect_status: 200 })
        const nav = page.getByRole('navigation', { name: 'Group settings' })
        await nav.waitFor()
        const text = await nav.innerText()
        for (const label of ['Profile', 'About page', 'Chiefs', 'Requirements', 'Ranks', 'Discord', 'Second server', 'Members', 'Superuser', 'Rules and switches', 'Change log'])
            assert.match(text, new RegExp(label, 'i'), `the list has ${label}`)
        assert.ok(text.toLowerCase().lastIndexOf('superuser') > text.toLowerCase().lastIndexOf('publishing'), 'Superuser comes last')
        // The first section loads when it comes into view (below the list on a phone).
        await page.locator('#tribe-group-settings-content').scrollIntoViewIfNeeded()
        await page.locator('#tribe-group-settings-content h2').first().waitFor()
        const box = await page.locator('#tribe-group-settings').boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the Settings tab overflows the page')
        await page.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/tribe-settings-${width}.png`, fullPage: true })
    })
}

test('picking a section loads it in place and puts it in the address bar', async ({ visit }) => {
    const { page } = await visit('admin', `${GROUP}#chiefs`, { expect_status: 200 })
    const nav = page.getByRole('navigation', { name: 'Group settings' })
    await nav.getByRole('link', { name: 'Rules and switches' }).click()
    await page.locator('#tribe-group-rules').waitFor()
    assert.match(page.url(), /section=rules/)
    assert.equal(await nav.getByRole('link', { name: 'Rules and switches' }).getAttribute('aria-current'), 'page')
})

for (const width of ['desktop', 'phone']) {
    test(`a superuser hides a group's members with the Hide members switch @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', `${GROUP}?section=rules#chiefs`, { width, expect_status: 200 })
        // The section loads when it comes into view (below the list on a phone).
        await page.locator('#tribe-group-settings-content').scrollIntoViewIfNeeded()
        const form = page.locator('#tribe-group-rules')
        const set_hidden = async (hidden) => {
            const toggle = form.getByRole('checkbox', { name: 'Hide members' })
            await toggle.waitFor()
            assert.equal(await toggle.isChecked(), !hidden)
            await toggle.setChecked(hidden, { force: true })
            await page_bar(page).getByRole('button', { name: 'Save' }).click()
            const said = page.locator('.toasts__toast').getByText('Rules and switches saved')
            await said.waitFor()
            await page.locator('.toasts__toast').getByRole('button', { name: 'Close' }).click()
            await said.waitFor({ state: 'detached' })
            assert.equal(await form.getByRole('checkbox', { name: 'Hide members' }).isChecked(), hidden)
        }
        await set_hidden(true)
        await page.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/tribe-hide-members-${width}.png`, fullPage: true })
        // Put it back: other specs read this group's roster.
        await set_hidden(false)
    })
}

test('?section= opens that section, and an edit puts Save and Discard in the bottom bar', async ({ visit }) => {
    const { page } = await visit('admin', `${GROUP}?section=about#chiefs`, { expect_status: 200 })
    const form = page.locator('#tribe-group-about-settings')
    await form.waitFor()
    assert.equal(await form.locator('.setting-row').count(), 2)
    const field = form.locator('#tribe-about-description')
    const before = await field.inputValue()
    assert.equal(await page_bar(page).isVisible(), false)
    await field.fill('Dreads, on time.')
    await page_bar(page).getByText('Unsaved changes').waitFor()
    await page_bar(page).getByRole('button', { name: 'Save' }).waitFor()
    assert.equal(await page.getByRole('button', { name: /^Save/ }).filter({ visible: true }).count(), 1)
    await page_bar(page).getByRole('button', { name: 'Discard' }).click()
    await page_bar(page).waitFor({ state: 'hidden' })
    assert.equal(await field.inputValue(), before)
})

// The coordinator leads no group (the member is seated as chief by the
// chief-seats spec, so it can't stand in for a pilot who leads nothing).
test('a member who leads nothing gets no Settings tab', async ({ visit }) => {
    const { page } = await visit('coordinator', `${GROUP}#chiefs`, { expect_status: 200 })
    assert.equal(await page.getByRole('navigation', { name: 'Group settings' }).count(), 0)
})

const CHIEFS_PARTIAL = '/partials/tribe_group_settings_component/?section=chiefs&tribe_id=901&group_id=902'

test('the Chiefs section refuses a member who leads nothing', async ({ visit }) => {
    const { page } = await visit('coordinator', GROUP, { expect_status: 200 })
    const response = await page.request.get(CHIEFS_PARTIAL, { headers: { 'HX-Request': 'true' } })
    assert.equal(response.status(), 403)
})

test('the Chiefs section refuses a target that is not a number', async ({ visit }) => {
    const { page } = await visit('admin', GROUP, { expect_status: 200 })
    const response = await page.request.post(CHIEFS_PARTIAL, {
        headers: { 'HX-Request': 'true', Origin: new URL(page.url()).origin },
        form: { chief_target: 'lots' },
    })
    assert.equal(response.status(), 400)
    const shown = await page.request.get(CHIEFS_PARTIAL, { headers: { 'HX-Request': 'true' } })
    assert.equal(shown.status(), 200)
    assert.match(await shown.text(), /tribe-chief-settings-title/)
})

test('saving how many chiefs a group wants opens that many seats', async ({ visit }) => {
    const { page } = await visit('admin', GROUP, { expect_status: 200 })
    const headers = { 'HX-Request': 'true', Origin: new URL(page.url()).origin }
    const before = await (await page.request.get(CHIEFS_PARTIAL, { headers })).text()
    const target = before.match(/<input[^>]*name="chief_target"[^>]*>/)?.[0].match(/value="(\d+)"/)?.[1]
    assert.ok(target, 'the target field shows the saved number')
    const open_seats = (html) => (html.match(/Open seat/g) ?? []).length
    const saved = await page.request.post(CHIEFS_PARTIAL, { headers, form: { chief_target: String(Number(target) + 2) } })
    assert.equal(saved.status(), 200)
    const after = await saved.text()
    assert.match(after, new RegExp(`value="${Number(target) + 2}"`))
    assert.equal(open_seats(after), open_seats(before) + 2)
    // Leave the group as the other specs expect it.
    await page.request.post(CHIEFS_PARTIAL, { headers, form: { chief_target: target } })
})

for (const width of ['desktop', 'phone']) {
    test(`an invite-only group with nothing to publish shows Invite members instead of Submit application @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', GROUP, { width, expect_status: 200 })
        const shots = process.env.E2E_SHOTS ?? '/tmp'
        const headers = { 'HX-Request': 'true', Origin: new URL(page.url()).origin }
        const save = async (form) => {
            const saved = await page.request.post('/partials/tribe_group_settings_component/?section=rules&tribe_id=901&group_id=902', { headers, form })
            assert.equal(saved.status(), 200)
            return saved.headers()['hx-trigger']
        }
        const usual = { posts_enabled: 'on', fleets_enabled: 'on', events_enabled: 'on', allow_alliance_posts: 'on' }
        // A kept rule would be lost here: the seeded group has none.
        const before = await (await page.request.get('/partials/tribe_group_settings_component/?section=rules&tribe_id=901&group_id=902', { headers })).text()
        assert.doesNotMatch(before.match(/<input[^>]*name="invite_only"[^>]*>/)[0], /checked/)
        const invite = page.getByRole('button', { name: 'Invite members' })
        const create_event = page.locator('#tribe-group-panel-events a', { hasText: 'Create event' })
        assert.equal(await invite.count(), 0)
        assert.equal(await create_event.count(), 1)
        try {
            assert.match(await save({ invite_only: 'on' }), /Rules and switches saved/)
            await page.reload()
            await invite.waitFor()
            assert.equal(await create_event.count(), 0)
            assert.equal(await page.locator('#tribe-group-tab-posts').count(), 0)
            if (width === 'desktop') {
                const box = await invite.boundingBox()
                const title = await page.getByRole('heading', { level: 1 }).boundingBox()
                assert.ok(box.x > title.x + title.width, 'Invite members is right of the title')
            }
            await page.screenshot({ path: `${shots}/tribe-invite-only-${width}.png` })
            await invite.click()
            await page.getByRole('heading', { name: /^Invite to/ }).waitFor()
            await page.waitForTimeout(400)
            await page.screenshot({ path: `${shots}/tribe-invite-only-dialog-${width}.png` })
            await page.locator('#invite-search-902').pressSequentially('Vessa')
            await page.getByRole('button', { name: 'Pick Vessa Korder' }).click()
            await page.getByRole('button', { name: 'Invite 1 member' }).click()
            await page.locator('.toasts__toast').getByText('1 invited').waitFor()
            await page.screenshot({ path: `${shots}/tribe-invite-only-sent-${width}.png` })
            await page.getByRole('link', { name: 'View', exact: true }).click()
            const row = page.locator('[data-queue-row]').filter({ hasText: 'Vessa Korder', visible: true }).first()
            await row.waitFor()
            // Take it back, so the next run can invite the same pilot.
            const id = Math.abs(Number(await row.getAttribute('data-queue-row')))
            const withdrawn = await page.request.delete(`/partials/tribe_group_invitations_component/?tribe_id=901&group_id=902&invitation_id=${id}`, { headers: { ...headers, 'HX-Request': 'true' } })
            assert.equal(withdrawn.status(), 200)

            const other = await visit('fc', GROUP, { width, expect_status: 200 })
            assert.equal(await other.page.getByRole('button', { name: 'Invite members' }).count(), 0)
            assert.equal(await other.page.getByRole('button', { name: 'Submit application' }).count(), 0)
            await other.page.goto(new URL(`${GROUP}#requirements`, page.url()).toString())
            await other.page.getByText('Ask a chief for an invite.').waitFor()
            await other.page.screenshot({ path: `${shots}/tribe-invite-only-pilot-${width}.png` })
            const guest = await visit('anonymous', GROUP, { width, expect_status: 200 })
            assert.equal(await guest.page.getByText('Sign in to apply').count(), 0)
        } finally {
            // Leave the group as the other specs expect it.
            await save(usual)
        }
    })
}
