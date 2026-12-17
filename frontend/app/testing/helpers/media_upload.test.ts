import { describe, expect, test } from 'vitest'
import { file_meta, overall_percent, submission_body } from '@helpers/media_upload'
import { media_status_color, parse_tags } from '@helpers/media'

const file = (name: string, type: string, bytes: number) => new File([new Uint8Array(bytes)], name, { type })

describe('media upload', () => {
    test('alt text is taken one line per image, in order', () => {
        const meta = file_meta([file('a.png', 'image/png', 3), file('b.jpg', 'image/jpeg', 5)], 'A Rifter\n  A Wolf  \nextra')
        expect(meta).toEqual([
            { content_type: 'image/png', size: 3, alt_text: 'A Rifter' },
            { content_type: 'image/jpeg', size: 5, alt_text: 'A Wolf' },
        ])
    })

    test('a missing line leaves that image without alt text', () => {
        expect(file_meta([file('a.png', 'image/png', 1), file('b.png', 'image/png', 1)], 'only one')[1].alt_text).toBe('')
    })

    test('the body carries the ticked boxes and defaults music to none', () => {
        const form = new FormData()
        form.set('title', '  Brawl in Amamake ')
        form.set('accept_terms', 'on')
        const body = submission_body('video', form, [file('v.mp4', 'video/mp4', 9)])
        expect(body.title).toBe('Brawl in Amamake')
        expect(body.music).toBe('none')
        expect(body.accept_terms).toBe(true)
        expect(body.ai_generated).toBe(false)
        expect(body.files).toEqual([{ content_type: 'video/mp4', size: 9, alt_text: '' }])
    })

    test('progress counts bytes across every file and never passes 100', () => {
        expect(overall_percent([50, 0], [100, 100])).toBe(25)
        expect(overall_percent([100, 100], [100, 100])).toBe(100)
        expect(overall_percent([200], [100])).toBe(100)
        expect(overall_percent([], [])).toBe(0)
    })
})

describe('media helpers', () => {
    test('tags split on commas and lines without # or blanks', () => {
        expect(parse_tags('#EVE Online, pvp\n\nMinmatar ,')).toEqual(['EVE Online', 'pvp', 'Minmatar'])
    })

    test('status colours: published green, refusals red, private yellow', () => {
        expect(media_status_color('published')).toBe('green')
        expect(media_status_color('denied')).toBe('fleet-red')
        expect(media_status_color('failed_check')).toBe('fleet-red')
        expect(media_status_color('private')).toBe('fleet-yellow')
        expect(media_status_color('waiting')).toBe('alliance-blue')
    })
})
