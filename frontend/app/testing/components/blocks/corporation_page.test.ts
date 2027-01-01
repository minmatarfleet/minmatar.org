import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, test, vi } from 'vitest'

import CorporationAboutIntro from '@components/blocks/CorporationAboutIntro.astro'
import CorporationApplicationPanel from '@components/blocks/CorporationApplicationPanel.astro'
import CorporationFacts from '@components/blocks/CorporationFacts.astro'
import CorporationFlyWithUs from '@components/blocks/CorporationFlyWithUs.astro'
import CorporationHowWeFly from '@components/blocks/CorporationHowWeFly.astro'
import CorporationPeople from '@components/blocks/CorporationPeople.astro'
import CorporationRequirementChecks from '@components/blocks/CorporationRequirementChecks.astro'
import { applied, corporation_page, LEADERSHIP } from '../../../rust/fixtures/features/corporation_page'

// Days of this year leave the year out, so the year has to stand still.
beforeAll(() => { vi.setSystemTime(new Date('2026-12-28T12:00:00Z')) })
afterAll(() => { vi.useRealTimers() })

// A corporation's page and what it says about the pilot's application (#3815).

const render = async (component: any, props: Record<string, unknown>) =>
    (await AstroContainer.create()).renderToString(component, { props })
const text = (html: string) => html.replace(/<(style|script)[\s\S]*?<\/\1>/g, '').replace(/<[^>]*>/g, ' ').replace(/&#39;/g, "'").replace(/\s+/g, ' ').trim()
const read = async (component: any, props: Record<string, unknown>) => text(await render(component, props))

describe('the application panel', () => {
    beforeEach(() => { vi.useFakeTimers({ now: new Date('2026-12-22T16:00:00Z'), toFake: ['Date'] }) })
    afterEach(() => { vi.useRealTimers() })

    const panel = (application: object, extra = {}) =>
        ({ corporation: corporation_page(), application, user_id: 7, trial_days: 47, ...extra })

    test('sent: the steps, the recruiters who are around, and the chat', async () => {
        const html = await render(CorporationApplicationPanel, panel(applied('open')))
        expect(text(html)).toContain('Application sent')
        expect(text(html)).toContain('Tue 22 Dec, 15:04 EVE')
        expect(text(html)).toContain('Usually about 1 day')
        expect(text(html)).toContain('About 47 days')
        expect(text(html)).toContain('Tay Alfrir')
        // On leave.
        expect(text(html)).not.toContain('Flooded')
        expect(html).toMatch(/href="https:\/\/discord\.com\/channels\/1\/2"/)
        expect(html).not.toContain('hx-get')
    })

    test('just sent, the chat is not there yet: the page looks again, and stops after a few minutes', async () => {
        const waiting = applied('open', { discord_thread_url: null, sent_at: '2026-12-22T15:59:00Z' })
        const html = await render(CorporationApplicationPanel, panel(waiting))
        expect(html).toContain('hx-trigger="load delay:10s"')
        expect(text(html)).not.toContain('Open the chat')
        const old = await render(CorporationApplicationPanel, panel({ ...waiting, sent_at: '2026-12-22T15:00:00Z' }))
        expect(old).not.toContain('hx-trigger')
    })

    test('longer than usual, once the recruiters were reminded', async () => {
        const late = applied('open', { sent_at: '2026-12-18T15:04:00Z', reminded_at: '2026-12-20T09:00:00Z' })
        const words = await read(CorporationApplicationPanel, panel(late))
        expect(words).toContain('No answer yet')
        expect(words).toContain('We reminded your recruiters on Sun 20 Dec.')
        expect(words).toContain('4 days so far, usually about 1')
        expect(await read(CorporationApplicationPanel, panel({ ...late, reminded_at: null }))).not.toContain('No answer yet')
    })

    test('works without an answer time or trial length', async () => {
        const words = await read(CorporationApplicationPanel, panel(applied('open'), {
            corporation: corporation_page({ application_process: null }), trial_days: null,
        }))
        expect(words).toContain('Usually a few days')
        expect(words).toContain('A few weeks')
    })

    test('accepted: how to join in EVE, with the name to copy', async () => {
        const html = await render(CorporationApplicationPanel, panel(applied('accepted')))
        expect(text(html)).toContain("You're in. Now join in EVE")
        expect(text(html)).toContain('Copy “Rattini Tribe”')
        expect(html.replace(/&#34;|&quot;/g, '"')).toContain('copy_text("Rattini Tribe", "Rattini Tribe copied")')
    })

    test('refused: other corporations to apply to, never a reason', async () => {
        const html = await render(CorporationApplicationPanel, panel(applied('rejected')))
        expect(text(html)).toContain('Rattini Tribe said no this time')
        expect(html).toContain('href="/alliance/corporations/soltech-armada/apply/"')
        const alone = await read(CorporationApplicationPanel, panel(applied('rejected', { suggestions: [] })))
        expect(alone).not.toContain('Your answers go with you')
    })

    test('with another corporation: where it is, and Move it here only when that works', async () => {
        const html = await render(CorporationApplicationPanel, panel(applied('open_elsewhere')))
        expect(text(html)).toContain('You applied to Soltech Armada')
        expect(text(html)).toContain('Sent 1 day ago')
        expect(html).toContain('hx-post="/partials/corporation_application_move_component/?corporation_id=98726134"')
        expect(html).toContain('data-confirm')
        expect(await read(CorporationApplicationPanel, panel(applied('open_elsewhere', { can_move: false })))).not.toContain('Move it here')
    })

    test('a name in the move question cannot carry markup', async () => {
        const html = await render(CorporationApplicationPanel, panel(applied('open_elsewhere', { corporation_name: '<img src=x>' })))
        expect(html).toContain('You applied to &lt;img src=x&gt;')
        const asked = html.match(/data-confirm="([^"]*)"/)?.[1].replace(/&#34;|&quot;/g, '"').replace(/&#38;|&amp;/g, '&') ?? '{}'
        expect(JSON.parse(asked).content).toContain('&lt;img')
    })

    test('no application, no panel', async () => {
        expect(await read(CorporationApplicationPanel, panel(applied('none')))).toBe('')
    })
})

describe('How we fly', () => {
    test('six ships, a typical month, fight sizes and roles', async () => {
        const html = await render(CorporationHowWeFly, { corporation: corporation_page() })
        const words = text(html)
        expect(html.match(/class="\[ ship \]"/g)).toHaveLength(6)
        expect(words).toContain('83 pilots')
        expect(words).toContain('1 pilot ')
        expect(words).toMatch(/5 fleets 4 Sep 6 Oct 5 Nov/)
        expect(words).toMatch(/40 kills 36 Sep 48 Oct 36 Nov/)
        expect(words).toMatch(/Small gangs 47% Fleets 35% Solo 18%/)
        expect(words).toMatch(/DPS 98% Support 65% Capitals 53% Remote repair 52%/)
        // Each chart starts at zero and its tallest bar is full.
        expect(html.match(/--share: 1\.000/g)).toHaveLength(2)
    })

    test('leaves out a figure of zero, and the whole section without any data', async () => {
        const about = corporation_page().about
        const words = await read(CorporationHowWeFly, {
            corporation: corporation_page({ about: { ...about, typical_month: { ...about?.typical_month, fleets: 0 } } }),
        })
        expect(words).not.toMatch(/\d fleets/)
        expect(words).toContain('40 kills')
        expect(await read(CorporationHowWeFly, { corporation: corporation_page({ about: null, public_summary: null }) })).toBe('')
    })
})

describe('the start of About', () => {
    test('pilots, average tenure and kills', async () => {
        const words = await read(CorporationAboutIntro, { corporation: corporation_page() })
        expect(words).toContain('161 pilots 1.6 years average tenure 7,345 kills in 90 days')
    })
})

describe('People', () => {
    test('the CEO, directors and recruiters, each once; structure managers only on the tab', async () => {
        const about = await read(CorporationPeople, { leadership: LEADERSHIP })
        expect(about).toMatch(/CEO BearThatCares EUTZ USTZ Directors/)
        expect(about.match(/Casper Sullivan/g)).toHaveLength(1)
        expect(about).not.toContain('Victor Savior')
        const tab = await read(CorporationPeople, { leadership: LEADERSHIP, everyone: true })
        expect(tab).toMatch(/Structure managers Victor Savior/)
        expect(tab).toMatch(/Flooded On Leave/i)
    })
})

describe('Fly with us', () => {
    test('requirements and the answer time, without a second Apply button', async () => {
        const html = await render(CorporationFlyWithUs, { corporation: corporation_page() })
        // The one beside the page's title is always in reach.
        expect(html).not.toContain('button')
        expect(text(html)).toContain('Sense of humor')
        expect(text(html)).toContain('Usually answered in 1 day')
        expect(await read(CorporationFlyWithUs, { corporation: corporation_page({ application_process: null }) }))
            .not.toContain('Usually answered')
        expect(await read(CorporationFlyWithUs, { corporation: corporation_page({ application_process: null, requirements: [] }) })).toBe('')
    })
})

describe('the header', () => {
    test('says the alliance and when it was founded, and links to an application elsewhere', async () => {
        const words = await read(CorporationFacts, { corporation: corporation_page() })
        expect(words).toContain('Founded Nov 2022')
        expect(words).not.toContain('Home')
    })
})

describe('requirement rows', () => {
    const check = { id: 1, kind: 'ships', importance: 'required', text: 'Fly our Cruisers doctrine', status: 'met', detail: '', ship_type_ids: [587], training_days: null }

    test('say what the picture shows to a screen reader', async () => {
        expect(await read(CorporationRequirementChecks, { checks: [check] })).toContain('Ready')
        expect(await read(CorporationRequirementChecks, { checks: [{ ...check, status: 'training', detail: '6 days to train' }] }))
            .toContain('6 days to train')
    })

    test('show the ship to the pilot, not to a recruiter', async () => {
        expect(await render(CorporationRequirementChecks, { checks: [check] })).toContain('/types/587/render')
        expect(await render(CorporationRequirementChecks, { checks: [check], mode: 'recruiter' })).not.toContain('/types/587/')
    })
})
