import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { brawler_log, logistics_log, quiet_log, shared_logs } from '../../rust/fixtures/features/combat_logs'

// The Combat log tab's partial: one log of a fleet, for who may read it (#4246).

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 3 } as { user_id: number } | false }))
const api = vi.hoisted(() => ({ log: vi.fn(), logs: vi.fn(), remove: vi.fn(), allowed: true }))
vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/gates', () => ({ get_gates: async () => ({}), can: () => api.allowed }))
vi.mock('@helpers/api.minmatar.org/combatlog', () => ({ get_log_by_id: api.log, delete_log: api.remove }))
vi.mock('@helpers/fetching/combatlog', () => ({ get_fleet_combatlogs: api.logs }))
vi.mock('@helpers/sde/items', () => ({ get_item_id: async () => null }))

import Partial from '@/pages/partials/fleet_combat_log_component.astro'

const failed = (cause: number) => Object.assign(new Error('no'), { cause })

async function open(query: string, method = 'GET') {
    const container = await AstroContainer.create()
    const request = new Request(`https://my.minmatar.org/partials/fleet_combat_log_component/?${query}`, { method, headers: { 'HX-Request': 'true' } })
    const response = await container.renderToResponse(Partial, { request })
    return { response, text: (await response.text()).replace(/\s+/g, ' ') }
}

beforeEach(() => {
    viewer.auth_token = 'token'
    viewer.user = { user_id: 3 }
    api.allowed = true
    for (const mock of [api.log, api.logs, api.remove]) mock.mockReset()
    api.log.mockResolvedValue(brawler_log)
    api.logs.mockResolvedValue([shared_logs[0]])
})

describe('reading a log', () => {
    test('your own: the numbers, and links to share another and remove it', async () => {
        const { response, text } = await open('fleet_id=3794&log=5501&share=1')
        expect(response.status).toBe(200)
        for (const words of ['43,160', 'From 3 pilots', 'Rhea Castell, Maller', '425mm AutoCannon II', '445 a hit', 'Share another log', 'Remove log', 'Only you, the Fleet Commander'])
            expect(text, words).toContain(words)
        expect(text).not.toContain('Whose log')
    })

    test('the FC picks a pilot, and can only read', async () => {
        api.log.mockResolvedValue(logistics_log)
        api.logs.mockResolvedValue(shared_logs)
        const { text } = await open('fleet_id=3794&log=5502&share=1')
        for (const words of ['Whose log', 'Tor Aldrik 2', 'log=5503', 'Repaired', '29,728', 'Only the pilot, the Fleet Commander'])
            expect(text, words).toContain(words)
        for (const words of ['Share another log', 'Remove log', 'Damage done', 'Hardest hit</small>'])
            expect(text, words).not.toContain(words)
    })

    test('a log without a shot says so', async () => {
        api.log.mockResolvedValue(quiet_log)
        expect((await open('fleet_id=3794&log=5501')).text).toContain('No fighting in this log')
    })
})

describe('who can\'t', () => {
    test('another fleet\'s log, or one of no fleet, isn\'t here', async () => {
        expect((await open('fleet_id=1&log=5501')).response.status).toBe(404)
        api.log.mockResolvedValue({ ...brawler_log, fleet_id: null })
        expect((await open('fleet_id=3794&log=5501')).response.status).toBe(404)
        expect((await open('fleet_id=3794')).response.status).toBe(404)
    })

    test('the API\'s refusal stands', async () => {
        api.log.mockRejectedValueOnce(failed(403)).mockRejectedValueOnce(failed(404))
        expect((await open('fleet_id=3794&log=5501')).response.status).toBe(403)
        expect((await open('fleet_id=3794&log=5501')).response.status).toBe(404)
    })

    test('signed out, or without fleets', async () => {
        api.allowed = false
        expect((await open('fleet_id=3794&log=5501')).response.status).toBe(403)
        api.allowed = true
        viewer.auth_token = false
        expect((await open('fleet_id=3794&log=5501')).response.status).toBe(403)
        expect(api.log).not.toHaveBeenCalled()
    })

    test('a failed load says so', async () => {
        api.log.mockRejectedValue(failed(500))
        expect((await open('fleet_id=3794&log=5501')).text).toContain('Try reloading the page')
    })
})

describe('removing your log', () => {
    test('it goes, and the page loads again', async () => {
        const { response } = await open('fleet_id=3794&log=5501', 'DELETE')
        expect(api.remove).toHaveBeenCalledWith('token', 5501)
        expect(response.headers.get('HX-Refresh')).toBe('true')
        expect(response.headers.get('HX-Trigger')).toContain('Combat log removed')
    })

    test('when it fails, the log stays and a message says so', async () => {
        api.remove.mockRejectedValue(failed(403))
        const { response, text } = await open('fleet_id=3794&log=5501', 'DELETE')
        expect(response.headers.get('HX-Refresh')).toBeNull()
        expect(response.headers.get('HX-Trigger')).toContain("The log wasn't removed")
        expect(text).toContain('43,160')
    })
})
