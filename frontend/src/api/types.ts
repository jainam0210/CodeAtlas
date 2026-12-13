/**
 * Convenience aliases over the generated OpenAPI types (schema.d.ts).
 * Everything here is derived from the generated file, so it cannot drift from the backend.
 */
import type { components, paths } from './schema'

export type Schemas = components['schemas']
export type Schema<K extends keyof Schemas> = Schemas[K]

export type Problem = Schemas['Problem']
export type RepoSummary = Schemas['RepoSummary']
export type RepoDetail = Schemas['RepoDetail']
export type Job = Schemas['Job']
export type GroundedAnswer = Schemas['GroundedAnswer']
export type Citation = Schemas['Citation']

/** Union of events streamed by GET /api/jobs/{job_id}/events. */
export type JobEvent =
  paths['/api/jobs/{job_id}/events']['get']['responses'][200]['content']['text/event-stream']

/** Union of events streamed by POST /api/repos/{repo_id}/ask. */
export type AskEvent =
  paths['/api/repos/{repo_id}/ask']['post']['responses'][200]['content']['text/event-stream']

/** JSON body of GET /api/repos/{repo_id}/export?format=json. */
export type ExportEnvelope =
  paths['/api/repos/{repo_id}/export']['get']['responses'][200]['content']['application/json']
