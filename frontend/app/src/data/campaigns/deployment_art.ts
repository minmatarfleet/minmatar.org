/**
 * The picture on a campaign's Deployment Update card, by the campaign's slug.
 * A campaign's cover is too busy at that size, so each one has its own
 * 720 by 480 picture: how to make it is in docs/design/deployment-update/README.md.
 * A campaign that isn't here gets the plain sky.
 */
const DEPLOYMENT_ART: Record<string, string> = {
    'second-providence-war': '/images/deployments/providence.webp',
}

export const deployment_art = (slug: string): string | undefined => DEPLOYMENT_ART[slug]
