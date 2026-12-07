import { expect, test, vi } from 'vitest'
import { tooltip_after_request } from '@helpers/tooltip_request'

function run(root: unknown) {
    const element = { closest: () => root }
    new Function(tooltip_after_request).call(element)
}

test('updates and reveals the tooltip while it is open', () => {
    const update = vi.fn()
    const remove = vi.fn()
    run({ _tippy: { popperInstance: { update } }, classList: { remove } })

    expect(update).toHaveBeenCalledOnce()
    expect(remove).toHaveBeenCalledWith('visually-hidden')
})

test('does nothing when the tooltip closed first (popperInstance is null)', () => {
    const remove = vi.fn()
    expect(() => run({ _tippy: { popperInstance: null }, classList: { remove } })).not.toThrow()
    expect(remove).not.toHaveBeenCalled()
})

test('does nothing when the tooltip is gone or has no tippy instance', () => {
    expect(() => run(null)).not.toThrow()
    expect(() => run({ classList: { remove: vi.fn() } })).not.toThrow()
})
