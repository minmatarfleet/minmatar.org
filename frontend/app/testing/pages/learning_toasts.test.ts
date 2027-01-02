// @vitest-environment node
// What Learning, Mentors, Media, Posts and Training say once something is done (docs/design/toasts).
import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { beforeEach, describe, expect, test, vi } from 'vitest'

const request = vi.hoisted(() => vi.fn())

vi.mock('@helpers/request_user', () => ({ get_request_user: () => ({ auth_token: 'token', user: { user_id: 1, username: 'rin' } }) }))
vi.mock('@helpers/gates', async (original) => ({ ...await original<object>(), get_gates: async () => ({}), can: () => true }))
vi.mock('@helpers/api.minmatar.org/client', async (original) => ({ ...await original<object>(), api_request: request, api_status_is: request }))

import Certificates from '@/pages/partials/learning_manage_certificates_component.astro'
import Creators from '@/pages/partials/creators_moderation_component.astro'
import Guides from '@/pages/partials/learning_manage_guides_component.astro'
import MentorClassEditor from '@/pages/partials/mentor_class_editor_component.astro'
import MentorSettings from '@/pages/partials/mentors_settings_component.astro'
import Mentors from '@/pages/partials/mentors_home_component.astro'
import Onboarding from '@/pages/partials/learning_manage_onboarding_component.astro'
import Out from '@/pages/partials/media_out_component.astro'
import PostActions from '@/pages/partials/post_actions_component.astro'
import Reddit from '@/pages/partials/reddit_review_component.astro'
import Schedule from '@/pages/partials/media_schedule_component.astro'
import Setup from '@/pages/partials/media_setup_component.astro'
import Skillsets from '@/pages/partials/learning_manage_skillsets_component.astro'
import Stories from '@/pages/partials/media_stories_component.astro'
import Tags from '@/pages/partials/post_tags_component.astro'
import Training from '@/pages/partials/training_component.astro'
import TrainingPlan from '@/pages/partials/training_plan_component.astro'
import UserPosts from '@/pages/partials/user_post_list_component.astro'

type Fields = Record<string, string>

async function send(component: any, query: string, form: Fields = {}, method = 'POST') {
    const container = await AstroContainer.create()
    return container.renderToResponse(component, {
        request: new Request(`https://my.minmatar.org/partials/x/?${query}`, { method, body: method === 'POST' ? new URLSearchParams(form) : undefined }),
    })
}
const toast = (response: Response) => JSON.parse(response.headers.get('HX-Trigger') ?? '{}')['toast:show'] ?? null

const plan = { id: 3, name: 'Magic 14', total_skill_points: 0, skills: [], active: true, links: [] }
/** Writes answer `changed` or the refusal. Reads answer what the test needs, and fail for the rest: the toast doesn't wait for them. */
const answers = (changed: unknown | Error = {}) =>
    request.mockImplementation(async (url: string, options: { method?: string } = {}) => {
        if (options.method && options.method !== 'GET') {
            if (changed instanceof Error) throw changed
            return changed
        }
        if (/skillsets/.test(url)) return [plan]
        if (/certificates|guides|programs|accounts|post.*tags/.test(url)) return []
        throw new Error('not asked here', { cause: 500 })
    })
const refused = new Error('Only the author can do this', { cause: 403 })

beforeEach(() => void answers())

describe('Learning', () => {
    test.each<[string, any, string, Fields]>([
        ['Guide saved', Guides, 'part=save', { slug: 'scanning', title: 'Scanning' }],
        ['Certificate saved', Certificates, 'part=save', { slug: 'basics', title: 'Basics' }],
        ['Certificate awarded', Certificates, 'part=award', { action: 'award', character_name: 'Runa Sted', certificate_slug: 'basics' }],
        ['Certificate revoked', Certificates, 'part=award', { action: 'revoke', character_name: 'Runa Sted', certificate_slug: 'basics' }],
        ['Link removed', Skillsets, 'part=unlink', { skillset_id: '3', link_id: '2' }],
        ['Skill plan deleted', Skillsets, 'part=delete', { skillset_id: '3' }],
    ])('%s', async (text, component, query, form) => {
        expect(toast(await send(component, query, form))).toEqual({ text })
    })

    test('a skill plan is saved, retired and restored by name', async () => {
        answers(plan)
        for (const [part, text] of [['save', 'Skill plan saved'], ['retire', 'Magic 14 retired'], ['restore', 'Magic 14 restored']])
            expect(toast(await send(Skillsets, `part=${part}`, { skillset_id: '3', name: 'Magic 14' }))).toEqual({ text })
    })

    test('asking everyone again names the program', async () => {
        answers({ program_type: 'srp', label: 'SRP rules', acknowledgments: 0 })
        expect(toast(await send(Onboarding, 'part=bump', { program_type: 'srp' })).text).toBe('Everyone is asked to acknowledge SRP rules again')
    })

    test('a guide that is refused says why in the form', async () => {
        answers(refused)
        const response = await send(Guides, 'part=save', { slug: 'scanning', title: 'Scanning' })
        expect(toast(response)).toBeNull()
        expect(await response.text()).toContain('Only the author can do this')
    })
})

describe('Mentors', () => {
    test('an answer is said in the backend’s words, without the full stop', async () => {
        answers({ message: 'Passed. The next mentor who fits has it.' })
        expect(toast(await send(Mentors, 'mode=pass&request_id=2'))).toEqual({ text: 'Passed. The next mentor who fits has it' })
    })

    test('an answer that is refused is a red toast', async () => {
        answers(refused)
        expect(toast(await send(Mentors, 'mode=pass&request_id=2'))).toEqual({ text: 'Only the author can do this', tone: 'failed' })
    })

    test('mentor settings saved', async () => {
        expect(toast(await send(MentorSettings, 'mode=save_settings', { classes_per_week: '2' }))).toEqual({ text: 'Settings saved' })
    })

    test('a new class opens its page and says it was published, or saved as a draft', async () => {
        answers({ id: 8 })
        for (const [form, text] of [[{ published: 'on' }, 'Class published'], [{}, 'Class saved']] as [Fields, string][]) {
            const response = await send(MentorClassEditor, 'mode=create', { title: 'Scanning', ...form })
            expect(toast(response)).toEqual({ text })
        }
    })

    test('a class that goes live says so; one saved again only that', async () => {
        for (const [status, text] of [['draft', 'Class published'], ['published', 'Class saved']]) {
            answers({ id: 8, status })
            expect(toast(await send(MentorClassEditor, 'mode=save&class_id=8', { title: 'Scanning', published: 'on' }))).toEqual({ text })
        }
    })
})

describe('Media, Reddit, creators and tags', () => {
    test.each<[string, any, Fields]>([
        ['Story approved', Stories, { action: 'approve', id: '2' }],
        ['Story sent back', Stories, { action: 'send-back', id: '2', note: 'Shorter' }],
        ['Story back in To approve', Schedule, { action: 'pull-back', id: '2' }],
        ['Marked as posted', Out, { action: 'posted', id: '2', url: 'https://tiktok.com/x' }],
        ['Channels saved', Setup, { action: 'channels' }],
    ])('%s', async (text, component, form) => {
        expect(toast(await send(component, '', form))).toEqual({ text })
    })

    test('a story that is refused says why by its form', async () => {
        answers(new Error('Already scheduled', { cause: 409 }))
        expect(toast(await send(Stories, '', { action: 'approve', id: '2' }))).toBeNull()
    })

    test('a Reddit post is approved, and the toast says if the CEO was told', async () => {
        answers({ changed: true, notified: true })
        expect(toast(await send(Reddit, '', { action: 'approve_change', id: '9', version: 'x' })).text).toBe('Approved. The CEO was messaged on Discord')
    })

    test('a creator is approved or suspended', async () => {
        for (const [status, text] of [['approved', 'Creator approved'], ['suspended', 'Creator suspended']])
            expect(toast(await send(Creators, 'part=status&account=3', { status }))).toEqual({ text })
    })

    test('tags are added, renamed and merged by name', async () => {
        answers({ tag_id: 1, tag: 'Lore' })
        expect(toast(await send(Tags, '', { action: 'create', tag: 'Lore' }))).toEqual({ text: 'Lore added' })
        expect(toast(await send(Tags, '', { action: 'rename', tag_id: '1', tag: 'Lore' }))).toEqual({ text: 'Lore saved' })
        expect(toast(await send(Tags, '', { action: 'merge', tag_id: '2', into_tag_id: '1' }))).toEqual({ text: 'Merged into Lore' })
    })
})

describe('Posts and training', () => {
    test.each<[string, any]>([['a post in the list', UserPosts], ['a post on its card', PostActions]])('%s', async (_, component) => {
        for (const [query, method, text] of [
            ['id=5&new_state=published', 'PATCH', 'Post published'],
            ['id=5&new_state=draft', 'PATCH', 'Post unpublished'],
            ['id=5&new_state=trash', 'PATCH', 'Post moved to the trash'],
            ['id=5', 'DELETE', 'Post deleted'],
        ]) expect(toast(await send(component, query, {}, method))).toEqual({ text })

        answers(new Error('down', { cause: 500 }))
        expect(toast(await send(component, 'id=5', {}, 'DELETE'))).toMatchObject({ text: 'The post wasn’t deleted', tone: 'failed', action: { repeat: true } })
    })

    test('a training plan is saved, a character moved, and the fleets switch says nothing', async () => {
        const at = 'character_id=7&fitting_id=21'
        expect(toast(await send(Training, `mode=add_goal&${at}`))).toEqual({ text: 'Plan saved' })
        expect(toast(await send(Training, `mode=move&${at}`, { account: 'new', moved: 'Runa Sted' }))).toEqual({ text: 'Runa Sted moved' })
        expect(toast(await send(Training, `mode=not_for_fleets&${at}`))).toBeNull()
        const planned = await send(TrainingPlan, `mode=add_goal&${at}`)
        expect(toast(planned)).toEqual({ text: 'Plan saved' })
        expect(JSON.parse(planned.headers.get('HX-Trigger') ?? '{}')['training-changed']).toBe(true)
    })
})
