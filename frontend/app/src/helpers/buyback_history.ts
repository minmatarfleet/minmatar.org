/** What the History tab of buyback asks for: the type filter, the page, and the order a link points at. */
import type { BuybackHistoryRow } from '@dtypes/api.minmatar.org'

export const BUYBACK_HISTORY_PAGE_SIZE = 50
export const BUYBACK_HISTORY_KINDS = ['sell', 'buy'] as const
export type BuybackHistoryKind = (typeof BUYBACK_HISTORY_KINDS)[number]

export interface BuybackHistoryParams {
    kind:   BuybackHistoryKind | '';
    page:   number;
    order:  number | null;
}

export function buyback_history_params(params: URLSearchParams): BuybackHistoryParams {
    const kind = params.get('type') ?? ''
    const page = params.get('page') ?? ''
    const order = params.get('order') ?? ''
    return {
        kind: BUYBACK_HISTORY_KINDS.find((known) => known === kind) ?? '',
        page: /^[1-9]\d{0,5}$/.test(page) ? Number(page) : 1,
        order: /^[1-9]\d{0,8}$/.test(order) ? Number(order) : null,
    }
}

/** The same view as a query, without the parts that are at their default. */
export function buyback_history_query({ kind, page, order }: Partial<BuybackHistoryParams>): string {
    const query = new URLSearchParams()
    if (kind) query.set('type', kind)
    if (page && page > 1) query.set('page', String(page))
    if (order) query.set('order', String(order))
    const text = query.toString()
    return text ? `?${text}` : ''
}

/** Finished rows with the linked order on top, on the first page of a list that can hold it. */
export function finished_with_linked_order(
    finished: BuybackHistoryRow[],
    linked: BuybackHistoryRow | null | undefined,
    { kind, page }: Pick<BuybackHistoryParams, 'kind' | 'page'>,
): BuybackHistoryRow[] {
    return linked && kind !== 'sell' && page === 1 ? [linked, ...finished] : finished
}
