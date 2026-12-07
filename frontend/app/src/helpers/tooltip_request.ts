// Runs when an htmx request inside a tippy tooltip finishes (`hx-on--after-request`, `this` is the element).
// The tooltip can close, or be destroyed, before the request ends: then its root is detached, `_tippy` is
// gone or `popperInstance` is null, and the request has nothing left to update.
export const tooltip_after_request = `
    const popper = this.closest('[data-tippy-root]')
    const popper_instance = popper?._tippy?.popperInstance
    if (!popper || !popper_instance) return
    popper_instance.update()
    popper.classList.remove('visually-hidden')
`
