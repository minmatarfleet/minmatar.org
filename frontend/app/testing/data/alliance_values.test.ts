import { existsSync } from 'node:fs'
import { join } from 'node:path'

import { describe, expect, test } from 'vitest'

import { ALLIANCE_VALUES, alliance_values_progress } from '@/data/alliance_values'
import { i18n } from '@helpers/i18n'

const { t } = i18n(new URL('https://my.minmatar.org/alliance/values/'))

describe('Our values', () => {
    test('every drawing is a file the site ships', () => {
        for (const { picture } of ALLIANCE_VALUES) expect(existsSync(join(process.cwd(), 'public', picture)), picture).toBe(true)
    })

    test('reading progress keeps its key and counts the seven values and what we don\'t tolerate', () => {
        const progress = alliance_values_progress(t)
        expect(progress.page_key).toBe('alliance/values')
        expect(progress.section_ids).toEqual([
            'we-like-the-game', 'we-respect-everyone', 'we-support-ourselves', 'we-support-each-other',
            'we-keep-it-cool', 'we-adapt-fast', 'we-create-content', 'we-dont-tolerate',
        ])
    })

    test('changing the words asks for a new read', () => {
        const reworded = ((key: string) => key === 'alliance.values.cool.line' ? 'Breathe.' : t(key as never)) as typeof t
        expect(alliance_values_progress(reworded).version).not.toBe(alliance_values_progress(t).version)
        expect(alliance_values_progress(t).version).toBe(alliance_values_progress(t).version)
    })
})
