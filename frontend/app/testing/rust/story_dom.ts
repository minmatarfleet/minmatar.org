// Mounts server-rendered story HTML into the happy-dom document with the
// same Alpine build and plugins the site loads, so play functions can click
// toggles, open menus and switch tabs in vitest, not only in the browser.
import Alpine from 'alpinejs'
import persist from '@alpinejs/persist'
import collapse from '@alpinejs/collapse'
import focus from '@alpinejs/focus'
import anchor from '@alpinejs/anchor'
import mask from '@alpinejs/mask'
import intersect from '@alpinejs/intersect'
import * as page_progress_store from '@helpers/pageProgress/localStore'

let started = false
export const alpine_errors: string[] = []

// Timers started while a story is mounted. vitest's happy-dom environment
// keeps Node's timers, so a timer a story leaves behind outlives the window:
// when it fires after teardown, `new CustomEvent()` is Node's again and
// happy-dom's dispatchEvent throws an unhandled "parameter 1 is not of type
// 'Event'" that fails the run although every test passed.
//
// The ids are numbers, as in a browser. Node returns a Timeout object, which
// Alpine wraps in a reactive proxy when a component stores it (`this.timer`),
// and clearInterval(proxy) would not find the timer.
type NodeTimer = ReturnType<typeof setTimeout>
const story_intervals = new Map<number, { timer: NodeTimer, stack: string }>()
const story_timeouts = new Map<number, NodeTimer>()
let next_timer_id = 1_000_000
let tracking = false

function track_timers() {
    const g = globalThis as any
    const { setTimeout: set_timeout, clearTimeout: clear_timeout, setInterval: set_interval, clearInterval: clear_interval } = g
    g.setTimeout = function (handler: any, ...rest: any[]) {
        if (!tracking || typeof handler !== 'function')
            return set_timeout(handler, ...rest)
        const id = next_timer_id++
        story_timeouts.set(id, set_timeout((...args: any[]) => {
            story_timeouts.delete(id)
            return handler(...args)
        }, ...rest))
        return id
    }
    g.clearTimeout = function (id: any) {
        if (typeof id !== 'number')
            return clear_timeout(id)
        clear_timeout(story_timeouts.get(id))
        story_timeouts.delete(id)
    }
    g.setInterval = function (...args: any[]) {
        if (!tracking)
            return set_interval(...args)
        const id = next_timer_id++
        const stack = new Error().stack?.split('\n').slice(2, 6).join('\n') ?? ''
        story_intervals.set(id, { timer: set_interval(...args), stack })
        return id
    }
    g.clearInterval = function (id: any) {
        if (typeof id !== 'number')
            return clear_interval(id)
        clear_interval(story_intervals.get(id)?.timer)
        story_intervals.delete(id)
    }
}

function start_alpine() {
    if (started)
        return
    started = true

    const win = window as any
    win.Alpine = Alpine
    track_timers()
    // Globals the site's scripts define and components call from x-init.
    win.tippy = win.tippy ?? (() => ({ destroy() {}, setContent() {}, show() {}, hide() {} }))
    win.tippy_options = win.tippy_options ?? {}
    win.__pageProgressLocal = win.__pageProgressLocal ?? page_progress_store
    win.htmx = win.htmx ?? { process() {}, ajax() { return Promise.resolve() }, trigger() {} }

    ;(Alpine as any).setErrorHandler?.((error: unknown, el: Element, expression?: string) => {
        alpine_errors.push(`${expression ?? ''}: ${error instanceof Error ? error.message : String(error)}`)
    })

    document.body.setAttribute('x-data', '{ viewport_width: window.innerWidth, color_blind_mode: false }')
    Alpine.plugin(persist)
    Alpine.plugin(collapse)
    Alpine.plugin(focus)
    Alpine.plugin(anchor)
    Alpine.plugin(mask)
    Alpine.plugin(intersect)
    Alpine.start()
}

/**
 * Destroys the mounted story the way the site removes a component (Alpine's
 * destroy() runs) and returns the intervals it left running, so the caller
 * can fail the story: a component must clear its interval in destroy(). Any
 * timer still pending is cleared here so nothing fires after the test.
 */
export function unmount_story(): string[] {
    const previous = document.getElementById('storybook-root')
    if (previous) {
        Alpine.destroyTree(previous)
        Alpine.mutateDom(() => previous.remove())
    }
    tracking = false
    const leaked = [...story_intervals.values()].map(({ stack }) => stack)
    for (const id of [...story_intervals.keys()])
        clearInterval(id)
    for (const id of [...story_timeouts.keys()])
        clearTimeout(id)
    return leaked
}

export async function mount_story(html: string): Promise<HTMLElement> {
    start_alpine()
    alpine_errors.length = 0
    unmount_story()
    tracking = true

    const root = document.createElement('div')
    root.id = 'storybook-root'
    root.innerHTML = html
    // Insert with Alpine's observer paused and initialise the tree once,
    // under the body's scope, as the site does on page load.
    Alpine.mutateDom(() => document.body.appendChild(root))
    Alpine.initTree(root)
    await Alpine.nextTick()
    await new Promise((resolve) => setTimeout(resolve, 0))
    return root
}
