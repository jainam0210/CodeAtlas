/**
 * MSW fixture data: one coherent, fictional repository ("taskboard", a FastAPI backend
 * plus a TypeScript web client). All responses are derived from these tables so ids,
 * paths and line numbers agree across endpoints. Fixture data only; never shown as real.
 */
import type { Schema } from '@/api/types'

export const REPO_ID = 'taskboard-3f9a1c2e'
export const LOCAL_REPO_ID = 'notes-cli-7b20d4aa'
export const COMMIT = '9c41e7b2d5a8f03c6e1b74d2a9f5c8e0b3d61a47'
export const SHORT_COMMIT = COMMIT.slice(0, 7)
export const NOW = '2026-12-13T10:15:00Z'
export const EARLIER = '2026-12-13T10:12:41Z'

export interface FixtureFile {
  id: number
  path: string
  language: string | null
  tier: Schema<'Tier'>
  size: number
  loc: number
  isTest?: boolean
  isConfig?: boolean
  isSecretLike?: boolean
  parseStatus: Schema<'ParseStatus'>
  skipReason?: string
  text: string | null
}

const MAIN_PY = `"""Application entry point for the taskboard API."""

from fastapi import FastAPI

from taskboard.api.routes import router
from taskboard.db.session import init_db


def create_app() -> FastAPI:
    """Build the FastAPI application and mount the task routes."""
    app = FastAPI(title="taskboard")
    app.include_router(router, prefix="/api")

    @app.on_event("startup")
    def _startup() -> None:
        init_db()

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, port=8000)
`

const ROUTES_PY = `"""HTTP routes for tasks."""

from fastapi import APIRouter, Depends, HTTPException

from taskboard.db.session import get_session
from taskboard.services.tasks import TaskCreate, TaskService

router = APIRouter()


@router.get("/tasks")
def list_tasks(session=Depends(get_session)) -> list[dict]:
    """Return all tasks, newest first."""
    service = TaskService(session)
    return [t.to_dict() for t in service.list_tasks()]


@router.post("/tasks", status_code=201)
def create_task(body: TaskCreate, session=Depends(get_session)) -> dict:
    """Create a task from the request body."""
    service = TaskService(session)
    task = service.create_task(body)
    return task.to_dict()


@router.get("/tasks/{task_id}")
def get_task(task_id: int, session=Depends(get_session)) -> dict:
    """Return one task or 404."""
    service = TaskService(session)
    task = service.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return task.to_dict()
`

const SERVICE_PY = `"""Task business logic."""

from dataclasses import dataclass

from taskboard.db.models import Task


@dataclass
class TaskCreate:
    title: str
    done: bool = False


class TaskService:
    def __init__(self, session) -> None:
        self.session = session

    def list_tasks(self) -> list[Task]:
        """All tasks ordered by creation time, newest first."""
        return (
            self.session.query(Task)
            .order_by(Task.created_at.desc())
            .all()
        )

    def create_task(self, data: TaskCreate) -> Task:
        """Validate and persist a new task."""
        title = data.title.strip()
        if not title:
            raise ValueError("title must not be empty")
        task = Task(title=title, done=data.done)
        self.session.add(task)
        self.session.commit()
        return task

    def get_task(self, task_id: int) -> Task | None:
        return self.session.get(Task, task_id)
`

const MODELS_PY = `"""SQLAlchemy models."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "done": self.done}
`

const SESSION_PY = `"""Database engine and session helpers."""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from taskboard.db.models import Base

engine = create_engine("sqlite:///taskboard.db")
SessionLocal = sessionmaker(bind=engine)


def get_session():
    """FastAPI dependency yielding a session per request."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def init_db() -> None:
    Base.metadata.create_all(engine)
`

const TEST_PY = `from taskboard.services.tasks import TaskCreate, TaskService


def test_create_task(session):
    service = TaskService(session)
    task = service.create_task(TaskCreate(title="  write docs "))
    assert task.title == "write docs"


def test_empty_title_rejected(session):
    service = TaskService(session)
    try:
        service.create_task(TaskCreate(title="   "))
    except ValueError:
        return
    raise AssertionError("expected ValueError")
`

const API_TS = `export interface Task {
  id: number
  title: string
  done: boolean
}

export async function fetchTasks(): Promise<Task[]> {
  const res = await fetch('/api/tasks')
  if (!res.ok) throw new Error(\`HTTP \${res.status}\`)
  return res.json()
}

export async function createTask(title: string): Promise<Task> {
  const res = await fetch('/api/tasks', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  })
  if (!res.ok) throw new Error(\`HTTP \${res.status}\`)
  return res.json()
}
`

const APP_TSX = `import { useEffect, useState } from 'react'

import { createTask, fetchTasks, type Task } from './api'

export function App() {
  const [tasks, setTasks] = useState<Task[]>([])

  useEffect(() => {
    fetchTasks().then(setTasks)
  }, [])

  async function add(title: string) {
    const task = await createTask(title)
    setTasks((prev) => [task, ...prev])
  }

  return <TaskList tasks={tasks} onAdd={add} />
}
`

const README = `# taskboard

A tiny task tracker: a FastAPI backend with SQLite storage and a React web client.

## Run

    pip install -e backend
    uvicorn taskboard.main:app --reload
    cd web && npm install && npm run dev

<script>alert("README HTML must render as text")</script>
`

const PYPROJECT = `[project]
name = "taskboard"
version = "0.3.0"
dependencies = ["fastapi>=0.110", "sqlalchemy>=2.0", "uvicorn>=0.29"]

[project.optional-dependencies]
test = ["pytest>=8"]

[project.scripts]
taskboard = "taskboard.main:app"
`

const PACKAGE_JSON = `{
  "name": "taskboard-web",
  "private": true,
  "scripts": { "dev": "vite", "build": "tsc -b && vite build", "test": "vitest" },
  "dependencies": { "react": "^19.0.0", "react-dom": "^19.0.0" },
  "devDependencies": { "typescript": "^5.6.0", "vite": "^6.0.0" }
}
`

function loc(text: string): number {
  return text.split('\n').filter((l) => l.trim() !== '').length
}

function file(
  id: number,
  path: string,
  language: string | null,
  tier: Schema<'Tier'>,
  text: string,
  extra: Partial<FixtureFile> = {},
): FixtureFile {
  return {
    id,
    path,
    language,
    tier,
    size: new TextEncoder().encode(text).length,
    loc: loc(text),
    parseStatus: 'ok',
    text,
    ...extra,
  }
}

export const FILES: FixtureFile[] = [
  file(1, 'backend/taskboard/main.py', 'python', 'deep', MAIN_PY),
  file(2, 'backend/taskboard/api/routes.py', 'python', 'deep', ROUTES_PY),
  file(3, 'backend/taskboard/services/tasks.py', 'python', 'deep', SERVICE_PY),
  file(4, 'backend/taskboard/db/models.py', 'python', 'deep', MODELS_PY),
  file(5, 'backend/taskboard/db/session.py', 'python', 'deep', SESSION_PY),
  file(6, 'backend/tests/test_tasks.py', 'python', 'deep', TEST_PY, { isTest: true }),
  file(7, 'web/src/api.ts', 'typescript', 'deep', API_TS),
  file(8, 'web/src/App.tsx', 'tsx', 'deep', APP_TSX),
  file(9, 'backend/pyproject.toml', 'toml', 'basic', PYPROJECT, { isConfig: true }),
  file(10, 'README.md', 'markdown', 'basic', README),
  file(11, 'web/package.json', 'json', 'basic', PACKAGE_JSON, { isConfig: true }),
  {
    id: 12,
    path: 'backend/.env',
    language: null,
    tier: 'basic',
    size: 64,
    loc: 2,
    isSecretLike: true,
    parseStatus: 'skipped',
    skipReason: 'secret-like file: content is never shown or sent to AI',
    text: null,
  },
]

export interface FixtureSymbol {
  id: number
  fileId: number
  name: string
  qualifiedName: string
  kind: Schema<'SymbolKind'>
  parentId: number | null
  start: number
  end: number
  signature: string | null
  docstring: string | null
  decorators?: string[]
  exported: boolean
  pagerank: number
}

export const SYMBOLS: FixtureSymbol[] = [
  { id: 1, fileId: 1, name: 'create_app', qualifiedName: 'taskboard.main.create_app', kind: 'function', parentId: null, start: 9, end: 19, signature: 'def create_app() -> FastAPI', docstring: 'Build the FastAPI application and mount the task routes.', exported: true, pagerank: 0.081 },
  { id: 2, fileId: 2, name: 'list_tasks', qualifiedName: 'taskboard.api.routes.list_tasks', kind: 'function', parentId: null, start: 11, end: 15, signature: 'def list_tasks(session=Depends(get_session)) -> list[dict]', docstring: 'Return all tasks, newest first.', decorators: ['router.get("/tasks")'], exported: true, pagerank: 0.064 },
  { id: 3, fileId: 2, name: 'create_task', qualifiedName: 'taskboard.api.routes.create_task', kind: 'function', parentId: null, start: 18, end: 23, signature: 'def create_task(body: TaskCreate, session=Depends(get_session)) -> dict', docstring: 'Create a task from the request body.', decorators: ['router.post("/tasks", status_code=201)'], exported: true, pagerank: 0.061 },
  { id: 4, fileId: 2, name: 'get_task', qualifiedName: 'taskboard.api.routes.get_task', kind: 'function', parentId: null, start: 26, end: 33, signature: 'def get_task(task_id: int, session=Depends(get_session)) -> dict', docstring: 'Return one task or 404.', decorators: ['router.get("/tasks/{task_id}")'], exported: true, pagerank: 0.058 },
  { id: 5, fileId: 3, name: 'TaskCreate', qualifiedName: 'taskboard.services.tasks.TaskCreate', kind: 'class', parentId: null, start: 8, end: 11, signature: 'class TaskCreate', docstring: null, decorators: ['dataclass'], exported: true, pagerank: 0.072 },
  { id: 6, fileId: 3, name: 'TaskService', qualifiedName: 'taskboard.services.tasks.TaskService', kind: 'class', parentId: null, start: 14, end: 37, signature: 'class TaskService', docstring: null, exported: true, pagerank: 0.118 },
  { id: 7, fileId: 3, name: 'list_tasks', qualifiedName: 'taskboard.services.tasks.TaskService.list_tasks', kind: 'method', parentId: 6, start: 18, end: 24, signature: 'def list_tasks(self) -> list[Task]', docstring: 'All tasks ordered by creation time, newest first.', exported: true, pagerank: 0.052 },
  { id: 8, fileId: 3, name: 'create_task', qualifiedName: 'taskboard.services.tasks.TaskService.create_task', kind: 'method', parentId: 6, start: 26, end: 34, signature: 'def create_task(self, data: TaskCreate) -> Task', docstring: 'Validate and persist a new task.', exported: true, pagerank: 0.067 },
  { id: 9, fileId: 3, name: 'get_task', qualifiedName: 'taskboard.services.tasks.TaskService.get_task', kind: 'method', parentId: 6, start: 36, end: 37, signature: 'def get_task(self, task_id: int) -> Task | None', docstring: null, exported: true, pagerank: 0.049 },
  { id: 10, fileId: 4, name: 'Task', qualifiedName: 'taskboard.db.models.Task', kind: 'class', parentId: null, start: 13, end: 22, signature: 'class Task(Base)', docstring: null, exported: true, pagerank: 0.131 },
  { id: 11, fileId: 5, name: 'get_session', qualifiedName: 'taskboard.db.session.get_session', kind: 'function', parentId: null, start: 12, end: 18, signature: 'def get_session()', docstring: 'FastAPI dependency yielding a session per request.', exported: true, pagerank: 0.094 },
  { id: 12, fileId: 5, name: 'init_db', qualifiedName: 'taskboard.db.session.init_db', kind: 'function', parentId: null, start: 21, end: 22, signature: 'def init_db() -> None', docstring: null, exported: true, pagerank: 0.044 },
  { id: 13, fileId: 6, name: 'test_create_task', qualifiedName: 'tests.test_tasks.test_create_task', kind: 'function', parentId: null, start: 4, end: 7, signature: 'def test_create_task(session)', docstring: null, exported: true, pagerank: 0.012 },
  { id: 14, fileId: 7, name: 'fetchTasks', qualifiedName: 'web/src/api.fetchTasks', kind: 'function', parentId: null, start: 7, end: 11, signature: 'export async function fetchTasks(): Promise<Task[]>', docstring: null, exported: true, pagerank: 0.038 },
  { id: 15, fileId: 7, name: 'createTask', qualifiedName: 'web/src/api.createTask', kind: 'function', parentId: null, start: 13, end: 21, signature: 'export async function createTask(title: string): Promise<Task>', docstring: null, exported: true, pagerank: 0.035 },
  { id: 16, fileId: 8, name: 'App', qualifiedName: 'web/src/App.App', kind: 'function', parentId: null, start: 5, end: 18, signature: 'export function App()', docstring: null, exported: true, pagerank: 0.029 },
  { id: 17, fileId: 4, name: 'Base', qualifiedName: 'taskboard.db.models.Base', kind: 'class', parentId: null, start: 9, end: 10, signature: 'class Base(DeclarativeBase)', docstring: null, exported: true, pagerank: 0.047 },
]

export interface FixtureEdge {
  id: number
  type: Schema<'EdgeType'>
  src: string
  dst: string | null
  dstName: string
  confidence: Schema<'Confidence'>
  originFileId: number
  line: number
}

/** Node ids use the API format: file:<id>, symbol:<id>, external:<id>. */
export const EDGES: FixtureEdge[] = [
  { id: 1, type: 'imports', src: 'file:1', dst: 'file:2', dstName: 'taskboard.api.routes', confidence: 'confirmed', originFileId: 1, line: 5 },
  { id: 2, type: 'imports', src: 'file:1', dst: 'file:5', dstName: 'taskboard.db.session', confidence: 'confirmed', originFileId: 1, line: 6 },
  { id: 3, type: 'imports', src: 'file:2', dst: 'file:5', dstName: 'taskboard.db.session', confidence: 'confirmed', originFileId: 2, line: 5 },
  { id: 4, type: 'imports', src: 'file:2', dst: 'file:3', dstName: 'taskboard.services.tasks', confidence: 'confirmed', originFileId: 2, line: 6 },
  { id: 5, type: 'imports', src: 'file:3', dst: 'file:4', dstName: 'taskboard.db.models', confidence: 'confirmed', originFileId: 3, line: 5 },
  { id: 6, type: 'imports', src: 'file:5', dst: 'file:4', dstName: 'taskboard.db.models', confidence: 'confirmed', originFileId: 5, line: 6 },
  { id: 7, type: 'imports', src: 'file:6', dst: 'file:3', dstName: 'taskboard.services.tasks', confidence: 'confirmed', originFileId: 6, line: 1 },
  { id: 8, type: 'imports', src: 'file:8', dst: 'file:7', dstName: './api', confidence: 'confirmed', originFileId: 8, line: 3 },
  { id: 9, type: 'imports', src: 'file:1', dst: 'external:1', dstName: 'fastapi', confidence: 'confirmed', originFileId: 1, line: 3 },
  { id: 10, type: 'imports', src: 'file:4', dst: 'external:2', dstName: 'sqlalchemy', confidence: 'confirmed', originFileId: 4, line: 5 },
  { id: 11, type: 'calls', src: 'symbol:2', dst: 'symbol:7', dstName: 'service.list_tasks', confidence: 'inferred', originFileId: 2, line: 15 },
  { id: 12, type: 'calls', src: 'symbol:3', dst: 'symbol:8', dstName: 'service.create_task', confidence: 'inferred', originFileId: 2, line: 22 },
  { id: 13, type: 'calls', src: 'symbol:4', dst: 'symbol:9', dstName: 'service.get_task', confidence: 'inferred', originFileId: 2, line: 30 },
  { id: 14, type: 'calls', src: 'symbol:2', dst: 'symbol:6', dstName: 'TaskService', confidence: 'confirmed', originFileId: 2, line: 14 },
  { id: 15, type: 'calls', src: 'symbol:8', dst: 'symbol:10', dstName: 'Task', confidence: 'confirmed', originFileId: 3, line: 31 },
  { id: 16, type: 'calls', src: 'symbol:1', dst: 'symbol:12', dstName: 'init_db', confidence: 'confirmed', originFileId: 1, line: 16 },
  { id: 17, type: 'calls', src: 'symbol:13', dst: 'symbol:8', dstName: 'service.create_task', confidence: 'inferred', originFileId: 6, line: 6 },
  { id: 18, type: 'calls', src: 'symbol:16', dst: 'symbol:14', dstName: 'fetchTasks', confidence: 'confirmed', originFileId: 8, line: 9 },
  { id: 19, type: 'calls', src: 'symbol:16', dst: 'symbol:15', dstName: 'createTask', confidence: 'confirmed', originFileId: 8, line: 13 },
  { id: 20, type: 'calls', src: 'symbol:16', dst: null, dstName: 'TaskList', confidence: 'unresolved', originFileId: 8, line: 17 },
  { id: 21, type: 'calls', src: 'symbol:7', dst: null, dstName: 'self.session.query', confidence: 'unresolved', originFileId: 3, line: 21 },
  { id: 22, type: 'inherits', src: 'symbol:10', dst: 'symbol:17', dstName: 'Base', confidence: 'confirmed', originFileId: 4, line: 13 },
  { id: 23, type: 'tests', src: 'file:6', dst: 'file:3', dstName: 'taskboard.services.tasks', confidence: 'inferred', originFileId: 6, line: 1 },
  { id: 24, type: 'routes_to', src: 'symbol:2', dst: 'symbol:2', dstName: 'GET /api/tasks', confidence: 'confirmed', originFileId: 2, line: 11 },
]

export const EXTERNALS = [
  { id: 1, name: 'fastapi', ecosystem: 'pypi' },
  { id: 2, name: 'sqlalchemy', ecosystem: 'pypi' },
  { id: 3, name: 'uvicorn', ecosystem: 'pypi' },
  { id: 4, name: 'react', ecosystem: 'npm' },
]

export const ENDPOINTS = [
  { id: 1, framework: 'fastapi', method: 'GET', path: '/api/tasks', handlerId: 2, fileId: 2, line: 11 },
  { id: 2, framework: 'fastapi', method: 'POST', path: '/api/tasks', handlerId: 3, fileId: 2, line: 18 },
  { id: 3, framework: 'fastapi', method: 'GET', path: '/api/tasks/{task_id}', handlerId: 4, fileId: 2, line: 26 },
]

export function fileById(id: number): FixtureFile {
  const f = FILES.find((x) => x.id === id)
  if (!f) throw new Error(`fixture file ${id} missing`)
  return f
}

export function fileByPath(path: string): FixtureFile | undefined {
  return FILES.find((x) => x.path === path)
}

export function symbolById(id: number): FixtureSymbol | undefined {
  return SYMBOLS.find((x) => x.id === id)
}

export function symbolRef(s: FixtureSymbol): Schema<'SymbolRef'> {
  return {
    id: s.id,
    name: s.name,
    qualified_name: s.qualifiedName,
    kind: s.kind,
    path: fileById(s.fileId).path,
    start_line: s.start,
    end_line: s.end,
  }
}

export function nodeLabel(id: string): string {
  const [kind, raw] = id.split(':') as [string, string]
  const n = Number(raw)
  if (kind === 'file') return fileById(n).path.split('/').pop() ?? raw
  if (kind === 'symbol') return symbolById(n)?.name ?? raw
  if (kind === 'external') return EXTERNALS.find((e) => e.id === n)?.name ?? raw
  return raw
}

export function nodePath(id: string): string | null {
  const [kind, raw] = id.split(':') as [string, string]
  const n = Number(raw)
  if (kind === 'file') return fileById(n).path
  if (kind === 'symbol') {
    const s = symbolById(n)
    return s ? fileById(s.fileId).path : null
  }
  return null
}

export function citation(
  id: string,
  path: string,
  start: number,
  end: number,
  symbol: string | null,
): Schema<'Citation'> {
  return { id, path, start_line: start, end_line: end, symbol, commit: SHORT_COMMIT }
}
