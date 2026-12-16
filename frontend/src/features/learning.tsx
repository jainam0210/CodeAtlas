import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, Check, ChevronRight, Eye, Sparkles } from 'lucide-react'
import { useState } from 'react'

import { api, unwrap } from '@/api/client'
import type { RepoDetail, Schema } from '@/api/types'
import { AiResult } from './ai'
import { PathEdges } from './graphs'
import { href } from './navigation'
import { Answer, Citations, Confidence, FileLink, Legend, Markdown, Notice, PageTitle, Pane, QueryState, RequestError, Section, SymbolLink } from './ui'
import { repoParams, words } from './common'
import type { InspectSymbol, OpenSource } from './common'

function useProgress(id: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (body: Schema<'ProgressRequest'>) => unwrap(await api.POST('/api/repos/{repo_id}/learning/progress', { params: { path: repoParams(id) }, body })),
    onSuccess: () => { void client.invalidateQueries({ queryKey: ['data', id, 'learning'] }) },
  })
}

function ProgressFeedback({ result, open }: { result: Schema<'ProgressResponse'>; open: OpenSource }) {
  return <output className="flow feedback"><strong>{result.correct == null ? words(result.status) : result.correct ? 'Correct' : 'Incorrect'}</strong>
    {result.explanation && <Markdown>{result.explanation}</Markdown>}
    {result.expected?.length ? <p className="muted">Expected: <code>{result.expected.join(', ')}</code></p> : null}
    <Citations items={result.evidence} open={open} />
  </output>
}

function LastOutcome({ progress }: { progress?: Schema<'ItemProgress'> }) {
  if (!progress) return null
  return <p className="muted">Last result: <strong>{words(progress.status)}</strong>{progress.score != null && <> · score {progress.score}</>} · <time dateTime={progress.updated_at}>{progress.updated_at.slice(0, 10)}</time></p>
}

function Quiz({ id, quiz, recorded, open }: { id: string; quiz: Schema<'QuizQuestion'>; recorded?: Schema<'ItemProgress'>; open: OpenSource }) {
  const [selected, setSelected] = useState<string[]>([])
  const progress = useProgress(id)
  return <form className="exercise flow" onSubmit={(event) => { event.preventDefault(); progress.mutate({ item_id: quiz.id, kind: 'quiz', answer: selected }) }}>
    <fieldset><legend>{quiz.question}</legend>
      <span className="pill">{quiz.origin === 'graph' ? 'Graph-derived' : 'AI question'}</span>
      {quiz.options.map((option) => <label className="check" key={option.id}><input type={quiz.multiple ? 'checkbox' : 'radio'} name={quiz.id} checked={selected.includes(option.id)} onChange={(event) => setSelected(quiz.multiple ? (event.target.checked ? [...selected, option.id] : selected.filter((value) => value !== option.id)) : [option.id])} />{option.text}</label>)}
    </fieldset>
    <button className="btn" disabled={selected.length === 0 || progress.isPending}>Check answer</button>
    {progress.error && <RequestError error={progress.error} />}
    {progress.data ? <ProgressFeedback result={progress.data} open={open} /> : <LastOutcome progress={recorded} />}
  </form>
}

function Exercise({ id, exercise, recorded, open }: { id: string; exercise: Schema<'Exercise'>; recorded?: Schema<'ItemProgress'>; open: OpenSource }) {
  const [text, setText] = useState('')
  const progress = useProgress(id)
  return <form className="exercise flow" onSubmit={(event) => {
    event.preventDefault()
    const answer = exercise.answer_format === 'nodes' || exercise.answer_format === 'path' ? text.split(',').map((value) => value.trim()).filter(Boolean) : [text.trim()]
    progress.mutate(exercise.deterministic_check ? { item_id: exercise.id, kind: 'exercise', answer } : { item_id: exercise.id, kind: 'exercise', status: 'completed', answer })
  }}>
    <label>{exercise.prompt}<input value={text} onChange={(event) => setText(event.target.value)} placeholder={exercise.answer_format === 'nodes' || exercise.answer_format === 'path' ? 'Comma-separated node IDs' : 'Your answer'} required /></label>
    {exercise.hint && <details><summary>Hint</summary><p>{exercise.hint}</p></details>}
    <button className="btn" disabled={!text.trim() || progress.isPending}>{exercise.deterministic_check ? 'Check exercise' : 'Record completion'}</button>
    {progress.error && <RequestError error={progress.error} />}
    {progress.data ? <ProgressFeedback result={progress.data} open={open} /> : <LastOutcome progress={recorded} />}
  </form>
}

function Stage({ id, stage, recorded, level, consent, open, inspect }: { id: string; stage: Schema<'Stage'>; recorded: Schema<'LearningResponse'>['item_progress']; level: Schema<'Level'>; consent: boolean; open: OpenSource; inspect: InspectSymbol }) {
  const progress = useProgress(id)
  const walkthrough = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/repos/{repo_id}/explain', { params: { path: repoParams(id) }, body: { stage_id: stage.id, level, use_cache: true } })),
  })
  return <div className="flow">
    <Section title={stage.title} action={<button className="btn" disabled={progress.isPending || stage.status === 'completed'} onClick={() => progress.mutate({ item_id: stage.id, kind: 'stage', status: 'completed' })}><Check size={16} />{stage.status === 'completed' ? 'Completed' : 'Mark completed'}</button>}>
      <ul className="compact">{stage.objectives.map((objective) => <li key={objective}>{objective}</li>)}</ul>
      {progress.error && <RequestError error={progress.error} />}
    </Section>
    {stage.reading_order.length > 0 && <Section title="Reading order"><ol className="rows">{[...stage.reading_order].sort((left, right) => left.order - right.order).map((item) => <li key={item.order}><span className="mono muted">{item.order}</span><div><FileLink path={item.path} open={open} /><small>{item.reason}</small></div></li>)}</ol></Section>}
    {stage.key_symbols.length > 0 && <Section title="Key symbols"><div className="actions">{stage.key_symbols.map((symbol) => <SymbolLink key={symbol.id} symbol={symbol} inspect={inspect} />)}</div></Section>}
    {stage.prerequisites.length > 0 && <Section title="Prerequisites">{stage.prerequisites.map((concept) => <details key={concept.name}><summary>{concept.name}{concept.general_knowledge && <span className="pill">General knowledge</span>}</summary><p>{concept.description}</p></details>)}</Section>}
    {stage.call_paths.length > 0 && <Section title="Static paths to trace"><Legend explain />{stage.call_paths.map((path, index) => <details key={index}><summary>Path {index + 1} · {path.length} edges · <Confidence value={path.confidence} /></summary><PathEdges edges={path.edges} open={open} inspect={inspect} /></details>)}</Section>}
    {stage.exercises.length > 0 && <Section title="Exercises">{stage.exercises.map((exercise) => <Exercise key={exercise.id} id={id} exercise={exercise} recorded={recorded[exercise.id]} open={open} />)}</Section>}
    {stage.quizzes.length > 0 && <Section title="Quizzes">{stage.quizzes.map((quiz) => <Quiz key={quiz.id} id={id} quiz={quiz} recorded={recorded[quiz.id]} open={open} />)}</Section>}
    <Section title="AI walkthrough" action={<button className="btn" disabled={!consent || walkthrough.isPending} onClick={() => walkthrough.mutate()}><Sparkles size={15} />{walkthrough.isPending ? 'Generating…' : stage.walkthrough_cached[level] ? 'Load walkthrough' : 'Generate walkthrough'}</button>}>
      {!consent && <p className="muted">Enable AI consent in repository Settings.</p>}
      {walkthrough.error && <RequestError error={walkthrough.error} />}
      {walkthrough.data && <AiResult result={walkthrough.data} open={open} />}
    </Section>
  </div>
}

export function Learn({ repo, consent, initialStage, open, inspect }: { repo: RepoDetail; consent: boolean; initialStage?: string; open: OpenSource; inspect: InspectSymbol }) {
  const [level, setLevel] = useState<Schema<'Level'>>('beginner')
  const [stage, setStage] = useState(initialStage ?? '')
  const [ai, setAi] = useState(false)
  const learning = useQuery({
    queryKey: ['data', repo.id, 'learning', level, ai && consent],
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/learning', { params: { path: repoParams(repo.id), query: { level, ai: ai && consent } }, signal })),
  })
  const data = learning.data
  const current = data?.stages.find((item) => item.id === stage || item.key === stage) ?? data?.stages[0]
  return <Pane><PageTitle title="Learn" detail="Work through source-backed stages and check your understanding.">
    <label className="inline-field">Level <select value={level} onChange={(event) => setLevel(event.target.value as Schema<'Level'>)}><option value="beginner">Beginner</option><option value="technical">Technical</option></select></label>
    <button className="btn" disabled={!consent || ai} onClick={() => setAi(true)}><Sparkles size={15} /> Include AI quizzes</button>
  </PageTitle>
    <QueryState query={learning}>{data && <>
      {ai && consent && data.ai_status !== 'ready' && <Notice>{data.ai_error ?? words(data.ai_status)}</Notice>}
      <div className="learn-progress"><span><BookOpen size={17} /> {data.completed_items} / {data.total_items} items completed</span><progress aria-label="Learning progress" value={data.completed_items} max={data.total_items || 1} /></div>
      <div className="learning-layout">
        <nav className="stage-list" aria-label="Learning stages">{data.stages.map((item) => <button key={item.id} aria-current={current?.id === item.id ? 'step' : undefined} className={current?.id === item.id ? 'active' : ''} onClick={() => setStage(item.id)}><span className="mono">{item.status === 'completed' ? <Check size={14} /> : String(item.order).padStart(2, '0')}</span>{item.title}<ChevronRight size={14} /></button>)}</nav>
        {current ? <Stage key={current.id + level} id={repo.id} stage={current} recorded={data.item_progress} level={level} consent={consent} open={open} inspect={inspect} /> : <p className="muted">No learning stages were returned.</p>}
      </div>
    </>}</QueryState>
  </Pane>
}

const categories: Schema<'InterviewCategory'>[] = ['motivation', 'architecture', 'technology_choices', 'data_structures', 'algorithms', 'database_design', 'api_design', 'concurrency', 'security', 'error_handling', 'testing', 'performance', 'scalability', 'tradeoffs', 'limitations', 'future_improvements']

function InterviewCard({ id, question, consent, open }: { id: string; question: Schema<'InterviewQuestion'>; consent: boolean; open: OpenSource }) {
  const [revealed, setRevealed] = useState(false)
  const [practice, setPractice] = useState(false)
  const [draft, setDraft] = useState('')
  const client = useQueryClient()
  const rating = useMutation({
    mutationFn: async (value: number) => unwrap(await api.POST('/api/repos/{repo_id}/interview/rating', { params: { path: repoParams(id) }, body: { question_id: question.id, rating: value } })),
    onSuccess: () => { void client.invalidateQueries({ queryKey: ['data', id, 'interview'] }) },
  })
  const grade = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/repos/{repo_id}/interview/grade', { params: { path: repoParams(id) }, body: { question_id: question.id, answer_text: draft.trim() } })),
  })
  const currentRating = rating.data?.rating ?? question.last_rating
  return <article className="interview-card flow">
    <span className="pill">{words(question.category)}</span>
    <h2>{question.question}</h2><p className="muted">{question.probing}</p>
    <div className="actions"><button className="btn" aria-expanded={revealed} onClick={() => setRevealed(!revealed)}><Eye size={15} />{revealed ? 'Hide answer' : 'Reveal answer'}</button><button className="btn" aria-expanded={practice} onClick={() => setPractice(!practice)}>Explain back</button></div>
    {revealed && <div className="flow">
      {!question.established && <Notice>Not established by the code.</Notice>}
      {question.answer ? <Answer answer={question.answer} open={open} /> : question.deterministic_answer && <Markdown>{question.deterministic_answer}</Markdown>}
      <Citations items={question.evidence} open={open} />
      {question.followups.length > 0 && <details><summary>Likely follow-ups</summary><ul className="compact">{question.followups.map((item) => <li key={item}>{item}</li>)}</ul></details>}
    </div>}
    <div className="actions rating-area"><span className="muted">Self-rating</span>{[1, 2, 3, 4, 5].map((value) => <button className={'btn' + (value === currentRating ? ' active' : '')} aria-label={'Rate ' + value + ' out of 5'} aria-pressed={value === currentRating} key={value} disabled={rating.isPending} onClick={() => rating.mutate(value)}>{value}</button>)}</div>
    {rating.error && <RequestError error={rating.error} />}
    {practice && <form className="flow explain-back" onSubmit={(event) => { event.preventDefault(); grade.mutate() }}>
      <label>Your answer<textarea value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Explain your answer and identify your evidence…" rows={4} maxLength={8000} required /></label>
      <button className="btn" disabled={!consent || !draft.trim() || grade.isPending}><Sparkles size={15} />{grade.isPending ? 'Grading…' : 'Grade with AI'}</button>
      {!consent && <p className="muted">Enable AI consent in repository Settings to grade an answer.</p>}
      {grade.error && <RequestError error={grade.error} />}
      {grade.data && <div className="flow">
        {grade.data.score != null && <strong>Score {grade.data.score}</strong>}
        {grade.data.rubric.map((item) => <div key={item.criterion}><strong>{item.criterion} · {item.met}</strong><p>{item.comment}</p><Citations items={item.citations} open={open} /></div>)}
        <AiResult result={grade.data} open={open} />
      </div>}
    </form>}
  </article>
}

export function Interview({ repo, consent, open }: { repo: RepoDetail; consent: boolean; open: OpenSource }) {
  const [category, setCategory] = useState<Schema<'InterviewCategory'> | ''>('')
  const [ai, setAi] = useState(false)
  const bank = useQuery({
    queryKey: ['data', repo.id, 'interview', category, ai && consent],
    queryFn: async ({ signal }) => unwrap(await api.GET('/api/repos/{repo_id}/interview', { params: { path: repoParams(repo.id), query: { category: category || undefined, ai: ai && consent } }, signal })),
  })
  return <Pane><PageTitle title="Interview" detail="Practice repository-specific questions and rate your confidence.">
    <button className="btn" disabled={!consent || ai} onClick={() => setAi(true)}><Sparkles size={15} /> Include AI answers</button>
  </PageTitle>
    <label className="inline-field">Category <select value={category} onChange={(event) => setCategory(event.target.value as typeof category)}><option value="">All categories</option>{categories.map((item) => <option key={item} value={item}>{words(item)}</option>)}</select></label>
    <QueryState query={bank}>{bank.data && <>
      {ai && consent && bank.data.ai_status !== 'ready' && <Notice>{bank.data.ai_error ?? words(bank.data.ai_status)}</Notice>}
      {bank.data.weak_areas.length > 0 && <Section title="Weak areas"><ul className="rows">{bank.data.weak_areas.map((area) => <li key={area.category}><div><strong>{words(area.category)}</strong><small>{area.average_rating.toFixed(1)} average across {area.ratings} ratings</small><div className="actions">{area.related_stages.map((stage) => <a className="text-link" key={stage} href={href({ repo: repo.id, page: 'learn', stage })}>{words(stage)}</a>)}</div>{area.related_files.map((path) => <FileLink key={path} path={path} open={open} />)}</div></li>)}</ul></Section>}
      {bank.data.questions.length > 0 ? bank.data.questions.map((question) => <InterviewCard id={repo.id} question={question} consent={consent} open={open} key={question.id} />) : <div className="empty"><p>No questions in this category.</p></div>}
    </>}</QueryState>
  </Pane>
}
