import { query_string } from '@helpers/string'
import { fitting_path } from '@helpers/ship_paths'

interface FittingViewParams {
    fitting_id:         number
    fitting_name:       string
    translatePath:      (path:string) => string
}

/**
 * What makes a link open a fit in the page's FittingView, for links that
 * aren't buttons (FittingViewLink is the button). A new tab, a modified click
 * or no JavaScript still lands on the fitting page.
 */
export function fitting_view_attributes({ fitting_id, fitting_name, translatePath }:FittingViewParams):Record<string, string | boolean> {
    const href = translatePath(fitting_path(fitting_id, fitting_name))
    const detail = JSON.stringify({ title: fitting_name, subtitle: '', href })
    const plain = '!$event.ctrlKey && !$event.metaKey && !$event.shiftKey && !$event.altKey'
    return {
        href,
        'hx-get': `${translatePath('/partials/fitting_view_component/')}?${query_string({ fitting_id, view: 'fitting' })}`,
        'hx-target': '#fitting-view-body',
        'hx-swap': 'innerHTML',
        'hx-trigger': 'fitting-view-load',
        'hx-indicator': '#fitting-view-body',
        'x-data': true,
        'x-on:click': `if (${plain}) { $event.preventDefault(); $dispatch('fitting-view-open', ${detail}); htmx.trigger($el, 'fitting-view-load') }`,
    }
}
