import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { AstroGlobal } from 'astro'

const mocks = vi.hoisted(() => ({
    onboarding: vi.fn(),
    primary: vi.fn(),
    user: vi.fn(),
}))
vi.mock('@helpers/onboarding/ordersRedirect', () => ({ should_redirect_to_orders_onboarding: mocks.onboarding }))
vi.mock('@helpers/api.minmatar.org/characters', () => ({ resolve_primary_for_claim: mocks.primary }))
vi.mock('@helpers/request_user', () => ({ get_request_user: mocks.user }))

import { get_order_volunteer, open_order_page } from '@helpers/order_page'

const astro = (id: string) => ({
    url: new URL(`https://my.minmatar.org/industry/orders/${id}/coordinators/?from=discord`),
    params: { id },
    redirect: (location: string) => new Response(null, { status: 302, headers: { location } }),
}) as unknown as AstroGlobal

describe('opening an order page', () => {
    beforeEach(() => {
        vi.clearAllMocks()
        mocks.user.mockReturnValue({ auth_token: 'token', user: { user_id: 1 } })
        mocks.onboarding.mockResolvedValue(false)
    })

    it('opens for a pilot who has read the orders briefing', async () => {
        expect(await open_order_page(astro('57'))).toEqual({ order_id: 57, response: null })
    })

    it('sends a pilot who has not read it there, and back to the same tab', async () => {
        mocks.onboarding.mockResolvedValue(true)
        const { response } = await open_order_page(astro('57'))
        expect(response?.headers.get('location')).toBe(
            `/industry/orders/onboarding/?return=${encodeURIComponent('/industry/orders/57/coordinators/?from=discord')}`,
        )
    })

    it('opens signed out, without asking about the briefing', async () => {
        mocks.user.mockReturnValue({ auth_token: false, user: false })
        expect((await open_order_page(astro('57'))).response).toBeNull()
        expect(mocks.onboarding).not.toHaveBeenCalled()
    })

    it.each(['abc', '0', '-4', '5x'])('answers 400 for the address %s', async (id) => {
        expect((await open_order_page(astro(id))).response?.status).toBe(400)
    })
})

describe('who offers on an order', () => {
    it("is the pilot's main", async () => {
        mocks.primary.mockResolvedValue({ character_id: 9, availability: 'ok' })
        expect(await get_order_volunteer('token')).toEqual({ character_id: 9, reason: null })
    })

    it('says why there is none', async () => {
        mocks.primary.mockResolvedValue({ character_id: 0, availability: 'no_primary' })
        expect((await get_order_volunteer('token')).reason).toBe('industry.orders.coordinators.main_pilot_required')
    })
})
