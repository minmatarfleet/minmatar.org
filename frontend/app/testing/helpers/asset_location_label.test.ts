import { describe, expect, it } from 'vitest'

import { asset_location_label } from '@helpers/fetching/characters'

describe('asset_location_label', () => {
    it('names a location the backend could not resolve as a private structure', () => {
        expect(asset_location_label('Unknown Location - 1051666202503')).toBe('Private structure (no access)')
    })

    it('keeps a resolved location name', () => {
        expect(asset_location_label('Amamake - Freeport')).toBe('Amamake - Freeport')
        expect(asset_location_label('Unknown Location - Jita')).toBe('Unknown Location - Jita')
    })
})
