// The approve form's TikTok choices: TikTok's Direct Post review wants a
// person to choose who sees a post and what viewers may do, with nothing
// preset, and shows the account's own limits and TikTok's consent line.
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const api = vi.hoisted(() => ({
    get_stories: vi.fn(),
    decide_story: vi.fn(),
    get_tiktok_creator: vi.fn(),
}))
vi.mock('@helpers/api.minmatar.org/publishing', () => api)
vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token' }) }))
vi.mock('@helpers/gates', () => ({ get_gates: async () => ({}), can: () => true }))

import Stories from '@/pages/partials/media_stories_component.astro'

const channel = (id: number, kind: string) => ({
    id, kind, source: 'agent', status: 'waiting', submitter: null, credit_name: 'Pilot One', ai_generated: true,
    scheduled_for: null, title: '', summary: '', caption: 'Knife fight', video_url: '', thumbnail_url: '',
    frame_sheet_url: '', images: [], fit_line: '', warnings: [], review: null,
    draft_title: '', draft_description: '', draft_tags: [], draft_caption: 'Knife fight',
})
const story = (kinds: string[]) => ({
    id: 5, title: 'Knife fight', origin_note: '', source: 'agent', proposed_for: '2026-12-20T18:00:00Z',
    discord_text: '', created_at: '2026-12-19T00:00:00Z', channels: kinds.map((kind, i) => channel(i + 1, kind)),
})
const CREATOR = {
    direct: true, problem: '', nickname: 'Minmatar Fleet', username: 'minmatarfleet', avatar_url: '',
    privacy_options: ['PUBLIC_TO_EVERYONE', 'MUTUAL_FOLLOW_FRIENDS', 'SELF_ONLY'],
    comment_disabled: false, duet_disabled: true, stitch_disabled: false, max_seconds: 600,
}

async function render() {
    const container = await AstroContainer.create()
    return await container.renderToString(Stories, { request: new Request('http://localhost/partials/media_stories_component/') })
}

beforeEach(() => {
    vi.clearAllMocks()
    api.get_stories.mockResolvedValue([story(['clip'])])
    api.get_tiktok_creator.mockResolvedValue(CREATOR)
})

describe('the TikTok choices on the approve form', () => {
    test('nothing is preset: who sees it has no default, and no interaction is ticked', async () => {
        const html = await render()
        expect(html).toContain('Posts to TikTok as Minmatar Fleet.')
        expect(html).toMatch(/<option value=""[^>]*selected[^>]*disabled[^>]*>Choose<\/option>/)
        expect(html).not.toMatch(/<option value="PUBLIC_TO_EVERYONE"[^>]*selected/)
        for (const name of ['tt-comment-1', 'tt-duet-1', 'tt-stitch-1', 'tt-disclose-1']) {
            expect(html).toMatch(new RegExp(`name="${name}"`))
            expect(html).not.toMatch(new RegExp(`name="${name}"[^>]*checked`))
        }
    })

    test('only the privacy options TikTok offers the account are listed', async () => {
        const html = await render()
        expect(html).toContain('>Everyone</option>')
        expect(html).toContain('>Only the account</option>')
        expect(html).not.toContain('>Followers</option>')
    })

    test('an interaction the account turned off is greyed out', async () => {
        const html = await render()
        expect(html).toMatch(/name="tt-duet-1"[^>]*disabled/)
        expect(html).not.toMatch(/name="tt-comment-1"[^>]*disabled/)
        expect(html).toContain('Duet (turned off on the account)')
    })

    test("TikTok's consent line links the Music Usage Confirmation", async () => {
        expect(await render()).toContain('href="https://www.tiktok.com/legal/page/global/music-usage-confirmation/en"')
    })

    test('when TikTok refuses the account now, the form says so instead', async () => {
        api.get_tiktok_creator.mockResolvedValue({ ...CREATOR, problem: 'TikTok refused (spam_risk_too_many_posts)' })
        const html = await render()
        expect(html).toContain('TikTok won&#39;t let the account post right now')
        expect(html).not.toContain('name="tt-privacy-1"')
    })

    test('while clips go to the drafts, there are no choices', async () => {
        api.get_tiktok_creator.mockResolvedValue({ direct: false })
        expect(await render()).not.toContain('tt-privacy-')
    })

    test('a story without a TikTok clip never asks TikTok', async () => {
        api.get_stories.mockResolvedValue([story(['reel'])])
        await render()
        expect(api.get_tiktok_creator).not.toHaveBeenCalled()
    })
})
