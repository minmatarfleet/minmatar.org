import sitemap from '@json/sitemap.json'
import type { BreadcrumbLinkProps, PageHeadingTab } from '@dtypes/layout_components'
import { dynamic_key, type i18n } from '@helpers/i18n'

/**
 * What the path at the top of a page (PageBreadcrumbs) says: the section the
 * menu lights, then pages by their names, then the open tab unless it is the
 * first one.
 */

type Translate = ReturnType<typeof i18n>['t']

const without_slash = (path: string) => path.split(/[?#]/)[0].replace(/\/+$/, '')
const same_name = (a?: string, b?: string) => a?.trim().toLowerCase() === b?.trim().toLowerCase()

/** The open tab of a row of links: `active_tab`, or else the tab whose `href` is the longest prefix of the page's path. */
export function current_link_tab<T extends { id: string, href?: string }>(tabs: T[], pathname: string, active_tab?: string): T | undefined {
    const requested = active_tab ? tabs.find((tab) => tab.id === active_tab) : undefined
    if (requested) return requested
    const page = without_slash(pathname)
    const prefix_length = (tab: T) => {
        if (!tab.href) return -1
        const base = without_slash(tab.href)
        return page === base || page.startsWith(`${base}/`) ? base.length : -1
    }
    return tabs.reduce<T | undefined>(
        (best, tab) => (prefix_length(tab) > (best ? prefix_length(best) : -1) ? tab : best),
        undefined,
    )
}

/** The translated name of the page `segments` lead to: `['ships', 'srp']` reads `ships.srp.page_title`, then `srp.page_title`. */
export function translated_page_name(t: Translate, segments: string[]): string | undefined {
    const dotted = segments.map((segment) => segment.replaceAll('-', '_'))
    return dotted
        .map((_, start) => t(dynamic_key(`${dotted.slice(start).join('.')}.page_title`)))
        .find((translation) => translation)
}

/** The path starts with the section the menu lights, when it lights one. */
export function start_at_section<T extends BreadcrumbLinkProps>(crumbs: T[], section: BreadcrumbLinkProps | undefined): (T | BreadcrumbLinkProps)[] {
    const first = crumbs[0]
    if (!section || !first || same_name(first.page_title, section.page_title)) return crumbs
    return [section, ...crumbs]
}

interface PagePath {
    breadcrumbs?:           BreadcrumbLinkProps[];
    breadcrumb_page_title?: string;
}

interface PageOfPath extends PagePath {
    t:              Translate;
    lang:           string;
    pathname:       string;
    title:          string;
    tabs?:          PageHeadingTab[];
    active_tab?:    string;
}

/** What PageLayout hands PageBreadcrumbs: the page's own trail, ending with the open tab, or with the page's title when its address has no name. */
export function page_path({ t, lang, pathname, title, tabs = [], active_tab, breadcrumbs, breadcrumb_page_title }: PageOfPath): PagePath {
    const tab = current_link_tab(tabs, pathname, active_tab)
    // Hash tabs (no href) are one page, and the first tab is the page itself.
    const open = tab && tab !== tabs[0] && tab.href ? tab : undefined

    if (breadcrumbs) {
        const last = breadcrumbs.at(-1)
        if (!open || !last || (last.page_title !== title && last.page_title !== breadcrumb_page_title)) return { breadcrumbs, breadcrumb_page_title }
        const tab_crumb = { page_title: open.label, accumulated_path: open.href }
        const parents = breadcrumbs.slice(0, -1)
        const first_tab = without_slash(tabs[0].href)
        const has_group = parents.some((crumb) => first_tab.endsWith(without_slash(crumb.accumulated_path)))
        return {
            breadcrumbs: has_group
                ? [...parents, tab_crumb]
                : [...parents, { ...last, accumulated_path: tabs[0].href }, tab_crumb],
            breadcrumb_page_title,
        }
    }

    if (open && without_slash(open.href) === without_slash(pathname) && without_slash(open.href) !== without_slash(tabs[0].href))
        return { breadcrumb_page_title: open.label }

    if (breadcrumb_page_title || tabs.length > 0) return { breadcrumb_page_title }

    const segments = pathname.split('/').filter((segment) => segment && segment !== lang)
    const named = translated_page_name(t, segments) || sitemap.some((page) => page.path === `/${segments.join('/')}/`)
    return { breadcrumb_page_title: named ? undefined : title }
}
