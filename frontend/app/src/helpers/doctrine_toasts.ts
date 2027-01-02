/** What the fit and doctrine pages say once a change is sent, saved or retired (docs/design/toasts). */
import type { i18n } from '@helpers/i18n'
import type { CatalogKind } from '@helpers/api.minmatar.org/fitting_admin'
import { query_string } from '@helpers/string'
import { named, type ToastMessage } from '@helpers/toast'

type I18n = Pick<ReturnType<typeof i18n>, 't' | 'translatePath'>

/** "Sent for approval", with the page that lists it: the queue for who may decide, or the pilot's own proposals. */
export const sent_toast = ({ t, translatePath }: I18n, list: 'review' | 'mine' = 'mine'): ToastMessage => ({
    text: t('doctrine_changes.toast.sent'),
    link: { label: t('view'), href: translatePath(`/ships/doctrines/${list}/`) },
})

/** "Sabre retired", with Undo: it is restored, and the page opens again. */
export const retired_toast = ({ t, translatePath }: I18n, kind: CatalogKind, id: number, name: string): ToastMessage => ({
    text: named(t, 'retired_named', name),
    action: {
        label: t('undo'),
        url: `${translatePath('/partials/retired_items_component/')}?${query_string({ kind, id, undo: 1 })}`,
        failed: t('doctrine_changes.toast.not_restored').replace('{name}', () => name),
    },
})
