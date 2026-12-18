import { describe, expect, test } from 'vitest'
import { file_meta, file_problem, files_to_send, overall_percent, submission_body, upload_signature } from '@helpers/media_upload'
import { media_status_color, parse_tags, publishing_label_key } from '@helpers/media'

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

describe('media upload retry', () => {
    const target = { key: 'k', url: 'https://bucket/k', content_type: 'image/png', size: 1 }

    test('a retry sends only the files that did not finish', () => {
        expect(files_to_send({ id: 7, targets: [target, target, target], done: [true, false, false], signature: '' })).toEqual([1, 2])
    })

    test('nothing to send once every file finished, so only "uploaded" is retried', () => {
        expect(files_to_send({ id: 7, targets: [target], done: [true], signature: '' })).toEqual([])
    })

    test('other files or edited details start a new submission, the same ones resume', () => {
        const shot = { name: 'a.png', size: 10, type: 'image/png', lastModified: 1 }
        const first = upload_signature([shot], [['caption', 'Rifters']])
        expect(upload_signature([shot], [['caption', 'Rifters']])).toBe(first)
        expect(upload_signature([{ ...shot, name: 'b.png' }], [['caption', 'Rifters']])).not.toBe(first)
        expect(upload_signature([{ ...shot, size: 11 }], [['caption', 'Rifters']])).not.toBe(first)
        expect(upload_signature([shot], [['caption', 'Wolves']])).not.toBe(first)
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
        expect(media_status_color('drafted')).toBe('fleet-yellow')
        expect(media_status_color('waiting')).toBe('alliance-blue')
    })
})

describe('media file checks', () => {
    const mb = 1024 ** 2

    test('accepts one MP4 or MOV video up to 5 GB', () => {
        expect(file_problem('video', [{ type: 'video/mp4', size: 100 * mb }])).toBe('')
        expect(file_problem('video', [{ type: 'video/quicktime', size: 5 * 1024 * mb }])).toBe('')
    })

    test('names what is wrong with the chosen files', () => {
        expect(file_problem('video', [])).toBe('none')
        expect(file_problem('video', [{ type: 'video/webm', size: mb }])).toBe('type')
        expect(file_problem('video', [{ type: 'video/mp4', size: 5 * 1024 * mb + 1 }])).toBe('size')
        expect(file_problem('video', [{ type: 'video/mp4', size: mb }, { type: 'video/mp4', size: mb }])).toBe('too_many')
    })

    test('accepts one MP4 or MOV clip up to 500 MB', () => {
        expect(file_problem('clip', [{ type: 'video/mp4', size: 500 * mb }])).toBe('')
        expect(file_problem('clip', [{ type: 'video/quicktime', size: mb }])).toBe('')
        expect(file_problem('clip', [{ type: 'video/mp4', size: 500 * mb + 1 }])).toBe('size')
        expect(file_problem('clip', [{ type: 'image/png', size: mb }])).toBe('type')
        expect(file_problem('clip', [{ type: 'video/mp4', size: mb }, { type: 'video/mp4', size: mb }])).toBe('too_many')
    })

    test('allows up to ten PNG or JPEG screenshots of 30 MB each', () => {
        const shot = { type: 'image/png', size: 30 * mb }
        expect(file_problem('screenshots', Array(10).fill(shot))).toBe('')
        expect(file_problem('screenshots', Array(11).fill(shot))).toBe('too_many')
        expect(file_problem('screenshots', [{ type: 'image/gif', size: mb }])).toBe('type')
        expect(file_problem('screenshots', [{ type: 'image/jpeg', size: 30 * mb + 1 }])).toBe('size')
    })
})

describe('publishing label', () => {
    test('each kind names its own platform', () => {
        expect(publishing_label_key('video')).toBe('media.approvals.publishing')
        expect(publishing_label_key('clip')).toBe('media.approvals.uploading_tiktok')
        expect(publishing_label_key('screenshots')).toBe('media.approvals.posting_instagram')
        expect(publishing_label_key('podcast')).toBe('media.approvals.publishing_other')
    })
})
