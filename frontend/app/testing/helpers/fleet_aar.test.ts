import { describe, expect, test } from 'vitest'
import { battle_report_url, editor_state, highlight_mentions, killed_share, largest_kills, main_fights, read_report } from '@helpers/fleet_aar'
import { draft, fights, fleet_kills, posted, rounds } from '../../rust/fixtures/features/after_action'

describe('after action reports', () => {
    test('the fights are the rounds; skirmishes count when there was nothing bigger', () => {
        const skirmish = { ...rounds[0], kind: 'skirmish' }
        expect(main_fights({ rounds: [...fights.rounds, skirmish] })).toEqual(fights.rounds)
        expect(main_fights({ rounds: [skirmish] })).toEqual([skirmish])
    })

    test('our share of the ships that died', () => {
        expect(killed_share(3, 1)).toBe(75)
        expect(killed_share(0, 2)).toBe(0)
        expect(killed_share(0, 0)).toBeNull()
    })

    test('the largest kills leave out losses, pods and anything past four', () => {
        const pod = { ...fleet_kills.killmails[0], killmail_id: 9, is_capsule: true, isk_value: 9e9 }
        expect(largest_kills({ killmails: [pod, ...fleet_kills.killmails] }).map((kill) => kill.killmail_id)).toEqual([1, 3, 4, 2])
    })

    test('a named pilot is highlighted, the longest name first and never half a word', () => {
        expect(highlight_mentions('@Ann Lee and @Ann.', ['Ann', 'Ann Lee'])).toBe('<span class="aar-mention">Ann Lee</span> and <span class="aar-mention">Ann</span>.')
        expect(highlight_mentions('@Annika', ['Ann'])).toBe('@Annika')
        expect(highlight_mentions('@A.B', ['AxB'])).toBe('@A.B')
        expect(highlight_mentions('@Ann', [])).toBe('@Ann')
    })

    test('the battle report dialog says when the editor opened it', () => {
        const path = (value: string) => value
        expect(battle_report_url(path, 501)).toBe('/partials/fleet_aar_battle_report_component/?fleet_id=501')
        expect(battle_report_url(path, 501, true)).toContain('editor=1')
    })

    test('the editor starts with an empty line under each list', () => {
        expect(editor_state(draft).went_well).toEqual([''])
        expect(editor_state(posted).next_time.at(-1)).toBe('')
        expect(editor_state(posted).posted).toBe(true)
    })

    test('what the editor sends is cleaned before it reaches the API', () => {
        expect(read_report('not json', false)).toBeNull()
        expect(read_report('[]', false)).toBeNull()
        expect(read_report('null', false)).toBeNull()
        const report = read_report(JSON.stringify({
            title: 'T', prologue: 7, moments: [{ time: '19:22', text: 'Hi', auto: 'yes', label: 'x' }, null],
            went_well: ['a', 3], image_ids: [1, 'b', 2.5], battle_report: false,
        }), true)
        expect(report).toEqual({
            title: 'T', prologue: '', closing: '',
            moments: [{ at: '', time: '19:22', text: 'Hi', auto: false }, { at: '', time: '', text: '', auto: false }],
            went_well: ['a', ''], next_time: [], battle_report: false, image_ids: [1], editor: '', loaded: '', post: true,
        })
    })
})
