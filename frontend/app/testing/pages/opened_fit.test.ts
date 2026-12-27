// @vitest-environment node
// The opened fit (#3802): one part that fails never takes the fit with it, and
// the check answers again for another character.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { fit_check_fits, fit_check_over, fit_plan_pilot, fit_plan_signed_out, fit_supply, hull_pilots } from '../../rust/fixtures/features/ships'

const api = vi.hoisted(() => ({ check: vi.fn(), supply: vi.fn(), pilots: vi.fn(), plan: vi.fn(), description: { value: 'Armor brawler.' } }))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fitting_by_id: async () => ({ id: 21, name: '[FL33T] Guardian', ship_id: 11987, eft_format: '[Guardian, [FL33T] Guardian]', description: api.description.value, refits: [] }),
    get_fitting_check: api.check,
    get_fitting_supply: api.supply,
    get_fitting_pilots: api.pilots,
    get_fitting_skill_plan: api.plan,
}))
const site = vi.hoisted(() => ({ is_production: false }))
vi.mock('@helpers/env', async (original) => ({
    ...(await original<typeof import('@helpers/env')>()),
    is_prod_mode: () => site.is_production,
    get_prod_url: () => 'https://my.minmatar.org',
}))
vi.mock('@helpers/api.minmatar.org/skill_plans', () => ({ get_my_fitting_skill_plan: async () => null }))
vi.mock('@helpers/fitting_render_groups', () => ({ fitting_render_groups: async () => [] }))
vi.mock('@helpers/sde/ships', async (original) => ({
    ...(await original<typeof import('@helpers/sde/ships')>()),
    get_ship_info: async () => ({ name: 'Guardian', is_structure: false }),
}))

import { fitting_lead, fitting_resource, fitting_verdict, training_time } from '@helpers/fitting_details'
import { useTranslations } from '@i18n/utils'
import CheckPartial from '@/pages/partials/fitting_check_component.astro'
import FittingViewPartial from '@/pages/partials/fitting_view_component.astro'

const TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'x' }).encode()

async function open(partial: Parameters<AstroContainer['renderToString']>[0], query: string, signed_in = true) {
    const container = await AstroContainer.create()
    return container.renderToString(partial, {
        request: new Request(`http://localhost:4321/partials/x/?${query}`, {
            headers: { 'hx-request': 'true', ...(signed_in ? { cookie: `auth_token=${TOKEN}` } : {}) },
        }),
    })
}

beforeEach(() => {
    site.is_production = false
    api.description.value = 'Armor brawler.'
    api.check.mockReset().mockResolvedValue(fit_check_over)
    api.supply.mockReset().mockResolvedValue(fit_supply)
    api.pilots.mockReset().mockResolvedValue(hull_pilots)
    api.plan.mockReset().mockResolvedValue(null)
})

describe('the opened fit', () => {
    test('answers whether it fits, where to buy it and who flies it', async () => {
        const html = await open(FittingViewPartial, 'fitting_id=21')
        for (const text of ['It doesn’t fit', '16.5 over', '22 for sale', '14 for sale', 'from 29.4M ISK', '2 of 14 items listed', 'Senna Vakir', 'Armor brawler.']) expect(html).toContain(text)
    })

    test('opens when every other part fails, and offers the check again', async () => {
        for (const part of [api.check, api.supply, api.pilots, api.plan]) part.mockRejectedValue(new Error('down'))
        const html = await open(FittingViewPartial, 'fitting_id=21')
        expect(html).toContain('[Guardian, [FL33T] Guardian]')
        expect(html).toContain('/partials/fitting_check_component/?fitting_id=21')
        expect(html).not.toContain('Who flies it')
    })

    test('signed out it asks for no pilots and offers signing in', async () => {
        const html = await open(FittingViewPartial, 'fitting_id=21', false)
        expect(api.pilots).not.toHaveBeenCalled()
        expect(html).toContain('Sign in to use your skills')
    })

    // Behind the proxy, the request itself says http://localhost:4321.
    test('its own page and signing in lead to the public site', async () => {
        site.is_production = true
        const html = await open(FittingViewPartial, 'fitting_id=21', false)
        const check = await open(CheckPartial, 'fitting_id=21', false)
        expect(html).toMatch(/href="https:\/\/my\.minmatar\.org\/ships\/fittings\/[^"]*" aria-label="Open full page"/)
        for (const part of [html, check]) {
            expect(part).toContain(`redirect_url=${encodeURIComponent('https://my.minmatar.org/ships/fittings/')}`)
            expect(part).not.toContain('localhost')
        }
    })

    test('a long description is the guide beside the modules, not the line under the title', async () => {
        api.description.value = 'Keep at range.\n\n**Never** tackle.'
        const html = await open(FittingViewPartial, 'fitting_id=21')
        expect(html).toContain('<strong>Never</strong>')
    })
})

describe('the skill plan', () => {
    test('signed out it is the skill points, with no training time', async () => {
        api.plan.mockResolvedValue(fit_plan_signed_out)
        const html = await open(FittingViewPartial, 'fitting_id=21&view=skills', false)
        expect(html).toContain('>2,246,400 SP<')
        expect(html).toContain('>5,194,800 more SP after Minimum<')
        expect(html).not.toContain('Hide skills')
        expect(html).not.toMatch(/SP, \d+ days/)
    })

    test('signed in it is what the pilot has left, with the whole plan behind a switch', async () => {
        api.plan.mockResolvedValue(fit_plan_pilot)
        const html = await open(FittingViewPartial, 'fitting_id=21&view=skills')
        expect(api.plan.mock.calls[0].slice(0, 3)).toEqual([21, TOKEN, undefined])
        for (const text of ['Hide skills Bear has', '>210,745 SP, 4 days<', '>2,246,400 SP<']) expect(html).toContain(text)
    })

    test('each copy button says what it copies', async () => {
        api.plan.mockResolvedValue(fit_plan_pilot)
        const html = await open(FittingViewPartial, 'fitting_id=21&view=skills')
        const labels = [...html.matchAll(/x-text="button_text"[^>]*>([^<]*)</g)].map((match) => match[1])
        expect(labels).toContain('Copy fit')
        expect(labels).toContain('Copy skill plan')
        expect(labels).not.toContain('Copy')
    })

    test('another character brings their own plan, and one that fails leaves the check', async () => {
        api.plan.mockResolvedValue(fit_plan_pilot)
        const html = await open(CheckPartial, 'fitting_id=21&character_id=634915984')
        expect(api.plan.mock.calls[0].slice(0, 3)).toEqual([21, TOKEN, 634915984])
        expect(html).toMatch(/id="fitting-skill-plan"[^>]*hx-swap-oob="true"/)
        api.plan.mockRejectedValue(new Error('down'))
        const without = await open(CheckPartial, 'fitting_id=21&character_id=634915984')
        expect(without).toContain('It doesn’t fit')
        expect(without).not.toContain('fitting-skill-plan')
    })
})

describe('the check for another character', () => {
    test('asks for that character, and Copy turns red when it fits', async () => {
        api.check.mockResolvedValue({ ...fit_check_fits, character_id: 2112625428 })
        const html = await open(CheckPartial, 'fitting_id=21&character_id=2112625428')
        expect(api.check).toHaveBeenCalledWith(21, TOKEN, 2112625428)
        expect(html).toContain('It fits')
        expect(html).toMatch(/id="fitting-copy-header"[^>]*hx-swap-oob="true"/)
        expect(html).not.toContain('Copy with swaps')
    })

    test('a failure offers trying again for the same character', async () => {
        api.check.mockRejectedValue(new Error('down'))
        expect(await open(CheckPartial, 'fitting_id=21&character_id=7')).toContain('character_id=7')
    })
})

describe('the rules', () => {
    test('over is what is missing, and rounding never invents it', () => {
        expect(fitting_resource(366.5, 350)).toEqual({ fill: (350 / 366.5) * 100, over: 16.5 })
        expect(fitting_resource(350, 350).over).toBe(0)
        expect(fitting_resource(0, 0)).toEqual({ fill: 0, over: 0 })
    })

    test('missing skills and nothing over is its own answer', () => {
        expect(fitting_verdict({ ...fit_check_over, can_use: false })).toBe('over')
        expect(fitting_verdict({ ...fit_check_fits, fits: false, can_use: false })).toBe('skills')
    })

    test('training time is in whole days', () => {
        const t = useTranslations('en')
        expect([0.4, 1, 1.2, 15].map((days) => training_time(days, t))).toEqual(['Under a day', '1 day', '2 days', '15 days'])
    })

    test('one short paragraph is the lead', async () => {
        expect(await fitting_lead('An **armor** brawler.')).toEqual({ short: 'An armor brawler.', long: '' })
        expect(await fitting_lead(null)).toEqual({ short: '', long: '' })
        expect((await fitting_lead('- one item')).long).toBe('- one item')
    })
})
