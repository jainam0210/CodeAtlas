/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "1" starts the MSW worker so the UI runs on fixture data (make dev-mock). */
  readonly VITE_USE_MOCKS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
