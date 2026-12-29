import { describe, expect, test } from 'vitest'
import { eve_input_value, kind_platform, parse_eve_input, story_approval, week_of } from '@helpers/media'

describe('publishing helpers', () => {
    test('each submission kind maps to its channel', () => {
        expect(kind_platform('video')).toBe('youtube')
        expect(kind_platform('clip')).toBe('tiktok')
        expect(kind_platform('screenshots')).toBe('instagram')
    })

    test('a time shows in EVE time whatever the browser zone', () => {
        expect(eve_input_value('2026-12-19T13:05:00+02:00')).toBe('2026-12-19T11:05')
        expect(eve_input_value(null)).toBe('')
        expect(eve_input_value('not a time')).toBe('')
    })

    test('a typed time is read as EVE time', () => {
        expect(parse_eve_input('2026-12-19T13:00:00Z')).toBe('2026-12-19T13:00:00.000Z')
        expect(parse_eve_input(' ')).toBeNull()
        expect(parse_eve_input('2026-12-19')).toBeNull()
        expect(parse_eve_input('2026-13-45T99:00:00Z')).toBeNull()
    })

    test('a week starts on Monday, across a year end', () => {
        expect(week_of('2026-12-20')).toBe('2026-12-14')
        expect(week_of('2026-12-14')).toBe('2026-12-14')
        expect(week_of('2026-12-28', 1)).toBe('2027-01-04')
        expect(week_of('2027-01-04', -1)).toBe('2026-12-28')
    })

    test('the approve form becomes the API body, with switched-off channels left out', () => {
        const form = new FormData()
        form.append('channel', '4')
        form.append('channel', '7')
        form.append('channel', 'x')
        form.append('include-4', 'on')
        form.append('at-4', '2026-12-19T18:00:00Z')
        form.append('title-4', '  Rifter brawl ')
        form.append('description-4', 'Small gang')
        form.append('tags-4', 'eve, rifter')
        form.append('caption-7', 'Not posting')
        form.append('at-7', '')
        form.append('discord_text', 'New video out')
        form.append('at-discord', '2026-12-19T18:30:00Z')
        const body = story_approval(form)
        const no_tiktok = { tiktok_privacy: '', tiktok_comment: false, tiktok_duet: false, tiktok_stitch: false, tiktok_brand_organic: false, tiktok_brand_content: false }
        expect(body.channels).toEqual([
            { id: 4, include: true, scheduled_for: '2026-12-19T18:00:00.000Z', title: 'Rifter brawl', description: 'Small gang', tags: ['eve', 'rifter'], caption: '', ...no_tiktok },
            { id: 7, include: false, scheduled_for: null, title: '', description: '', tags: [], caption: 'Not posting', ...no_tiktok },
        ])
        expect(body.discord).toEqual({ include: false, text: 'New video out', scheduled_for: '2026-12-19T18:30:00.000Z' })
        expect(body.private_first).toBe(false)
    })

    test('a TikTok clip carries who sees it and what the approver allowed', () => {
        const form = new FormData()
        form.append('channel', '9')
        form.append('include-9', 'on')
        form.append('tt-privacy-9', 'PUBLIC_TO_EVERYONE')
        form.append('tt-comment-9', 'on')
        form.append('tt-brand-content-9', 'on')
        const [clip] = story_approval(form).channels
        expect(clip).toMatchObject({ tiktok_privacy: 'PUBLIC_TO_EVERYONE', tiktok_comment: true, tiktok_duet: false, tiktok_stitch: false })
        // A disclosure choice counts only while the disclosure switch is on.
        expect(clip.tiktok_brand_content).toBe(false)
        form.append('tt-disclose-9', 'on')
        expect(story_approval(form).channels[0].tiktok_brand_content).toBe(true)
    })

    test('ticking private first and the Discord switch carries through', () => {
        const form = new FormData()
        form.append('include-discord', 'on')
        form.append('private_first', 'on')
        const body = story_approval(form)
        expect(body.discord.include).toBe(true)
        expect(body.private_first).toBe(true)
        expect(body.channels).toEqual([])
    })
})

describe('shorts', () => {
    test('a Short is one vertical video of 300 MB at most, for Instagram Reels', async () => {
        const { file_problem } = await import('@helpers/media_upload')
        expect(file_problem('short', [{ type: 'video/mp4', size: 300 * 1024 ** 2 }])).toBe('')
        expect(file_problem('short', [{ type: 'video/mp4', size: 301 * 1024 ** 2 }])).toBe('size')
        expect(file_problem('short', [{ type: 'image/png', size: 10 }])).toBe('type')
        expect(file_problem('clip', [{ type: 'video/mp4', size: 400 * 1024 ** 2 }])).toBe('')
    })

    test('a Reel is an Instagram channel', () => {
        expect(kind_platform('reel')).toBe('instagram')
    })
})
