/** The columns of buyback History, shared by its tables and their loading state. */
export const BUYBACK_HISTORY_TEMPLATE = 'minmax(3.5rem, 0.4fr) minmax(6.5rem, 0.8fr) minmax(10rem, 1.5fr) minmax(5rem, 0.8fr) minmax(6rem, 0.8fr) minmax(9rem, 1.1fr) minmax(9rem, 1.2fr)'
export const BUYBACK_HISTORY_MIN_WIDTH = '56rem'

export function buyback_history_columns(t: (key: any) => string): string[] {
    return [
        t('buyback.history.type'),
        t('date_created'),
        t('buyback.history.pilot'),
        t('location'),
        t('size_m3'),
        t('buyback.contract.price'),
        t('buyback.table.acceptor'),
    ]
}
