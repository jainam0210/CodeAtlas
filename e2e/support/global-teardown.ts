import { rmSync } from 'node:fs'

import { E2E_ROOT } from './env'

/** Remove the temporary fixture repository and CodeAtlas data directory. */
export default function globalTeardown() {
  rmSync(E2E_ROOT, { recursive: true, force: true })
}
