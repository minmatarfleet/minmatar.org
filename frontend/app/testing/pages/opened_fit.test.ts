// @vitest-environment node
// The opened fit (#3802): one part that fails never takes the fit with it, and
// the check answers again for another character.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import * as jose from 'jose'
import { fit_check_fits, fit_check_over, fit_check_signed_out, fit_plan_pilot, fit_plan_signed_out, fit_supply, hull_pilots } from '../../rust/fixtures/features/ships'

const api = vi.hoisted(() => ({ check: vi.fn(), supply: vi.fn(), pilots: vi.fn(), plan: vi.fn(), mine: vi.fn(), description: { value: 'Armor brawler.' } }))
vi.mock('@helpers/api.minmatar.org/ships', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/ships')>()),
    get_fitting_by_id: async () => ({ id: 21, name: '[FL33T] Guardian', ship_id: 11987, eft_format: '[Guardian, [FL33T] Guardian]', description: api.description.value, refits: [], tags: ['fleet_composition', 'brawl'], areas: ['fleet_composition'], style: 'brawl' }),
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
vi.mock('@helpers/api.minmatar.org/skill_plans', () => ({ get_my_fitting_skill_plan: api.mine }))
vi.mock('@helpers/fitting_contents', () => ({ fitting_contents: async () => ({ ship_name: 'Guardian', slots: [], drones: [], groups: [] }) }))
vi.mock('@helpers/sde/ships', async (original) => ({
    ...(await original<typeof import('@helpers/sde/ships')>()),
    get_ship_info: async () => ({ name: 'Guardian', is_structure: false }),
}))

import { fitting_description, fitting_over, fitting_prices, training_time, whole_plan } from '@helpers/fitting_details'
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
    api.mine.mockReset().mockResolvedValue({ srp_amount: 35_000_000 })
})

describe('the opened fit', () => {
    test('answers what it is for, what it costs, who flies it and what it is over by', async () => {
        const html = await open(FittingViewPartial, 'fitting_id=21')
        for (const text of ['16.5 CPU over for Bear', 'See swaps', '29.4M\u00a0ISK', '36 in Amamake', '35M\u00a0ISK', 'Senna Vakir', 'Armor brawler.', '/ships/fittings/?area=fleet_composition', '/ships/fittings/?tag=brawl']) expect(html).toContain(text)
    })

    test('opens when every other part fails, and offers the check again', async () => {
        for (const part of [api.check, api.supply, api.pilots, api.plan, api.mine]) part.mockRejectedValue(new Error('down'))
        const html = await open(FittingViewPartial, 'fitting_id=21')
        expect(html).toContain('[Guardian, [FL33T] Guardian]')
        expect(html).toContain('/partials/fitting_check_component/?fitting_id=21')
        expect(html).not.toContain('Who flies it')
    })

    test('signed out it asks for no pilots and offers signing in', async () => {
        api.check.mockResolvedValue(fit_check_signed_out)
        const html = await open(FittingViewPartial, 'fitting_id=21', false)
        expect(api.pilots).not.toHaveBeenCalled()
        expect(html).toContain('Sign in to use yours')
    })

    // Behind the proxy, the request itself says http://localhost:4321.
    test('its own page and signing in lead to the public site', async () => {
        api.check.mockResolvedValue(fit_check_signed_out)
        site.is_production = true
        const html = await open(FittingViewPartial, 'fitting_id=21', false)
        const check = await open(CheckPartial, 'fitting_id=21', false)
        expect(html).toMatch(/href="https:\/\/my\.minmatar\.org\/ships\/fittings\/[^"]*" aria-label="Open full page"/)
        for (const part of [html, check]) {
            expect(part).toContain(`redirect_url=${encodeURIComponent('https://my.minmatar.org/ships/fittings/')}`)
            expect(part).not.toContain('localhost')
        }
    })

    test('a long description opens with its first paragraph, the rest behind Read more', async () => {
        api.description.value = 'Keep at range.\n\n**Never** tackle.'
        const html = await open(FittingViewPartial, 'fitting_id=21')
        expect(html).toContain('<strong>Never</strong>')
        expect(html).toContain('Read more')
        expect(html.indexOf('Keep at range.')).toBeLessThan(html.indexOf('<strong>Never</strong>'))
    })
})

describe('the skill plan', () => {
    test('signed out it is the skill points, with no training time', async () => {
        api.check.mockResolvedValue(fit_check_signed_out)
        api.plan.mockResolvedValue(fit_plan_signed_out)
        const html = await open(FittingViewPartial, 'fitting_id=21&view=skills', false)
        // Ready to fly, and Fully trained with what comes on top.
        for (const text of ['With every skill at V', '>2,246,400 SP<', '>7,441,200 SP<', '>Fly it<', '>Fit it<']) expect(html).toContain(text)
        expect(html).not.toMatch(/\d+ days?</)
    })

    test('signed in it is what the pilot has left, with the level they have', async () => {
        api.plan.mockResolvedValue(fit_plan_pilot)
        const html = await open(FittingViewPartial, 'fitting_id=21&view=skills')
        expect(api.plan.mock.calls[0].slice(0, 3)).toEqual([21, TOKEN, undefined])
        for (const text of ['>IV → V<', '>4 days<', '>101 days<', 'Swap 2 modules to fit', 'for Damage Control II']) expect(html).toContain(text)
        expect(html).not.toContain(' SP<')
    })

    test('each copy button says what it copies', async () => {
        api.plan.mockResolvedValue(fit_plan_pilot)
        const html = await open(FittingViewPartial, 'fitting_id=21&view=skills')
        const labels = [...html.matchAll(/x-text="button_text"[^>]*>([^<]*)</g)].map((match) => match[1])
        expect(labels).toEqual(['Copy fit', 'Copy with swaps', 'Copy fit', 'Copy with swaps'])
        expect(html).toContain('>Copy skill plan<')
    })

    test('another character brings their own plan and ring, and a plan that fails leaves the rest', async () => {
        api.plan.mockResolvedValue(fit_plan_pilot)
        const html = await open(CheckPartial, 'fitting_id=21&character_id=634915984')
        expect(api.plan.mock.calls[0].slice(0, 3)).toEqual([21, TOKEN, 634915984])
        for (const id of ['fitting-skill-plan', 'fitting-ring', 'fitting-copy-header', 'fitting-copy-bar'])
            expect(html).toMatch(new RegExp(`id="${id}"[^>]*hx-swap-oob="true"`))
        api.plan.mockRejectedValue(new Error('down'))
        const without = await open(CheckPartial, 'fitting_id=21&character_id=634915984')
        expect(without).toContain('16.5 CPU over for Bear')
        expect(without).toContain('No skill plan yet')
    })

    test('fully trained holds each skill once, at the last level', () => {
        const whole = whole_plan(fit_plan_signed_out)
        expect(whole.skills).toHaveLength(10)
        expect(whole.skills.find(({ name }) => name === 'Gallente Cruiser')?.level).toBe(5)
        expect(whole.eve_text.split('\n').slice(-2)).toEqual(['Gallente Cruiser IV', 'Gallente Cruiser V'])
        const nothing = { skills: [], sp: 0, days: 0, eve_text: '' }
        expect(whole_plan({ minimum: nothing, optimal: fit_plan_signed_out.optimal })).toEqual(fit_plan_signed_out.optimal)
    })
})

describe('the check for another character', () => {
    test('asks for that character, and Copy is red alone when it fits', async () => {
        api.check.mockResolvedValue({ ...fit_check_fits, character_id: 2112625428 })
        const html = await open(CheckPartial, 'fitting_id=21&character_id=2112625428')
        expect(api.check).toHaveBeenCalledWith(21, TOKEN, 2112625428)
        expect(html).not.toContain('over for')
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
        expect(fitting_over(fit_check_over)).toEqual({ cpu: 16.5, power: 0 })
        expect(fitting_over({ ...fit_check_over, cpu_used: 350.01 })).toEqual({ cpu: 0, power: 0 })
    })

    test('only skills missing is not over: no red line', async () => {
        api.check.mockResolvedValue({ ...fit_check_fits, fits: false, can_use: false })
        const html = await open(CheckPartial, 'fitting_id=21')
        for (const text of ['over for Bear', 'Doesn’t fit']) expect(html).not.toContain(text)
        // A rack too many has no number on the ring.
        api.check.mockResolvedValue({ ...fit_check_fits, fits: false, can_use: true })
        expect(await open(CheckPartial, 'fitting_id=21')).toContain('Doesn’t fit for Bear')
    })

    test('the price is the lowest of contracts and market at each place', () => {
        const [home] = fit_supply
        expect(fitting_prices(fit_supply)).toEqual([{ price: 29_400_000, count: 36, place: 'Amamake' }])
        expect(fitting_prices([{ ...home, market: null }])).toEqual([{ price: 33_000_000, count: 22, place: 'Amamake' }])
        expect(fitting_prices([{ ...home, for_sale: 0, market: null }])).toEqual([])
    })

    test('training time is in whole days', () => {
        const t = useTranslations('en')
        expect([0.4, 1, 1.2, 15].map((days) => training_time(days, t))).toEqual(['Under a day', '1 day', '2 days', '15 days'])
    })

    test('a description is its first paragraph and the rest, with no way to run a script', () => {
        expect(fitting_description(null)).toEqual({ first: '', rest: '' })
        expect(fitting_description('An **armor** brawler.').rest).toBe('')
        expect(fitting_description('One.\r\n\r\n- two\r\n- three').rest).toContain('<li>two</li>')
        expect(fitting_description('<img src=x onerror=alert(1)>Hi').first).not.toContain('onerror')
    })
})
