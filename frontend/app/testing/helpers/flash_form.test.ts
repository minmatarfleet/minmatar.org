import { describe, expect, test } from 'vitest'
import { flash_confirm_text } from '@helpers/flash_form'

const audiences = [{ id: 3, display_name: 'Alliance' }, { id: 7, display_name: 'Academy' }]

describe('flash_confirm_text', () => {
    test('names the audience the fleet will ping', () => {
        expect(flash_confirm_text('Ping AUDIENCE now.', audiences, 7)).toBe('Ping Academy now.')
    })

    test('an audience the pilot cannot use gives no line', () => {
        expect(flash_confirm_text('Ping AUDIENCE now.', audiences, 99)).toBeNull()
        expect(flash_confirm_text('Ping AUDIENCE now.', [], 0)).toBeNull()
    })
})
