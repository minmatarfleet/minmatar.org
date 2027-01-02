// Affiliations (#3875): the list, a group's page, and who sees what, on the groups that
// backend/app/management/commands/_affiliations.py seeds. "fc" is a Fleet Commander,
// "member" an ordinary pilot. Finding a group or a pilot by name asks ESI, so only
// groups we already know are searched here.

import { assert, test } from '../harness.mjs'

const ENEMY = '/universe/affiliations/alliance/99000924/'
// Picking a system reads the SDE.
const SDE = { needs_sde: true }
const FRIEND = '/universe/affiliations/alliance/99000921/'
const FRENEMY = '/universe/affiliations/alliance/99000922/'
const UNSAVED = '/universe/affiliations/alliance/99000926/'
const shot = (name) => `${process.env.E2E_SHOTS ?? '/tmp'}/affiliations-${name}.png`

// The tab row measures itself just after the page or a change is drawn.
const fits = async (page) =>
    page.waitForFunction(() => document.documentElement.scrollWidth <= window.innerWidth + 1, null, { timeout: 3000 })
        .catch(() => assert.fail('the page overflows sideways'))

// A tab that doesn't fit the row on a phone is in its More menu.
const open_tab = async (group, name) => {
    const tab = group.getByRole('tab', { name })
    const more = group.getByRole('button', { name: 'More sections' })
    await tab.or(more).first().waitFor()
    if (await tab.count()) return tab.click()
    await more.click()
    await group.page().locator('.action-menu__list a').filter({ hasText: name, visible: true }).click()
}

const pick_system = async (dialog, name) => {
    await dialog.getByRole('combobox', { name: 'System' }).fill(name)
    await dialog.getByRole('option', { name: new RegExp(name) }).first().click()
}

// The question names what goes away.
const confirm = async (page, target, action) => {
    const question = page.getByRole('dialog').filter({ has: page.getByRole('button', { name: 'Keep' }) }).filter({ visible: true })
    await question.getByText(target).first().waitFor()
    await question.getByRole('button', { name: action, exact: true }).click()
}

/** The toast that says what was done. */
const said = (page, text) => page.locator('.toasts').getByText(text, { exact: true }).waitFor()

for (const width of ['desktop', 'phone']) {
    test(`a pilot reads the standings and finds a group @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/universe/affiliations/', { width, expect_status: 200 })
        const main = page.locator('main')
        for (const name of ['Harbor Lights', 'Copper Wake', 'Quiet Orbit', 'Glass Lantern'])
            await main.getByText(name).first().waitFor()
        const text = await main.textContent()
        assert.match(text, /Stages in Huola/)
        assert.match(text, /Talking about docking in Huola/)
        assert.match(text, /2 structures/)
        assert.doesNotMatch(text, /Kourmonen/, 'a pilot is told of a staging that is for Fleet Commanders')
        await fits(page)
        await page.screenshot({ path: shot(`list-${width}`), fullPage: true })

        await main.getByRole('searchbox', { name: 'Find any group in EVE' }).pressSequentially('lantern')
        const results = page.locator('#standing-find-results')
        await results.getByText('Lantern Choir').waitFor()
        await page.screenshot({ path: shot(`find-${width}`) })
        await results.getByRole('link', { name: /Lantern Choir/ }).click()
        await page.waitForURL(`**${UNSAVED}`)
        assert.equal(await page.locator('main').getByRole('button', { name: 'Set standing' }).count(), 0)
    })

    test(`an enemy's page shows each pilot what is for them @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', ENEMY, { width, expect_status: 200 })
        const group = page.locator('#standing-group')
        await group.getByText('Hidden Keepstar').waitFor()
        assert.match(await group.textContent(), /40 Abaddon/)
        await group.getByText('Little Lantern').waitFor()
        await fits(page)
        await page.screenshot({ path: shot(`enemy-${width}`), fullPage: true })
        await group.getByRole('tab', { name: 'Structures' }).click()
        await group.getByText('Lamp Room').waitFor()
        await fits(page)
        await page.screenshot({ path: shot(`structures-${width}`), fullPage: true })
        await group.getByRole('tab', { name: 'Notes' }).click()
        await group.getByText('Bridges from the Keepstar.').waitFor()
        await page.screenshot({ path: shot(`notes-${width}`), fullPage: true })
        assert.doesNotMatch(await page.content(), /leader wants to talk/)

        const { page: member } = await visit('member', ENEMY, { width, expect_status: 200 })
        const html = await member.content()
        assert.match(html, /Their Fortizar/)
        assert.doesNotMatch(html, /Hidden Keepstar|Bridges from|leader wants|Abaddon|Diplomats|Moon Drill|Not theirs/)
        assert.match(html, /142 kills/)
        assert.equal(await member.locator('#standing-action').count(), 0)
        await member.screenshot({ path: shot(`enemy-member-${width}`), fullPage: true })
    })
}

for (const width of ['desktop', 'phone']) {
    test(`an FC confirms a recommendation and undoes it @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', ENEMY, { width, expect_status: 200 })
        const group = page.locator('#standing-group')
        await group.getByRole('link', { name: 'All 2' }).click()
        const open = group.getByRole('button', { name: 'Kills behind Metenox Moon Drill, Lamaa' })
        await open.click()
        await group.getByRole('link', { name: /^Open the kill/ }).first().waitFor()
        await fits(page)
        await page.screenshot({ path: shot(`recommendations-${width}`), fullPage: true })
        await group.getByRole('button', { name: 'How we work this out' }).click()
        const dialog = page.getByRole('dialog').filter({ visible: true })
        await dialog.getByText('They lose a skyhook').waitFor()
        await page.waitForTimeout(500)
        await page.screenshot({ path: shot(`how-${width}`) })
        await page.keyboard.press('Escape')
        await dialog.waitFor({ state: 'hidden' })

        const panel = group.getByRole('tabpanel', { name: 'Recommendations' })
        await panel.getByRole('button', { name: 'Confirm Metenox Moon Drill, Lamaa' }).click()
        await panel.getByText('Metenox Moon Drill in Lamaa added to Structures').waitFor()
        await said(page, 'Metenox Moon Drill, Lamaa confirmed')
        await page.screenshot({ path: shot(`confirmed-${width}`) })
        await open_tab(group, 'Structures')
        await group.getByText('VII, moon 4').filter({ visible: true }).waitFor()
        await open_tab(group, 'Overview')
        await group.getByRole('link', { name: 'All 1' }).click()
        await panel.getByRole('button', { name: /^Undo/ }).click()
        await open.waitFor()
        await open.click()
        await panel.getByRole('button', { name: 'Not theirs: Metenox Moon Drill, Lamaa' }).click()
        await panel.getByText('Not theirs: Metenox Moon Drill in Lamaa').waitFor()
        await panel.getByRole('button', { name: /^Undo/ }).click()
        await open.waitFor()
    })
}

for (const width of ['desktop', 'phone']) {
    test(`an FC saves an agreement with two groups, changes it and ends it @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', FRENEMY, { width, expect_status: 200 })
        const group = page.locator('#standing-group')
        assert.equal(await group.getByRole('tab', { name: 'Agreements' }).count(), 0)
        await page.locator('#standing-action').getByRole('button', { name: 'Add', exact: true }).click()
        const dialog = page.getByRole('dialog').filter({ visible: true })
        await dialog.getByRole('button', { name: 'Agreement' }).click()
        // A term's name ticks both sides; a box ticks one. Its drawn box covers the input: force.
        await dialog.getByRole('button', { name: 'Drills' }).click()
        assert.ok(await dialog.getByRole('checkbox', { name: 'They: Drills' }).isChecked())
        await dialog.getByRole('checkbox', { name: 'We: Miners' }).check({ force: true })
        const region = dialog.getByRole('combobox', { name: 'Add a region' })
        await region.fill('metrop')
        await dialog.getByRole('option', { name: 'Metropolis' }).waitFor()
        assert.equal(await region.evaluate((field) => field.validationMessage), 'Pick the region from the list, or clear this.')
        await dialog.getByRole('option', { name: 'Metropolis' }).click()
        await dialog.getByRole('checkbox', { name: 'We: Metropolis' }).uncheck({ force: true })
        await dialog.getByRole('combobox', { name: 'Other groups in it' }).fill('Harbor')
        const option = dialog.getByRole('option', { name: 'Harbor Lights' })
        await option.waitFor()
        // Typed but not picked: the form says so instead of leaving the group out.
        assert.equal(await dialog.getByRole('combobox', { name: 'Other groups in it' }).evaluate((field) => field.validationMessage), 'Pick the group from the list, or clear this.')
        await option.click()
        await dialog.getByRole('button', { name: 'Remove Harbor Lights' }).waitFor()
        await dialog.getByRole('radio', { name: 'No', exact: true }).check()
        await page.waitForTimeout(500)
        await page.screenshot({ path: shot(`agreement-form-${width}`) })
        // Nobody is picked beforehand, and it isn't saved without.
        await dialog.getByRole('button', { name: 'Save', exact: true }).click()
        assert.equal(await dialog.getByRole('radio', { name: 'Everyone', exact: true }).evaluate((field) => field.validity.valueMissing), true)
        await dialog.getByRole('radio', { name: 'Alliance, no trials' }).check()
        await dialog.getByRole('button', { name: 'Save', exact: true }).click()
        await dialog.waitFor({ state: 'hidden' })

        await open_tab(group, 'Agreements')
        await group.getByText('Stay out of our fights in').waitFor()
        // What a side left out isn't said while it promised something else.
        assert.match(await group.locator('.standing-agreement').textContent(), /Don't shoot their.*Drills.*Miners.*Don't shoot our.*Drills.*Stay out of our fights in\s*Metropolis/s)
        assert.equal(await group.getByText('No promise').count(), 0)
        await group.getByAltText('Harbor Lights').waitFor()
        await fits(page)
        await page.screenshot({ path: shot(`agreement-${width}`), fullPage: true })

        // "member" isn't a full member yet: nothing tells them there is one.
        const { page: hidden } = await visit('member', FRENEMY, { width, expect_status: 200 })
        assert.doesNotMatch(await hidden.locator('main').innerHTML(), /agreement|Metropolis|no trials/i)

        const change = group.getByRole('button', { name: 'Change Agreement with Copper Wake' })
        await change.click()
        await dialog.getByRole('textbox', { name: 'Agreed with' }).fill('Wick Harbormaster')
        assert.ok(await dialog.getByRole('checkbox', { name: 'They: Metropolis' }).isChecked())
        await dialog.getByRole('radio', { name: 'Everyone', exact: true }).check()
        await dialog.getByRole('button', { name: 'Save', exact: true }).click()
        await dialog.waitFor({ state: 'hidden' })
        await group.getByText('Agreed with Wick Harbormaster').waitFor()

        // The other group has it too, next to its own.
        const { page: other } = await visit('member', FRIEND, { width, expect_status: 200 })
        await open_tab(other.locator('#standing-group'), 'Agreements')
        await other.getByText('Don\'t shoot anything of theirs').waitFor()
        await other.getByText('Stay out of our fights in').waitFor()
        assert.equal(await other.getByRole('button', { name: /^Change/ }).count(), 0)
        await fits(other)
        await other.screenshot({ path: shot(`agreements-member-${width}`), fullPage: true })

        // The list says what we have to keep to, and nothing of what they do.
        const { page: list } = await visit('member', '/universe/affiliations/', { width, expect_status: 200 })
        await list.getByText('Don\'t shoot drills and miners').first().waitFor()
        assert.doesNotMatch(await list.locator('main').textContent(), /Metropolis/)
        await list.screenshot({ path: shot(`agreements-list-${width}`), fullPage: true })

        await change.click()
        await dialog.getByRole('button', { name: 'End agreement' }).click()
        await confirm(page, 'Agreement with Copper Wake', 'End agreement')
        await group.getByText(/^Ended \d+ \w+/).waitFor()
        await page.waitForTimeout(500)
        await page.screenshot({ path: shot(`agreements-ended-${width}`) })
        await group.getByRole('button', { name: 'Remove Agreement with Copper Wake' }).click()
        await confirm(page, 'Agreement with Copper Wake', 'Remove')
        await group.getByRole('tab', { name: 'Agreements' }).waitFor({ state: 'detached' })
    }, SDE)
}

test('an FC adds stagings one after another, changes one and removes it', async ({ visit }) => {
    const { page } = await visit('fc', FRIEND, { width: 'desktop', expect_status: 200 })
    const group = page.locator('#standing-group')
    await page.screenshot({ path: shot('friend'), fullPage: true })
    await page.locator('#standing-action').getByRole('button', { name: 'Add', exact: true }).click()
    const dialog = page.getByRole('dialog').filter({ visible: true })
    await dialog.getByRole('button', { name: 'Staging' }).waitFor()
    await page.waitForTimeout(500)
    await page.screenshot({ path: shot('add') })
    await dialog.getByRole('button', { name: 'Staging' }).click()
    await pick_system(dialog, 'Huola')
    await dialog.getByRole('textbox', { name: 'Where' }).fill('Dock Nine')
    await dialog.getByRole('radio', { name: 'Capitals' }).check()
    await page.screenshot({ path: shot('add-staging') })
    await dialog.getByRole('button', { name: 'Save and add another' }).click()

    // Saved behind the form, which is open and empty again.
    await group.getByText('Dock Nine').waitFor()
    await dialog.getByRole('button', { name: 'Save and add another' }).waitFor()
    await said(page, 'Staging added')
    await page.screenshot({ path: shot('add-another') })
    assert.equal(await dialog.getByRole('textbox', { name: 'Where' }).inputValue(), '')
    await page.keyboard.press('Escape')
    await dialog.waitFor({ state: 'hidden' })

    await group.getByRole('button', { name: 'Huola' }).click()
    await dialog.getByRole('textbox', { name: 'Where' }).fill('Dock Ten')
    await dialog.getByRole('button', { name: 'Save', exact: true }).click()
    await group.getByText('Dock Ten').waitFor()
    await said(page, 'Staging saved')
    await group.getByRole('button', { name: 'Huola' }).click()
    await dialog.getByRole('button', { name: 'Remove' }).click()
    await confirm(page, /Huola/, 'Remove')
    await group.getByText('Dock Ten').waitFor({ state: 'detached' })
}, SDE)

test('a refused record keeps the form open with what was typed', async ({ visit }) => {
    const { page } = await visit('fc', FRIEND, { width: 'phone', expect_status: 200 })
    await page.locator('#standing-action').getByRole('button', { name: 'Add', exact: true }).click()
    const dialog = page.getByRole('dialog').filter({ visible: true })
    await dialog.getByRole('button', { name: 'Ship cache' }).click()
    await pick_system(dialog, 'Huola')
    await dialog.getByLabel('Paste the D-scan, or type the ships').fill('forty of something')
    await dialog.getByRole('button', { name: 'Save', exact: true }).click()
    await dialog.getByRole('alert').filter({ hasText: /\w/ }).waitFor()
    await page.screenshot({ path: shot('refused-phone') })
    assert.equal(await dialog.getByLabel('Paste the D-scan, or type the ships').inputValue(), 'forty of something')
}, SDE)

test('an FC sets a standing, writes a note and takes the group off the list', async ({ visit }) => {
    const { page } = await visit('fc', UNSAVED, { width: 'desktop', expect_status: 200 })
    const group = page.locator('#standing-group')
    await page.screenshot({ path: shot('unsaved'), fullPage: true })
    await page.locator('#standing-action').getByRole('button', { name: 'Set standing' }).click()
    const dialog = page.getByRole('dialog').filter({ visible: true })
    const talks = dialog.getByRole('textbox', { name: /talking about/ })
    assert.equal(await talks.isVisible(), false)
    await dialog.getByRole('radio', { name: 'Developing' }).check()
    await talks.fill('shared timers')
    await page.screenshot({ path: shot('set-developing') })
    await dialog.getByRole('button', { name: 'Save', exact: true }).click()
    await group.getByRole('button', { name: 'Edit group' }).click()
    assert.equal(await talks.inputValue(), 'shared timers')
    await dialog.getByRole('radio', { name: 'Neutral' }).check()
    assert.equal(await talks.isVisible(), false)
    await page.waitForTimeout(500)
    await page.screenshot({ path: shot('set-standing') })
    await dialog.getByRole('button', { name: 'Save', exact: true }).click()
    // The page is drawn again; a dialog opened before that goes with the old one.
    await group.locator('.standing-group__about').getByText('Neutral').first().waitFor()
    await page.locator('#standing-action').getByRole('button', { name: 'Add', exact: true }).click()
    await dialog.getByRole('button', { name: 'Note' }).click()
    await dialog.getByRole('textbox', { name: 'Note' }).fill('Sings at midnight.')
    await dialog.getByRole('button', { name: 'Save', exact: true }).click()
    await dialog.waitFor({ state: 'hidden' })
    await group.getByRole('tab', { name: 'Notes' }).click()
    await group.getByText('Sings at midnight.').waitFor()

    await group.getByRole('button', { name: 'Edit group' }).click()
    await dialog.getByRole('button', { name: 'Remove standing' }).click()
    await confirm(page, /Lantern Choir/, 'Remove standing')
    await page.waitForURL('**/universe/affiliations/')
    await said(page, 'Lantern Choir removed')
    // The note is kept, so the group is still there, without a standing.
    const left = page.locator('#standing-list section').filter({ has: page.getByRole('heading', { name: 'No standing yet' }) })
    await left.getByRole('link', { name: /Lantern Choir/ }).waitFor()
})

// The second round (#4191). "scout" is in Recon and no Fleet Commander. A group for each
// width, so that neither run finds what the other saved.
const NO_STANDING = '/universe/affiliations/alliance/99000929/'
const BARE = { desktop: '/universe/affiliations/alliance/99000927/', phone: '/universe/affiliations/alliance/99000928/' }
const TO_ADD = {
    desktop: { name: 'Tin Weather Alliance', path: '/universe/affiliations/alliance/99000931/' },
    phone: { name: 'Salt Weather Alliance', path: '/universe/affiliations/alliance/99000932/' },
}

for (const width of ['desktop', 'phone']) {
    test(`an FC adds a group from the list @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', '/universe/affiliations/', { width, expect_status: 200 })
        const main = page.locator('main')
        await main.getByRole('heading', { name: 'No standing yet' }).waitFor()
        await main.getByRole('link', { name: /Order of the Paper Kite/ }).waitFor()
        assert.doesNotMatch(await main.textContent(), /Staging not known/)
        await fits(page)
        await page.screenshot({ path: shot(`tiles-${width}`), fullPage: true })

        const open = page.getByRole('button', { name: 'Add group' }).filter({ visible: true })
        await open.click()
        const dialog = page.getByRole('dialog').filter({ visible: true })
        const search = dialog.getByRole('combobox', { name: 'Alliance or corporation' })
        await search.fill('weather')
        await dialog.getByRole('option', { name: TO_ADD[width].name }).waitFor()
        await page.waitForTimeout(400)
        await page.screenshot({ path: shot(`add-find-${width}`) })
        await dialog.getByRole('option', { name: TO_ADD[width].name }).click()
        await dialog.locator('strong').getByText(TO_ADD[width].name).waitFor()
        // Changing one's mind goes back to what the search found.
        await dialog.getByRole('button', { name: 'Change' }).click()
        assert.equal(await search.inputValue(), 'weather')
        await dialog.getByRole('option', { name: TO_ADD[width].name }).click()
        await dialog.getByRole('radio', { name: 'Neutral' }).check()
        await page.waitForTimeout(400)
        await page.screenshot({ path: shot(`add-standing-${width}`) })
        await dialog.getByRole('button', { name: 'Add group' }).click()
        await page.waitForURL(`**${TO_ADD[width].path}`)
        await said(page, `${TO_ADD[width].name} added`)
        await page.locator('#standing-group').getByText('Neutral').first().waitFor()
    })

    test(`Recon fills in an enemy, and is offered nothing else @${width}`, async ({ visit }) => {
        const { page } = await visit('scout', BARE[width], { width, expect_status: 200 })
        const group = page.locator('#standing-group')
        await group.getByRole('button', { name: 'Add staging' }).waitFor()
        await group.getByRole('button', { name: 'Add ship cache' }).waitFor()
        assert.equal(await group.getByRole('button', { name: 'Edit group' }).count(), 0)
        await fits(page)
        await page.screenshot({ path: shot(`recon-${width}`), fullPage: true })

        await page.locator('#standing-action').getByRole('button', { name: 'Add', exact: true }).click()
        const dialog = page.getByRole('dialog').filter({ visible: true })
        await dialog.getByRole('button', { name: 'Note' }).waitFor()
        assert.equal(await dialog.getByRole('button', { name: /Agreement|Contact/ }).count(), 0)
        await page.waitForTimeout(400)
        await page.screenshot({ path: shot(`recon-add-${width}`) })
        await page.keyboard.press('Escape')
        await dialog.waitFor({ state: 'hidden' })

        await group.getByRole('button', { name: 'Add staging' }).click()
        await dialog.getByRole('radio', { name: 'Fleet Commanders and Recon' }).waitFor()
        assert.equal(await dialog.getByRole('radio', { name: 'Diplomats' }).count(), 0)
        await pick_system(dialog, 'Huola')
        await dialog.getByRole('textbox', { name: 'Where' }).fill('Their Fortizar')
        await page.waitForTimeout(400)
        await page.screenshot({ path: shot(`recon-staging-${width}`) })
        await dialog.getByRole('button', { name: 'Save', exact: true }).click()
        await group.getByText('Their Fortizar').waitFor()
        await group.getByRole('button', { name: 'Add ship cache' }).waitFor()
        await fits(page)
        await page.screenshot({ path: shot(`recon-saved-${width}`), fullPage: true })

        const { page: list } = await visit('scout', '/universe/affiliations/', { width, expect_status: 200 })
        await list.locator('main').getByText('Harbor Lights').waitFor()
        assert.equal(await list.getByRole('button', { name: 'Add group' }).count(), 0)
    }, SDE)
}

test('Recon can fill in a group without a standing, and a pilot sees no gap', async ({ visit }) => {
    const { page } = await visit('scout', NO_STANDING, { expect_status: 200 })
    await page.locator('#standing-group').getByRole('button', { name: 'Add ship cache' }).waitFor()
    await page.locator('#standing-action').getByRole('button', { name: 'Add', exact: true }).waitFor()
    assert.equal(await page.getByRole('button', { name: 'Set standing' }).count(), 0)
    const { page: member } = await visit('member', BARE.desktop, { expect_status: 200 })
    await member.locator('#standing-group').waitFor()
    assert.equal(await member.getByRole('button', { name: /^Add/ }).count(), 0)
    const { page: list } = await visit('member', '/universe/affiliations/', { expect_status: 200 })
    await list.locator('main').getByText('Harbor Lights').waitFor()
    assert.doesNotMatch(await list.locator('main').textContent(), /No standing yet|Paper Kite/)
})

test('a link shared before Affiliations moved to Universe opens the same group (#4246)', async ({ visit }) => {
    const { page } = await visit('member', ENEMY.replace('/universe/', '/intel/'), { expect_status: 200 })
    assert.equal(new URL(page.url()).pathname, ENEMY)
    const crumbs = await page.locator('ol.crumbs > li').evaluateAll((items) =>
        items.map((item) => (item.querySelector('button, a') ?? item).textContent.trim()))
    assert.deepEqual(crumbs.slice(0, 2), ['Universe', 'Affiliations'])
}, { read_only: true })

const LEAGUE_ALLIANCE = '/universe/affiliations/alliance/99000941/'
const toast_says = (page, text) => page.locator('.toasts__toast').filter({ hasText: text }).first().waitFor()

for (const width of ['desktop', 'phone']) {
    test(`a pilot reads a coalition, one of its alliances and every agreement @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/universe/affiliations/', { width, expect_status: 200 })
        const main = page.locator('main')
        const tile = main.getByRole('link', { name: /The Birch League 7 alliances/ })
        assert.match(await tile.textContent(), /7 alliances.*Don't shoot XL and L structures/s)
        assert.doesNotMatch(await main.textContent(), /Tallow Street Team/, 'an alliance in a coalition has no tile of its own')
        await main.getByRole('searchbox', { name: 'Find any group in EVE' }).pressSequentially('tallow str')
        await page.locator('#standing-find-results').getByText('In The Birch League').waitFor()

        const { page: league } = await visit('member', await tile.getAttribute('href'), { width, expect_status: 200 })
        const group = league.locator('#standing-group')
        await group.getByRole('link', { name: 'Hearthguard Federation' }).waitFor()
        assert.equal(await group.getByRole('link', { name: 'Sons of Birch' }).isVisible(), width === 'desktop')
        if (width === 'phone') {
            await group.getByRole('button', { name: 'Show all 7' }).click()
            await group.getByRole('link', { name: 'Sons of Birch' }).waitFor()
        }
        assert.equal(await league.getByRole('button', { name: 'Edit coalition' }).count(), 0)
        await fits(league)
        await league.screenshot({ path: shot(`coalition-${width}`), fullPage: true })

        const { page: alliance } = await visit('member', LEAGUE_ALLIANCE, { width, expect_status: 200 })
        await alliance.getByRole('link', { name: 'In The Birch League' }).waitFor()
        await open_tab(alliance.locator('#standing-group'), 'Agreements')
        await alliance.getByRole('link', { name: 'From The Birch League' }).waitFor()
        await fits(alliance)
        await alliance.screenshot({ path: shot(`coalition-alliance-${width}`), fullPage: true })

        await page.getByRole('link', { name: 'Agreements', exact: true }).click()
        await page.waitForURL('**/universe/affiliations/agreements/')
        const rows = page.getByRole('list', { name: 'Every agreement' })
        const row = rows.getByRole('link', { name: /The Birch League/ })
        await row.waitFor()
        await fits(page)
        await page.waitForTimeout(500)
        await page.screenshot({ path: shot(`agreements-all-${width}`), fullPage: true })
        await row.click()
        await page.waitForURL('**/universe/affiliations/coalition/*/#agreements')
        await page.getByText('Agreed with Kael Ordane').waitFor()
        await page.screenshot({ path: shot(`coalition-agreement-${width}`), fullPage: true })
    })

    test(`an FC makes a coalition, changes it and breaks it up @${width}`, async ({ visit }) => {
        const [first, partner] = width === 'phone' ? ['Silver Grove', 'Duskfall'] : ['Slate Society', 'Greenway']
        const name = `The ${first} Pact`
        const { page } = await visit('fc', '/universe/affiliations/', { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Add group' }).first().click()
        const dialog = page.getByRole('dialog').filter({ visible: true })
        await page.waitForTimeout(400)
        await page.screenshot({ path: shot(`add-group-${width}`) })
        await dialog.getByRole('button', { name: 'Make a coalition' }).click()
        await dialog.getByRole('textbox', { name: 'Name' }).fill(name)
        await dialog.getByRole('radio', { name: 'Frenemy' }).check()
        const search = dialog.getByRole('combobox', { name: 'Alliances' })
        // One that is in a coalition already can't be added.
        await search.fill('tallow str')
        await dialog.getByRole('option', { name: /Tallow Street Team/ }).click()
        await dialog.getByText('Tallow Street Team is in The Birch League already.').waitFor()
        await search.fill(first)
        await dialog.getByRole('option', { name: new RegExp(first) }).click()
        await dialog.getByText(`Flies with ${first}`).waitFor()
        await page.screenshot({ path: shot(`coalition-new-${width}`) })
        // One alliance is no coalition: the form keeps what was typed.
        await dialog.getByRole('button', { name: 'Make a coalition' }).click()
        await dialog.getByText(/at least two alliances/i).waitFor()
        await dialog.getByRole('button', { name: `Add ${partner}` }).click()
        await dialog.getByRole('button', { name: `Remove ${partner}` }).waitFor()
        await dialog.getByRole('button', { name: 'Make a coalition' }).click()
        await page.waitForURL('**/universe/affiliations/coalition/*/')
        await toast_says(page, `${name} added`)
        await page.getByText('2 alliances', { exact: true }).waitFor()

        await page.getByRole('button', { name: 'Edit coalition' }).click()
        await dialog.getByRole('textbox', { name: 'Name' }).fill(`${name} Two`)
        await dialog.getByRole('radio', { name: 'Enemy', exact: true }).check()
        await page.waitForTimeout(400)
        await page.screenshot({ path: shot(`coalition-edit-${width}`) })
        await dialog.getByRole('button', { name: 'Save', exact: true }).click()
        await toast_says(page, `${name} Two saved`)
        await page.getByRole('heading', { name: `${name} Two` }).waitFor()

        // Two is the fewest: the last one can't be taken out.
        const coalition_url = page.url()
        await page.getByRole('link', { name: partner }).click()
        await page.getByRole('button', { name: `Take out of ${name} Two` }).click()
        await confirm(page, partner, `Take out of ${name} Two`)
        await toast_says(page, `${partner} wasn't taken out of ${name} Two`)

        await page.goto(coalition_url)
        await page.getByRole('button', { name: 'Edit coalition' }).click()
        await dialog.getByRole('button', { name: 'Break up coalition' }).click()
        await confirm(page, `${name} Two`, 'Break up coalition')
        await page.waitForURL('**/universe/affiliations/')
        await toast_says(page, `${name} Two broken up`)
    })
}
