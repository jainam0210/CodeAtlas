import { useQuery } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { useState } from 'react'

import { api, unwrap } from '@/api/client'
import { repoParams } from './common'
import type { OpenSource } from './common'
import type { RepoAi } from './consent'
import { Answer, Citations, Markdown, Notice, Pending, RequestError, Section } from './ui'

const statusMessages = {
  not_requested: 'The server did not generate an interpretation. Try again.',
  no_consent: 'Grant AI consent for the active provider in repository Settings.',
  no_provider: 'Choose an AI provider and check its key configuration in Settings.',
  insufficient_evidence: 'The indexed source does not establish an interpretation.',
  quota_exhausted: 'The provider quota is exhausted. Try again after it resets or switch providers in Settings.',
  error: 'The provider could not generate an interpretation. Check the provider and model in Settings.',
} as const

export function Interpretation({ id, kind, groupDepth, ai, open }: { id: string; kind: 'overview' | 'architecture'; groupDepth?: number; ai: RepoAi; open: OpenSource }) {
  const [requested, setRequested] = useState(false)
  const response = useQuery({
    queryKey: ['data', id, kind, 'interpretation', ai.provider, ai.model, groupDepth],
    enabled: requested && ai.granted,
    queryFn: async ({ signal }) => {
      const path = repoParams(id)
      if (kind === 'overview') return unwrap(await api.GET('/api/repos/{repo_id}/overview', { params: { path, query: { ai: true } }, signal }))
      return unwrap(await api.GET('/api/repos/{repo_id}/architecture', { params: { path, query: { ai: true, group_depth: groupDepth } }, signal }))
    },
  })
  const result = requested && ai.granted ? response.data : undefined
  const interpretation = result?.ai
  const items = interpretation ? [interpretation.purpose, interpretation.architectural_style, ...interpretation.patterns].filter((item) => item != null) : []
  return <Section title="AI interpretation" action={<button className="btn" disabled={!ai.granted || response.isFetching || result?.ai_status === 'ready'} onClick={() => {
    if (requested) void response.refetch()
    else setRequested(true)
  }}><Sparkles size={15} />{result?.ai_status === 'ready' ? 'Generated' : requested && !response.isFetching ? 'Try again' : 'Generate'}</button>}>
    <p className="muted">{kind === 'architecture' ? 'Inferred interpretation of the repository architecture.' : 'Inferred interpretation based on the indexed source.'}</p>
    {ai.checking && <Pending label="Checking AI consent…" />}
    {!ai.granted && !ai.checking && <p className="muted">Enable AI consent in repository Settings to generate an interpretation.</p>}
    {requested && ai.granted && response.isFetching && <Pending label="Generating interpretation…" />}
    {requested && ai.granted && response.error && <RequestError error={response.error} />}
    {result && result.ai_status !== 'ready' && <Notice error={result.ai_status !== 'insufficient_evidence'}>{result.ai_error?.trim() || statusMessages[result.ai_status]}</Notice>}
    {items.map((item, index) => <div className="flow interpretation" key={index}><div className="actions"><strong>{item.title}</strong><span className="pill">{item.supported === false ? 'Unsupported' : item.confidence}</span></div><Markdown>{item.text}</Markdown><Citations items={item.citations} open={open} /></div>)}
    {!!interpretation?.not_enough_evidence.length && <Notice><strong>Insufficient evidence</strong><ul className="compact">{interpretation.not_enough_evidence.map((item) => <li key={item}>{item}</li>)}</ul></Notice>}
    {interpretation?.answer && <Answer answer={interpretation.answer} open={open} />}
  </Section>
}
