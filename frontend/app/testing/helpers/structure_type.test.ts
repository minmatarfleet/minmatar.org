import { describe, expect, it } from 'vitest'
import { get_structure_id, get_structure_type } from '@helpers/eve'

describe('get_structure_type', () => {
    it('maps a hull type id to its key', () => {
        expect(get_structure_type(35833)).toBe('fortizar')
        expect(get_structure_id('fortizar')).toBe(35833)
    })

    it('maps a faction variant to its hull', () => {
        expect(get_structure_type(47513)).toBe('fortizar')
        expect(get_structure_type(40340)).toBe('keepstar')
    })

    it('is null for an unknown type', () => {
        expect(get_structure_type(1)).toBeNull()
    })
})
