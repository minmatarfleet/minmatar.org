/**
 * Analytics consent (privacy policy, section 8).
 *
 * Visitors whose browser time zone is in Europe get the "Count your visit?"
 * bar (AnalyticsConsentBar.astro). Until they press Allow, Google Analytics,
 * PostHog and Sentry session replays don't start. Plain Sentry error reports
 * are sent for every visitor (sentry.client.config.js).
 *
 * Everyone else is counted as before, and anyone can turn it off with the
 * "Analytics on this device" switch on the privacy page. The choice is kept
 * in localStorage on this device only.
 *
 * The hosting has no country lookup, so the time zone stands in for it.
 *
 * Loaded as a classic script in <head>, before the analytics snippets.
 * ClientRouter re-runs head scripts on soft navigations, so it sets itself
 * up once and keeps hooks by name.
 */
(function () {
    if (window.minmatar_consent) return

    var KEY = 'minmatar_analytics_consent'
    var GA_ID = 'G-H2HFG2XB2N'
    // Time zones in Europe that don't start with Europe/.
    var OTHER_EUROPEAN_ZONES = [
        'Atlantic/Azores', 'Atlantic/Canary', 'Atlantic/Faroe', 'Atlantic/Faeroe', 'Atlantic/Madeira',
        'Atlantic/Reykjavik', 'Arctic/Longyearbyen', 'Asia/Nicosia', 'Asia/Famagusta', 'Africa/Ceuta',
    ]

    var waiting = {}
    var on_grant = {}
    var on_deny = {}

    function time_zone() {
        try {
            return Intl.DateTimeFormat().resolvedOptions().timeZone || ''
        } catch (e) {
            return ''
        }
    }

    function is_region(zone) {
        var z = typeof zone === 'string' ? zone : time_zone()
        return z.indexOf('Europe/') === 0 || OTHER_EUROPEAN_ZONES.indexOf(z) !== -1
    }

    /** 'granted', 'denied', or null when the visitor hasn't chosen. */
    function stored() {
        try {
            var value = localStorage.getItem(KEY)
            return value === 'granted' || value === 'denied' ? value : null
        } catch (e) {
            return null
        }
    }

    function allowed() {
        var choice = stored()
        if (choice) return choice === 'granted'
        return !is_region()
    }

    function should_ask() {
        return is_region() && stored() === null
    }

    /** Runs fn now if analytics may run, otherwise once the visitor allows it. */
    function when_allowed(name, fn) {
        if (allowed()) {
            delete waiting[name]
            fn()
            return
        }
        waiting[name] = fn
    }

    /** Runs fn whenever the visitor turns analytics on on this page, such as off and then on again. */
    function when_granted(name, fn) {
        on_grant[name] = fn
    }

    /** Runs fn whenever the visitor turns analytics off on this page. */
    function when_denied(name, fn) {
        on_deny[name] = fn
    }

    function run(hooks, clear) {
        for (var name in hooks) {
            if (!Object.prototype.hasOwnProperty.call(hooks, name)) continue
            var fn = hooks[name]
            if (clear) delete hooks[name]
            try { fn() } catch (e) {}
        }
    }

    function set(granted) {
        try {
            localStorage.setItem(KEY, granted ? 'granted' : 'denied')
        } catch (e) {}
        window['ga-disable-' + GA_ID] = !granted
        if (granted) {
            run(waiting, true)
            run(on_grant, false)
        } else {
            run(on_deny, false)
        }
        try {
            window.dispatchEvent(new CustomEvent('minmatar-analytics-consent', { detail: { granted: granted } }))
        } catch (e) {}
    }

    /** Google Analytics: loads gtag.js once and records this page. */
    function start_google_analytics() {
        window['ga-disable-' + GA_ID] = false
        window.dataLayer = window.dataLayer || []
        if (!window.gtag) {
            window.gtag = function () { window.dataLayer.push(arguments) }
        }
        if (!document.querySelector('script[data-gtag]')) {
            var script = document.createElement('script')
            script.async = true
            script.src = 'https://www.googletagmanager.com/gtag/js?id=' + GA_ID
            script.setAttribute('data-gtag', '')
            document.head.appendChild(script)
        }
        window.gtag('js', new Date())
        window.gtag('config', GA_ID)
    }

    if (stored() === 'denied') window['ga-disable-' + GA_ID] = true

    window.minmatar_consent = {
        KEY: KEY,
        is_region: is_region,
        stored: stored,
        allowed: allowed,
        should_ask: should_ask,
        when_allowed: when_allowed,
        when_granted: when_granted,
        when_denied: when_denied,
        set: set,
        start_google_analytics: start_google_analytics,
    }
})()
