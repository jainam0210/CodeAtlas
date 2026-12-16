import { execFileSync } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

import { expect, test } from '@playwright/test'

test('teardown preserves the caller-owned scratch directory', () => {
  const parent = mkdtempSync(path.join(tmpdir(), 'codeatlas-parent-test-'))
  const sentinel = path.join(parent, 'worker-data.txt')
  writeFileSync(sentinel, 'belongs to another worker')
  const teardown = pathToFileURL(path.join(import.meta.dirname, '../support/global-teardown.ts'))
  // Playwright workers already inherited the running suite's directory. A fresh process
  // exercises the production initializer and cleanup together with its own environment.
  const env: NodeJS.ProcessEnv = { ...process.env, CODEATLAS_E2E_ROOT: parent }
  delete env.CODEATLAS_E2E_RUN_DIR
  delete env.CODEATLAS_E2E_RUN_ID
  try {
    const child = execFileSync(process.execPath, ['--experimental-strip-types', '--input-type=module', '-e',
      `const teardown = await import(${JSON.stringify(teardown.href)}); teardown.default();
      console.log(process.env.CODEATLAS_E2E_RUN_DIR || process.env.CODEATLAS_E2E_ROOT)`,
    ], { env, encoding: 'utf8' }).trim()
    expect(existsSync(sentinel)).toBe(true)
    expect(child).not.toBe(parent)
    expect(path.dirname(child)).toBe(parent)
    expect(existsSync(child)).toBe(false)
  } finally {
    rmSync(parent, { recursive: true, force: true })
  }
})
