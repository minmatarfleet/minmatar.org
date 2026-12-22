// Every character's roles in one grid (#3748). The admin has a main (Damage, Support) and "Alt Pilot",
// whose Logistics and Dreadnought were filled in from skills.

import { assert, test } from '../harness.mjs'

const PAGE = '/account/tags/'
const row = (page, name) => page.getByRole('region', { name, exact: true })
const box = (scope, role) => scope.locator('label').filter({ hasText: role })
const saved_with = (page, click) => Promise.all([
    page.waitForResponse((response) => response.url().includes('character_roles_component') && response.request().method() === 'POST'),
    click(),
])
const ticked = (scope) => scope.locator('input:checked').evaluateAll((inputs) => inputs.map((input) => input.labels[0].innerText.trim() || input.labels[0].textContent.trim()))

async function no_sideways_scroll(page) {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

test('every character is a row and one click saves a role', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    const names = await page.locator('main section h2').allInnerTexts()
    assert.equal(names.length, 2)
    assert.equal(names[1], 'Alt Pilot')
    const main = row(page, names[0])
    assert.deepEqual(await ticked(main), ['Damage', 'Support'])
    await no_sideways_scroll(page)

    await saved_with(page, () => box(main, 'Hauler').click())
    await page.getByRole('status').getByText('Saved').waitFor()
    await saved_with(page, () => box(main, 'Support').click())

    const again = await visit('admin', PAGE, { expect_status: 200 })
    assert.deepEqual(await ticked(row(again.page, names[0])), ['Damage', 'Hauler'])
})

test('a click that fails to save puts the tick back and says so', async ({ visit, allow }) => {
    allow(/character_roles_component|Failed to load resource|htmx:/)
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    await page.route('**/partials/character_roles_component**', (route) => route.fulfill({ status: 502 }))
    const alt = row(page, 'Alt Pilot')
    await box(alt, 'Carrier').click()
    await alt.getByRole('alert').getByText("Couldn't save. Try again.").waitFor()
    assert.deepEqual(await ticked(alt), ['Logistics', 'Dreadnought'])

    await page.unroute('**/partials/character_roles_component**')
    await page.route('**/partials/character_roles_component**', (route) => route.abort())
    await box(alt, 'Logistics').click()
    await page.waitForTimeout(300)
    assert.deepEqual(await ticked(alt), ['Logistics', 'Dreadnought'])
})

test('a second click waits for the first, and a failure still puts the right tick back', async ({ visit, allow }) => {
    allow(/character_roles_component|Failed to load resource|htmx:/)
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    const alt = row(page, 'Alt Pilot')
    let posts = 0
    await page.route('**/partials/character_roles_component**', async (route) => {
        posts += 1
        await new Promise((resolve) => { setTimeout(resolve, 400) })
        await route.fulfill({ status: 502 })
    })
    await box(alt, 'Carrier').dblclick()
    await alt.getByRole('alert').getByText("Couldn't save. Try again.").waitFor()
    assert.equal(posts, 1)
    assert.deepEqual(await ticked(alt), ['Logistics', 'Dreadnought'])
})

test('on a phone a character opens to its roles, and the note goes once one changes @phone', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { width: 'phone', expect_status: 200 })
    await no_sideways_scroll(page)
    const main = page.locator('main section').first()
    const alt = row(page, 'Alt Pilot')
    assert.equal(await main.getByRole('checkbox').count(), 0, 'the main starts closed')

    // The whole line opens it, not only the arrow (its button covers the name, hence force).
    await main.locator('h2').click({ force: true })
    await box(main, 'Industry').waitFor()
    await no_sideways_scroll(page)

    await alt.getByText('Filled in from skills').waitFor()
    await saved_with(page, () => box(alt, 'Dreadnought').click())
    await alt.getByText('Filled in from skills').waitFor({ state: 'hidden' })
    await alt.locator('h2').click({ force: true })
    await alt.getByText('Logistics', { exact: true }).first().waitFor()

    const again = await visit('admin', PAGE, { width: 'phone', expect_status: 200 })
    assert.equal(await row(again.page, 'Alt Pilot').getByText('Filled in from skills').isVisible(), false)
})

test("an old link to one character's roles opens the grid at that character @phone", async ({ visit }) => {
    const { page } = await visit('member', '/account/tags/123458/', { width: 'phone' })
    assert.match(page.url(), /\/account\/tags\/\?character_id=123458$/)
    await row(page, 'Member Pilot').getByText('Damage').waitFor()
})

test('a pilot with no characters is sent to add one', async ({ visit }) => {
    const { page } = await visit('outsider', PAGE, { expect_status: 200 })
    await page.getByText('No characters yet').waitFor()
    assert.equal(await page.getByRole('link', { name: 'Add a character' }).getAttribute('href'), '/account/')
})
