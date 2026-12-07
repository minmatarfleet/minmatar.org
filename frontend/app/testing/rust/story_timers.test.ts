// Components that start an interval must clear it in Alpine's destroy().
// One left running keeps firing after the page swaps the component out, and in
// vitest it fires after happy-dom is torn down, where dispatchEvent throws
// "parameter 1 is not of type 'Event'" and fails a run whose tests all passed.
// stories.test.ts checks every story; these name the components that leaked.
import { afterEach, describe, expect, test } from 'vitest'
import { apply_decorators, render_story } from './render_story'
import { mount_story, unmount_story } from './story_dom'
import * as fleet_list from '../../rust/stories/features/fleets/FleetList.stories'
import * as structure_timer_list from '../../rust/stories/features/intel-and-combat/StructureTimerList.stories'
import * as countdown from '../../rust/stories/components/feedback/Countdown.stories'
import * as error_refetch from '../../rust/stories/components/feedback/ErrorRefetch.stories'
import * as fleet_status from '../../rust/stories/features/fleets/FleetStatus.stories'

type StoryModule = Record<string, any>

async function intervals_left_by(mod: StoryModule, name: string) {
    const meta = mod.default
    const story = mod[name]
    const args = { ...(meta.args ?? {}), ...(story.args ?? {}) }
    const parameters = { ...(meta.parameters ?? {}), ...(story.parameters ?? {}) }
    const decorators = [...(story.decorators ?? []), ...(meta.decorators ?? [])]
    const html = await apply_decorators(await render_story(meta.component, args), decorators, { args, parameters })
    await mount_story(html)
    return unmount_story()
}

afterEach(() => {
    unmount_story()
})

describe('story timers', () => {
    test('FleetList clears its tick interval on destroy', async () => {
        expect(await intervals_left_by(fleet_list, 'Typical')).toEqual([])
    })

    test('StructureTimerList clears its tick interval on destroy', async () => {
        expect(await intervals_left_by(structure_timer_list, 'Busy')).toEqual([])
    })

    test('Countdown clears its interval on destroy before it expires', async () => {
        expect(await intervals_left_by(countdown, 'Default')).toEqual([])
    })

    test('ErrorRefetch clears its retry countdown on destroy', async () => {
        expect(await intervals_left_by(error_refetch, 'CountdownRetry')).toEqual([])
    })

    test('FleetStatus clears the fleet-time check on destroy', async () => {
        expect(await intervals_left_by(fleet_status, 'FcTooEarly')).toEqual([])
    })
})
