import { randomBytes } from 'node:crypto'
import { mkdtempSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

/**
 * Shared settings for the real-backend project. The config file is loaded again in every
 * worker, so values are generated once and handed down through the environment.
 */
const prefix = 'codeatlas-e2e-'
const marker = '.codeatlas-e2e-owner'
const parent = realpathSync(process.env.CODEATLAS_E2E_ROOT ?? tmpdir())

export function ownsRunDirectory(directory: string, owner: string): boolean {
  if (!/^[a-f0-9]{48}$/.test(owner) || path.dirname(directory) !== parent
      || !path.basename(directory).startsWith(prefix)) return false
  try {
    return realpathSync(directory) === directory
      && readFileSync(path.join(directory, marker), 'utf8') === owner
  } catch {
    return false
  }
}

function loadRunDirectory() {
  const existingDir = process.env.CODEATLAS_E2E_RUN_DIR
  const existingOwner = process.env.CODEATLAS_E2E_RUN_ID
  if (existingDir && existingOwner && ownsRunDirectory(existingDir, existingOwner)) {
    return { directory: existingDir, owner: existingOwner }
  }
  const directory = mkdtempSync(path.join(parent, prefix))
  const owner = randomBytes(24).toString('hex')
  writeFileSync(path.join(directory, marker), owner, { flag: 'wx', mode: 0o600 })
  process.env.CODEATLAS_E2E_RUN_DIR = directory
  process.env.CODEATLAS_E2E_RUN_ID = owner
  return { directory, owner }
}

export const { directory: E2E_ROOT, owner: E2E_OWNER } = loadRunDirectory()
process.env.CODEATLAS_E2E_TOKEN ??= randomBytes(24).toString('base64url')
export const E2E_TOKEN = process.env.CODEATLAS_E2E_TOKEN
export const REAL_PORT = 8799
export const REAL_URL = `http://127.0.0.1:${REAL_PORT}`
/** The git copy of evals/fixtures/python that the real-backend test imports. */
export const PYTHON_FIXTURE = path.join(E2E_ROOT, 'python-fixture')
export const REPO_ROOT = path.resolve(import.meta.dirname, '..', '..')
