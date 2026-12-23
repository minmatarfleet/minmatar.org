// Ship Reimbursement, Your losses (#3862): one half failing leaves the other.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { my_totals } from '../../rust/fixtures/features/srp_overview'

const viewer = vi.hoisted(() => ({ features: ['srp.view', 'srp.resolve'] }))
const api = vi.hoisted(() => ({ totals: vi.fn(), losses: vi.fn(), save_amount: vi.fn(), save_role: vi.fn(), programs: vi.fn() }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({
        user_id: 1, features: viewer.features, legacy_permissions: [],
        is_superuser: false, gate_source: 'features', led_corporations: [],
    }),
}))
vi.mock('@helpers/api.minmatar.org/srp', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/srp')>()),
    get_my_srp_totals: api.totals,
    get_srp_programs: api.programs,
    set_srp_program_amount: api.save_amount,
    set_srp_program_role: api.save_role,
}))
vi.mock('@helpers/fetching/srp', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/srp')>()),
    fetch_my_losses: api.losses,
}))
vi.mock('@components/blocks/SrpPage.astro', async () => await import('@components/compositions/Flexblock.astro'))

import LossesPage from '../../src/pages/ships/srp/losses.astro'
import ProgramsPartial from '../../src/pages/partials/srp_programs_component.astro'

const get = async () => await (await AstroContainer.create()).renderToResponse(LossesPage, {
    request: new Request('https://my.minmatar.org/ships/srp/losses/'), partial: false,
})

describe('Your losses', () => {
    beforeEach(() => {
        viewer.features = ['srp.view', 'srp.resolve']
        api.totals.mockReset().mockResolvedValue(my_totals)
        api.losses.mockReset().mockResolvedValue([])
    })

    it('keeps the list when the totals fail, and the totals when the list fails', async () => {
        api.totals.mockRejectedValue(new Error('totals are down'))
        const without_totals = await (await get()).text()
        expect(without_totals).toContain('/partials/srp_totals_component/')
        expect(without_totals).toContain('id="srp-losses"')

        api.totals.mockResolvedValue(my_totals)
        api.losses.mockRejectedValue(new Error('losses are down'))
        const without_losses = await (await get()).text()
        expect(without_losses).toContain('ISK paid to you')
        expect(without_losses).toContain('losses are down')
    })

    it('is refused without the right to claim', async () => {
        viewer.features = ['srp.view']
        expect((await get()).status).toBe(403)
        expect(api.totals).not.toHaveBeenCalled()
    })
})

describe('SRP amounts', () => {
    it('shows what was saved when a later change fails', async () => {
        viewer.features = ['srp.view', 'srp.programs.manage']
        const program = (srp_value: number) => ({
            id: 7, fleet_role: 'remote-repair', stale_requests: 0, open_requests: 0,
            eve_type: { id: 11987, name: 'Guardian' }, eve_group: { id: 832, name: 'Logistics' }, eve_category: { id: 6, name: 'Ship' },
            current_amount: { id: 1, srp_value },
        })
        api.programs.mockResolvedValueOnce([program(300_000_000)]).mockResolvedValue([program(350_000_000)])
        api.save_amount.mockResolvedValue({})
        api.save_role.mockRejectedValue(new Error('the role was not saved'))

        const body = new URLSearchParams({ amount_7: '350M', role_7: 'cynos' })
        const html = await (await AstroContainer.create()).renderToString(ProgramsPartial, {
            request: new Request('https://my.minmatar.org/partials/srp_programs_component/?part=save', { method: 'POST', body }),
        })
        expect(api.save_amount).toHaveBeenCalledWith('token', 7, 350_000_000)
        expect(html).toContain('the role was not saved')
        expect(html).toContain('value="350M"')
    })
})
