/**
 * The Alpine state of the deployment bar (components/blocks/DeploymentBanner.astro).
 *
 * The bar is fixed to the foot of the screen, so it docks above every other bar
 * pinned there instead of covering it (#3405): the phone action bar
 * (PageHeader's .subheader-bar, fixed up to 1279px), the ranking and news reels
 * (.bottom-bar, on the orders, freight contracts and market pages) and the
 * freight quote's phone dock. Its lift is the highest top edge among them.
 *
 * It then publishes its own top edge as --bottom-bar-height, so a sticky
 * SaveBar sits above it (as it does above the Enlist bar), and sizes a spacer
 * at the end of the page so the last row scrolls clear of it. ClientRouter
 * resets the <html> attributes on every navigation, which drops the published
 * value, so it publishes again after each swap, and after each htmx swap,
 * which can bring a reel in.
 */

/** Bars fixed to the foot of the screen that the deployment bar stacks above. */
export const DEPLOYMENT_BANNER_BOTTOM_BARS = '.subheader-bar, .bottom-bar, .freight-summary__dock'

/** Where Hide remembers the deployment it hid. */
export const DEPLOYMENT_BANNER_HIDDEN_KEY = 'deployment_banner_hidden'

/**
 * `signature` changes whenever a deployment or its campaign does, so Hide
 * lasts until then.
 */
export function deployment_banner_alpine_state(signature: string): string {
    const bars = JSON.stringify(DEPLOYMENT_BANNER_BOTTOM_BARS)
    const key = JSON.stringify(DEPLOYMENT_BANNER_HIDDEN_KEY)

    return `{
        open: false,
        published: '',
        place: null,
        observer: null,
        init() {
            let hidden = null
            try { hidden = localStorage.getItem(${key}) } catch (e) {}
            this.open = hidden !== ${JSON.stringify(signature)}
            this.place = () => this.publish()
            this.$nextTick(this.place)
            this.observer = new ResizeObserver(this.place)
            this.observer.observe(this.$refs.dock)
            /* Measured again once it has risen into place (an observer misses the transform). */
            this.$refs.dock.addEventListener('animationend', this.place)
            window.addEventListener('resize', this.place)
            document.addEventListener('astro:after-swap', this.place)
            document.addEventListener('htmx:afterSettle', this.place)
        },
        publish() {
            if (!this.open || !this.$refs.dock) return this.clear()
            this.$refs.dock.style.setProperty('--dock-lift', this.lift() + 'px')
            this.published = Math.ceil(window.innerHeight - this.$refs.dock.getBoundingClientRect().top) + 'px'
            document.documentElement.style.setProperty('--bottom-bar-height', this.published)
        },
        /* The highest resting top edge (from the foot of the screen) of the other bars fixed to the foot of the screen; watched so a bar that grows (More on the phone action bar) lifts the dock with it. */
        lift() {
            let lift = 0
            for (const bar of document.querySelectorAll(${bars})) {
                if (bar.closest('.deployment-banner')) continue
                const style = getComputedStyle(bar)
                if (style.position !== 'fixed' || style.display === 'none') continue
                /* From the layout, not getBoundingClientRect: a reel slides in with a transform, which no observer reports. */
                const top_edge = (parseFloat(style.bottom) || 0) + bar.offsetHeight
                if (top_edge <= 0) continue
                this.observer?.observe(bar)
                lift = Math.max(lift, Math.ceil(top_edge))
            }
            return lift
        },
        clear() {
            const root = document.documentElement.style
            if (this.published && root.getPropertyValue('--bottom-bar-height') === this.published) root.removeProperty('--bottom-bar-height')
            this.published = ''
        },
        hide() {
            this.open = false
            this.clear()
            try { localStorage.setItem(${key}, ${JSON.stringify(signature)}) } catch (e) {}
        },
        destroy() {
            this.observer?.disconnect()
            window.removeEventListener('resize', this.place)
            document.removeEventListener('astro:after-swap', this.place)
            document.removeEventListener('htmx:afterSettle', this.place)
            this.clear()
        },
    }`
}
