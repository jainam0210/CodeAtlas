import { execFileSync } from 'node:child_process'
import { cpSync, existsSync } from 'node:fs'
import path from 'node:path'

import { E2E_ROOT, PYTHON_FIXTURE, REPO_ROOT } from './env'

/** SPEC §5.2 sandbox flags; the fixture copy is data, so no hook or driver may run. */
const SANDBOX = [
  '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', '-c', 'core.symlinks=false',
  '-c', 'protocol.file.allow=never', '-c', 'protocol.ext.allow=never', '-c', 'submodule.recurse=false',
  '-c', 'core.sshCommand=false', '-c', 'diff.external=', '-c', 'init.defaultBranch=main', '-c', 'commit.gpgsign=false',
]

function git(args: string[], date: string) {
  execFileSync('git', [...SANDBOX, ...args], {
    cwd: PYTHON_FIXTURE,
    stdio: 'pipe',
    timeout: 60_000,
    env: {
      PATH: process.env.PATH ?? '',
      HOME: E2E_ROOT,
      GIT_CONFIG_GLOBAL: '/dev/null',
      GIT_CONFIG_NOSYSTEM: '1',
      GIT_TERMINAL_PROMPT: '0',
      GIT_AUTHOR_NAME: 'Fixture',
      GIT_AUTHOR_EMAIL: 'fixture@example.invalid',
      GIT_COMMITTER_NAME: 'Fixture',
      GIT_COMMITTER_EMAIL: 'fixture@example.invalid',
      GIT_AUTHOR_DATE: date,
      GIT_COMMITTER_DATE: date,
      LC_ALL: 'C',
    },
  })
}

/**
 * Copy evals/fixtures/python into a temporary git repository with two commits, so the
 * real-backend test can import it through the UI and see real Git history. Nothing in the
 * fixture is executed.
 */
export default function globalSetup() {
  if (existsSync(PYTHON_FIXTURE)) return
  cpSync(path.join(REPO_ROOT, 'evals', 'fixtures', 'python'), PYTHON_FIXTURE, { recursive: true })
  git(['init', '-q'], '2026-01-05T12:00:00Z')
  git(['add', '-A', '--', '.', ':!pkg/api.py'], '2026-01-05T12:00:00Z')
  git(['commit', '-q', '--no-verify', '-m', 'Add the package core'], '2026-01-05T12:00:00Z')
  git(['add', '-A'], '2026-01-12T12:00:00Z')
  git(['commit', '-q', '--no-verify', '-m', 'Add the public API module'], '2026-01-12T12:00:00Z')
}
