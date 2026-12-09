import { useEffect, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import { t } from '../i18n'

// In-app replacements for window.alert and window.confirm.
// The browser's own boxes are titled with the page address ("localhost:8000 says"),
// which looks broken in the desktop app. These are titled "OptiLearn" instead.

let root = null

function getRoot() {
  if (!root) {
    const host = document.createElement('div')
    host.id = 'optilearn-dialog-root'
    document.body.appendChild(host)
    root = createRoot(host)
  }
  return root
}

function Dialog({ message, confirmLabel, cancelLabel, danger, onClose }) {
  const okRef = useRef(null)

  useEffect(() => {
    okRef.current?.focus()
    const onKey = (event) => {
      if (event.key === 'Escape') onClose(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div
      role="presentation"
      style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.45)', display: 'grid', placeItems: 'center', zIndex: 10000, padding: 16 }}
      onClick={() => onClose(false)}
    >
      <div
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="optilearn-dialog-title"
        aria-describedby="optilearn-dialog-message"
        style={{ background: 'var(--color-surface, var(--surface, #fff))', color: 'var(--text, inherit)', borderRadius: 16, padding: 18, maxWidth: 420, width: '100%', display: 'grid', gap: 12, boxShadow: '0 8px 32px rgba(0,0,0,0.22)' }}
        onClick={(event) => event.stopPropagation()}
      >
        <strong id="optilearn-dialog-title" style={{ fontSize: '1rem' }}>OptiLearn</strong>
        <p id="optilearn-dialog-message" style={{ margin: 0, fontSize: '0.95rem', lineHeight: 1.5, whiteSpace: 'pre-wrap' }}>
          {message}
        </p>
        <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 6 }}>
          {cancelLabel && (
            <button
              type="button"
              onClick={() => onClose(false)}
              style={{ background: 'transparent', color: 'var(--text, inherit)', border: '1px solid var(--border, #ccc)', borderRadius: 10, padding: '8px 14px', cursor: 'pointer' }}
            >
              {t(cancelLabel)}
            </button>
          )}
          <button
            ref={okRef}
            type="button"
            onClick={() => onClose(true)}
            style={{ background: danger ? '#d9534f' : '#2a8dbf', color: '#fff', border: 'none', borderRadius: 10, padding: '8px 14px', fontWeight: 700, cursor: 'pointer' }}
          >
            {t(confirmLabel)}
          </button>
        </div>
      </div>
    </div>
  )
}

function open(props) {
  return new Promise((resolve) => {
    const r = getRoot()
    const onClose = (result) => {
      r.render(null)
      resolve(result)
    }
    r.render(<Dialog {...props} onClose={onClose} />)
  })
}

/** Show a message with an OK button. Resolves when it is closed. */
export function showAlert(message) {
  return open({ message, confirmLabel: 'OK', cancelLabel: null }).then(() => undefined)
}

/** Ask a yes/no question. Resolves to true if the teacher confirms. */
export function showConfirm(message, { confirmLabel = 'OK', cancelLabel = 'Cancel', danger = false } = {}) {
  return open({ message, confirmLabel, cancelLabel, danger })
}
