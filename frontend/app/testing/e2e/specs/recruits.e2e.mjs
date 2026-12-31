// Corporation applications > Recruits (#4111): how the pilots who were
// accepted are getting on, for a corporation's leaders and for a recruiter.
// The people are seeded by backend/app/management/commands/_recruits.py.

import { assert, test } from '../harness.mjs'

const RECRUITS = '/alliance/corporations/applications/recruits/'

const visible = (locator) => locator.filter({ visible: true })
const row = (page, pilot) => visible(page.locator('#recruits').getByRole('row').filter({ hasText: pilot }))
const message = (page, pilot) => row(page, pilot).locator('a[href^="https://discord.com/users/"]')

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png`, animations: 'disabled' })
    }
}

async function no_sideways_scroll(page) {
    const { scroll, client } = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
    }))
    assert.ok(scroll <= client, `the page scrolls sideways: ${scroll} > ${client}`)
}

/** The row reads this, whichever width's cells are showing. */
async function reads(page, pilot, ...expected) {
    await row(page, pilot).waitFor()
    const text = await row(page, pilot).innerText()
    for (const part of expected) assert.match(text, part)
}

for (const width of ['desktop', 'phone'])
    test(`a director sees who recruited each pilot (${width})`, async ({ visit }) => {
        const { page } = await visit('leader', RECRUITS, { width, expect_status: 200 })

        await reads(page, 'Ilsa Sorn', /Accepted, not in game yet/, /Lena Corvus/)
        await reads(page, 'Kaelen Vorn', /Day \d+ of trial/, /Halla Brenn/)
        await reads(page, 'Orrin Dahl', /Day \d+ of trial/, /not recorded/i)
        await reads(page, 'Mira Aldis', /On leave/, /Lena Corvus/)
        await reads(page, 'Jorin Dask', /Member since \w+/, /Lena Corvus/)
        await reads(page, 'Pell Eskar', /Now in Cinder Vanguard/, /Halla Brenn/)
        await reads(page, 'Rusk Ulma', /Left/, /Halla Brenn/)

        assert.equal(await message(page, 'Kaelen Vorn').count(), 1)
        assert.equal(await message(page, 'Rusk Ulma').count(), 0)

        // They lead one corporation, so there is nothing to choose.
        assert.equal(await visible(page.locator('select[name="corporation_id"]')).count(), 0)
        // Links isn't theirs to open, so it isn't offered.
        assert.equal(await page.locator('a[href$="/applications/links/"]').count(), 0)
        await no_sideways_scroll(page)
        await shot(page, `${width}-recruits-director`)
    })

test('a recruiter sees only the pilots they accepted', async ({ visit }) => {
    const { page } = await visit('recruiter', RECRUITS, { expect_status: 200 })
    await reads(page, 'Kaelen Vorn', /Day \d+ of trial/)
    await row(page, 'Pell Eskar').waitFor()
    await row(page, 'Rusk Ulma').waitFor()
    const text = await page.locator('#recruits').innerText()
    assert.doesNotMatch(text, /Ilsa Sorn|Orrin Dahl|Mira Aldis|Jorin Dask/)
    assert.doesNotMatch(text, /Recruited by|not recorded/i)
    await shot(page, 'desktop-recruits-recruiter')
})

// Records: Ilsa Sorn was accepted into MegaCorp, Toma Rask into Cinder Vanguard.
async function records(visit, persona) {
    const { page } = await visit(persona, '/alliance/corporations/applications/records/', { expect_status: 200 })
    await visible(page.locator('main').getByText('Ilsa Sorn')).first().waitFor()
    return page.locator('main').innerText()
}

test("a leader reads only their own corporation's records", async ({ visit }) => {
    assert.doesNotMatch(await records(visit, 'leader'), /Toma Rask/i)
})

test("application staff still read every corporation's records", async ({ visit }) => {
    assert.match(await records(visit, 'recruiter'), /Toma Rask/i)
})

test("a retry of the last corporation can't answer for the one just picked", async ({ visit, allow }) => {
    // The retry is aborted on purpose, and htmx logs it.
    allow(/htmx:(afterRequest|sendAbort)/)
    const { page } = await visit('two_corps', RECRUITS, { expect_status: 200 })
    const picker = visible(page.locator('select[name="corporation_id"]'))
    const is_retry = (request) => request.url().includes('delay=')
    const retried = page.waitForRequest(is_retry)
    const retry_over = Promise.race(['requestfinished', 'requestfailed'].map((name) => page.waitForEvent(name, is_retry)))
    let picked
    const pick_sent = new Promise((resolve) => { picked = resolve })

    await page.route('**/partials/recruits_component/**', async (route) => {
        const url = route.request().url()
        if (is_retry(route.request())) {
            // Slow: it answers once the other corporation is picked, and before that one does.
            await pick_sent
            return route.continue().catch(() => {})
        }
        if (url.includes(await picker.locator('option', { hasText: 'MegaCorp' }).getAttribute('value')))
            // MegaCorp couldn't be read, so its box tries again, as ErrorRefetch does.
            return route.fulfill({ contentType: 'text/html', body: `<div id="recruits"><div hx-get="${url}&delay=5" hx-trigger="load" hx-target="#recruits" hx-swap="outerHTML">Trying now</div></div>` })
        picked()
        await retry_over
        await page.waitForTimeout(300)
        return route.continue()
    })
    await picker.selectOption({ label: 'MegaCorp' })
    await retried
    await picker.selectOption({ label: 'Cinder Vanguard' })
    await row(page, 'Toma Rask').waitFor()
    assert.equal(await row(page, 'Ilsa Sorn').count(), 0)
})

for (const width of ['desktop', 'phone']) {
    test(`someone who leads two corporations switches between them (${width})`, async ({ visit }) => {
        const { page } = await visit('two_corps', RECRUITS, { width, expect_status: 200 })
        await row(page, 'Toma Rask').waitFor()
        assert.equal(await row(page, 'Ilsa Sorn').count(), 0)

        await visible(page.locator('select[name="corporation_id"]')).selectOption({ label: 'MegaCorp' })
        await row(page, 'Ilsa Sorn').waitFor()
        assert.equal(await row(page, 'Toma Rask').count(), 0)
        await no_sideways_scroll(page)
        await shot(page, `${width}-recruits-two-corporations`)
    })

    test(`a corporation that doesn't load leaves the picker on the pilots shown (${width})`, async ({ visit, allow }) => {
        allow(/htmx:|ERR_FAILED/)
        const { page } = await visit('two_corps', RECRUITS, { width, expect_status: 200 })
        const picker = visible(page.locator('select[name="corporation_id"]'))
        const before = await picker.inputValue()
        const failed = visible(page.getByRole('alert')).filter({ hasText: "MegaCorp didn't load" })

        let answer
        const held = new Promise((resolve) => { answer = resolve })
        await page.route('**/partials/recruits_component/**', async (route) => { await held; await route.abort() })
        await picker.selectOption({ label: 'MegaCorp' })
        // While it loads, the pilots of the other corporation are dimmed.
        await page.waitForFunction(() => Number(getComputedStyle(document.querySelector('#recruits')).opacity) < 1)
        answer()
        await failed.waitFor()
        assert.equal(await picker.inputValue(), before)
        await row(page, 'Toma Rask').waitFor()
        await page.waitForFunction(() => getComputedStyle(document.querySelector('#recruits')).opacity === '1')
        await no_sideways_scroll(page)
        await shot(page, `${width}-recruits-not-loaded`)

        // Picking it again works, and takes the message away.
        await page.unroute('**/partials/recruits_component/**')
        await picker.selectOption({ label: 'MegaCorp' })
        await row(page, 'Ilsa Sorn').waitFor()
        assert.equal(await failed.count(), 0)
    })

    test(`a director goes from their corporation to a recruit's Discord (${width})`, async ({ visit }) => {
        const { page } = await visit('leader', '/alliance/corporations/megacorp/', { width, expect_status: 200 })
        await visible(page.locator('main').getByRole('link', { name: 'Corporation applications', exact: true })).click()
        await page.waitForURL('**/alliance/corporations/applications/')
        await visible(page.locator('a[href$="/applications/recruits/"]')).first().click()
        await page.waitForURL(`**${RECRUITS}`)

        // Message says it leaves the site, and goes nowhere until they agree.
        await message(page, 'Kaelen Vorn').click()
        await visible(page.getByRole('dialog')).filter({ hasText: /leaving our site/i }).waitFor()
        assert.ok(page.url().endsWith(RECRUITS), page.url())
        await shot(page, `${width}-recruits-message`)
    })
}

for (const width of ['desktop', 'phone'])
    test(`a recruiter with an alt corporation opens on their own recruits and switches (${width})`, async ({ visit }) => {
        const { page } = await visit('alt_ceo', RECRUITS, { width, expect_status: 200 })
        const picker = visible(page.getByRole('combobox', { name: 'Whose recruits' }))
        const picked = () => picker.evaluate((select) => select.selectedOptions[0].text)

        // Their main isn't in the corporation they lead, so its recruit doesn't come first.
        await reads(page, 'Nessa Quill', /Accepted, not in game yet/)
        assert.equal(await picked(), 'Pilots you accepted')
        assert.equal(await row(page, 'Bram Oster').count(), 0)
        await no_sideways_scroll(page)
        await shot(page, `${width}-recruits-own`)

        await picker.selectOption({ label: 'Two Rifters' })
        await reads(page, 'Bram Oster', /Member since \w+/, /not recorded/i)
        assert.equal(await row(page, 'Nessa Quill').count(), 0)
        await shot(page, `${width}-recruits-alt-corporation`)

        await picker.selectOption({ label: 'Pilots you accepted' })
        await row(page, 'Nessa Quill').waitFor()
        assert.equal(await row(page, 'Bram Oster').count(), 0)
    })
