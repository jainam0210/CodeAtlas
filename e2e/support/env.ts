import { randomBytes } from 'node:crypto'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

/**
 * Shared settings for the real-backend project. The config file is loaded again in every
 * worker, so values are generated once and handed down through the environment.
 */
process.env.CODEATLAS_E2E_ROOT ??= mkdtempSync(path.join(tmpdir(), 'codeatlas-e2e-'))
process.env.CODEATLAS_E2E_TOKEN ??= randomBytes(24).toString('base64url')

export const E2E_ROOT = process.env.CODEATLAS_E2E_ROOT
export const E2E_TOKEN = process.env.CODEATLAS_E2E_TOKEN
export const REAL_PORT = 8799
export const REAL_URL = `http://127.0.0.1:${REAL_PORT}`
/** The git copy of evals/fixtures/python that the real-backend test imports. */
export const PYTHON_FIXTURE = path.join(E2E_ROOT, 'python-fixture')
export const REPO_ROOT = path.resolve(import.meta.dirname, '..', '..')
