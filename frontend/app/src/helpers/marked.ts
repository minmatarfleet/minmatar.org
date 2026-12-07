
import { useTranslations, useTranslatedPath } from '@i18n/utils';

import { marked } from 'marked';
import { get_app_url } from '@helpers/env'

// The Alpine attributes an off-site link gets: "leaving the website?" before
// it opens. They are constant (the link reads its own href), so the
// sanitizer in @helpers/safe_html can keep exactly these values and drop any
// other x-data a writer puts in their Markdown.
const lang = 'en'
const t = useTranslations(lang)
const translatePath = useTranslatedPath(lang)

export const EXTERNAL_LINK_X_DATA = `{
	hide_external_link_disclaimer: $persist(false),
	show_external_link_disclaimer(href) {
		show_alert_dialog({
			title: '${t('leaving_website')}',
			partial: '${translatePath('/partials/external_link_disclaimer_dialog/')}',
		}).then(accepted => {
			if (accepted) window.open(href, '_blank')
		})
	}
}`

export const EXTERNAL_LINK_X_ON_CLICK = `hide_external_link_disclaimer ? window.open($el.href, '_blank') : show_external_link_disclaimer($el.href)`

const EXTERNAL_LINK_ATTRIBUTES = `target="_blank" rel="nofollow noopener noreferrer" x-data="${EXTERNAL_LINK_X_DATA}" x-on:click.prevent="${EXTERNAL_LINK_X_ON_CLICK}"`

export function getRenderer(open_in_new_tab: boolean = false) {
	const renderer = new marked.Renderer()
	const linkRenderer = renderer.link

	renderer.link = (href, title, text) => {
		let replace = ''

		if (href.startsWith('https://my.minmatar.org')) {
			href = href.replace('https://my.minmatar.org', '')
		}

		const localLink = href.startsWith(`${get_app_url()}`) || href.startsWith('/')

		if (!localLink) {
			replace = EXTERNAL_LINK_ATTRIBUTES
		} else if (open_in_new_tab) {
			replace = 'target="_blank" rel="noopener noreferrer"'
		}

		const html = linkRenderer.call(renderer, href, title, text)
		return localLink && !open_in_new_tab ? html : html.replace(/^<a /, `<a ${replace} `)
	}

	return renderer
}

export const renderer = getRenderer()
