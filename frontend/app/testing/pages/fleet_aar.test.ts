import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { battle_report, fights, posted } from '../../rust/fixtures/features/after_action'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 1 } as { user_id: number } | false }))
const api = vi.hoisted(() => ({ save: vi.fn(), make: vi.fn(), fights: vi.fn(), image: vi.fn() }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/api.minmatar.org/fleets', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/fleets')>()),
    save_fleet_aar: api.save,
    make_fleet_battle_report: api.make,
    get_fleet_fights: api.fights,
    start_fleet_aar_image: api.image,
}))

import SavePartial from '@/pages/partials/fleet_aar_component.astro'
import BattleReportPartial from '@/pages/partials/fleet_aar_battle_report_component.astro'
import FleetOverview from '@components/blocks/FleetOverview.astro'
import { POST } from '@/pages/api/fleet_aar_image'

const SITE = 'https://my.minmatar.org'
const refused = (status: number, message: string) => Object.assign(new Error(message), { cause: status })

async function call(component: any, path: string, form?: Record<string, string | string[]>) {
    const container = await AstroContainer.create()
    const body = new FormData()
    for (const [name, value] of Object.entries(form ?? {}))
        for (const item of [value].flat()) body.append(name, item)
    const request = new Request(`${SITE}${path}`, form ? { method: 'POST', body, headers: { 'HX-Request': 'true' } } : {})
    return container.renderToResponse(component, { request })
}

beforeEach(() => {
    viewer.auth_token = 'token'
    viewer.user = { user_id: 1 }
    for (const mock of Object.values(api)) mock.mockReset()
})

describe('saving the report', () => {
    const report = JSON.stringify({ title: 'T', prologue: 'We formed.' })
    const path = '/partials/fleet_aar_component/?fleet_id=501'

    test('a draft says when it was saved', async () => {
        const response = await call(SavePartial, path, { report, post: '' })
        expect(await response.text()).toMatch(/Draft saved \d\d:\d\d EVE/)
        expect(api.save).toHaveBeenCalledWith('token', 501, expect.objectContaining({ prologue: 'We formed.', post: false }))
    })

    test('a posted report goes back to the fleet', async () => {
        const response = await call(SavePartial, path, { report, post: '1' })
        expect(response.headers.get('HX-Redirect')).toContain('/fleets/history/501/')
        expect(api.save.mock.calls[0][2].post).toBe(true)
    })

    test('a refused save says what to fix, and any other failure to try again', async () => {
        api.save.mockRejectedValueOnce(refused(400, 'Keep the title under 100 characters.'))
        expect(await (await call(SavePartial, path, { report, post: '1' })).text()).toContain('Keep the title under 100 characters.')
        api.save.mockRejectedValueOnce(refused(500, 'stack trace'))
        const text = await (await call(SavePartial, path, { report, post: '1' })).text()
        expect(text).toContain('role="alert"')
        expect(text).not.toContain('stack trace')
        expect(await (await call(SavePartial, path, { report: 'oops', post: '' })).text()).toContain('role="alert"')
    })

    test('a signed-out viewer or a missing fleet saves nothing', async () => {
        expect((await call(SavePartial, '/partials/fleet_aar_component/', { report, post: '' })).status).toBe(404)
        viewer.user = false
        expect((await call(SavePartial, path, { report, post: '' })).status).toBe(403)
        expect(api.save).not.toHaveBeenCalled()
    })
})

describe('making a battle report', () => {
    const path = '/partials/fleet_aar_battle_report_component/?fleet_id=501'

    test('lists the fights for whoever can edit the fleet', async () => {
        api.fights.mockResolvedValueOnce(fights)
        const html = await (await call(BattleReportPartial, path)).text()
        expect(html.match(/type="checkbox"/g)).toHaveLength(3)
        api.fights.mockResolvedValueOnce({ ...fights, can_edit: false })
        expect((await call(BattleReportPartial, path)).status).toBe(403)
    })

    test('opens the new report, or puts it beside the report being written', async () => {
        api.make.mockResolvedValue(battle_report)
        const opened = await call(BattleReportPartial, path, { start: ['a', 'b'] })
        expect(opened.headers.get('HX-Redirect')).toContain('/brs/Ab3dE6gH/')
        expect(api.make).toHaveBeenCalledWith('token', 501, ['a', 'b'], false)
        const beside = await call(BattleReportPartial, `${path}&editor=1`, { start: 'a' })
        expect(api.make).toHaveBeenLastCalledWith('token', 501, ['a'], true)
        expect(beside.headers.get('HX-Trigger')).toBe('fleet-aar-battle-report')
        expect(await beside.text()).toContain('hx-swap-oob="true"')
    })

    test('says why it was refused', async () => {
        api.make.mockRejectedValueOnce(refused(429, 'You have started the most reports for today.'))
        expect(await (await call(BattleReportPartial, path, { start: 'a' })).text()).toContain('the most reports for today')
        api.make.mockRejectedValueOnce(refused(500, 'stack trace'))
        expect(await (await call(BattleReportPartial, path, { start: 'a' })).text()).toContain('Try again in a minute')
    })
})

describe('the Overview of a finished fleet', () => {
    const fleet = { id: 501, objective: 'Defend the Amamake ihub', fleet_commander_id: 2003, fleet_commander_name: 'Halla Brenn' }
    const render = async (props: Record<string, unknown>) =>
        (await AstroContainer.create()).renderToString(FleetOverview as any, { props: { fleet, fights, ...props } })

    test('shows the report written on the site', async () => {
        const html = await render({ aar: posted, fleet: { ...fleet, aar_link: 'https://discord.com/channels/1/2' } })
        expect(html).toContain('we formed early')
        expect(html).toContain('Discord thread')
        // The report's thread isn't listed a second time.
        expect(html).not.toContain('aarlink-button')
    })

    test('still links a report that was written in Discord', async () => {
        const html = await render({ aar: null, fleet: { ...fleet, aar_link: 'https://discord.com/channels/1/2' } })
        expect(html).toContain('aarlink-button')
        expect(html).toContain('https://discord.com/channels/1/2')
    })
})

describe('a screenshot link', () => {
    const post = (query: string, body: unknown, type = 'application/json') => POST({
        request: new Request(`${SITE}/api/fleet_aar_image${query}`, { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': type } }),
    } as any) as Promise<Response>

    test('asks the API for one upload', async () => {
        api.image.mockResolvedValueOnce({ id: 3, url: 'https://b2.test/x', content_type: 'image/jpeg' })
        const response = await post('?fleet_id=501', { size: 100 })
        expect(response.status).toBe(201)
        expect(api.image).toHaveBeenCalledWith('token', 501, 100)
    })

    test('refuses another site, a signed-out viewer and a bad request', async () => {
        expect((await post('?fleet_id=501', { size: 100 }, 'text/plain')).status).toBe(400)
        expect((await post('?fleet_id=0', { size: 100 })).status).toBe(400)
        expect((await post('?fleet_id=501', { size: 'big' })).status).toBe(400)
        viewer.auth_token = false
        expect((await post('?fleet_id=501', { size: 100 })).status).toBe(403)
        expect(api.image).not.toHaveBeenCalled()
    })

    test('passes on why the API refused, and hides anything else', async () => {
        api.image.mockRejectedValueOnce(refused(400, 'Keep screenshots under 5 MB.'))
        const response = await post('?fleet_id=501', { size: 100 })
        expect([response.status, (await response.json()).detail]).toEqual([400, 'Keep screenshots under 5 MB.'])
        api.image.mockRejectedValueOnce(new Error('ECONNREFUSED'))
        const down = await post('?fleet_id=501', { size: 100 })
        expect([down.status, (await down.json()).detail]).toEqual([502, "The screenshot didn't upload. Try again."])
    })
})

