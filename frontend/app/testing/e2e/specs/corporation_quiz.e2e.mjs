// The corporation quiz (#3838): its questions, one corporation, and Apply.
// Both corporations play EU hours: MegaCorp asks for nothing, and Cinder
// Vanguard for 20M skill points. The browser's clock is EVE time, so evenings
// are the EU's; neither has enough kills to match on.

import { assert, test } from '../harness.mjs'

const QUIZ = '/alliance/corporations/quiz/'
const RESULT = `${QUIZ}result/`

const button = (page, name) => page.getByRole('button', { name }).filter({ visible: true })
const box = (page, name) => page.getByRole('checkbox', { name, exact: true })
const link = (page, name) => page.getByRole('link', { name, exact: true }).filter({ visible: true })
const heading = (page, name) => page.getByRole('heading', { name, exact: true }).filter({ visible: true })

async function no_sideways_scroll(page) {
    const { scroll, client } = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
    }))
    assert.ok(scroll <= client, `the page scrolls sideways: ${scroll} > ${client}`)
}

for (const width of ['desktop', 'phone'])
    test(`the questions end on a corporation to apply to (${width})`, async ({ visit, allow }) => {
        // Several pages load, so what every page fetches is fetched again.
        allow(/fetched \/partials\/\S+ \d times/)
        const { page } = await visit('anonymous', '/alliance/corporations/', { width, expect_status: 200 })
        await link(page, 'Take the quiz').first().click()
        await page.waitForURL(`**${QUIZ}`)

        await heading(page, 'What do you want to do?').waitFor()
        await no_sideways_scroll(page)
        await button(page, 'Small gangs').click()
        await heading(page, 'When do you play?').waitFor()
        // The question takes the focus a tick after it shows.
        await page.waitForFunction(() => document.activeElement?.id === 'quiz-when', null, { timeout: 5_000 })
        await no_sideways_scroll(page)

        // Back keeps the answer, from the page or the browser.
        await button(page, 'Back').click()
        await heading(page, 'What do you want to do?').waitFor()
        assert.equal(await button(page, 'Small gangs').getAttribute('aria-pressed'), 'true')
        await button(page, 'Small gangs').click()
        assert.ok(await button(page, 'Next').isDisabled(), 'Next is on with nothing picked')
        await box(page, 'Evenings, Weekdays').check()
        await box(page, 'Mornings, Weekends').check()
        await button(page, 'Next').click()
        await heading(page, 'How experienced are you?').waitFor()
        await page.goBack()
        await heading(page, 'When do you play?').waitFor()
        assert.ok(await box(page, 'Evenings, Weekdays').isChecked())
        assert.ok(await box(page, 'Mornings, Weekends').isChecked())
        assert.ok(!await box(page, 'Evenings, Weekends').isChecked())
        await button(page, 'Next').click()
        await button(page, 'New to PvP').click()
        await heading(page, 'What size of corporation?').waitFor()
        await no_sideways_scroll(page)
        await button(page, 'Small and close-knit').click()

        await page.waitForURL(`**${RESULT}?**`)
        await heading(page, 'MegaCorp').waitFor()
        await page.getByText('When you play').first().waitFor()
        await page.getByText('Once you have 20M skill points').waitFor()
        await no_sideways_scroll(page)

        await link(page, 'Apply').click()
        await page.waitForURL('**/alliance/corporations/megacorp/apply/')
    })

test('a recruitment link follows the pilot to the application', async ({ visit, allow }) => {
    allow(/fetched \/partials\/\S+ \d times/)
    const { page } = await visit('anonymous', '/go/apply/quiz/', { width: 'phone', expect_status: 200 })
    await page.waitForURL(`**${QUIZ}?via=apply`)
    await button(page, 'A bit of everything').click()
    await box(page, 'Evenings, Weekdays').check()
    await button(page, 'Next').click()
    await button(page, 'New to PvP').click()
    await button(page, 'Either is fine').click()
    await page.waitForURL(/result\/\?.*via=apply/)
    await heading(page, 'MegaCorp').waitFor()
    // Through the corporation's own page too.
    await link(page, 'Learn more').click()
    await page.waitForURL('**/megacorp/?via=apply')
    await link(page, 'Apply').click()
    await page.waitForURL('**/megacorp/apply/?via=apply')
})

test('only experienced pilots are asked about alts and capitals', async ({ visit, allow }) => {
    allow(/fetched \/partials\/\S+ \d times/)
    const { page } = await visit('anonymous', QUIZ, { width: 'phone', expect_status: 200 })
    await button(page, 'A bit of everything').click()
    await box(page, 'Evenings, Weekdays').check()
    await button(page, 'Next').click()
    await button(page, 'Experienced').click()
    await heading(page, 'Any alts or capitals?').waitFor()
    await no_sideways_scroll(page)
    await button(page, 'Alts and capitals').click()
    await heading(page, 'What size of corporation?').waitFor()

    // Changing their mind takes the question, and its answer, away.
    await button(page, 'Back').click()
    await heading(page, 'Any alts or capitals?').waitFor()
    await button(page, 'Back').click()
    await button(page, 'New to PvP').click()
    await heading(page, 'What size of corporation?').waitFor()
    await button(page, 'Back').click()
    await button(page, 'Experienced').click()
    await button(page, 'Alts and capitals').click()
    await button(page, 'Either is fine').click()
    await page.waitForURL(/result\/\?.*characters=capital_alts/)
})

test('a question can be skipped to only when those before it are answered', async ({ visit }) => {
    const { page } = await visit('anonymous', `${QUIZ}#size`, { expect_status: 200 })
    await heading(page, 'What do you want to do?').waitFor()
})

test('a result shared with one time still opens', async ({ visit }) => {
    const { page } = await visit('anonymous', `${RESULT}?activity=everything&when=evenings&experience=new_to_pvp&size=either&offset=0`, { expect_status: 200 })
    await heading(page, 'MegaCorp').waitFor()
})

test('a result without its answers starts the quiz', async ({ visit }) => {
    const { page } = await visit('anonymous', `${RESULT}?activity=mining`, { expect_status: 200 })
    await page.waitForURL(`**${QUIZ}`)
    await heading(page, 'What do you want to do?').waitFor()
})
