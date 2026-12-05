// @vitest-environment node
import { beforeEach, describe, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({ get_group_requirements: vi.fn(), save_group_requirement: vi.fn() }))
const sde = vi.hoisted(() => ({ get_type_names: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/tribes', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/tribes')>()),
    get_group_requirements: api.get_group_requirements,
    save_group_requirement: api.save_group_requirement,
}))
vi.mock('@helpers/sde/items', async (original) => ({
    ...(await original<typeof import('@helpers/sde/items')>()),
    get_type_names: sde.get_type_names,
}))

import { requirements_section } from '@helpers/fetching/tribe_group_requirements_section'
import { tribe_group_requirements } from '../../rust/fixtures/features/corporations-and-tribes'

const t = (key: string) => key
const BASE = 'http://localhost/partials/tribe_group_settings_component/'

function get(query = '') {
    const url = new URL(`${BASE}?section=requirements${query}`)
    return requirements_section('token', 7, new Request(url), url.searchParams, t)
}

function post(query: string, fields: Record<string, string> = {}) {
    const url = new URL(`${BASE}?section=requirements${query}`)
    const body = new URLSearchParams(fields)
    const request = new Request(url, { method: 'POST', body, headers: { 'content-type': 'application/x-www-form-urlencoded' } })
    return requirements_section('token', 7, request, url.searchParams, t)
}

beforeEach(() => {
    api.get_group_requirements.mockReset().mockResolvedValue(tribe_group_requirements)
    api.save_group_requirement.mockReset()
    sde.get_type_names.mockReset().mockResolvedValue(new Map([[3333, 'Picked Ship']]))
})

describe('the requirements section of the Chiefs tab', () => {
    test('lists the requirements', async () => {
        const section = await get()
        expect(section.data).toBe(tribe_group_requirements)
        expect(section.editing).toBeNull()
        expect(section.bad_request).toBe(false)
    })

    test('opens the editor for an existing requirement with the API names', async () => {
        const section = await get('&edit=11')
        expect(section.editing?.id).toBe(11)
        expect(section.editing?.draft.skills.map((s) => s.type_id)).toEqual([20525, 20533])
        expect(section.editing?.names[19722]).toBe('Naglfar')
        expect(sde.get_type_names).not.toHaveBeenCalled()
    })

    test('opens an empty editor for a new requirement', async () => {
        const section = await get('&edit=new')
        expect(section.editing?.id).toBeNull()
        expect(section.editing?.draft).toEqual({ skills: [{ type_id: null, level: 5 }], ships: [] })
    })

    test('a non-numeric requirement id is a bad request', async () => {
        expect((await get('&edit=abc')).bad_request).toBe(true)
        expect((await post('&op=delete&requirement=abc')).bad_request).toBe(true)
        expect((await post('&edit=new', { op: 'nonsense' })).bad_request).toBe(true)
        expect((await post('')).bad_request).toBe(true)
    })

    test('removing one shows the list and a saved line, or the reason', async () => {
        api.save_group_requirement.mockResolvedValueOnce({ data: tribe_group_requirements, error: null })
        let section = await post('&op=delete&requirement=11')
        expect(api.save_group_requirement).toHaveBeenCalledWith('token', 7, 11, null)
        expect(section.status).toEqual({ kind: 'success', message: 'tribes.requirements_edit.removed' })

        api.save_group_requirement.mockResolvedValueOnce({ data: null, error: 'Not allowed' })
        section = await post('&op=delete&requirement=11')
        expect(section.status).toEqual({ kind: 'error', message: 'Not allowed' })
    })

    test('adding a row renders the editor again, naming new picks from the SDE', async () => {
        const section = await post('&edit=new', {
            op: 'add_ship', skill_rows: '0', ship_rows: '1', ship_type_0: '3333',
        })
        expect(section.editing?.draft.ships).toEqual([
            { type_id: 3333, location_ids: [] },
            { type_id: null, location_ids: [] },
        ])
        expect(section.editing?.names[3333]).toBe('Picked Ship')
        expect(api.save_group_requirement).not.toHaveBeenCalled()
    })

    test('saving shows the list on success and keeps the editor with the reason on a refusal', async () => {
        const fields = { op: 'save', skill_rows: '1', skill_type_0: '20525', skill_level_0: '4', ship_rows: '0' }
        api.save_group_requirement.mockResolvedValueOnce({ data: tribe_group_requirements, error: null })
        let section = await post('&edit=11', fields)
        expect(api.save_group_requirement).toHaveBeenCalledWith('token', 7, 11, {
            qualifying_skills: [{ skill_type_id: 20525, minimum_level: 4 }],
            asset_types: [],
        })
        expect(section.editing).toBeNull()
        expect(section.status?.kind).toBe('success')

        api.save_group_requirement.mockResolvedValueOnce({ data: null, error: "20525 isn't a ship." })
        section = await post('&edit=new', fields)
        expect(section.editing?.draft.skills[0].type_id).toBe(20525)
        expect(section.status).toEqual({ kind: 'error', message: "20525 isn't a ship." })

        api.save_group_requirement.mockResolvedValueOnce({ data: null, error: null })
        section = await post('&edit=new', fields)
        expect(section.status).toEqual({ kind: 'error', message: 'tribes.requirements_edit.failed' })
    })

    test('an API failure is returned for ErrorRefetch', async () => {
        api.get_group_requirements.mockRejectedValueOnce(new Error('502'))
        const section = await get()
        expect(section.error).toBeInstanceOf(Error)
        expect(section.data).toBeNull()
    })
})
