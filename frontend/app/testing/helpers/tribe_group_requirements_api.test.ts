// @vitest-environment node
import { expect, test, vi } from 'vitest'

const client = vi.hoisted(() => ({ api_response: vi.fn(), api_request: vi.fn() }))

vi.mock('@helpers/api.minmatar.org/client', async (original) => ({
    ...(await original<typeof import('@helpers/api.minmatar.org/client')>()),
    api_response: client.api_response,
    api_request: client.api_request,
}))

import { get_group_requirements, save_group_requirement } from '@helpers/api.minmatar.org/tribes'
import { requirements_section } from '@helpers/fetching/tribe_group_requirements_section'

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status })
const BODY = { qualifying_skills: [], asset_types: [{ type_id: 19722, location_ids: [] }] }

test('reads the requirements of a group, allowing a refusal', async () => {
    client.api_request.mockResolvedValue({ requirements: [], locations: [] })
    await get_group_requirements('token', 7)
    expect(client.api_request.mock.calls[0][0]).toMatch(/\/groups\/7\/requirements$/)
    expect(client.api_request.mock.calls[0][1]).toMatchObject({ allow: [403, 404] })
})

test('adds with POST, replaces with PUT, removes with DELETE', async () => {
    client.api_response.mockImplementation(async () => json({ requirements: [], locations: [] }))
    await save_group_requirement('token', 7, null, BODY)
    await save_group_requirement('token', 7, 11, BODY)
    await save_group_requirement('token', 7, 11, null)
    const calls = client.api_response.mock.calls.slice(-3)
    expect(calls.map(([url, options]) => [url.replace(/^.*\/groups/, ''), options.method])).toEqual([
        ['/7/requirements', 'POST'],
        ['/7/requirements/11', 'PUT'],
        ['/7/requirements/11', 'DELETE'],
    ])
    expect(calls[2][1]).not.toHaveProperty('body')
})

test('a refused change returns the reason from the API', async () => {
    client.api_response.mockResolvedValue(json({ detail: "19722 isn't a skill." }, 400))
    expect(await save_group_requirement('token', 7, null, BODY)).toEqual({ data: null, error: "19722 isn't a skill." })
})

test('an ESI outage (502) keeps the editor open with the reason', async () => {
    const detail = "ESI didn't answer while checking the skills and ships, so nothing was saved. Try again in a minute."
    client.api_request.mockResolvedValue({ requirements: [], locations: [] })
    // The real client throws on an error status the caller didn't allow.
    client.api_response.mockImplementation(async (_url: string, options: { allow?: number[] }) => {
        if (!options.allow?.includes(502))
            throw new Error('Error 502')
        return json({ detail }, 502)
    })
    const url = new URL('http://localhost/partials/tribe_group_settings_component/?section=requirements&edit=new')
    const body = new URLSearchParams({ op: 'save', skill_rows: '1', skill_type_0: '20525', skill_level_0: '4', ship_rows: '0' })
    const request = new Request(url, { method: 'POST', body, headers: { 'content-type': 'application/x-www-form-urlencoded' } })

    const section = await requirements_section('token', 7, request, url.searchParams, (key: string) => key)

    expect(section.editing?.draft.skills[0].type_id).toBe(20525)
    expect(section.status).toEqual({ kind: 'error', message: detail })
})
