/**
 * Sibling pages shown as tabs under a PageHeading (#3619). Each group is defined
 * once here, so every page in the group shows the same tabs in the same order.
 */
import type { PageHeadingTab } from '@dtypes/layout_components'

type Translate = (key: any) => string
type TranslatePath = (path: string) => string

export function orders_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [
        { id: 'orders', label: t('page_tabs.orders'), href: translatePath('/industry/orders/') },
        { id: 'summary', label: t('page_tabs.summary'), href: translatePath('/industry/orders/summary/') },
        { id: 'history', label: t('page_tabs.history'), href: translatePath('/industry/orders/history/') },
    ]
}
