// @vitest-environment node
//
// The Intel page went away and every old link leads to the tool's new home (#4246).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const viewer = vi.hoisted(() => ({ auth_token: 'token' as string | false, user: { user_id: 3 } as { user_id: number } | false }))
const api = vi.hoisted(() => ({ log: vi.fn() }))
vi.mock('@helpers/request_user', () => ({ get_request_user: () => viewer }))
vi.mock('@helpers/api.minmatar.org/combatlog', () => ({ get_log_by_id: api.log }))

import Intel from '@/pages/intel.astro'
import Capitals from '@/pages/intel/capitals/index.astro'
import Logs from '@/pages/intel/combatlog.astro'
import OneLog from '@/pages/intel/combatlog/[log_id].astro'
import Moons from '@/pages/intel/moons/index.astro'
import MoonSystem from '@/pages/intel/moons/[system_name].astro'

async function open(page: any, path: string, params = {}) {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(page, { params, request: new Request(`http://localhost:4321${path}`) })
    return [response.status, response.headers.get('location')]
}

const failed = (cause: number) => Object.assign(new Error('no'), { cause })

beforeEach(() => {
    viewer.auth_token = 'token'
    viewer.user = { user_id: 3 }
    api.log.mockReset()
})

test.each([
    ['/intel/', Intel, '/universe/'],
    ['/intel/capitals/', Capitals, '/universe/affiliations/'],
    ['/intel/moons/', Moons, '/universe/moons/'],
    ['/intel/moons/Huola/', MoonSystem, '/universe/moons/'],
    ['/intel/combatlog/', Logs, '/fleets/history/'],
])('%s leads to its new home', async (path, page, target) => {
    expect(await open(page, path)).toEqual([301, target])
})

describe('an old link to one combat log', () => {
    const one = (log_id = '12') => open(OneLog, `/intel/combatlog/${log_id}/`, { log_id })

    test('opens the tab on its fleet', async () => {
        api.log.mockResolvedValue({ fleet_id: 3794 })
        expect(await one()).toEqual([302, '/fleets/history/3794/?log=12#combat-log'])
        expect(api.log).toHaveBeenCalledWith('token', 12)
    })

    test('is not found without a fleet, for who may not read it, and when it is gone', async () => {
        api.log.mockResolvedValueOnce({ fleet_id: null }).mockRejectedValueOnce(failed(403)).mockRejectedValueOnce(failed(404))
        for (let time = 0; time < 3; time++) expect((await one())[0]).toBe(404)
        expect((await one('nonsense'))[0]).toBe(404)
    })

    test('signed out, asks to sign in first', async () => {
        viewer.auth_token = false
        viewer.user = false
        const [status, location] = await one()
        expect(status).toBe(302)
        expect(location).not.toContain('/fleets/')
        expect(api.log).not.toHaveBeenCalled()
    })
})
