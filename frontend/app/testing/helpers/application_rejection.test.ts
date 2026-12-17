// Deny asks why (#3539): the dialog posts its reason and note as JSON in `data`.
import { describe, expect, test } from 'vitest'

import {
    APPLICATION_REJECTION_NOTE_MAX_LENGTH,
    APPLICATION_REJECTION_REASONS,
    application_rejection_from_form,
    is_application_rejection_reason,
} from '@helpers/corporations/application_rejection'

describe('application_rejection_from_form', () => {
    test('reads the reason and trims the note', () => {
        expect(application_rejection_from_form(JSON.stringify({ reason: 'no_reply', note: '  quiet  ' })))
            .toEqual({ reason: 'no_reply', note: 'quiet' })
    })

    test('a missing note is empty', () => {
        expect(application_rejection_from_form(JSON.stringify({ reason: 'security' })))
            .toEqual({ reason: 'security', note: '' })
    })

    test('no reason, an unknown one, or a broken body is refused', () => {
        for (const raw of [null, undefined, '', 'not json', '{}', JSON.stringify({ reason: '' }), JSON.stringify({ reason: 'rude' })])
            expect(application_rejection_from_form(raw)).toBeNull()
    })

    test('the note is cut to what the API stores', () => {
        const note = 'x'.repeat(APPLICATION_REJECTION_NOTE_MAX_LENGTH + 20)
        expect(application_rejection_from_form(JSON.stringify({ reason: 'other', note }))?.note)
            .toHaveLength(APPLICATION_REJECTION_NOTE_MAX_LENGTH)
    })

    test('every listed reason is known', () => {
        for (const code of APPLICATION_REJECTION_REASONS)
            expect(is_application_rejection_reason(code)).toBe(true)
        expect(is_application_rejection_reason('pending')).toBe(false)
    })
})
