// Applying to a corporation, from its page to "Application sent", and moving
// the application to another (#3815). Cinder Vanguard asks for more skill
// points than the joiner has; MegaCorp asks for nothing.

import { assert, test } from '../harness.mjs'

const CINDER = '/alliance/corporations/cinder-vanguard/'
const MEGACORP = '/alliance/corporations/megacorp/'

const button = (page, name) => page.getByRole('button', { name, exact: true })
const link = (page, name) => page.getByRole('link', { name, exact: true }).filter({ visible: true })
const heading = (page, name) => page.getByRole('heading', { name, exact: true }).filter({ visible: true })
const choice = (page, name) => page.locator('label').filter({ hasText: name })

async function no_sideways_scroll(page) {
    const { scroll, client } = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
    }))
    assert.ok(scroll <= client, `the page scrolls sideways: ${scroll} > ${client}`)
}

for (const width of ['desktop', 'phone'])
    test(`Apply is the page's red button, and People a tab (${width})`, async ({ visit }) => {
        const { page } = await visit('anonymous', CINDER, { width, expect_status: 200 })
        const apply = link(page, 'Apply')
        await apply.waitFor()
        assert.equal(await page.getByRole('tab', { name: 'Apply' }).count(), 0)
        const about = await page.getByRole('tab', { name: 'About' }).boundingBox()
        const title = await page.locator('main h1').boundingBox()
        const box = await apply.boundingBox()
        if (width === 'desktop') {
            assert.ok(box.y < about.y && box.x > title.x + title.width, 'Apply is in line with the title')
        } else {
            assert.ok(box.y > page.viewportSize().height - 100, 'Apply is in the bottom bar')
        }
        await no_sideways_scroll(page)

        await apply.click()
        await page.waitForURL(`**${CINDER}apply/`)
        await heading(page, 'See if you can apply').waitFor()
        await link(page, 'Sign in with your main character').waitFor()
        await no_sideways_scroll(page)
    })

test('an old link to the Apply tab opens the application', async ({ visit, allow }) => {
    // Two pages load, so what every page fetches is fetched twice.
    allow(/fetched \/partials\/\S+ 2 times/)
    const { page } = await visit('anonymous', `${CINDER}#apply`, { expect_status: 200 })
    await page.waitForURL(`**${CINDER}apply/`)
})

test('members have nothing to apply for', async ({ visit }) => {
    const { page } = await visit('member', MEGACORP, { expect_status: 200 })
    await page.getByRole('tablist').waitFor()
    assert.equal(await link(page, 'Apply').count(), 0)
    await page.goto(`${MEGACORP}apply/`)
    await heading(page, 'See if you can apply').waitFor()
    assert.equal(await button(page, 'Continue').count(), 0)
    assert.equal(await button(page, 'Send application').count(), 0)
})

test('a pilot applies, comes back to finish it, and moves it (phone)', async ({ visit }) => {
    const { page } = await visit('joiner', `${CINDER}apply/`, { width: 'phone', expect_status: 200 })
    await heading(page, 'One requirement to go').waitFor()
    await button(page, 'Apply anyway').click()
    await page.waitForURL(/#about-you$/)

    // Send with nothing answered goes to the first question and says what to do.
    await button(page, 'Send application').click()
    await page.getByText('Write a few words to send your application').waitFor()
    const introduction = page.getByLabel('What drew you to Cinder Vanguard?')
    assert.ok(await introduction.evaluate((el) => el === document.activeElement), 'the first question has the focus')

    await introduction.fill('Small gangs with the same people every week.')
    await choice(page, 'Evenings').click()
    await choice(page, 'Remote repair').click()
    await choice(page, 'Yes, I also fly in another group').click()
    await choice(page, 'I agree to the').locator('.choice').click({ position: { x: 20, y: 20 } })
    await choice(page, "I've added all my characters").click()
    await no_sideways_scroll(page)

    // Closing keeps the answers, and the page says so instead of Apply.
    await page.getByRole('link', { name: 'Close' }).click()
    await page.getByText("We kept your answers. There's 1 left.").waitFor()
    assert.equal(await link(page, 'Apply').count(), 0)
    await link(page, 'Finish it').click()
    assert.equal(await introduction.inputValue(), 'Small gangs with the same people every week.')
    await page.getByLabel('How did you find us?').selectOption({ label: 'Our Reddit post' })
    await button(page, 'Send application').click()

    await page.waitForURL(`**${CINDER}`)
    await heading(page, 'Application sent').waitFor()
    assert.equal(await heading(page, 'Application not sent').count(), 0)
    assert.equal(await link(page, 'Apply').count(), 0)

    // One application at a time: another corporation offers to take it over.
    await page.goto(MEGACORP)
    await heading(page, 'You applied to Cinder Vanguard').waitFor()
    await link(page, 'See your application').waitFor()
    await button(page, 'Move it here').click()
    await button(page, 'Move application').click()
    await heading(page, 'Application sent').waitFor()
    assert.equal(new URL(page.url()).pathname, MEGACORP)
    await no_sideways_scroll(page)

    // They said they also fly in another group, so their account asks for that character (#4232).
    await page.goto('/account/')
    await heading(page, 'Link your dual citizen character').waitFor()
    await no_sideways_scroll(page)
})
