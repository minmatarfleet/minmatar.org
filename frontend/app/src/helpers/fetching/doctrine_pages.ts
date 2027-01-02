/** What the doctrine list and a doctrine's page load. Both read fine without the pilot's readiness, and don't wait long for it. */
import type { DoctrineBoard, DoctrineReadiness } from '@dtypes/api.minmatar.org'
import type { DoctrineType } from '@dtypes/layout_components'
import { get_doctrine_board, get_doctrine_readiness } from '@helpers/api.minmatar.org/doctrines'
import type { ApiToken } from '@helpers/api.minmatar.org/client'
import { doctrine_places, each_doctrine_once, type DoctrinePlace } from '@helpers/doctrine_board'
import { in_variant, shown_variant, type DoctrineVariant } from '@helpers/doctrine_variants'
import { fetch_doctrine_by_id, fetch_doctrine_covers, fetch_doctrines } from '@helpers/fetching/doctrines'

const READINESS_WAIT_MS = 3000

async function unless_it_fails<Result>(request:Promise<Result>):Promise<Result | null> {
    try {
        return await request
    } catch (error) {
        console.error('Doctrine readiness unavailable:', error)
        return null
    }
}

/** Signed in, the board can fail where the plain one wouldn't (a stale session): places come first. */
async function load_board(auth_token:ApiToken):Promise<DoctrineBoard | null> {
    const board = () => AbortSignal.timeout(READINESS_WAIT_MS)
    return await unless_it_fails(get_doctrine_board(auth_token, board()))
        ?? (auth_token ? await unless_it_fails(get_doctrine_board(undefined, board())) : null)
}

export async function fetch_doctrine_list(auth_token:ApiToken):Promise<DoctrinePlace[]> {
    const [doctrines, board] = await Promise.all([fetch_doctrines(auth_token), load_board(auth_token)])
    return doctrine_places(doctrines, board)
}

/** The row of doctrines at the foot of a page; empty when it can't be loaded. */
export async function fetch_doctrine_switcher(auth_token:ApiToken):Promise<DoctrinePlace[]> {
    const [doctrines, board] = await Promise.all([unless_it_fails(fetch_doctrine_covers()), load_board(auth_token)])
    return doctrines ? each_doctrine_once(doctrine_places(doctrines, board)) : []
}

export interface DoctrinePage {
    /** With only the ships of the variant shown. */
    doctrine:   DoctrineType
    readiness:  DoctrineReadiness | null
    /** Null for a doctrine without a Navy variant. */
    variant:    DoctrineVariant | null
}

/** `asked` is the variant in the address, if any. */
export async function fetch_doctrine_page(id:number, auth_token:ApiToken, asked:string | null = null):Promise<DoctrinePage> {
    const [doctrine, readiness] = await Promise.all([
        fetch_doctrine_by_id(id),
        auth_token ? unless_it_fails(get_doctrine_readiness(auth_token, id, AbortSignal.timeout(READINESS_WAIT_MS))) : null,
    ])
    const variant = shown_variant(doctrine, asked)
    return { doctrine: in_variant(doctrine, variant), readiness, variant }
}
