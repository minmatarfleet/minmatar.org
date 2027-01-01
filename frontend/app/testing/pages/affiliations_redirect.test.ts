// @vitest-environment node
//
// Affiliations moved from Intel to Universe, and links shared before that still open the same page (#4246).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import MovedAffiliations from '@/pages/intel/affiliations/[...path].astro'

async function open(path: string | undefined, search = '') {
    const container = await AstroContainer.create()
    const response = await container.renderToResponse(MovedAffiliations, {
        params: { path },
        request: new Request(`http://localhost:4321/intel/affiliations/${path ? `${path}/` : ''}${search}`),
    })
    return [response.status, response.headers.get('location')]
}

describe('/intel/affiliations/', () => {
    test('the list opens under Universe', async () => {
        expect(await open(undefined)).toEqual([301, '/universe/affiliations/'])
    })

    test('a group, the review queue and a bloc keep the rest of their address', async () => {
        expect(await open('alliance/99')).toEqual([301, '/universe/affiliations/alliance/99/'])
        expect(await open('review/character/7')).toEqual([301, '/universe/affiliations/review/character/7/'])
        expect(await open('blocs/3')).toEqual([301, '/universe/affiliations/blocs/3/'])
    })

    test('the query stays', async () => {
        expect(await open('review', '?tab=members')).toEqual([301, '/universe/affiliations/review/?tab=members'])
    })
})
