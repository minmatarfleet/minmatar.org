/**
 * A button beside the page's title that belongs to one tab (Add timer to
 * Timers): Alpine data for `x-show="shown"`, kept up with the page's hash tabs
 * by `x-on:section-tabs:change.window="follow($event.detail.tab)"`.
 */
export function tab_button(tab: string, tabs: readonly string[], hash_aliases: Record<string, string> = {}): string {
    // Tabs inside a tab send the same event, so only the page's own tabs count.
    return `{
        tabs: ${JSON.stringify(tabs)},
        aliases: ${JSON.stringify(hash_aliases)},
        shown: ${tabs[0] === tab},
        init() {
            const hash = window.location.hash.slice(1)
            const alias = Object.keys(this.aliases).find((prefix) => hash.startsWith(prefix))
            this.follow(this.tabs.includes(hash) || !alias ? hash : this.aliases[alias])
        },
        follow(tab) {
            if (!this.tabs.includes(tab)) return
            this.shown = tab === ${JSON.stringify(tab)}
            this.$nextTick(() => this.$dispatch('page-heading:buttons'))
        },
    }`
}
