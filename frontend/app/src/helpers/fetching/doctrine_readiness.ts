import { get_training_overview } from '@helpers/api.minmatar.org/training'
import { doctrine_readiness, format_doctrine_readiness } from '@helpers/corporations/doctrine_readiness'

/**
 * The applicant's ready doctrine ships as one line for their corporation
 * application (#3225), read with their own token at submit. '' when the
 * training overview can't be read: the application still goes through.
 */
export async function applicant_doctrine_readiness(access_token: string): Promise<string> {
    try {
        return format_doctrine_readiness(doctrine_readiness(await get_training_overview(access_token)))
    } catch {
        return ''
    }
}
