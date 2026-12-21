import { t_key, type i18n } from '@helpers/i18n'
import { query_string } from '@helpers/string'

type Translate = ReturnType<typeof i18n>['t']

const CHANGE_KINDS = [
    'fitting_create', 'fitting_versioned', 'fitting_delete',
    'refit_create', 'refit_update', 'refit_delete',
    'substitution_add', 'substitution_remove',
    'doctrine_create', 'full', 'doctrine_retire',
] as const

/** What a change request does, in words; a kind this page doesn't know shows as it is stored. */
export function change_kind_label(t: Translate, change_kind: string): string {
    const known = CHANGE_KINDS.find((kind) => kind === change_kind)
    return known ? t(t_key('doctrine_changes.kind.', known)) : change_kind
}

/** The query that opens a request in the review stream. */
export function change_review_query(request: { kind: string, id: number }): string {
    return `?${query_string({ kind: request.kind, id: String(request.id) })}`
}
