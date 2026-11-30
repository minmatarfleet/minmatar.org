// campaign_table(): see src/components/partials/CampaignTableAlpine.astro.
// A plain file (not an inline script) so the Storybook preview loads it too.
if (!window.campaign_table) {
    window.campaign_table = function (options) {
        const settings = options || {}
        return {
            q: '',
            filters: Object.assign({}, settings.filters || {}),
            chips: Object.assign({}, settings.chips || {}),
            sort: settings.sort || '',
            dir: settings.dir || 1,
            page: 1,
            page_size: String(settings.page_size || 15),
            total: 0,
            matched: 0,
            first: 0,
            last: 0,
            pages: 1,

            init() {
                const again = () => { this.page = 1; this.apply() }
                this.$watch('q', again)
                this.$watch('filters', again, { deep: true })
                this.$watch('chips', again, { deep: true })
                this.$watch('page_size', again)
                this.$nextTick(() => this.apply())
            },

            rows() {
                return Array.from(this.$root.querySelectorAll('[data-row]'))
            },

            filtered() {
                return this.q !== '' || Object.values(this.filters).some((value) => value) || Object.values(this.chips).some((on) => on)
            },

            clear() {
                this.q = ''
                Object.keys(this.filters).forEach((name) => { this.filters[name] = '' })
                Object.keys(this.chips).forEach((name) => { this.chips[name] = false })
            },

            sort_by(key) {
                this.dir = this.sort === key ? -this.dir : 1
                this.sort = key
                this.page = 1
                this.apply()
            },

            aria_sort(key) {
                return this.sort === key ? (this.dir > 0 ? 'ascending' : 'descending') : 'none'
            },

            go(page) {
                this.page = Math.min(Math.max(1, page), this.pages)
                this.apply()
            },

            page_numbers() {
                if (this.pages < 2) return []
                const shown = new Set([1, this.pages])
                for (let n = this.page - 2; n <= this.page + 2; n++) if (n >= 1 && n <= this.pages) shown.add(n)
                const sorted = Array.from(shown).sort((a, b) => a - b)
                const out = []
                sorted.forEach((n, index) => {
                    const previous = sorted[index - 1]
                    if (previous !== undefined && n - previous === 2) out.push({ key: 'p' + (n - 1), n: n - 1 })
                    else if (previous !== undefined && n - previous > 2) out.push({ key: 'gap' + n, gap: true })
                    out.push({ key: 'p' + n, n })
                })
                return out
            },

            apply() {
                const rows = this.rows()
                const query = this.q.trim().toLowerCase()
                const data = (row, prefix, name) => row.getAttribute(`data-${prefix}-${name}`) || ''
                const matches = rows.filter((row) =>
                    (!query || (row.dataset.search || '').includes(query))
                    && Object.entries(this.filters).every(([name, value]) => !value || data(row, 'f', name) === value)
                    && Object.entries(this.chips).every(([name, on]) => !on || data(row, 'c', name) === '1'))

                if (this.sort) {
                    const key = this.sort
                    const value = (row) => data(row, 's', key)
                    matches.sort((a, b) => {
                        const x = value(a), y = value(b)
                        // Empty values sort last whichever way round.
                        if (!x !== !y) return x ? -1 : 1
                        return x.localeCompare(y, undefined, { numeric: true }) * this.dir
                    })
                    matches.forEach((row) => row.parentNode.appendChild(row))
                }

                const size = this.page_size === 'all' ? Math.max(matches.length, 1) : parseInt(this.page_size)
                this.pages = Math.max(1, Math.ceil(matches.length / size))
                if (this.page > this.pages) this.page = this.pages
                const start = (this.page - 1) * size
                const visible = new Set(matches.slice(start, start + size))
                rows.forEach((row) => { row.style.display = visible.has(row) ? '' : 'none' })

                this.total = rows.length
                this.matched = matches.length
                this.first = matches.length ? start + 1 : 0
                this.last = Math.min(start + size, matches.length)
            },
        }
    }
}
