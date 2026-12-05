import { get_training_overview } from '@helpers/api.minmatar.org/training'
import { doctrine_readiness_line, skills_read } from '@helpers/corporations/doctrine_readiness'

/**
 * The applicant's ready doctrine ships as one line for their corporation
 * application (#3225), read with their own token at submit. null when the
 * training overview can't be read or no skills have been read yet, so
 * recruiters see "not available" rather than "none yet"; the application
 * still goes through.
 */
export async function applicant_doctrine_readiness(access_token: string): Promise<string | null> {
    try {
        const overview = await get_training_overview(access_token)
        return skills_read(overview) ? doctrine_readiness_line(overview) : null
    } catch {
        return null
    }
}
