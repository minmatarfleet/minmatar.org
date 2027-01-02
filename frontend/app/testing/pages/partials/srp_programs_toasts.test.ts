// What the SRP amounts page says after a save (#4243): one toast that counts what changed.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
    add_srp_program: vi.fn(), get_srp_programs: vi.fn(), keep_srp_filed_amounts: vi.fn(),
    recalculate_srp_hull: vi.fn(), set_srp_program_amount: vi.fn(), set_srp_program_role: vi.fn(),
}))
vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...(await original() as object), get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/api.minmatar.org/srp', async (original) => ({ ...(await original() as object), ...api }))

import Programs from '@/pages/partials/srp_programs_component.astro'

const hull = (id: number, name: string, amount: number) => ({
    id, eve_type: { id: id * 10, name }, eve_group: { name: 'Destroyer' }, fleet_role: 'damage', current_amount: { srp_value: amount },
})

async function post(query: string, form: Record<string, string>) {
    const response = await (await AstroContainer.create()).renderToResponse(Programs, {
        request: new Request(`http://localhost/partials/srp_programs_component/?${query}`, { method: 'POST', body: new URLSearchParams(form) }),
    })
    return { html: await response.text(), toast: JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] }
}

beforeEach(() => {
    vi.resetAllMocks()
    api.get_srp_programs.mockResolvedValue([hull(1, 'Sabre', 80_000_000), hull(2, 'Rifter', 1_000_000)])
})

it('counts the amounts that changed', async () => {
    expect((await post('', { amount_1: '85M', amount_2: '2M' })).toast).toEqual({ text: '2 amounts saved' })
    expect((await post('', { amount_1: '85M', amount_2: '1M' })).toast).toEqual({ text: '1 amount saved' })
    expect((await post('', { amount_1: '80M', amount_2: '1M' })).toast).toEqual({ text: 'Nothing changed' })
})

it('names a hull that was added, and the requests that now pay another amount', async () => {
    expect((await post('part=add', { eve_type_id: '10', srp_value: '85M', fleet_role: 'damage' })).toast).toEqual({ text: 'Sabre added at 85M' })
    api.recalculate_srp_hull.mockResolvedValue({ updated: 3 })
    expect((await post('part=pay&ship_type_id=10', {})).toast).toEqual({ text: '3 Sabre requests now pay 80M' })
    api.keep_srp_filed_amounts.mockResolvedValue({ updated: 1 })
    expect((await post('part=keep&ship_type_id=10', {})).toast).toEqual({ text: '1 Sabre request keeps its amount' })
})

it('an amount it cannot read stays in the page', async () => {
    const { html, toast } = await post('', { amount_1: 'lots' })
    expect(toast).toBeUndefined()
    expect(html).toContain('role="alert"')
})
