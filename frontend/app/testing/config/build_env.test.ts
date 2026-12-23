import { mkdtempSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

import { load_build_env } from './build_env'

function env_file(text: string) {
	const path = join(mkdtempSync(join(tmpdir(), 'build-env-')), '.env.BUILDONLY')
	writeFileSync(path, text)
	return path
}

describe('load_build_env', () => {
	it('sets each NAME=value line, quotes kept as export $(cat) keeps them', () => {
		const env = load_build_env(env_file('API_URL="DUMMY-VALUE"\nICONS_BUG=1\n\n# a note\n'), {})
		expect(env).toEqual({ API_URL: '"DUMMY-VALUE"', ICONS_BUG: '1' })
	})

	it('overrides a value already set, as the npm scripts do', () => {
		const env = load_build_env(env_file('API_URL=from-file\n'), { API_URL: 'from-shell', OTHER: 'kept' })
		expect(env).toEqual({ API_URL: 'from-file', OTHER: 'kept' })
	})

	it('loads the repository file vitest.config.ts uses', () => {
		const env = load_build_env(join(process.cwd(), '.env.BUILDONLY'), {})
		expect(env.API_URL).toBeDefined()
	})
})
