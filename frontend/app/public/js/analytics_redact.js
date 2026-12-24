// Strips passwords and whereabouts out of links before PostHog sends an event.
//
// The voice page's Open Mumble link is mumble://name:token@voice.minmatar.org,
// and autocapture records the clicked element's href and its ancestors'
// attributes (data-url). Any URL of the form scheme://user:secret@host keeps
// the user and loses the secret, wherever it sits in the event.
// `pilot=` goes from any address, and `ship=` and `from=` from the jump planner's
// (a tab on Universe) and the freight calculator's: together they say where somebody's ship is.
// The assets pages show nothing else, so clicks there aren't recorded at all,
// and the search leaves their addresses
// (docs/idle-assets.md).
// Loaded in the head before posthog.init (components/partials/Posthog.astro).
;(function () {
    var URL_PASSWORD = /([a-z][a-z0-9+.-]*:\/\/[^\s\/:@"'<>]*):[^\s@\/"'<>]+@/gi
    var URL_PILOT = /([?&;]pilot=)[^&#\s"']+/gi
    var URL_WHEREABOUTS = /([?&;](?:ship|from|origin)=)[^&#\s"']+/gi
    var URL_FIND = /([?&;]find=)[^&#\s"']+/gi
    var ROUTES = /jump[-_]planner|\/universe\/?\?|freight/i
    var ASSETS = /\/(?:assets|market\/freight\/exports)(?:\/|$)/

    function redact_text(text) {
        if (text.indexOf('@') !== -1) text = text.replace(URL_PASSWORD, '$1:[redacted]@')
        if (ROUTES.test(text)) text = text.replace(URL_WHEREABOUTS, '$1[redacted]')
        if (ASSETS.test(text)) text = text.replace(URL_FIND, '$1[redacted]')
        return text.replace(URL_PILOT, '$1[redacted]')
    }

    function redact(value, depth) {
        if (depth > 8) return value
        if (typeof value === 'string')
            return redact_text(value)
        if (Array.isArray(value)) {
            for (var i = 0; i < value.length; i++) value[i] = redact(value[i], depth + 1)
            return value
        }
        if (value && typeof value === 'object') {
            for (var key in value)
                if (Object.prototype.hasOwnProperty.call(value, key)) value[key] = redact(value[key], depth + 1)
        }
        return value
    }

    window.redact_analytics_event = function (event) {
        if (!event) return event
        if (event.event === '$autocapture' && ASSETS.test(window.location.pathname)) return null
        try {
            if (event.properties) redact(event.properties, 0)
            if (event.$set) redact(event.$set, 0)
            if (event.$set_once) redact(event.$set_once, 0)
        } catch (e) {}
        return event
    }
})()
