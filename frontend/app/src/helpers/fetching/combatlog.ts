import { useTranslations } from '@i18n/utils';

const t = useTranslations('en');

import type { FleetCombatLog } from '@dtypes/layout_components'
import { get_saved_logs } from '@helpers/api.minmatar.org/combatlog'
import { unique_values } from '@helpers/array'
import { get_users_character } from '@helpers/fetching/characters'

export async function get_fleet_combatlogs(access_token:string, fleet_id:number) {
    const fleet_logs = await get_saved_logs(access_token as string, { fleet_id: fleet_id })
    const not_null_logs = fleet_logs.filter(fleet_log => fleet_log)
    const user_ids = unique_values(not_null_logs.map(log => log.user_id))
    const loggers = user_ids.length > 0 ? await get_users_character(user_ids) : []

    return fleet_logs.map(fleet_log => {
        const logger = loggers.find(log => log.user_id === fleet_log.user_id)

        return {
            id: fleet_log.id,
            uploaded_at: fleet_log.uploaded_at,
            user_id: fleet_log.user_id,
            character_name: fleet_log.character_name,
            system_name: fleet_log.system_name,
            logger: logger !== undefined ? {
                character_id: logger.character_id,
                character_name: logger.character_name,
                corporation: {
                    id: logger.corporation_id,
                    name: logger.corporation_name,
                }
            } : {
                character_id: 0,
                character_name: t('unknown_character')
            }
        } as FleetCombatLog
    })
}
