/** Past timers: newest first, only once repaired, and one reported twice is listed once. */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

const hours = (count: number) => new Date(Date.UTC(2026, 11, 20) + count * 36e5).toISOString()

vi.mock('@helpers/request_user', () => ({
    get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }),
}))
vi.mock('@helpers/api.minmatar.org/structures', () => ({
    get_structure_timers: vi.fn(async () => {
        const one = (id: number, name: string, timer: string, repair_ends = timer) => ({
            id, name, timer, repair_ends, type: 'fortizar', state: 'armor', system_name: 'Amamake', corporation_name: null, alliance_name: null, updated_at: null, structure_id: null,
        })
        return [
            one(1, 'Older', hours(1)),
            one(2, 'Newer', hours(5)),
            one(3, 'Newer again', hours(5)),
            one(4, 'Still open', hours(6), new Date(Date.now() + 36e5).toISOString()),
        ]
    }),
}))

import Partial from '../../../src/pages/partials/structure_timers_list_component.astro'

test('lists repaired timers, newest first, without duplicates', async () => {
    const container = await AstroContainer.create()
    const html = await container.renderToString(Partial, { request: new Request('http://localhost/partials/structure_timers_list_component/') })
    expect(html.indexOf('Newer')).toBeGreaterThan(-1)
    expect(html.indexOf('Newer')).toBeLessThan(html.indexOf('Older'))
    expect(html).not.toContain('Newer again')
    expect(html).not.toContain('Still open')
})
