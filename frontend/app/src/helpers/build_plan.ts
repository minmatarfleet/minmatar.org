import type { PlanStage, SavedPlan, SavedPlanPatch, SavedPlanSummary } from '@dtypes/api.minmatar.org'
import { own_blueprint, type BuildChoice } from '@helpers/build_profit'
import { number_thousand_separator } from '@helpers/numbers'

type Translate = (key: any) => string

/** The step's panel; `build_plan_step_component` swaps it. */
export const BUILD_PLAN_ID = 'build-plan'
/** The plan's name and totals; swapped out of band with the step. */
export const PLAN_HEADER_ID = 'build-plan-header'

export type PlanStageKind = SavedPlanSummary['stages'][number]['kind']

/** The stages with jobs to start and wait for. */
export const has_jobs = (kind: string): boolean => ['invent', 'react', 'build'].includes(kind)

export const plan_path = (plan_id: number): string => `/industry/planner/plans/${plan_id}/`

/** 20 Sabre, or 20 Sabre and 2 more. */
export function plan_name({ items }: Pick<SavedPlanSummary, 'items'>, t: Translate): string {
    const [first] = items
    const name = `${number_thousand_separator(first.quantity)} ${first.name}`
    return items.length === 1 ? name :
        t('industry.planner.plan_and_more').replace('{plan}', name).replace('{count}', String(items.length - 1))
}

/** The plan as the planner's own page reads it, to change it there. */
export const plan_choice = ({ id, choice }: Pick<SavedPlan, 'id' | 'choice'>): BuildChoice => ({
    items: choice.items.map(({ type_id, quantity, decryptor, me, te, use_own }) => ({
        type_id,
        quantity: quantity ?? null,
        blueprint: me != null || te != null ? own_blueprint(me, te) : decryptor && decryptor !== 'auto' ? decryptor : use_own ? '' : 'invent',
    })),
    location: choice.location,
    open: '',
    tab: 'where',
    build: choice.build,
    buy: choice.buy,
    refiner: choice.refiner,
    adding: false,
    plan: id,
})

export interface PlanStep {
    kind: PlanStageKind;
    /** The stage it opens: the one the plan is at, else its first. */
    stage: number;
    done: boolean;
    /** The plan got to it. */
    reached: boolean;
    /** Its stage is on the page. */
    shown: boolean;
}

/** The stages as the bar shows them: rounds of the same kind are one step. */
export function plan_steps({ stage: at, stages }: Pick<SavedPlanSummary, 'stage' | 'stages'>, shown = at): PlanStep[] {
    const kinds = [...new Set(stages.map(({ kind }) => kind))]
    return kinds.map((kind) => {
        const numbers = stages.flatMap((stage, number) => stage.kind === kind ? [number] : [])
        return {
            kind,
            stage: numbers.includes(at) ? at : numbers[0],
            done: numbers[numbers.length - 1] < at,
            reached: numbers[0] <= at,
            shown: numbers.includes(shown),
        }
    })
}

/** What to do in a stage: "Buy 32 items in Jita". */
export function stage_text(plan: Pick<SavedPlanSummary, 'items' | 'stages' | 'system_name'>, number: number, t: Translate): string {
    const { kind, count } = plan.stages[number]
    if (kind === 'buy' && count === 0) return t('industry.planner.do.buy.none')
    const places = [...new Set(plan.items.map(({ sells_in }) => sells_in))]
    if (kind === 'ship' || kind === 'return')
        return t('industry.planner.do.ship').replace('{place}', kind === 'ship' ? plan.system_name : 'Jita')
    if (kind === 'sell' && plan.items.every(({ market }) => market === 'jita_buy'))
        return t('industry.planner.do.sell_buy')
    if (kind === 'sell')
        return t('industry.planner.do.sell').replace('{place}', places.join(', '))
    return t(`industry.planner.do.${kind}${count === 1 ? '.one' : ''}`).replace('{count}', number_thousand_separator(count))
}

/** Everything the lines name, as EVE's Multibuy and inventory take it. */
export const multibuy = (lines: PlanStage['lines']): string =>
    lines.map(({ name, quantity }) => `${name} ${quantity}`).join('\n')

/** 8 days, or hours under two of them. */
export function duration_text(seconds: number, lang: string): string {
    const hours = Math.ceil(seconds / 3600)
    const [unit, amount] = hours < 48 ? ['hour', hours] as const : ['day', Math.ceil(hours / 24)] as const
    return new Intl.NumberFormat(lang, { style: 'unit', unit, unitDisplay: 'long' }).format(amount)
}

/** How far jobs are, in percent. */
export function progress_percent({ started_at, ready_at }: { started_at: string, ready_at: string }, now = Date.now()): number {
    const [from, to] = [Date.parse(started_at), Date.parse(ready_at)]
    return to <= from ? 100 : Math.round(Math.min(1, Math.max(0, (now - from) / (to - from))) * 100)
}

export const is_past = (time: string | null | undefined, now = Date.now()): boolean => !!time && Date.parse(time) <= now

/** htmx attributes that post a change to the plan's partial and swap the step. */
export const plan_request = (translatePath: (path: string) => string, plan_id: number, send: Record<string, string | number>) => ({
    'hx-post': translatePath(`/partials/build_plan_step_component/?plan=${plan_id}`),
    'hx-vals': JSON.stringify(send),
    'hx-target': `#${BUILD_PLAN_ID}`,
    'hx-swap': 'outerHTML',
    'hx-disabled-elt': 'this',
    'hx-indicator': '.loader',
})

/** What a button or field on the step's page asks for. */
export function step_change(form: { get: (name: string) => unknown, has: (name: string) => boolean }): SavedPlanPatch {
    const number = (name: string) => parseInt(String(form.get(name) ?? '')) || 0
    return {
        finished: form.has('finish'),
        ...(form.has('stage') ? { stage: number('stage') } : {}),
        ...(form.has('started') ? { jobs_started: number('started') === 1 } : {}),
        ...(form.has('refiner') ? { refiner: number('refiner') } : {}),
        // A switch that is off isn't sent.
        ...(form.has('ping_switch') ? { ping_on_discord: form.has('ping') } : {}),
    }
}

export interface StepButton {
    /** Of `industry.planner.*`. */
    label: 'at_this_step' | 'bought_it' | 'shipped_it' | 'create_contract' | 'refined_it' | 'got_minerals' | 'started_them' | 'not_started' | 'they_are_done' | 'next_step' | 'finish';
    /** The one to press first. */
    main?: boolean;
    /** What it posts, as `step_change` reads it. */
    send?: Record<string, number>;
    href?: string;
}

/** The buttons of the step on the page, beside "Copy Multibuy". */
export function step_buttons({ stage, current }: Pick<SavedPlan, 'stage' | 'current'>): StepButton[] {
    const { kind, running } = current
    if (current.number !== stage) return [{ label: 'at_this_step', send: { stage: current.number } }]

    const send = { stage: stage + 1 }
    if (kind === 'buy') return [{ label: 'bought_it', send }]
    if (kind === 'ship' || kind === 'return')
        return current.reward_isk ?
            [{ label: 'shipped_it', send }, { label: 'create_contract', href: '/market/freight/calculator/', main: true }] :
            [{ label: 'shipped_it', send, main: true }]
    if (kind === 'refine') return [{ label: current.is_helper ? 'got_minerals' : 'refined_it', send, main: true }]
    if (kind === 'sell') return [{ label: 'finish', send: { finish: 1 }, main: true }]
    if (!running) return [{ label: 'started_them', send: { started: 1 }, main: true }]
    if (is_past(running.ready_at)) return [{ label: 'next_step', send, main: true }]
    // Jobs that EVE shows did start.
    return [...(running.seen ? [] : [{ label: 'not_started' as const, send: { started: 0 } }]), { label: 'they_are_done', send }]
}
