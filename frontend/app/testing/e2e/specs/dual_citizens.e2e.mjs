// The account page asks a dual citizen for the character they fly in another
// group (#4232, docs/dual-citizens.md), and their leaders see it. Seeded by
// _dual_citizens.py. The tests follow each other: the answer first, then the
// link, which ends the ask, then a leader removing the flag.

import { assert, test } from '../harness.mjs'

const ACCOUNT = '/account/'
const MEMBERS = '/alliance/corporations/megacorp/#members'
const APPLICATION = '/alliance/corporations/application/23456/423200'
const box = (page) => page.locator('#dual-citizen')
const button = (page, name) => page.getByRole('button', { name, exact: true }).filter({ visible: true })

// The red button of the open pop-up, which has the same words as the one that opens it.
const submit = (page) => page.locator('form.dual-citizen-flag button[type="submit"]').filter({ visible: true })

async function no_sideways_scroll(page) {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

async function shot(page, name, only = null) {
    if (!process.env.E2E_SHOTS) return
    if (only) return only.screenshot({ path: `${process.env.E2E_SHOTS}/dual-citizens-${name}.png` })
    await page.screenshot({ path: `${process.env.E2E_SHOTS}/dual-citizens-${name}.png` })
}

test('a refused login says which character is ours, and the ask stays (phone)', async ({ visit }) => {
    const { page } = await visit('dual_citizen', `${ACCOUNT}?error=dual_citizen_ours&character=Rhea%20Solvan`, { width: 'phone', expect_status: 200 })
    await box(page).getByRole('alert').filter({ hasText: 'Rhea Solvan is in Minmatar Fleet' }).waitFor()
    const login = new URL(await box(page).getByRole('link', { name: 'Sign in with another character' }).getAttribute('href'))
    assert.equal(login.searchParams.get('dual_citizen'), 'true')
    await no_sideways_scroll(page)
    await shot(page, 'refused-phone')
})

test("a pilot who isn't a dual citizen tells their CEO once", async ({ visit }) => {
    const { page } = await visit('dual_citizen', ACCOUNT, { expect_status: 200 })
    await box(page).getByRole('heading', { name: 'Is Ivo Marr your dual citizen character?' }).waitFor()
    await shot(page, 'asks-desktop')
    await button(page, "I'm not a dual citizen").click()
    await page.getByLabel('What did we get wrong?').fill('I sold that character.')
    await shot(page, 'dialog-desktop')
    await button(page, 'Send to my CEO').click()
    await box(page).getByText('Your CEO will check.').waitFor()
    assert.equal(await button(page, "I'm not a dual citizen").count(), 0)
    await page.reload()
    await box(page).getByText('Your CEO will check.').waitFor()
})

const member = (page) => page.locator('#corporation-panel-members tbody.member').filter({ hasText: 'Rhea Solvan' })

async function open_member(page) {
    await member(page).first().waitFor()
    await member(page).first().getByRole('button', { name: /Rhea Solvan/ }).first().click()
    await member(page).first().getByRole('link', { name: 'zKillboard' }).waitFor()
}

// A change reloads the list, which closes the row.
async function and_list_reloads(page, change) {
    const reloaded = page.waitForResponse((response) => response.url().includes('/partials/corporation_members_table_component/'))
    await change()
    await reloaded
    await member(page).first().getByRole('link', { name: 'zKillboard' }).waitFor({ state: 'hidden' })
    await open_member(page)
}

test('a leader sees who is asked, why, and what they said', async ({ visit }) => {
    const { page } = await visit('leader', MEMBERS, { expect_status: 200 })
    await open_member(page)
    const row = member(page).first()
    await row.getByText('Dual citizen character not linked').waitFor()
    await row.getByText('Told us in voice they also fly in another alliance. By Lena Corvus.').waitFor()
    await row.getByText('I sold that character.').waitFor()
    await shot(page, 'member-desktop', row)
})

test('linking the character ends the ask and keeps the main (phone)', async ({ visit }) => {
    const { page } = await visit('dual_citizen', ACCOUNT, { width: 'phone', expect_status: 200 })
    await shot(page, 'asks-phone')
    await button(page, 'Yes, link it').click()
    await page.getByText('Ivo Marr linked').filter({ visible: true }).waitFor()
    assert.equal(await box(page).count(), 0)
    const row = page.locator('#pilots-list')
    await row.getByText('Dual citizen', { exact: true }).filter({ visible: true }).first().waitFor()
    await row.getByRole('link', { name: 'Change your dual citizen character' }).filter({ visible: true }).waitFor()
    await no_sideways_scroll(page)
    await page.waitForTimeout(500)
    const line = page.locator('#dual-citizen-linked')
    await line.scrollIntoViewIfNeeded()
    await shot(page, 'linked-phone')

    // We may have linked the wrong one: they can still say they aren't one.
    await line.getByText("I'm not a dual citizen").click()
    await page.getByLabel('What did we get wrong?').filter({ visible: true }).fill('That is my brother.')
    await button(page, 'Send to my CEO').click()
    await line.getByText('Your CEO will check.').waitFor()

    // Changing it to one of ours: the box is gone, so the page says it in passing.
    await page.goto(`${ACCOUNT}?error=dual_citizen_ours&character=Rhea%20Solvan`)
    await page.getByText('Rhea Solvan is in Minmatar Fleet').filter({ visible: true }).waitFor()
})

for (const width of ['desktop', 'phone']) {
    test(`a leader sees the linked character, removes the flag and sets it again @${width}`, async ({ visit }) => {
        const { page } = await visit('leader', MEMBERS, { width, expect_status: 200 })
        await open_member(page)
        await no_sideways_scroll(page)
        await shot(page, `member-linked-${width}`, member(page).first())
        await button(page, 'Not a dual citizen').click()
        await page.getByRole('heading', { name: "Rhea Solvan isn't a dual citizen?" }).waitFor()
        await and_list_reloads(page, () => submit(page).click())
        await button(page, 'Flag as dual citizen').click()
        await page.getByLabel('How do you know?').filter({ visible: true }).fill('Their killboard is all Northern Accord')
        await shot(page, `member-flag-${width}`)
        await and_list_reloads(page, () => submit(page).click())
        await member(page).first().getByText('Their killboard is all Northern Accord. By Lena Corvus.').waitFor({ state: 'attached' }) // History is folded on phones.
    })

    test(`a recruiter flags an applicant and takes it back @${width}`, async ({ visit }) => {
        const { page } = await visit('recruiter', APPLICATION, { width, expect_status: 200 })
        await button(page, 'Flag as dual citizen').click()
        await page.getByLabel('How do you know?').filter({ visible: true }).fill('Their killboard')
        await shot(page, `applicant-flag-${width}`)
        await submit(page).click()
        await page.getByText('Not linked yet').waitFor()
        await no_sideways_scroll(page)
        await page.waitForTimeout(600)
        await shot(page, `applicant-${width}`)
        await button(page, 'Not a dual citizen').click()
        await submit(page).click()
        await button(page, 'Flag as dual citizen').waitFor()
        assert.equal(await page.getByText('Not linked yet').count(), 0)
    })
}
