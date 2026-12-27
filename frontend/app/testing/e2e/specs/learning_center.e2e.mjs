// The Learning Center (#3804): search every guide, Start here for a pilot on trial, and the end of a guide.

import { assert, test } from '../harness.mjs'

const search_box = (page) => page.getByRole('searchbox', { name: 'Search guides' })
const results = (page) => page.locator('.guide-results')
const front = (page) => page.locator('.guide-search__front')
const heading = (page, name) => page.getByRole('heading', { name, exact: true })

async function no_sideways_scroll(page) {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

async function shoot(page, name) {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/learning-${name}.png`, fullPage: true })
}

// Reading is saved for the pilot, so each width reads a guide of its own.
const GUIDE_TO_READ = { desktop: 'new-player-fleet-guide', phone: 'onboarding-fleet-types-and-hangar' }

for (const width of ['desktop', 'phone']) {
    test(`search finds the part of a guide, and Back returns to the search @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/learning/', { width, expect_status: 200 })
        await heading(page, 'Most read').waitFor()
        await no_sideways_scroll(page)
        await shoot(page, `front-${width}`)

        await search_box(page).pressSequentially('thrasher', { delay: 40 })
        const first = results(page).getByRole('link').first()
        await first.waitFor()
        assert.match(await first.innerText(), /thrasher\s+destroyer guide/i)
        assert.equal(await front(page).isVisible(), false)
        await page.waitForURL(/\/learning\/\?q=thrasher$/)
        await no_sideways_scroll(page)
        await shoot(page, `results-${width}`)

        await first.click()
        await page.waitForURL(/navy-destroyer-metagame\/#thrasher-t1$/)
        await page.waitForFunction(() => {
            const box = document.querySelector('#thrasher-t1')?.getBoundingClientRect()
            return box && box.top > -50 && box.top < window.innerHeight
        })

        await page.goBack()
        await page.waitForURL(/\/learning\/\?q=thrasher$/)
        await results(page).getByRole('link').first().waitFor()
        assert.equal(await search_box(page).inputValue(), 'thrasher')

        await search_box(page).fill('')
        await front(page).waitFor()
        await page.waitForURL(/\/learning\/$/)
    })

    test(`a search with no match names it and offers a mentor @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/learning/?q=zorblax', { width })
        await results(page).getByText('No guide on “zorblax” yet').waitFor()
        assert.equal(await heading(page, 'Most read').filter({ visible: true }).count(), 1)
        await no_sideways_scroll(page)
        await shoot(page, `nothing-${width}`)
        await results(page).getByRole('link', { name: 'Ask a mentor' }).click()
        await page.waitForURL(/\/learning\/mentors\/$/)
    })

    test(`the tabs fit without a More menu @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/learning/', { width })
        const tabs = page.getByRole('navigation', { name: 'Learning Center sections' }).filter({ visible: true })
        assert.equal(await tabs.count(), 1)
        assert.equal(await tabs.getByRole('link').filter({ visible: true }).count(), 4)
        await tabs.getByRole('link', { name: /roles/i }).filter({ visible: true }).click()
        await page.waitForURL(/\/learning\/fleet-roles\/$/)
        await page.locator('.guide-tiles a').first().waitFor()
        await no_sideways_scroll(page)
        await page.waitForTimeout(500)
        await shoot(page, `roles-${width}`)
    })

    test(`the end of a guide says what to read next once it is read @${width}`, async ({ visit }) => {
        const { page } = await visit('member', `/learning/guides/${GUIDE_TO_READ[width]}/`, { width })
        const end = page.locator('.guide-end')
        await end.getByRole('heading', { name: 'Read next' }).waitFor()
        assert.equal(await end.locator('.guide-end__done').isVisible(), false)
        assert.equal(await end.locator('.guide-end__next a').count(), 2)

        // Every part counts once it has been on screen for a second.
        const ids = await page.evaluate(() => JSON.parse(document.querySelector('.page-progress-tracker').dataset.config).sectionIds)
        for (const id of ids) {
            await page.evaluate((target) => document.getElementById(target)?.scrollIntoView({ block: 'start', behavior: 'instant' }), id)
            await page.waitForTimeout(1300)
        }
        await end.locator('.guide-end__done').waitFor()
        await end.scrollIntoViewIfNeeded()
        await no_sideways_scroll(page)
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/learning-end-${width}.png` })
        await end.getByRole('link', { name: 'Fleet schedule' }).click()
        await page.waitForURL(/\/fleets\/upcoming\/$/)
    })
}

test('a pilot on trial gets Start here, and goes back to the part they stopped at', async ({ visit }) => {
    const { page } = await visit('applicant', '/learning/', { expect_status: 200 })
    await heading(page, 'Start here').waitFor()
    assert.equal(await page.getByRole('link', { name: 'Keep reading' }).count(), 0)

    await page.goto('/learning/guides/onboarding-fleet-types-and-hangar/', { waitUntil: 'networkidle' })
    const [read] = await Promise.all([
        page.waitForResponse((response) => response.request().method() === 'POST' && response.url().includes('/sections/')),
        page.evaluate(() => {
            const [first] = JSON.parse(document.querySelector('.page-progress-tracker').dataset.config).sectionIds
            document.getElementById(first).scrollIntoView({ block: 'start', behavior: 'instant' })
        }),
    ])
    assert.equal(read.status(), 200)

    await page.goto('/learning/', { waitUntil: 'networkidle' })
    const keep_reading = page.getByRole('link', { name: 'Keep reading' })
    await keep_reading.waitFor()
    await shoot(page, 'trial-desktop')
    await page.setViewportSize({ width: 390, height: 844 })
    await no_sideways_scroll(page)
    await shoot(page, 'trial-phone')
    await keep_reading.click()
    await page.waitForURL(/onboarding-fleet-types-and-hangar\/#.+/)
})

test('a visitor searches too, without a mentor or the fleet schedule', async ({ visit }) => {
    const { page } = await visit('anonymous', '/learning/?q=zorblax')
    await results(page).getByText('No guide on “zorblax” yet').waitFor()
    assert.equal(await page.getByRole('link', { name: 'Ask a mentor' }).count(), 0)
    await page.goto('/learning/guides/new-player-fleet-guide/')
    await page.locator('.guide-end').waitFor()
    assert.equal(await page.getByRole('link', { name: 'Fleet schedule' }).filter({ visible: true }).count(), 0)
})

test('an old Learning Center link opens the front page', async ({ visit }) => {
    const { page } = await visit('anonymous', '/learning-center/')
    await page.waitForURL(/\/learning\/$/)
})

test('a category tile opens the list on that category', async ({ visit }) => {
    const { page } = await visit('anonymous', '/learning/')
    await page.locator('a[href*="?category="]').first().click()
    await page.waitForURL(/\/learning\/guides\/\?category=/)
    const items = page.locator('.guides-catalog__item')
    const shown = await items.filter({ visible: true }).count()
    assert.ok(shown > 0 && shown < await items.count())
    await shoot(page, 'category-desktop')
})

for (const width of ['desktop', 'phone']) {
    test(`All guides gives an overview the whole row on desktop only, and every guide its cover @${width}`, async ({ visit }) => {
        const { page } = await visit('anonymous', '/learning/guides/', { width, expect_status: 200 })
        const seen = await page.evaluate(async () => {
            const box = (element) => element.getBoundingClientRect()
            const images = [...document.querySelectorAll('.guide-card__cover img')]
            for (const image of images) image.loading = 'eager'
            await Promise.all(images.map((image) => image.decode().catch(() => {})))
            const items = [...document.querySelectorAll('.guides-catalog__item')]
            const wide = document.querySelector('.guides-catalog__item--full-row')
            const card = wide.querySelector('.guide-card')
            return {
                broken: images.filter((image) => !image.naturalWidth).map((image) => image.src),
                sources: new Set(images.map((image) => image.src)).size,
                cards: images.length,
                row: box(items[0].parentElement).width,
                wide: box(wide).width,
                normal: box(items[0]).width,
                words_end: box(card.querySelector('.guide-card__body')).right,
                cover_top: box(card.querySelector('.guide-card__cover')).top,
                body_top: box(card.querySelector('.guide-card__body')).top,
                card_middle: box(card).left + box(card).width / 2,
            }
        })
        assert.deepEqual(seen.broken, [])
        assert.equal(seen.sources, seen.cards)
        if (width === 'desktop') {
            assert.ok(Math.abs(seen.wide - seen.row) < 2, `the overview is ${seen.wide} of ${seen.row}`)
            assert.ok(seen.normal < seen.row / 1.9)
            assert.ok(seen.words_end < seen.card_middle, 'the words stay left of the picture')
        } else {
            assert.ok(Math.abs(seen.wide - seen.normal) < 2, 'a normal card on phones')
            assert.ok(seen.body_top > seen.cover_top, 'the words are under the picture')
        }
        await no_sideways_scroll(page)
        await shoot(page, `all-guides-${width}`)
    })
}
