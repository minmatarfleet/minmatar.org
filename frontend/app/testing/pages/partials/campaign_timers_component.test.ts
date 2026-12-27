/** A campaign's Timers tab: the board, or its own past timers in its place. */
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test, vi } from 'vitest'

const at = (hours: number) => new Date(Date.now() + hours * 36e5).toISOString()

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', () => ({ get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/campaign_access', () => ({ can_view_campaign: async () => true }))
vi.mock('@helpers/api.minmatar.org/campaigns', () => ({
    get_campaign_timers: vi.fn(async () => {
        const one = (id: number, system: string, from: number, done: boolean) => ({
            id, system, name: `Orbital Skyhook (${system} I)`, structure_type: 'orbital_skyhook', type_name: 'Orbital Skyhook', type_id: 81080,
            state: 'armor', final: true, at: at(from), repair_ends: at(from + 1), done, ours: false,
        })
        return [one(1, 'Dital', -0.5, false), one(2, 'Huola', 30, false), one(3, 'Kamela', -50, true)]
    }),
}))

import Partial from '../../../src/pages/partials/campaign_timers_component.astro'

const render = async (query = '') => (await AstroContainer.create())
    .renderToString(Partial, { request: new Request(`http://localhost/partials/campaign_timers_component/?slug=war${query}`) })

test('the board leaves out what has repaired and links to the past timers', async () => {
    const html = await render()
    expect(html.indexOf('id="timer-1"')).toBeGreaterThan(-1)
    expect(html.indexOf('id="timer-1"')).toBeLessThan(html.indexOf('id="timer-2"'))
    expect(html).not.toContain('id="timer-3"')
    expect(html).toContain('view=past')
})

test('past timers list only what has repaired, with a way back', async () => {
    const html = await render('&view=past')
    expect(html).toContain('Kamela')
    expect(html).not.toContain('Dital')
    expect(html).not.toContain('Huola')
    expect(html).toContain('Upcoming timers')
})
