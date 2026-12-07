// A failed fleet save keeps what the FC typed and names the field (#3450, FLT-1).
import { describe, expect, test } from 'vitest'
import {
    FLEET_OBJECTIVE_MAX_LENGTH,
    fleet_form_error,
    fleet_save_error_message,
    posted_fleet_values,
} from '@helpers/fleet_form_values'

function form(fields: Record<string, string>) {
    const data = new FormData()
    for (const [name, value] of Object.entries(fields)) data.set(name, value)
    return data
}

describe('posted_fleet_values', () => {
    test('keeps the objective, description and picks the FC posted', () => {
        const values = posted_fleet_values(form({
            objective: 'Hold Amamake',
            description: 'A long briefing',
            fleet_type: 'training',
            doctrine_id: '7',
            location_id: '60008494',
            eve_date: '2026-12-24',
            eve_time: '19:00',
            hide_volunteers: 'on',
        }))
        expect(values.objective).toBe('Hold Amamake')
        expect(values.description).toBe('A long briefing')
        expect(values.fleet_type).toBe('training')
        expect(values.doctrine_id).toBe('7')
        expect(values.eve_time).toBe('19:00')
        expect(values.hide_volunteers).toBe(true)
        expect(values.disable_motd).toBe(false)
    })
})

describe('fleet_form_error', () => {
    test('names the objective when it is too long', () => {
        const objective = 'x'.repeat(FLEET_OBJECTIVE_MAX_LENGTH + 1)
        expect(fleet_form_error({ objective }, 'Objective', 'at most {max} characters'))
            .toBe('Objective: at most 200 characters')
    })

    test('lets an objective of exactly the limit through', () => {
        const objective = 'x'.repeat(FLEET_OBJECTIVE_MAX_LENGTH)
        expect(fleet_form_error({ objective }, 'Objective', 'at most {max} characters')).toBeNull()
    })
})

describe('fleet_save_error_message', () => {
    test('labels the API refusing a long objective', () => {
        expect(fleet_save_error_message('Error creating fleet: String should have at most 200 characters', 'Objective'))
            .toBe('Objective: Error creating fleet: String should have at most 200 characters')
    })

    test('leaves other errors alone', () => {
        expect(fleet_save_error_message('Audience does not exist', 'Objective')).toBe('Audience does not exist')
    })
})
