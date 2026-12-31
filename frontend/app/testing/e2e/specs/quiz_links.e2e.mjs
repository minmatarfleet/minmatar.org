// Quiz links on Corporation applications > Links (#3838): make one, see it in
// the list, open it, rename it, and make one for a pilot.

import { assert, test } from '../harness.mjs'

const LINKS = '/alliance/corporations/applications/links/'

const visible = (locator) => locator.filter({ visible: true })
const button = (page, name) => visible(page.getByRole('button', { name, exact: true }))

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

for (const width of ['desktop', 'phone'])
    test(`a recruiter makes, opens and renames a quiz link (${width})`, async ({ visit }) => {
        const { page } = await visit('admin', LINKS, { width, expect_status: 200 })
        await button(page, 'Typing "apply" in #public').waitFor()
        await button(page, 'Holiday roam video').click()
        await visible(page.getByRole('heading', { name: '4 finished the quiz and matched with' })).waitFor()
        await visible(page.getByText('MegaCorp', { exact: true })).waitFor()
        await no_sideways_scroll(page)
        await shot(page, `${width}-quiz-links`)
        await button(page, 'Holiday roam video').click()

        await button(page, 'Make a link').click()
        const name = visible(page.locator('#quiz-link-name'))
        await name.waitFor()
        assert.match(await name.inputValue(), /^r\/evejobs, \w+ \d+ \w+$/)
        await shot(page, `${width}-quiz-links-make`)
        await name.fill(`Our post ${width}`)
        await button(page, 'Make link').click()
        await button(page, 'Copy link').waitFor()
        await no_sideways_scroll(page)
        await shot(page, `${width}-quiz-links-made`)
        await page.keyboard.press('Escape')

        // The list read itself again behind the dialog.
        await button(page, `Our post ${width}`).click()
        await visible(page.getByText('Nobody has opened it yet.')).waitFor()
        await no_sideways_scroll(page)
        await shot(page, `${width}-quiz-links-open`)

        await button(page, 'Rename').click()
        await visible(page.locator('input[name="name"]')).fill('Not this')
        await button(page, 'Cancel').click()
        await button(page, 'Rename').click()
        assert.equal(await visible(page.locator('input[name="name"]')).inputValue(), `Our post ${width}`)
        await visible(page.locator('input[name="name"]')).fill(`Forum post ${width}`)
        await button(page, 'Save').click()
        const renamed = button(page, `Forum post ${width}`)
        await renamed.waitFor()
        assert.equal(await renamed.getAttribute('aria-expanded'), 'true')

        // Opening the dialog again starts over.
        await button(page, 'Make a link').click()
        await visible(page.getByRole('radio', { name: 'One pilot' })).check()
        await visible(page.getByLabel('Pilot’s name')).fill('Sten Orlo')
        await button(page, 'Make link').click()
        await button(page, 'Copy message').waitFor()
        const message = await visible(page.getByLabel('Message to send')).inputValue()
        assert.match(message, /https?:\/\/\S+\/go\/[a-z2-9]{6}\/quiz/)
        assert.match(message, /The link shows us what you did with it\./)
        await no_sideways_scroll(page)
        await shot(page, `${width}-quiz-links-pilot`)
        await page.keyboard.press('Escape')
        await button(page, 'Sten Orlo').first().click()
        await no_sideways_scroll(page)
        await shot(page, `${width}-quiz-links-pilot-open`)
    })
