// @vitest-environment node
// What Structures say once something is done (docs/design/toasts).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, expect, test, vi } from 'vitest'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request }))

import Add from '@/pages/partials/structures_add_component.astro'
import Fitting from '@/pages/partials/structure_fitting_component.astro'
import Retire from '@/pages/partials/structures_retire_component.astro'
import Review from '@/pages/partials/structures_review_component.astro'
import Settings from '@/pages/partials/structure_settings_component.astro'
import Tax from '@/pages/partials/structure_tax_component.astro'
import TaxReview from '@/pages/partials/structures_tax_review_component.astro'

async function post(component: any, form: Record<string, string>) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request('https://my.minmatar.org/partials/x/?id=5', { method: 'POST', body: new URLSearchParams(form) }),
    })
}
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null
const row = { name: 'Azbel', short_name: 'Azbel', location_id: 5, location_name: 'Azbel' }

beforeEach(() => void request.mockReset().mockResolvedValue(row))

test.each<[string, any, Record<string, string>]>([
    ['Azbel approved', Review, { id: '1', action: 'approve' }],
    ['Azbel declined', Review, { id: '1', action: 'decline' }],
    ["Azbel's taxes updated", TaxReview, { id: '1', action: 'approve' }],
    ['Tax change for Azbel declined', TaxReview, { id: '1', action: 'decline' }],
    ['Azbel retired', Retire, { id: '5' }],
    ['Scan saved', Fitting, { text: 'Standup Cloning Center I' }],
])('%s', async (text, component, form) => {
    const response = await post(component, form)
    expect(toast(response).text).toBe(text)
    expect(response.headers.get('HX-Refresh')).toBe('true')
})

test('an approved structure links to its page', async () => {
    expect(toast(await post(Review, { id: '1', action: 'approve' })).link).toEqual({ label: 'View', href: '/structures/5/' })
})

test('a decision that is refused says why and keeps the row', async () => {
    request.mockRejectedValue(new Error('Already decided', { cause: 409 }))
    for (const [component, text] of [[Review, "Your decision wasn't saved. Already decided"], [TaxReview, "Your decision wasn't saved. Already decided"], [Retire, 'Nothing was retired. Already decided']] as const) {
        const response = await post(component, { id: '1', action: 'approve' })
        expect(toast(response)).toMatchObject({ text, tone: 'failed' })
        expect(response.headers.get('HX-Reswap')).toBe('none')
    }
})

test('saved settings name the structure; refused ones say why in the form', async () => {
    const saved = await post(Settings, { short_name: 'Azbel' })
    expect(toast(saved)).toEqual({ text: 'Azbel saved' })
    expect((await saved.text()).trim()).toBe('')

    request.mockRejectedValue(new Error('That name is taken', { cause: 400 }))
    const refused = await post(Settings, { short_name: 'Azbel' })
    expect(toast(refused)).toBeNull()
    expect(await refused.text()).toContain('That name is taken')
})

test('a tax change is sent for approval, and the page says it is waiting', async () => {
    const response = await post(Tax, { facility_tax: '2.5' })
    expect(toast(response)).toEqual({ text: 'Tax change sent for approval' })
    expect(await response.text()).toContain('waiting for approval')
})

test('a structure sent for approval closes the pop-up on an empty first step; a refused one keeps the answers', async () => {
    const answers = { go: 'submit', name: 'Kourmonen - Azbel', short_name: 'Azbel' }
    const sent = await post(Add, answers)
    expect(toast(sent)).toEqual({ text: 'Sent for approval' })
    const html = await sent.text()
    expect(html).toContain('close_dialog()')
    expect(html).not.toContain('Kourmonen')

    request.mockRejectedValue(new Error('Already listed', { cause: 400 }))
    const refused = await post(Add, answers)
    expect(toast(refused)).toBeNull()
    const form = await refused.text()
    expect(form).toContain('Already listed')
    expect(form).toContain('Kourmonen - Azbel')
})
