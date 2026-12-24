import { beforeEach, describe, expect, it, vi } from 'vitest'

import { applicationAlpineState, CORPORATION_APPLICATION_FORM, L3ARN_APPLICATION_FORM } from '@helpers/corporations/application_form'
import { application_drafts_key } from '@helpers/corporations/application_drafts'

const USER = 7
const CORPORATION = 98000001

// Evaluate the state like Alpine does (a plain object literal).
function state(config = CORPORATION_APPLICATION_FORM, viewer = { user_id: USER, corporation_id: CORPORATION }): Record<string, any> {
    const form = new Function(`return (${applicationAlpineState(config, viewer)})`)()
    form.$nextTick = (callback: () => void) => callback()
    form.init()
    return form
}

function fill(form: Record<string, any>) {
    form.introduction = 'Hello'
    form.activity_region = 'EU'
    form.activity_period = 'evening'
    form.roles = ['fleet_damage']
    form.how_found = 'reddit_post_seen'
    form.agree_tenets = true
    form.confirm_auth_chars = true
    form.answer_changed()
}

const saved = (user = USER) => JSON.parse(localStorage.getItem(application_drafts_key(user)) ?? '{}')

beforeEach(() => localStorage.clear())

describe('what is still missing', () => {
    it('lists the required answers in page order until each is given', () => {
        const form = state()
        expect(form.missing()).toEqual(['introduction', 'activity_period', 'roles', 'agree_tenets', 'confirm_auth_chars', 'how_found'])
        fill(form)
        expect(form.missing()).toEqual([])
        form.roles = ['not-a-role']
        expect(form.missing()).toEqual(['roles'])
    })

    it('the doctrine comment is optional (#3225), and spaces are not an answer', () => {
        const form = state()
        fill(form)
        form.doctrines = ''
        expect(form.missing()).toEqual([])
        form.introduction = '   '
        expect(form.missing()).toEqual(['introduction'])
    })

    it('a ticked disclosure, and Other as the source, need their name', () => {
        const form = state()
        fill(form)
        form.is_existing_player_alt = true
        form.is_other_alliance_member = true
        form.how_found = 'other'
        expect(form.missing()).toEqual(['main_character_name', 'other_alliance_affiliation', 'how_found_other'])
    })

    it('the Academy also asks for goals and Omega, and counts corporations in the length', () => {
        const form = state(L3ARN_APPLICATION_FORM)
        fill(form)
        expect(form.missing()).toEqual(['goals', 'confirm_omega'])
        form.goals = 'Fly'
        form.confirm_omega = true
        form.other_corporations = ['x'.repeat(2000)]
        expect(form.missing()).toEqual(['length'])
    })

    it('says nothing before Send is pressed', () => {
        const form = state()
        expect(form.is_missing('introduction')).toBe(false)
        form.tried = true
        expect(form.is_missing('introduction')).toBe(true)
        expect(form.is_missing('how_found how_found_other')).toBe(true)
    })
})

describe('pressing Send', () => {
    function page() {
        const form = document.createElement('form')
        form.innerHTML = '<div data-question="introduction"><textarea id="intro"></textarea></div><div data-question="how_found how_found_other"><select id="found" data-answer="how_found"></select></div>'
        document.body.replaceChildren(form)
        for (const question of form.querySelectorAll('div')) question.scrollIntoView = vi.fn()
        const sent = vi.fn()
        form.addEventListener('send-application', sent)
        return { form, sent }
    }

    it('goes to the first missing answer and sends nothing', () => {
        const { form, sent } = page()
        const answers = state()
        answers.send(form)
        expect(document.activeElement?.id).toBe('intro')
        expect(sent).not.toHaveBeenCalled()

        fill(answers)
        answers.how_found = ''
        answers.send(form)
        expect(document.activeElement?.id).toBe('found')
        expect(sent).not.toHaveBeenCalled()
    })

    it('sends once, however often it is pressed', () => {
        const { form, sent } = page()
        const answers = state()
        fill(answers)
        answers.send(form)
        answers.send(form)
        expect(sent).toHaveBeenCalledTimes(1)
    })

    const response = (successful: boolean, redirect: string | null) => ({ detail: { successful, xhr: { getResponseHeader: () => redirect } } })

    it.each([
        ['stays sending while the page changes', true, '/alliance/', true, false],
        ['can be pressed again after a refusal', true, null, false, false],
        ['says so when the site did not answer', false, null, false, true],
    ])('%s', (_name, successful, redirect, sending, failed) => {
        const answers = state()
        answers.sending = true
        answers.answered(response(successful, redirect))
        expect(answers).toMatchObject({ sending, failed })
    })
})

describe('kept answers', () => {
    it('come back for the same corporation and pilot, with how many are left', () => {
        const form = state()
        form.introduction = 'Hello'
        form.answer_changed()
        expect(saved().drafts[CORPORATION].left).toBe(5)
        expect(state().introduction).toBe('Hello')
        expect(state(CORPORATION_APPLICATION_FORM, { user_id: 8, corporation_id: CORPORATION }).introduction).toBe('')
        expect(state(CORPORATION_APPLICATION_FORM, { user_id: USER, corporation_id: 98000002 }).introduction).toBe('')
    })

    it('opening the form without answering keeps nothing', () => {
        state().answer_changed()
        expect(saved().drafts ?? {}).toEqual({})
    })

    it('once sent, the draft goes and the answers start the next form, without the confirmations', () => {
        const form = state()
        fill(form)
        form.sent()
        expect(saved().drafts).toEqual({})

        const next = state(CORPORATION_APPLICATION_FORM, { user_id: USER, corporation_id: 98000002 })
        expect(next.introduction).toBe('Hello')
        expect(next.roles).toEqual(['fleet_damage'])
        expect(next.missing()).toEqual(['agree_tenets', 'confirm_auth_chars'])
    })

    it('a broken or odd draft is ignored', () => {
        localStorage.setItem(application_drafts_key(USER), 'not json')
        expect(state().introduction).toBe('')
        localStorage.setItem(application_drafts_key(USER), JSON.stringify({ drafts: { [CORPORATION]: { answers: { introduction: ['x'], roles: 'all' } } } }))
        expect(state()).toMatchObject({ introduction: '', roles: [] })
    })

    it('works when the browser refuses storage', () => {
        const refuse = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('denied') })
        const form = state()
        fill(form)
        expect(form.missing()).toEqual([])
        refuse.mockRestore()
    })
})

describe('the disclosure fields', () => {
    it('are filled from the account when ticked and empty, and cleared when unticked', () => {
        const form = state()
        form.prefill = { main: 'Main Pilot', alliance: 'Other Alliance' }
        form.is_existing_player_alt = true
        form.onExistingPlayerAltChange()
        expect(form.main_character_name).toBe('Main Pilot')
        form.main_character_name = 'Typed Name'
        form.onExistingPlayerAltChange()
        expect(form.main_character_name).toBe('Typed Name')
        form.is_existing_player_alt = false
        form.onExistingPlayerAltChange()
        expect(form.main_character_name).toBe('')

        form.is_other_alliance_member = true
        form.onOtherAllianceMemberChange()
        expect(form.other_alliance_affiliation).toBe('Other Alliance')
    })

    it('stay empty without account data', () => {
        const form = state()
        form.is_existing_player_alt = true
        form.onExistingPlayerAltChange()
        expect(form.main_character_name).toBe('')
    })
})
