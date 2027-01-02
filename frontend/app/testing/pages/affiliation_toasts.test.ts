// @vitest-environment node
// What the Affiliations pages say once something is done (docs/design/toasts).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1, username: 'rin' } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request, api_status_is: request,
    api_response: async (...args: unknown[]) => Response.json(await request(...args)),
}))

import Group from '@/pages/partials/affiliation_group_component.astro'
import List from '@/pages/partials/affiliation_list_component.astro'
import Add from '@/pages/partials/intel_affiliation_add_component.astro'
import Decision from '@/pages/partials/intel_affiliation_decision_component.astro'
import Bloc from '@/pages/partials/intel_bloc_settings_component.astro'
import Investigate from '@/pages/partials/intel_entity_investigate_component.astro'
import Certificates from '@/pages/partials/learning_manage_certificates_component.astro'
import { enemy } from '../../rust/fixtures/features/affiliations'
import { affiliation_suggested } from '../../rust/fixtures/features/intel-and-combat'

type Fields = Record<string, string>

async function post(component: any, query: string, form: Fields = {}) {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/?${query}`, { method: 'POST', headers: { 'hx-request': 'true' }, body: new URLSearchParams(form) }),
    })
}
const events = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')
const toast = (response: Response) => events(response)['toast:show'] ?? null

/** Writes answer `changed` or the refusal. Reads answer from `reads` by a part of their address, or fail. */
const answers = (changed: unknown | Error = {}, reads: Record<string, unknown> = {}) =>
    request.mockImplementation(async (url: string, options: { method?: string } = {}) => {
        if (options.method && options.method !== 'GET') {
            if (changed instanceof Error) throw changed
            return changed
        }
        const read = Object.keys(reads).find((part) => url.includes(part))
        if (!read) throw new Error('not asked here', { cause: 500 })
        return reads[read]
    })
const refused = new Error('Someone else is on it', { cause: 409 })

beforeEach(() => {
    request.mockReset()
    answers()
})

const GROUP = 'kind=alliance&eve_id=110'
const page = { '/alliance/110': enemy }

describe('A group\'s page', () => {
    test.each<[string, Fields]>([
        [`${enemy.name} set to Enemy`, { action: 'standing', standing: 'enemy' }],
        [`Reading ${enemy.name}'s kills again`, { action: 'read' }],
        ['Structure added', { action: 'save', kind: 'structure' }],
        ['Staging saved', { action: 'save', kind: 'staging', record_id: '4' }],
        ['Note removed', { action: 'delete', kind: 'note', record_id: '4' }],
        ['Agreement ended', { action: 'end', kind: 'agreement', record_id: '4' }],
        ['Copper Wake confirmed', { action: 'decide', affiliation_id: '4', status: 'confirmed', name: 'Copper Wake' }],
        ['Copper Wake taken off', { action: 'decide', affiliation_id: '4', status: 'rejected', name: 'Copper Wake' }],
        ['Astrahus, Huola confirmed', { action: 'recommend', key: 'a', verdict: 'confirmed', name: 'Astrahus, Huola' }],
        ['Not theirs: Astrahus, Huola', { action: 'recommend', key: 'a', verdict: 'rejected', name: 'Astrahus, Huola' }],
        ['Undone', { action: 'undo', decision_id: '4' }],
    ])('%s', async (text, form) => {
        answers({}, page)
        const response = await post(Group, GROUP, form)
        expect(toast(response)).toEqual({ text })
        expect(await response.text()).toContain('id="standing-group"')
    })

    test('the list opens with who was removed', async () => {
        const response = await post(Group, GROUP, { action: 'remove', name: 'Rusty Nail Union' })
        expect(toast(response)).toEqual({ text: 'Rusty Nail Union removed' })
        expect(response.headers.get('HX-Redirect')).toBe('/universe/affiliations/')
    })

    test('a form that opens again is followed by its toast', async () => {
        answers({}, page)
        const response = await post(Group, GROUP, { action: 'save_another', kind: 'staging' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toMatch(/x-on:dialog:opened\.window\.once="[^"]*Staging added/)
    })

    test('a refusal stays in the form that was sent', async () => {
        answers(refused, page)
        const response = await post(Group, GROUP, { action: 'save', kind: 'note', error_id: 'note-error' })
        expect(toast(response)).toBeNull()
        expect(response.headers.get('HX-Retarget')).toBe('#note-error')
        expect(await response.text()).toContain('Someone else is on it')
    })

    test('a refused button is a red toast over the page as it was', async () => {
        answers(refused, page)
        const response = await post(Group, GROUP, { action: 'recommend', key: 'a', verdict: 'confirmed', name: 'Astrahus' })
        expect(toast(response)).toEqual({ text: 'Nothing was changed. Someone else is on it', tone: 'failed' })
        expect(response.headers.get('HX-Reswap')).toBe('none')
    })
})

describe('The list', () => {
    test('a group added opens its page and says so', async () => {
        const response = await post(List, '', { group: 'alliance:110', group_name: 'Rusty Nail Union', standing: 'enemy' })
        expect(toast(response)).toEqual({ text: 'Rusty Nail Union added' })
        expect(response.headers.get('HX-Redirect')).toBe('/universe/affiliations/alliance/110/')
    })

    test('a campaign\'s groups are added', async () => {
        expect(toast(await post(List, '', { campaign_id: '3' }))).toEqual({ text: 'Groups added' })
        answers(refused)
        expect(toast(await post(List, '', { campaign_id: '3' }))).toBeNull()
    })
})

describe('Who flies for whom', () => {
    const named = affiliation_suggested.entity.name

    test('a decision names who it is about', async () => {
        answers(affiliation_suggested)
        expect(toast(await post(Decision, 'affiliation_id=4', { status: 'confirmed' }))).toEqual({ text: `${named} confirmed` })
        expect(toast(await post(Decision, 'affiliation_id=4', { status: 'rejected' }))).toEqual({ text: `${named} rejected` })
    })

    test('a refused decision is a red toast over the row as it was', async () => {
        answers(refused)
        const response = await post(Decision, 'affiliation_id=4', { status: 'confirmed' })
        expect(toast(response)).toEqual({ text: 'Nothing was decided. Someone else is on it', tone: 'failed' })
        expect(response.headers.get('HX-Reswap')).toBe('none')
    })

    test('looking into a group says so, or why not', async () => {
        expect(toast(await post(Investigate, GROUP, { name: 'Rusty Nail Union' }))).toEqual({ text: 'Looking into Rusty Nail Union' })
        expect(toast(await post(Investigate, GROUP))).toEqual({ text: 'Looking into this group' })
        answers(refused)
        expect(toast(await post(Investigate, GROUP))).toEqual({ text: 'Not looked into. Someone else is on it', tone: 'failed' })
    })

    test('an affiliation added by hand opens with its name', async () => {
        answers(affiliation_suggested)
        const response = await post(Add, 'bloc_id=7', { kind: 'alliance', name: named, relation: 'member' })
        expect(toast(response)).toEqual({ text: `${named} added` })
    })

    test('a bloc saved or merged says so, and a refusal stays in its form', async () => {
        answers({}, { blocs: { blocs: [{ id: 7, name: 'The League', notes: '' }] } })
        expect(toast(await post(Bloc, 'bloc_id=7&action=save', { name: 'The League' }))).toEqual({ text: 'Bloc saved' })
        expect(toast(await post(Bloc, 'bloc_id=7&action=merge', { into_bloc_id: '8' }))).toEqual({ text: 'Blocs merged' })
        answers(refused, { blocs: { blocs: [{ id: 7, name: 'The League', notes: '' }] } })
        const response = await post(Bloc, 'bloc_id=7&action=save', { name: 'The League' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('Not saved: Someone else is on it')
    })
})

describe('The order of certificates', () => {
    test('a new order shows itself, and one that is refused is a red toast', async () => {
        expect(toast(await post(Certificates, 'part=order', { order: 'logi' }))).toBeNull()
        answers(refused)
        expect(toast(await post(Certificates, 'part=order', { order: 'logi' }))).toEqual({ text: 'Order not saved. Someone else is on it', tone: 'failed' })
    })
})
