import { account_user_id_query } from '@helpers/account_user_query'
import { get_app_url, get_public_api_url } from '@helpers/env'

/** Signs a character in with EVE again, so that its assets can be read, and comes back to `path`. */
export const log_in_path = (character_id: number, path: string, auth_token?: string | false): string =>
    `${get_public_api_url()}/api/eveonline/characters/add?redirect_url=${get_app_url()}${path}${account_user_id_query(auth_token)}&character_id=${character_id}`
