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
const names = (page) => stops(page).getByRole('heading', { level: 3 }).allTextContents()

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

    const before = await names(page)
    await stops(page).getByRole('button', { name: `Details of ${before[0]}` }).click()
    await stops(page).getByRole('button', { name: /^Use / }).first().click()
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
        await stops(page).getByRole('button', { name: /^See all/ }).first().click()
        await page.getByRole('heading', { name: 'Pick a stop after Amamake' }).waitFor()
        await shot(page, `${width}-all`)
        const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
        assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
    }, SDE)
}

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
