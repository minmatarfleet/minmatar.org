import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import {
    DEPLOYMENT_BANNER_HIDDEN_KEY,
    deployment_banner_alpine_state,
} from '@helpers/deployment_banner'

// #3405: the deployment bar covered the bars fixed to the foot of the screen
// (the phone action bar, the orders and freight reels). It now docks above them.

const VIEWPORT = 800
const DOCK_HEIGHT = 44

/** A bar fixed `bottom_gap` above the foot of the screen, `height` tall. */
function bar(class_name: string, height: number, { bottom_gap = 0, position = 'fixed', display = 'block' } = {}) {
    const element = document.createElement('div')
    element.className = class_name
    element.style.position = position
    element.style.display = display
    element.style.bottom = `${bottom_gap}px`
    Object.defineProperty(element, 'offsetHeight', { value: display === 'none' ? 0 : height })
    // Mid slide-in: the drawn box is still below its resting place, which the dock must not follow.
    const drawn_top = VIEWPORT - bottom_gap - height + 20
    element.getBoundingClientRect = () => ({ top: drawn_top, bottom: drawn_top + height, height } as DOMRect)
    document.body.append(element)
    return element
}

/** Evaluates the state like Alpine does, with a dock that sits where --dock-lift puts it. */
function mount(signature = 'jita-push:60003760') {
    const state: Record<string, any> = new Function(`return (${deployment_banner_alpine_state(signature)})`)()
    const wrapper = document.createElement('div')
    wrapper.className = 'deployment-banner'
    const dock = document.createElement('aside')
    dock.getBoundingClientRect = () => {
        const lift = parseFloat(dock.style.getPropertyValue('--dock-lift')) || 0
        const top = VIEWPORT - lift - DOCK_HEIGHT
        return { top, bottom: top + DOCK_HEIGHT, height: DOCK_HEIGHT } as DOMRect
    }
    wrapper.append(dock)
    document.body.append(wrapper)
    state.$refs = { dock }
    state.$nextTick = (callback: () => void) => callback()
    state.init()
    return { state, dock }
}

const published = () => document.documentElement.style.getPropertyValue('--bottom-bar-height')
const lift = (dock: HTMLElement) => dock.style.getPropertyValue('--dock-lift')

describe('deployment bar docking (#3405)', () => {
    let original_height: number

    beforeEach(() => {
        original_height = window.innerHeight
        Object.defineProperty(window, 'innerHeight', { configurable: true, value: VIEWPORT })
        localStorage.clear()
    })

    afterEach(() => {
        Object.defineProperty(window, 'innerHeight', { configurable: true, value: original_height })
        document.body.innerHTML = ''
        document.documentElement.style.removeProperty('--bottom-bar-height')
        localStorage.clear()
    })

    it('sits on the foot of the screen when nothing else is docked there', () => {
        const { state, dock } = mount()
        expect(lift(dock)).toBe('0px')
        expect(published()).toBe(`${DOCK_HEIGHT}px`)
        state.destroy()
    })

    it('docks directly above the phone action bar', () => {
        bar('subheader-bar', 60)
        const { state, dock } = mount()
        expect(lift(dock)).toBe('60px')
        expect(published()).toBe(`${60 + DOCK_HEIGHT}px`)
        state.destroy()
    })

    it('stacks above the orders and freight reels instead of covering them', () => {
        bar('bottom-bar', 72)
        const { state, dock } = mount()
        expect(lift(dock)).toBe('72px')
        expect(published()).toBe(`${72 + DOCK_HEIGHT}px`)
        state.destroy()
    })

    it('clears the highest bar when several are stacked', () => {
        bar('subheader-bar', 60)
        bar('freight-summary__dock', 90, { bottom_gap: 60 })
        bar('bottom-bar', 72)
        const { state, dock } = mount()
        expect(lift(dock)).toBe('150px')
        state.destroy()
    })

    it('ignores bars that are not fixed (the desktop page header) or hidden (an empty action bar)', () => {
        bar('subheader-bar', 60, { position: 'static' })
        bar('bottom-bar', 72, { display: 'none' })
        const { state, dock } = mount()
        expect(lift(dock)).toBe('0px')
        state.destroy()
    })

    it('Hide clears the published height and keeps the bar closed until the deployment changes', () => {
        const { state } = mount('jita-push:60003760')
        state.hide()
        expect(state.open).toBe(false)
        expect(published()).toBe('')
        expect(localStorage.getItem(DEPLOYMENT_BANNER_HIDDEN_KEY)).toBe('jita-push:60003760')
        state.destroy()

        expect(mount('jita-push:60003760').state.open).toBe(false)
        expect(mount('amamake-hold:1022734985679').state.open).toBe(true)
    })
})
