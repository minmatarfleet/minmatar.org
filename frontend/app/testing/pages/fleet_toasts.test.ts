// @vitest-environment node
// (happy-dom drops the Cookie header from Request, and the partials read auth_token from it.)
// What the fleet pages say when something is done or fails (#4243): one toast, no pop-up.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import * as jose from 'jose'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
    update_fleet: vi.fn(),
    delete_fleet: vi.fn(),
    declassify_fleet: vi.fn(),
    sit_out_fleet: vi.fn(),
    preping: vi.fn(),
    refresh_fleet_motd: vi.fn(),
    copy_fleet: vi.fn(),
    resolve_fleet_invite_names: vi.fn(),
    nudge_fleet_missing_signups: vi.fn(),
    get_fleet_missing_signups: vi.fn(),
    share_fleet_video: vi.fn(),
    share_fleet_screenshots: vi.fn(),
}))
const set_character_waypoint = vi.hoisted(() => vi.fn())
vi.mock('@helpers/api.minmatar.org/fleets', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fleets')>()),
    ...api,
}))
vi.mock('@helpers/api.minmatar.org/characters', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/characters')>()),
    set_character_waypoint,
}))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
    can: () => true,
}))

import RefreshMotd from '@/pages/fleets/upcoming/[fleet_id]/refresh-motd.astro'
import Copy from '@/pages/partials/fleet_copy_component.astro'
import Declassify from '@/pages/partials/fleet_declassify_component.astro'
import InviteAnswer from '@/pages/partials/fleet_invite_answer_component.astro'
import MissingSignups from '@/pages/partials/fleet_missing_signups_component.astro'
import Preping from '@/pages/partials/preping_buttom_component.astro'
import Remove from '@/pages/partials/fleet_remove_button_component.astro'
import Resolve from '@/pages/partials/fleet_invite_resolve_component.astro'
import Share from '@/pages/partials/fleet_share_component.astro'
import State from '@/pages/partials/fleet_state_button_component.astro'
import Waypoint from '@/pages/partials/fleet_waypoint_component.astro'

const AUTH_TOKEN = new jose.UnsecuredJWT({ user_id: 1, username: 'fc' }).encode()
const refused = (message: string) => Object.assign(new Error(`Error updating fleet: ${message}`), { cause: 403 })
const AGAIN = { label: 'Try again', repeat: true }

async function call(partial: any, method: string, query = '', form?: [string, string][]) {
    const body = form && new FormData()
    form?.forEach(([key, value]) => body!.append(key, value))
    const response = await (await AstroContainer.create()).renderToResponse(partial, {
        params: { fleet_id: '123' },
        request: new Request(`http://localhost:4321/partials/x/?fleet_id=123${query}`, {
            method,
            body,
            headers: { Cookie: `auth_token=${AUTH_TOKEN}`, 'HX-Request': 'true' },
        }),
    })
    const html = await response.text()
    expect(html).not.toContain('show_alert_dialog')
    return { headers: response.headers, html, toast: JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] }
}

beforeEach(() => {
    vi.resetAllMocks()
    vi.spyOn(console, 'log').mockImplementation(() => {})
    api.get_fleet_missing_signups.mockResolvedValue({ pilots: [], last_nudge: null, next_nudge_at: null })
})

describe('done', () => {
    it.each([
        ['cancel', State, 'PATCH', '&status=cancelled', 'Fleet cancelled'],
        ['restore', State, 'PATCH', '&status=pending', 'Fleet restored'],
        ['delete', Remove, 'DELETE', '', 'Fleet deleted'],
        ['open to everyone', Declassify, 'POST', '', 'Fleet is open to everyone'],
        ['sit out', InviteAnswer, 'POST', '', "You're sitting out"],
        ['MOTD', RefreshMotd, 'POST', '', 'MOTD updated'],
    ])('%s', async (_, partial, method, query, text) => {
        expect((await call(partial, method, query)).toast).toEqual({ text })
    })

    it('a pre-ping', async () => {
        api.preping.mockResolvedValue(true)
        expect((await call(Preping, 'POST')).toast).toEqual({ text: 'Pre-ping sent' })
    })

    it('a copy, unless settings were left off: the new page names those', async () => {
        const form: [string, string][] = [['eve_date', '2099-01-01'], ['eve_time', '19:00']]
        api.copy_fleet.mockResolvedValue({ id: 7, copied_from: 123, not_copied: [] })
        const copied = await call(Copy, 'POST', '', form)
        expect(copied.toast).toEqual({ text: 'Fleet copied' })
        expect(copied.headers.get('HX-Redirect')).toMatch(/\/fleets\/upcoming\/7$/)

        api.copy_fleet.mockResolvedValue({ id: 7, copied_from: 123, not_copied: ['campaign', 'unknown'] })
        const partly = await call(Copy, 'POST', '', form)
        expect(partly.toast).toBeUndefined()
        expect(partly.headers.get('HX-Redirect')).toMatch(/\/fleets\/upcoming\/7\?not_copied=campaign$/)
    })

    it('pasted pilots, counted; none found says so in the form only', async () => {
        const pilot = (id: number) => ({ kind: 'pilot', id, name: `Pilot ${id}`, blocked: null })
        api.resolve_fleet_invite_names.mockResolvedValue({ matched: [pilot(1)], not_found: ['Nobody'] })
        const one = await call(Resolve, 'POST', '', [['names', 'Pilot 1\nNobody']])
        expect(one.toast).toEqual({ text: '1 pilot added' })
        expect(one.html).toContain('Nobody')
        api.resolve_fleet_invite_names.mockResolvedValue({ matched: [pilot(1), pilot(2)], not_found: [] })
        expect((await call(Resolve, 'POST', '', [['names', 'x']])).toast).toEqual({ text: '2 pilots added' })
        api.resolve_fleet_invite_names.mockResolvedValue({ matched: [], not_found: ['Nobody'] })
        expect((await call(Resolve, 'POST', '', [['names', 'x']])).toast).toBeUndefined()
    })

    it('DMs, and nothing while the card only refreshes', async () => {
        api.nudge_fleet_missing_signups.mockResolvedValue({ pilots: 12 })
        expect((await call(MissingSignups, 'POST')).toast).toEqual({ text: 'DMs on their way to 12 pilots' })
        expect((await call(MissingSignups, 'GET')).toast).toBeUndefined()
    })

    it('a video is added once shared, not while its link is checked', async () => {
        api.share_fleet_video.mockResolvedValue(null)
        const form: [string, string][] = [['url', 'https://youtu.be/x']]
        expect((await call(Share, 'POST', '&view=video', form)).toast).toEqual({ text: 'Video added' })
        expect((await call(Share, 'POST', '&view=video&check=1', form)).toast).toBeUndefined()
        expect((await call(Share, 'POST', '&view=screenshots', [['ids', '1'], ['ids', '2']])).toast).toEqual({ text: '2 screenshots added' })
    })

    it('a waypoint names the system', async () => {
        set_character_waypoint.mockResolvedValue(204)
        const query = '&character_id=1&destination_id=2&destination=Amamake'
        expect((await call(Waypoint, 'POST', query)).toast).toEqual({ text: 'Waypoint set to Amamake' })
        set_character_waypoint.mockResolvedValue(409)
        expect((await call(Waypoint, 'POST', query)).toast).toEqual({ text: 'That character needs the Desktop permissions', tone: 'failed' })
        set_character_waypoint.mockRejectedValue(new Error('down'))
        expect((await call(Waypoint, 'POST', query)).toast).toEqual({ text: "The waypoint wasn't set", tone: 'failed', action: AGAIN })
    })
})

describe('failed', () => {
    it.each([
        ['cancel', State, 'PATCH', '&status=cancelled', api.update_fleet, "The fleet wasn't cancelled"],
        ['delete', Remove, 'DELETE', '', api.delete_fleet, "The fleet wasn't deleted"],
        ['open to everyone', Declassify, 'POST', '', api.declassify_fleet, "The fleet wasn't opened to everyone"],
        ['pre-ping', Preping, 'POST', '', api.preping, "The pre-ping wasn't sent"],
        ['MOTD', RefreshMotd, 'POST', '', api.refresh_fleet_motd, "The MOTD wasn't updated"],
    ])('%s: Try again, or why when it was refused', async (_, partial, method, query, request, text) => {
        request.mockRejectedValue(new Error('fetch failed'))
        const failed = await call(partial, method, query)
        expect(failed.toast).toEqual({ text, tone: 'failed', action: AGAIN })
        expect(failed.headers.get('HX-Redirect')).toBeNull()
        request.mockRejectedValue(refused('Only its FC can.'))
        expect((await call(partial, method, query)).toast).toEqual({ text: `${text}. Only its FC can.`, tone: 'failed' })
    })
})
