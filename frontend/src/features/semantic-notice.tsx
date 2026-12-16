import { formatNumber } from './common'
import type { SemanticIndexing } from './semantic-state'
import { Notice } from './ui'

const chunks = ({ done, total }: SemanticIndexing) => total ? `${formatNumber(done)} of ${formatNumber(total)} chunks` : 'starting'

export function SemanticIndexingNotice({ state, children }: { state: SemanticIndexing; children: string }) {
  return <Notice><output><strong>Semantic search is still indexing</strong> ({chunks(state)}). {children}</output></Notice>
}

export function SemanticIndexingStatus({ state }: { state: SemanticIndexing }) {
  return <span className="semantic-status" title="Every other feature is ready.">Semantic search indexing · {chunks(state)}</span>
}
