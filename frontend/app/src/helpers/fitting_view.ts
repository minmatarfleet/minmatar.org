import { query_string } from '@helpers/string'
import { short_fit_name } from '@helpers/doctrine_groups'
import { fitting_path } from '@helpers/ship_paths'

interface FittingViewParams {
    fitting_id:         number
    fitting_name:       string
    /** Opened from this doctrine: the fit says when the pilot's ship isn't where it is flown. */
    doctrine_id?:       number
    /** A question to answer before it opens. */
    ask_first?:         { title:string, accept_label:string, cancel_label:string }
    translatePath:      (path:string) => string
}

/**
 * What makes a link open a fit in the page's FittingView, for links that
 * aren't buttons (FittingViewLink is the button). A new tab, a modified click
 * or no JavaScript still lands on the fitting page.
 */
export function fitting_view_attributes({ fitting_id, fitting_name, doctrine_id, ask_first, translatePath }:FittingViewParams):Record<string, string | boolean> {
    const href = translatePath(fitting_path(fitting_id, fitting_name))
    const detail = JSON.stringify({ title: short_fit_name(fitting_name), subtitle: '' })
    const open = `$dispatch('fitting-view-open', ${detail}); htmx.trigger($el, 'fitting-view-load')`
    const plain = '!$event.ctrlKey && !$event.metaKey && !$event.shiftKey && !$event.altKey'
    return {
        href,
        'hx-get': `${translatePath('/partials/fitting_view_component/')}?${query_string({ fitting_id, view: 'overview', ...(doctrine_id ? { doctrine_id } : {}) })}`,
        'hx-target': '#fitting-view-body',
        'hx-swap': 'innerHTML',
        'hx-trigger': 'fitting-view-load',
        'hx-indicator': '#fitting-view-body',
        'x-data': true,
        'x-on:click': `if (${plain}) { $event.preventDefault(); ${ask_first ? `if (await show_confirm_dialog(${JSON.stringify(ask_first)})) { ${open} }` : open} }`,
    }
}
