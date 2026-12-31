import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_fleet_aar.py.
const NO_REPORT = '/fleets/history/3791/'
const REPORT = '/fleets/history/3792/'

const SDE = { needs_sde: true }

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name, fullPage = false) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/aar-${name}.png`, animations: 'disabled', fullPage })
    }
}

/** Nothing on the page is wider than the screen. */
const assert_no_sideways_scroll = async (page) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
}

for (const width of ['desktop', 'phone']) {
    test(`AAR editor: the ISK destroyed and lost stand apart (${width})`, async ({ visit }) => {
        const { page } = await visit('admin', `${NO_REPORT}aar/`, { width })
        const totals = page.locator('.aar-editor__side dl')
        await totals.waitFor()
        assert.match(await totals.textContent(), /ISK[^]*ISK/)
        const gap = await totals.evaluate((list) => {
            // The widest amounts the page writes.
            const [destroyed, lost] = list.querySelectorAll('dt + dd')
            destroyed.textContent = '88.8B\u00a0ISK'
            lost.textContent = '88.8B\u00a0ISK'
            const box = (cell) => { const range = document.createRange(); range.selectNodeContents(cell); return range.getBoundingClientRect() }
            return { between: box(lost).left - box(destroyed).right, end: list.getBoundingClientRect().right - box(lost).right }
        })
        assert.ok(gap.between >= 4, `the amounts are ${gap.between}px apart`)
        assert.ok(gap.end >= 0, `the last amount sticks out ${-gap.end}px`)
    })
}

test('AAR: the FC writes it from the fleet, the draft saves itself, and it shows once posted', async ({ visit }) => {
    const { page } = await visit('admin', NO_REPORT, { width: 'desktop' })
    await page.getByRole('tab', { name: 'Overview' }).waitFor()
    await shot(page, 'fleet-no-report', true)
    await page.getByRole('link', { name: 'Write the AAR' }).locator('visible=true').first().click()

    // Forming up and the two fights are already in it.
    await page.getByRole('heading', { name: 'Learnings' }).waitFor()
    const moments = page.getByPlaceholder('What happened?')
    await moments.first().waitFor()
    assert.equal(await moments.count(), 3)

    // Nothing to post before the prologue.
    const post = page.getByRole('button', { name: /Post to #aars|Publish/ })
    assert.equal(await post.isDisabled(), true)
    await page.getByLabel('Prologue').pressSequentially('We formed for the ihub. @')
    const name = await page.getByRole('option').first().textContent()
    await shot(page, 'editor-names')
    await page.keyboard.press('Enter')
    assert.ok((await page.getByLabel('Prologue').inputValue()).startsWith(`We formed for the ihub. @${name}`))
    await moments.nth(1).fill('They landed at zero.')
    await page.getByLabel('Went well').first().fill('Logi held.')
    await page.keyboard.press('Enter')
    await page.keyboard.type('Scouts were early.')
    await page.getByText(/Draft saved \d\d:\d\d EVE/).waitFor()

    // The FC picks which fights go in the battle report.
    await page.getByRole('button', { name: 'Make a battle report' }).click()
    const dialog = page.locator('.modal .dialog')
    await dialog.getByRole('checkbox').first().waitFor()
    assert.equal(await dialog.getByRole('checkbox').count(), 2)
    await shot(page, 'pick-fights')
    await dialog.getByRole('checkbox').last().uncheck({ force: true })
    await dialog.getByRole('button', { name: 'Make the report' }).click()
    await page.getByRole('button', { name: 'Remove the battle report' }).waitFor()
    await shot(page, 'editor', true)

    // The draft is there after a reload.
    await page.getByText(/Draft saved \d\d:\d\d EVE/).waitFor()
    await page.waitForTimeout(2000)
    await page.reload()
    await page.waitForFunction(() => [...document.querySelectorAll('textarea')].some((field) => field.value === 'Scouts were early.'))

    await post.click()
    await page.waitForURL(/\/fleets\/history\/3791/)
    await page.getByText('They landed at zero.').waitFor()
    assert.equal(await page.locator('.aar-mention').first().textContent(), name)
    await shot(page, 'posted', true)
}, SDE)

test('AAR: a pilot reads the report and sees who flew', async ({ visit }) => {
    const { page } = await visit('member', REPORT, { width: 'desktop' })
    await page.getByRole('article', { name: 'Two rounds over the Auga timer' }).waitFor()
    await page.getByRole('heading', { name: 'Largest kills' }).waitFor()
    assert.equal(await page.getByRole('link', { name: 'Edit' }).count(), 0)
    await shot(page, 'read', true)
    await page.getByRole('tab', { name: 'Participants' }).click()
    await page.getByRole('heading', { name: 'Who flew' }).waitFor()
    await page.getByText('Tempest Fleet Issue').locator('visible=true').first().waitFor()
    await shot(page, 'participants', true)
    // The editor is for the FC.
    const response = await page.request.get(new URL(`${REPORT}aar`, page.url()).href)
    assert.equal((await response.text()).includes('What happened?'), false)
}, SDE)

test('AAR on a phone: the post button stays in reach', async ({ visit }) => {
    const { page: reader } = await visit('member', REPORT, { width: 'phone' })
    await reader.getByRole('article', { name: 'Two rounds over the Auga timer' }).waitFor()
    await assert_no_sideways_scroll(reader)
    await shot(reader, 'read-phone', true)
    await reader.getByRole('tab', { name: 'Participants' }).click()
    await assert_no_sideways_scroll(reader)
    await shot(reader, 'participants-phone', true)

    const { page } = await visit('admin', `${REPORT}aar`, { width: 'phone' })
    await page.getByPlaceholder('What happened?').first().waitFor()
    await assert_no_sideways_scroll(page)
    assert.equal(await page.getByRole('button', { name: 'Save changes' }).isVisible(), true)
    await shot(page, 'editor-phone')
    await shot(page, 'editor-phone-full', true)

    // Words without a time would be lost: the row says so and Save waits.
    await page.getByRole('button', { name: 'Add a moment' }).click()
    await page.getByLabel('EVE time').fill('')
    await page.getByPlaceholder('What happened?').last().fill('Bridged home.')
    await page.getByText('Give this a time, like 19:30.').locator('visible=true').waitFor()
    assert.equal(await page.getByRole('button', { name: 'Save changes' }).isDisabled(), true)
    await page.getByLabel('EVE time').fill('2130')
    await page.getByLabel('EVE time').blur()

    // A second open editor can't overwrite what the first one saved.
    const { page: other } = await visit('admin', `${REPORT}aar`, { width: 'desktop' })
    await other.getByPlaceholder('What happened?').first().waitFor()
    await page.getByRole('button', { name: 'Save changes' }).click()
    await page.getByText('Bridged home.').waitFor()
    await other.getByLabel('Closing').fill('Mine.')
    await other.getByRole('button', { name: 'Save changes' }).click()
    await other.getByText(/Someone else changed this report/).waitFor()
    assert.equal(await other.getByLabel('Closing').inputValue(), 'Mine.')
}, SDE)
