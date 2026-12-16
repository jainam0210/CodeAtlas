import { sourceColumn } from './common'
import { basicSetup } from 'codemirror'
import { HighlightStyle, syntaxHighlighting } from '@codemirror/language'
import { tags } from '@lezer/highlight'
import { Compartment, EditorState, StateEffect, StateField } from '@codemirror/state'
import { Decoration, EditorView, keymap } from '@codemirror/view'
import type { DecorationSet } from '@codemirror/view'
import { languages } from '@codemirror/language-data'
import { useEffect, useRef } from 'react'

import type { Schema } from '@/api/types'
import type { SourceLocation } from './common'

const setHighlight = StateEffect.define<{ start?: number; end?: number }>()
const highlighted = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(value, transaction) {
    for (const effect of transaction.effects) {
      if (!effect.is(setHighlight)) continue
      const start = effect.value.start
      if (start == null || start < 1 || start > transaction.state.doc.lines) return Decoration.none
      const end = Math.min(transaction.state.doc.lines, Math.max(start, effect.value.end ?? start))
      const markers = []
      for (let line = start; line <= end; line++) {
        markers.push(Decoration.line({ class: 'source-line-highlight' }).range(transaction.state.doc.line(line).from))
      }
      return Decoration.set(markers)
    }
    return value.map(transaction.changes)
  },
  provide: (field) => EditorView.decorations.from(field),
})

const syntax = HighlightStyle.define([
  { tag: [tags.keyword, tags.operatorKeyword], color: 'var(--syntax-keyword)' },
  { tag: [tags.string, tags.special(tags.string), tags.inserted], color: 'var(--syntax-string)' },
  { tag: [tags.number, tags.bool, tags.atom, tags.null], color: 'var(--syntax-literal)' },
  { tag: [tags.comment, tags.meta], color: 'var(--syntax-comment)', fontStyle: 'italic' },
  { tag: [tags.function(tags.variableName), tags.definition(tags.variableName), tags.tagName], color: 'var(--syntax-name)' },
  { tag: [tags.typeName, tags.className, tags.namespace, tags.attributeName], color: 'var(--syntax-type)' },
  { tag: [tags.regexp, tags.escape, tags.processingInstruction], color: 'var(--syntax-literal)' },
  { tag: [tags.heading, tags.strong], fontWeight: 'bold' },
  { tag: tags.emphasis, fontStyle: 'italic' },
])

const codeTheme = EditorView.theme({
  '&': { height: '100%', fontSize: '13px' },
  '.cm-scroller': { fontFamily: 'var(--font-mono)', lineHeight: '1.72' },
  '.cm-content': { padding: '14px 0', caretColor: 'var(--ink)' },
  '.cm-line': { padding: '0 12px' },
  '.cm-gutters': { background: 'var(--surface)', color: 'var(--quiet)', border: '0', minWidth: '52px' },
  '.cm-lineNumbers .cm-gutterElement': { paddingRight: '12px' },
  '.cm-activeLine, .cm-activeLineGutter': { background: 'var(--hover)' },
  '.cm-line.source-line-highlight': { background: 'var(--accent-soft)', boxShadow: 'inset 2px 0 var(--accent)' },
  '&.cm-focused': { outline: 'none' },
})

type EditorActions = { definition: (line: number, col: number) => void; references: (line: number, col: number) => void }

export default function CodeEditor({ file, location, actions, editorRef }: { file: Schema<'FileContent'>; location: SourceLocation; actions: EditorActions; editorRef: { current: EditorView | null } }) {
  const mount = useRef<HTMLDivElement>(null)
  const latest = useRef(actions)
  useEffect(() => { latest.current = actions }, [actions])
  useEffect(() => {
    if (!mount.current) return
    const language = new Compartment()
    function run(view: EditorView, action: keyof EditorActions) {
      const cursor = view.state.selection.main.head
      const line = view.state.doc.lineAt(cursor)
      latest.current[action](line.number, sourceColumn(line.text, cursor - line.from))
      return true
    }
    const view = new EditorView({
      parent: mount.current,
      state: EditorState.create({
        doc: file.text ?? "",
        extensions: [
          keymap.of([{ key: 'F12', run: (instance) => run(instance, 'definition') }, { key: 'Shift-F12', run: (instance) => run(instance, 'references') }]),
          basicSetup,
          codeTheme,
          syntaxHighlighting(syntax),
          highlighted,
          EditorState.readOnly.of(true),
          EditorView.contentAttributes.of({ 'aria-label': 'Source code' }),
          EditorView.editorAttributes.of({ 'aria-label': file.path }),
          language.of([]),
          EditorView.domEventHandlers({
            click(event, instance) {
              if (!(event.metaKey || event.ctrlKey)) return false
              const position = instance.posAtCoords({ x: event.clientX, y: event.clientY })
              if (position == null) return false
              const line = instance.state.doc.lineAt(position)
              latest.current.definition(line.number, sourceColumn(line.text, position - line.from))
              return true
            },
          }),
        ],
      }),
    })
    editorRef.current = view
    const syntaxLanguage = languages.find((item) => item.name.toLowerCase() === file.language?.toLowerCase()) ??
      languages.find((item) => item.extensions?.includes(file.path.split('.').at(-1) ?? ''))
    let disposed = false
    void syntaxLanguage?.load().then((support) => {
      if (!disposed) view.dispatch({ effects: language.reconfigure(support) })
    }).catch(() => { /* Source remains readable when a language chunk is unavailable. */ })
    return () => { disposed = true; editorRef.current = null; view.destroy() }
  }, [file.path, file.text, file.language, editorRef])

  const { start, end, path } = location
  useEffect(() => {
    const view = editorRef.current
    if (!view || view.dom.getAttribute("aria-label") !== path) return
    const line = start != null && start >= 1 && start <= view.state.doc.lines ? view.state.doc.line(start) : null
    view.dispatch({ effects: [setHighlight.of({ start, end }), ...(line ? [EditorView.scrollIntoView(line.from, { y: 'center' })] : [])], ...(line ? { selection: { anchor: line.from } } : {}) })
  }, [editorRef, path, start, end])

  return <div className="code-editor" ref={mount} />
}

