import * as Sentry from '@sentry/astro'

const dsn = import.meta.env.PUBLIC_SENTRY_DSN
const enabled = Boolean(dsn)
	&& !String(dsn).includes('DUMMY')
	&& import.meta.env.PROD

Sentry.init({
	dsn,
	enabled,
	environment: enabled ? 'production' : undefined,
	ignoreErrors: [
		'Transition was aborted because of invalid state',
		// "View transition was skipped because document visibility state is hidden" (MINMATAR-FRONTEND-EG)
		/transition was skipped/i,
		/AbortError: Transition was skipped/,
		/InvalidStateError: Transition was aborted/,
		// Astro's router rejects a view transition while the tab is hidden (MINMATAR-FRONTEND-GE)
		/Skipped ViewTransition due to document being hidden/,
	],
	integrations: [
		new Sentry.BrowserTracing(),
		new Sentry.Replay(),
	],
	replaysSessionSampleRate: 0.1,
	replaysOnErrorSampleRate: 1.0,
})
