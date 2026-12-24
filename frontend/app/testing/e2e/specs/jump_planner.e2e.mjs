import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_jump_planner.py. The star map is the SDE's.
const PLANNER = '/universe/jump-planner/'
const AMAMAKE = 30002537
const TAMA = 30002813
const SDE = { needs_sde: true }
const ROUTE = `${PLANNER}?ship=19722&pilot=123458&from=${AMAMAKE}&to=${TAMA}&at=19:20&fatigue=0`

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/jump-${name}.png`, animations: 'disabled', fullPage: true })
    }
}

const stops = (page) => page.getByRole('region', { name: 'Stops' })
const names = (page) => stops(page).getByRole('heading', { level: 3 }).evaluateAll(all => all.map(heading => heading.textContent.trim()))

test('Jump planner: pick a destination, a plan and another stop', async ({ visit }) => {
    const { page } = await visit('member', PLANNER, { width: 'desktop' })
    await page.getByRole('button', { name: /Change ship/ }).click()
    await page.getByRole('link', { name: /Naglfar Fleet Issue.*Huola, can't undock/ }).waitFor()
    await shot(page, 'ships')
    await page.getByRole('link', { name: /^Naglfar\b(?! Fleet)/ }).click()
    await page.waitForURL(/ship=19722/)

    const to = page.getByRole('combobox', { name: 'To' })
    await to.fill('Tama')
    await page.getByRole('option', { name: /^Tama/ }).first().click()
    await stops(page).waitFor()
    assert.equal((await names(page)).at(-1), 'Tama')
    assert.match(page.url(), new RegExp(`to=${TAMA}`))
    // Nobody gave us the Desktop scopes here, so the pilot types it.
    await page.getByRole('link', { name: 'Read it from EVE' }).waitFor()

    await page.getByRole('radio', { name: 'Rest at both' }).check({ force: true })
    await page.waitForURL(/plan=rest_all/)
    // Every stop stays shut when the block comes back.
    await page.waitForTimeout(500)
    assert.equal(await stops(page).getByRole('heading', { name: 'Stations' }).count(), 0)

    const before = await names(page)
    // Two taps: the stop's name, then a system (the first in the list is the stop as it is).
    await stops(page).getByRole('button', { name: `Change ${before[0]}` }).click()
    const list = page.locator('.jump-others', { has: page.getByRole('heading', { name: 'Pick a stop after Amamake' }) })
    await list.getByRole('button').nth(1).click()
    await page.waitForURL(/stops=/)
    const after = await names(page)
    assert.notEqual(after[0], before[0])
    assert.deepEqual(after.slice(1), before.slice(1))

    await page.getByLabel('Fatigue now').fill('0:40')
    await page.getByLabel('Fatigue now').press('Tab')
    await page.waitForURL(/fatigue=40/)
}, SDE)

for (const width of ['desktop', 'phone']) {
    test(`Jump planner: a stop opened, and every system in range (${width})`, async ({ visit }) => {
        const { page } = await visit('member', ROUTE, { width })
        await stops(page).waitFor()
        await shot(page, `${width}-route`)
        const [first] = await names(page)
        await stops(page).getByRole('button', { name: `Details of ${first}` }).click()
        await stops(page).getByRole('heading', { name: 'Stations' }).first().waitFor()
        await shot(page, `${width}-open`)
        await stops(page).getByRole('button', { name: `Change ${first}` }).click()
        await page.getByRole('heading', { name: 'Pick a stop after Amamake' }).waitFor()
        await shot(page, `${width}-all`)
        const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
        assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
    }, SDE)
}

test('Jump planner: a tab on Universe, and its own address opens it', async ({ visit }) => {
    const { page } = await visit('member', '/universe/', { width: 'phone' })
    assert.equal(await page.getByRole('link', { name: 'Jump planner' }).filter({ visible: true }).count(), 0)
    const tab = page.getByRole('tab', { name: 'Jump planner' })
    if (!await tab.isVisible()) await page.getByRole('button', { name: /More/ }).filter({ visible: true }).first().click()
    await page.getByText('Jump planner', { exact: true }).filter({ visible: true }).first().click()
    await page.locator('#jump-planner').waitFor()
    await shot(page, 'phone-tab')

    const { page: linked } = await visit('member', ROUTE, { width: 'desktop' })
    await stops(linked).waitFor()
    const address = new URL(linked.url())
    assert.equal(address.pathname, '/universe/')
    assert.equal(address.hash, '#jumps')
    assert.equal(address.searchParams.get('to'), String(TAMA))
}, SDE)

test('Jump planner: a ship that is stuck, and a pilot with no capital', async ({ visit }) => {
    const { page } = await visit('member', `${PLANNER}?ship=73787&pilot=123458&from=30003067`, { width: 'desktop' })
    await page.getByRole('heading', { name: "You can't undock it in Huola" }).waitFor()
    await shot(page, 'stuck')

    const { page: admin } = await visit('admin', PLANNER, { width: 'desktop' })
    await admin.getByRole('heading', { name: 'No capital yet? Try one on.' }).waitFor()
    await shot(admin, 'none')
    await admin.getByRole('link', { name: 'Revelation' }).click()
    await admin.getByRole('combobox', { name: 'From' }).waitFor()
    await admin.getByText('Worked out with jump skills at level V.').waitFor()
}, SDE)

test("Jump planner: another pilot's link shows the route, not their ship", async ({ visit }) => {
    const { page } = await visit('admin', ROUTE, { width: 'desktop' })
    await stops(page).waitFor()
    assert.equal(await page.getByRole('combobox', { name: 'From' }).inputValue(), 'Amamake')
    assert.equal(await page.getByText('Member Pilot').count(), 0)
}, SDE)

for (const width of ['desktop', 'phone']) {
    test(`Jump planner: ask for cynos and take the ask back (${width})`, async ({ visit }) => {
        const { page } = await visit('member', ROUTE.replace('19:20', width === 'phone' ? '20:20' : '19:20'), { width })
        await page.getByRole('button', { name: 'Ask for cynos' }).click()
        const send = page.getByRole('button', { name: 'Send' })
        await send.waitFor()
        assert.equal(await page.getByRole('checkbox', { name: 'Vimeini' }).isChecked(), true)
        // Nobody is there to ask.
        assert.equal(await page.getByRole('checkbox', { name: 'Ignoitton' }).count(), 0)
        await shot(page, `${width}-ask`)
        await send.click()

        await stops(page).getByText('Asked 2').filter({ visible: true }).waitFor()
        await shot(page, `${width}-asked`)
        // The ask is the route's, not the page's.
        await page.reload()
        await stops(page).getByText('Asked 2').filter({ visible: true }).waitFor()
        await page.getByRole('button', { name: 'Take back the ask' }).click()
        await page.getByRole('button', { name: 'Ask for cynos' }).waitFor()
        assert.equal(await stops(page).getByText('Asked 2').count(), 0)
    }, SDE)
}

test('Jump planner: choose which of your pilots can be asked', async ({ visit }) => {
    const { page } = await visit('fc', PLANNER, { width: 'phone' })
    const pilot = page.locator('#jump-cyno-pilots').getByRole('checkbox')
    const open = async () => {
        await page.getByRole('button', { name: 'Light cynos for others' }).click()
        await page.getByText(/^Rapier in/).waitFor()
    }
    await open()
    await shot(page, 'phone-light')
    assert.equal(await pilot.isChecked(), true)
    for (const wanted of [false, true]) {
        await Promise.all([
            page.waitForResponse(response => response.url().includes('jump_cyno_pilots_component') && response.request().method() === 'POST'),
            page.locator('#jump-cyno-pilots').getByText('Fleet Commander').click(),
        ])
        await page.reload()
        await open()
        assert.equal(await pilot.isChecked(), wanted)
    }
}, SDE)

test('Jump planner: ask to hear when a stuck ship can undock', async ({ visit }) => {
    const { page } = await visit('member', `${PLANNER}?ship=73787&pilot=123458&from=30003067`, { width: 'phone' })
    await page.getByRole('button', { name: 'Tell me when it can undock' }).click()
    await page.getByText("You'll get a Discord message when it can undock.").waitFor()
    await shot(page, 'phone-watching')
}, SDE)
