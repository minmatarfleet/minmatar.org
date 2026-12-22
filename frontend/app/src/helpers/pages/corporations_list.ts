import { useTranslations } from '@i18n/utils';

import { prod_error_messages } from '@helpers/env'
import type { CorporationObject } from '@dtypes/layout_components'
import { get_corporations_list } from '@helpers/fetching/corporations'

/** The corporations on the Our corporations slides; the same for every viewer. */
export async function get_corporations_list_data(lang:'en' = 'en'):Promise<CorporationObject[]> {
    const t = useTranslations(lang);

    try {
        return await get_corporations_list('alliance')
    } catch (error) {
        throw new Error(prod_error_messages() ? t('get_all_corporations_error') : error.message)
    }
}
