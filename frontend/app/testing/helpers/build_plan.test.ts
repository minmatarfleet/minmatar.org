import { describe, expect, test } from 'vitest'
import { plan_all_stock, plan_buy, plan_helper, plan_react, plan_ready, plan_refine, plan_sell, plan_ship, plan_waiting, saved_plans } from '../../rust/fixtures/features/industry'
import {
    duration_text, is_past, multibuy, plan_choice, plan_name, plan_steps, progress_percent, stage_text, step_buttons, step_change,
} from '@helpers/build_plan'
import { choice_query } from '@helpers/build_profit'
import { ui } from '@i18n/ui'

const t = (key: string): string => (ui.en as Record<string, string>)[key]
const change = (fields: Record<string, string>) => step_change(new Map(Object.entries(fields)))

describe('the steps', () => {
    test('rounds of a kind are one step, done after its last', () => {
        const kinds = plan_steps(plan_buy).map(({ kind }) => kind)
        expect(kinds).toEqual(['buy', 'ship', 'refine', 'invent', 'react', 'build', 'sell'])
        const build = (stage: number) => plan_steps({ ...plan_buy, stage }).find(({ kind }) => kind === 'build')
        expect(build(5)).toMatchObject({ stage: 5, done: false, reached: true })
        expect(build(6)).toMatchObject({ stage: 6, done: false, reached: true })
        expect(build(7)).toMatchObject({ stage: 5, done: true })
    })

    test('looking at another step leaves the plan where it is', () => {
        const steps = plan_steps(plan_react, 1)
        expect(steps.filter(({ shown }) => shown).map(({ kind }) => kind)).toEqual(['ship'])
        expect(steps.filter(({ done }) => done)).toHaveLength(4)
    })

    test('say what to do, one or more', () => {
        expect(stage_text(plan_buy, 0, t)).toBe('Buy 32 items in Jita')
        const last = plan_buy.stages.length - 1
        expect(stage_text(plan_buy, last, t)).toBe('Sell in Amamake')
        const to_buyers = plan_buy.items.map((item) => ({ ...item, sells_in: 'Jita', market: 'jita_buy' as const }))
        expect(stage_text({ ...plan_buy, items: to_buyers }, last, t)).toBe('Sell to buy orders in Jita')
        expect(stage_text(plan_all_stock, 0, t)).toBe('Nothing to buy')
        expect(stage_text(plan_ship, 1, t)).toBe('Ship to Amamake')
        expect(stage_text(plan_react, 4, t)).toBe('Start 22 reactions')
        expect(stage_text(plan_sell, 7, t)).toBe('Sell in Amamake')
        expect(stage_text({ ...plan_buy, stages: [{ kind: 'build', count: 1 }, { kind: 'return', count: 0 }] }, 0, t)).toBe('Start 1 build')
        expect(stage_text({ ...plan_buy, stages: [{ kind: 'build', count: 1 }, { kind: 'return', count: 0 }] }, 1, t)).toBe('Ship to Jita')
    })
})

test('names', () => {
    expect(plan_name(plan_buy, t)).toBe('20 Sabre')
    expect(plan_name({ items: [...plan_buy.items, ...saved_plans[1].items, ...saved_plans[2].items] }, t)).toBe('20 Sabre and 2 more')
})

test('the planner opens on what the plan was made from', () => {
    expect(choice_query(plan_choice(plan_buy))).toBe('type_id=22456&quantity=20&location=amamake&plan=7')
    const [item] = plan_buy.choice.items
    const with_item = (changes: object) => plan_choice({ id: 7, choice: { ...plan_buy.choice, items: [{ ...item, ...changes }] } }).items[0].blueprint
    expect(with_item({ use_own: false })).toBe('invent')
    expect(with_item({ me: 8, te: 0 })).toBe('me8-0')
    expect(with_item({ decryptor: 'none' })).toBe('none')
    expect(with_item({ decryptor: '34201' })).toBe('34201')
})

test('a list as Multibuy takes it', () => {
    expect(multibuy([{ type_id: 34, name: 'Tritanium', quantity: 1_200_000 }, { type_id: 35, name: 'Pyerite', quantity: 5 }])).toBe('Tritanium 1200000\nPyerite 5')
})

test('how long, and how far', () => {
    expect(duration_text(90 * 60, 'en')).toBe('2 hours')
    expect(duration_text(47.5 * 3600, 'en')).toBe('2 days')
    expect(duration_text(8 * 24 * 3600 - 60, 'en')).toBe('8 days')
    const [start, middle, end] = [0, 5_000, 10_000]
    const run = { started_at: new Date(start).toISOString(), ready_at: new Date(end).toISOString() }
    expect([-1, start, middle, end, end + 1].map((now) => progress_percent(run, now))).toEqual([0, 0, 50, 100, 100])
    expect(is_past(run.ready_at, end)).toBe(true)
    expect(is_past(run.ready_at, middle)).toBe(false)
    expect(is_past(null)).toBe(false)
})

test('the buttons of a step, and the one to press first', () => {
    const labels = (plan: Parameters<typeof step_buttons>[0]) => step_buttons(plan).map(({ label, main }) => main ? `${label}*` : label)
    expect(labels(plan_buy)).toEqual(['bought_it'])
    expect(labels(plan_ship)).toEqual(['shipped_it', 'create_contract*'])
    // Nobody delivers there, so there is no contract to make.
    expect(labels({ ...plan_ship, current: { ...plan_ship.current, reward_isk: null } })).toEqual(['shipped_it*'])
    expect(labels(plan_refine)).toEqual(['refined_it*'])
    expect(labels(plan_helper)).toEqual(['got_minerals*'])
    expect(labels(plan_react)).toEqual(['started_them*'])
    expect(labels(plan_waiting)).toEqual(['not_started', 'they_are_done'])
    expect(labels({ ...plan_waiting, current: { ...plan_waiting.current, running: { ...plan_waiting.current.running!, seen: true } } })).toEqual(['they_are_done'])
    expect(labels(plan_ready)).toEqual(['next_step*'])
    expect(labels(plan_sell)).toEqual(['finish*'])
    expect(step_buttons({ ...plan_ship, stage: 4 })).toEqual([{ label: 'at_this_step', send: { stage: 1 } }])
    expect(step_buttons(plan_react)[0].send).toEqual({ started: 1 })
    expect(step_buttons(plan_ready)[0].send).toEqual({ stage: 5 })
})

test('what a button asks for', () => {
    expect(change({ stage: '0' })).toEqual({ finished: false, stage: 0 })
    expect(change({ started: '1' })).toEqual({ finished: false, jobs_started: true })
    expect(change({ started: '0' })).toEqual({ finished: false, jobs_started: false })
    expect(change({ refiner: '123', step: '2' })).toEqual({ finished: false, refiner: 123 })
    expect(change({ ping_switch: '1', ping: 'on' })).toEqual({ finished: false, ping_on_discord: true })
    expect(change({ ping_switch: '1' })).toEqual({ finished: false, ping_on_discord: false })
    expect(change({ finish: '1' })).toEqual({ finished: true })
})
