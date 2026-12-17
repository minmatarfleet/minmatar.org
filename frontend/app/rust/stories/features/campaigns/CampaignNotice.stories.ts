import { expect } from 'storybook/test'
import CampaignNotice from '@components/blocks/CampaignNotice.astro'

type Ctx = { canvasElement: HTMLElement }

// The dialog sits in an Alpine x-teleport <template> until it opens.
const dialog = (canvasElement: HTMLElement) =>
    (canvasElement.querySelector('template') as HTMLTemplateElement).content

const storage_key = (canvasElement: HTMLElement) =>
    (canvasElement.querySelector('.campaign-notice') as HTMLElement).getAttribute('x-data')?.match(/campaign_notice:[^"]+/)?.[0]

export default {
    title: 'Features/Campaigns/CampaignNotice',
    component: CampaignNotice,
    parameters: {
        docs: {
            description: {
                component: [
                    'The notice a campaign\'s Overview opens once for each visitor (Settings › Basics › Notice): Sneak, the campaign\'s name, the notice\'s title and Markdown text, and Got it. Got it, the close button, Escape or a click outside dismisses it, and the browser remembers that per campaign and notice text, so an edited notice shows again.',
                    'Scenarios: the Second Providence War notice, a title without text, and a notice for another campaign.',
                ].join('\n\n'),
            },
        },
    },
    argTypes: {
        slug: { control: 'text', description: 'The campaign; part of the key that remembers the dismissal.' },
        kicker: { control: 'text', description: 'The campaign\'s name, above the title.' },
        title: { control: 'text', description: 'The notice\'s title (`notice_title`).' },
        markdown: { control: 'text', description: 'The notice\'s text, Markdown (`notice_md`).' },
    },
    args: {
        slug: 'second-providence-war',
        kicker: 'Second Providence War',
        title: 'These pages are still in development',
        markdown: 'Our tribes are still building these pages, both the tools and the story behind them.\n\nCheck back for new features!',
    },
}

export const StillInDevelopment = {
    play: async ({ canvasElement }: Ctx) => {
        const content = dialog(canvasElement)
        await expect(content.querySelector('h3')?.textContent).toBe('These pages are still in development')
        await expect(content.querySelector('.campaign-notice__kicker')?.textContent).toBe('Second Providence War')
        await expect(content.querySelectorAll('.campaign-notice__text p')).toHaveLength(2)
        await expect(content.querySelector('img')?.getAttribute('src')).toBe('/images/sneak-coffee.png')
        await expect(Array.from(content.querySelectorAll('button')).some((button) => button.textContent?.includes('Got it'))).toBe(true)
        await expect(storage_key(canvasElement)).toMatch(/^campaign_notice:second-providence-war:/)
    },
}

export const TitleOnly = {
    args: { markdown: '' },
    play: async ({ canvasElement }: Ctx) => {
        await expect(dialog(canvasElement).querySelector('.campaign-notice__text')).toBeNull()
    },
}

export const AnotherCampaign = {
    args: { slug: 'amamake-defense', kicker: 'Amamake Defense' },
    play: async ({ canvasElement }: Ctx) => {
        // Each campaign remembers its own dismissal.
        await expect(storage_key(canvasElement)).toMatch(/^campaign_notice:amamake-defense:/)
    },
}
