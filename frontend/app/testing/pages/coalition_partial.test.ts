// @vitest-environment node
// Making, changing, breaking up a coalition and taking an alliance out of it (#4278).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request }))

import Coalition from '@/pages/partials/affiliation_coalition_component.astro'
import Offers from '@/pages/partials/affiliation_coalition_offers_component.astro'

async function render(component: any, init: RequestInit, query = '') {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, { request: new Request(`https://my.minmatar.org/partials/x/${query}`, init) })
}
const post = (fields: [string, string][]) => render(Coalition, { method: 'POST', body: new URLSearchParams(fields) })
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
const league: [string, string][] = [['action', 'save'], ['name', 'The League'], ['standing', 'frenemy'], ['alliances', '1'], ['alliances', '2']]
const named: [string, string][] = [['coalition_id', '9'], ['coalition_name', 'The League']]
const two: [string, string][] = [['action', 'take_out'], ...named, ['alliance_id', '2'], ['alliance_name', 'Two']]

beforeEach(() => void request.mockReset().mockResolvedValue({ id: 9 }))

test('a new one opens its page, in the order picked', async () => {
    const response = await post(league)
    expect(response.headers.get('HX-Redirect')).toBe('/universe/affiliations/coalition/9/')
    expect(toast(response)).toEqual({ text: 'The League added' })
    expect(request.mock.calls[0][1].body).toMatchObject({ name: 'The League', standing: 'frenemy', alliance_ids: [1, 2] })
})

test('a changed one shows its page again', async () => {
    const response = await post([...league, ['coalition_id', '9'], ['was_alliances', '1'], ['was_alliances', '3']])
    expect([response.headers.get('HX-Refresh'), toast(response).text]).toEqual(['true', 'The League saved'])
    expect(request.mock.calls[0][0]).toMatch(/coalitions\/9$/)
    expect(request.mock.calls[0][1].body).toMatchObject({ alliance_ids: [1, 2], was_alliance_ids: [1, 3] })
})

test('what is refused is said in the form', async () => {
    request.mockRejectedValue(new Error('Two is in The Pact already.', { cause: 400 }))
    const response = await post(league)
    expect(await response.text()).toContain('Two is in The Pact already.')
    expect([response.headers.get('HX-Redirect'), toast(response)]).toEqual([null, null])
    request.mockClear()
    expect(await (await post(league.filter(([key]) => key !== 'standing'))).text()).toContain('Pick where we stand.')
    expect(request).not.toHaveBeenCalled()
})

test('breaking one up goes back to the list; an alliance taken out keeps its page', async () => {
    const broken = await post([['action', 'break_up'], ...named])
    expect([broken.headers.get('HX-Redirect'), toast(broken).text]).toEqual(['/universe/affiliations/', 'The League broken up'])
    const out = await post(two)
    expect([out.headers.get('HX-Refresh'), toast(out).text]).toEqual(['true', 'Two taken out of The League'])
})

test('a refusal outside the form says why in a toast and changes nothing', async () => {
    request.mockRejectedValue(new Error('A coalition has at least two alliances.', { cause: 400 }))
    const out = await post(two)
    expect(toast(out)).toMatchObject({ text: 'Two wasn\'t taken out of The League. A coalition has at least two alliances.', tone: 'failed' })
    expect(out.headers.get('HX-Reswap')).toBe('none')
    expect(toast(await post([['action', 'break_up'], ...named])).text).toMatch(/^The League wasn't broken up/)
})

test('anything else is no request of ours', async () => {
    expect((await post([['action', 'nonsense']])).status).toBe(400)
    expect((await render(Coalition, { method: 'GET' })).status).toBe(400)
})

test('offers ask with the ids only, and nothing is asked before one is picked', async () => {
    request.mockResolvedValue({ flies_with: 'One', offered: [{ id: 3, name: 'O\'Three "x"', share: 0.5 }], agreements: [] })
    const html = await (await render(Offers, {}, '?ids=1,x,2')).text()
    expect(request.mock.calls[0][0]).toMatch(/options\?ids=1%2C2$/)
    expect(html).toContain('Flies with One')
    expect(html).toContain('50%')
    request.mockClear()
    expect((await (await render(Offers, {}, '?ids=')).text()).trim()).not.toContain('Flies with')
    expect(request).not.toHaveBeenCalled()
    request.mockRejectedValue(new Error('down', { cause: 500 }))
    expect((await render(Offers, {}, '?ids=1')).status).toBe(200)
})
