import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { fc_reads, just_asked, nothing_asked, recon_opens, recon_reports } from '../../rust/fixtures/features/fleet_scouting'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } as { user_id: number } | false }))
const api = vi.hoisted(() => ({ get: vi.fn(), pilots: vi.fn(), ask: vi.fn(), take_back: vi.fn(), take: vi.fn(), hand_back: vi.fn(), send: vi.fn() }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/api.minmatar.org/fleets', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fleets')>()),
    get_fleet_scouting: api.get,
    get_scouted_pilots: api.pilots,
    ask_for_scouting: api.ask,
    take_back_scouting: api.take_back,
    take_scouting: api.take,
    hand_back_scouting: api.hand_back,
    send_scouting: api.send,
}))

import ScoutingPartial from '@/pages/partials/fleet_scouting_component.astro'
import PilotsPartial from '@/pages/partials/fleet_scouted_pilots_component.astro'
import { bar_heights, scout_picture, scout_reason, scouting_rows } from '@helpers/fleet_scouting'
import { i18n } from '@helpers/i18n'

const SITE = 'https://example.test'
const { t } = i18n(new URL(SITE))

async function render(query: string, form?: Record<string, string | string[]>, Page: typeof ScoutingPartial = ScoutingPartial) {
    const container = await AstroContainer.create()
    const body = new URLSearchParams()
    for (const [name, value] of Object.entries(form ?? {}))
        for (const one of [value].flat()) body.append(name, one)
    const response = await container.renderToResponse(Page, {
        partial: true,
        request: new Request(`${SITE}/partials/fleet_scouting_component/?${query}`, form && { method: 'POST', body }),
    })
    return { response, html: await response.text() }
}

const refused = (status: number, message: string) => Object.assign(new Error(message), { cause: status })

beforeEach(() => {
    viewer.auth_token = 'token'
    viewer.user = { user_id: 1 }
    Object.values(api).forEach((mock) => mock.mockReset())
    api.get.mockResolvedValue(nothing_asked)
})

describe('the Scouting tab', () => {
    test('the FC asks for what they ticked and typed, and pings', async () => {
        api.ask.mockResolvedValue(just_asked)
        const { html } = await render('fleet_id=3871&action=ask', { keys: ['timer:1', 'alliance:99003581'], other: ' Auga ', ping: '1' })
        expect(api.ask).toHaveBeenCalledWith('token', 3871, { keys: ['timer:1', 'alliance:99003581'], other: 'Auga', ping: true })
        expect(html).toContain('3 without a scout')
        expect(api.get).not.toHaveBeenCalled()
    })

    test('a refused form stays as it was and says why next to the button', async () => {
        api.ask.mockRejectedValue(refused(400, 'No system or group is called Augga.'))
        const { response, html } = await render('fleet_id=3871&action=ask', { other: 'Augga' })
        expect(response.headers.get('HX-Retarget')).toBe('#fleet-scouting-refusal-ask')
        expect(response.headers.get('HX-Reswap')).toBe('innerHTML')
        expect(html.trim()).toBe('No system or group is called Augga.')

        api.send.mockRejectedValue(refused(500, '<html>'))
        const report = await render('fleet_id=3871&action=report&request_id=3', { local: 'Rurik Holt' })
        expect(report.response.headers.get('HX-Retarget')).toBe('#fleet-scouting-refusal-3')
        expect(report.html).toContain('Try again')
        expect(report.html).not.toContain('<html>')
    })

    test('a scout takes, sends Local or that nobody is there, and hands back', async () => {
        api.take.mockResolvedValue(recon_reports)
        expect((await render('fleet_id=3871&action=take&request_id=1', {})).html).toContain('Send to the FC')
        expect(api.take).toHaveBeenCalledWith('token', 3871, 1)

        api.send.mockResolvedValue(fc_reads)
        await render('fleet_id=3871&action=report&request_id=1', { local: 'Rurik Holt\nTovi Karsk\n', note: 'Docked' })
        expect(api.send).toHaveBeenLastCalledWith('token', 3871, 1, { local: 'Rurik Holt\nTovi Karsk', system: '', note: 'Docked', nobody: false })
        await render('fleet_id=3871&action=report&request_id=3', { system: 'Auga', nobody: '1' })
        expect(api.send).toHaveBeenLastCalledWith('token', 3871, 3, { local: '', system: 'Auga', note: '', nobody: true })

        api.hand_back.mockResolvedValue(recon_opens)
        expect((await render('fleet_id=3871&action=hand_back&request_id=1', {})).html).not.toContain('Send to the FC')
    })

    test('losing the race for one shows the tab as it is now, and why', async () => {
        api.take.mockRejectedValue(refused(409, 'Somebody took that one.'))
        api.get.mockResolvedValue(recon_opens)
        const { response, html } = await render('fleet_id=3871&action=take&request_id=1', {})
        expect(response.headers.get('HX-Retarget')).toBeNull()
        expect(html).toContain('Somebody took that one.')
        expect(html).toContain('aria-label="Take Auga"')
    })

    test('only the FC can take a request back, only a scout can take one', async () => {
        api.get.mockResolvedValue(just_asked)
        const fc = (await render('fleet_id=3871')).html
        expect(fc).toContain('Stop asking for Auga')
        expect(fc).not.toContain('Take Auga')
        api.get.mockResolvedValue(recon_opens)
        const scout = (await render('fleet_id=3871')).html
        expect(scout).toContain('Take Auga')
        expect(scout).not.toContain('Stop asking for')
        expect(scout).not.toContain('What should Recon watch?')
    })

    test('it refreshes itself until the fleet is over', async () => {
        expect((await render('fleet_id=3871')).html).toContain('every 60s')
        api.get.mockResolvedValue({ ...fc_reads, can_ask: false, over: true })
        expect((await render('fleet_id=3871')).html).not.toContain('every 60s')
    })

    test('signed out, without a fleet, or with an unknown action nothing is sent', async () => {
        expect((await render('')).response.status).toBe(404)
        expect((await render('fleet_id=3871&action=done&request_id=1', {})).response.status).toBe(400)
        expect((await render('fleet_id=3871&action=take', {})).response.status).toBe(400)
        viewer.user = false
        expect((await render('fleet_id=3871&action=take&request_id=1', {})).response.status).toBe(403)
        expect(api.take).not.toHaveBeenCalled()
    })

    test('when it can\'t load it offers to try again', async () => {
        api.get.mockRejectedValue(refused(500, 'Down'))
        const { html } = await render('fleet_id=3871')
        expect(html).toContain('Down')
        expect(html).not.toContain('id="fleet-scouting-board"')
    })
})

test('See all lists everyone in Local, also a name EVE does not know', async () => {
    api.pilots.mockResolvedValue({ name: 'Siseide', created_at: new Date().toISOString(), pilots: [
        { id: 634915984, name: 'Rurik Holt', group: 'Fraternity.', standing: 'hostile' },
        { id: null, name: 'Tovi Karsk', group: '', standing: 'neutral' },
    ] })
    const { html } = await render('fleet_id=3871&request_id=1', undefined, PilotsPartial)
    expect(api.pilots).toHaveBeenCalledWith('token', 3871, 1)
    expect(html).toContain('Rurik Holt')
    expect(html).toContain('Tovi Karsk')
    expect(html.match(/<img/g)).toHaveLength(1)
    expect(html).toContain('1 min ago')
})

test('why a location is worth watching, and its picture', () => {
    const [timer, target, form_up] = nothing_asked.locations
    expect(scout_reason(t, timer)).toBe('Fortizar, armor timer 18:45')
    expect(scout_reason(t, target)).toBe('Astrahus, target')
    expect(scout_reason(t, form_up)).toBe('Where you form up')
    expect(scout_picture(timer).kind).toBe('render')
    expect(scout_picture(form_up)).toEqual({ src: '/images/home-amamake-cover.jpg', kind: 'cover' })
    expect(scout_picture({ ...form_up, name: 'Dal' }).src).toBe('/images/home-cover-og.jpg')
    expect(scout_picture(nothing_asked.groups[0]).kind).toBe('logo')
})

test('rows: forms for what is yours, cards for what was found, locations first', () => {
    const { forms, waiting } = scouting_rows(recon_reports.requests, true)
    expect(forms.map(({ name }) => name)).toEqual(['Siseide', 'Fraternity.'])
    expect(waiting.map(({ name }) => name)).toEqual(['Amamake', 'Pandemic Horde'])
    const read = scouting_rows([...fc_reads.requests].reverse(), false)
    expect(read.cards.at(-1)?.name).toBe('Fraternity.')
    expect(read.waiting.map(({ name }) => name)).toEqual(['Amamake'])
})

test('bars: the tallest fills the height, none is invisible', () => {
    expect(bar_heights([0, 50, 100])).toEqual([3, 50, 100])
    expect(bar_heights([0, 0])).toEqual([3, 3])
})
