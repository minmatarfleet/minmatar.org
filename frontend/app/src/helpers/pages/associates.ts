import { useTranslations } from '@i18n/utils';

import { prod_error_messages } from '@helpers/env'
import type { CorporationObject } from '@dtypes/layout_components'
import { get_corporations_list_auth, get_corporations_list, get_user_corporation_id } from '@helpers/fetching/corporations'
import { by_size_trial_last } from '@helpers/corporations/showcase'

export interface AssociatesData {
    corporations?:          CorporationObject[];
    user_corporation_id?:   number;
}

export async function get_associates_data(auth_token:string | null, lang:'en' = 'en', user_id:number | null) {
    const t = useTranslations(lang);
    let corporations:CorporationObject[] = []
    
    try {
        const user_corporation_id = (user_id ? await get_user_corporation_id(user_id) : null)

        if (auth_token && user_id)
            corporations = await get_corporations_list_auth(auth_token, user_id, 'associate')
        else
            corporations = await get_corporations_list('associate')

        return {
            // The viewer's own corporation comes first.
            corporations: [...corporations].sort((a, b) =>
                Number(b.corporation_id === user_corporation_id) - Number(a.corporation_id === user_corporation_id)
                || by_size_trial_last(a, b)),
            user_corporation_id: user_corporation_id,
        } as AssociatesData
    } catch (error) {
        throw new Error(prod_error_messages() ? t('get_all_corporations_error') : error.message)
    }
}