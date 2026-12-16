import { rmSync } from 'node:fs'

import { E2E_OWNER, E2E_ROOT, ownsRunDirectory } from './env.ts'

/** Remove the temporary fixture repository and CodeAtlas data directory. */
export default function globalTeardown() {
  if (ownsRunDirectory(E2E_ROOT, E2E_OWNER)) rmSync(E2E_ROOT, { recursive: true, force: true })
}
