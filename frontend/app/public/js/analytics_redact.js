// Strips passwords out of links before PostHog sends an event.
//
// The voice page's Open Mumble link is mumble://name:token@voice.minmatar.org,
// and autocapture records the clicked element's href and its ancestors'
// attributes (data-url). Any URL of the form scheme://user:secret@host keeps
// the user and loses the secret, wherever it sits in the event.
// Loaded in the head before posthog.init (components/partials/Posthog.astro).
;(function () {
    var URL_PASSWORD = /([a-z][a-z0-9+.-]*:\/\/[^\s\/:@"'<>]*):[^\s@\/"'<>]+@/gi

    function redact(value, depth) {
        if (depth > 8) return value
        if (typeof value === 'string')
            return value.indexOf('@') === -1 ? value : value.replace(URL_PASSWORD, '$1:[redacted]@')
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
        try {
            if (event.properties) redact(event.properties, 0)
            if (event.$set) redact(event.$set, 0)
            if (event.$set_once) redact(event.$set_once, 0)
        } catch (e) {}
        return event
    }
})()
