// The assets and skillsets lists a page asks for again after a failed load.
// Each fills the page's Alpine state from its own x-data, pilot name included:
// these tests run that code, so a name that breaks it fails here.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({ get_assets: vi.fn(), get_skillsets: vi.fn() }))

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1 } }) }))
vi.mock('@helpers/gates', async (original) => ({
    ...(await original<typeof import('@helpers/gates')>()),
    get_gates: async () => ({}),
    can: (_:unknown, gate:string) => gate === 'characters.view_staff',
}))
vi.mock('@helpers/fetching/characters', async (original) => ({
    ...(await original<typeof import('@helpers/fetching/characters')>()),
    get_assets: api.get_assets,
    get_skillsets: api.get_skillsets,
}))

import AssetsList from '../../../src/pages/partials/assets_list_component.astro'
import SkillsetsList from '../../../src/pages/partials/skillsets_list_component.astro'

const LOCATIONS = [{ location_name: 'Amamake - Home', assets: [{ id: 587, name: 'Rifter', count: 3 }] }]

/** The page's Alpine state once the partial is in and its init() has run. */
async function page_state(partial:typeof AssetsList, name:string) {
    const container = await AstroContainer.create()
    const html = await container.renderToString(partial, {
        request: new Request(`http://localhost/partials/${name}/?character_id=7`),
    })
    const source = new DOMParser().parseFromString(html, 'text/html')
        .querySelector('[x-data*="character_name"]')!.getAttribute('x-data')
    const state:Record<string, unknown> = {}
    // As Alpine does: the expression reads and writes the page's state by name.
    new Function('state', `with (state) { (${source}).init() }`)(new Proxy(state, { has: () => true }))
    return state
}

const assets_state = (character_name:string) => {
    api.get_assets.mockResolvedValue({ character_id: 7, character_name, locations: LOCATIONS, location_icons: [] })
    return page_state(AssetsList, 'assets_list_component')
}

const skillsets_state = (character_name:string) => {
    api.get_skillsets.mockResolvedValue({
        character_id: 7,
        character_name,
        skillsets: [{ name: 'Rifter', progress: 1, missing_skills: [] }],
    })
    return page_state(SkillsetsList, 'skillsets_list_component')
}

beforeEach(() => {
    Object.values(api).forEach(mock => mock.mockReset())
})

describe('the assets list', () => {
    test('fills in for a pilot with an apostrophe in their name', async () => {
        for (const character_name of ["T'est Pilot", "O'Neill D'Arc"])
            expect(await assets_state(character_name)).toMatchObject({
                character_id: 7, character_name, total_assets_count: 3, assets_locations_filtered: LOCATIONS,
            })
    })

    test('fills in for a pilot with a plain name', async () => {
        expect(await assets_state('Plain Pilot')).toMatchObject({
            character_name: 'Plain Pilot', total_assets_count: 3, assets_locations_filtered: LOCATIONS,
        })
    })
})

describe('the skillsets list', () => {
    test('counts for a pilot with an apostrophe in their name', async () => {
        for (const character_name of ["T'est Pilot", "O'Neill D'Arc"])
            expect(await skillsets_state(character_name)).toMatchObject({ character_id: 7, character_name, skillsets_count: 1 })
    })

    test('counts for a pilot with a plain name', async () => {
        expect(await skillsets_state('Plain Pilot')).toMatchObject({ character_name: 'Plain Pilot', skillsets_count: 1 })
    })
})
