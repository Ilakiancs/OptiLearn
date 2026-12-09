/*
 * English / සිංහල / தமிழ் switch for the interface language. Each name is written in its
 * own script, so anyone can find their language whatever is showing now.
 */
import { Translate } from '@phosphor-icons/react'
import { t, UI_LANGUAGES, useUiLanguage } from '../i18n'

export default function UiLanguageSwitch({ style, compact = false }) {
  const { language, setLanguage } = useUiLanguage()
  return (
    <div
      role="group"
      aria-label={t('App language')}
      title={t('App language')}
      style={{
        display: 'inline-flex', alignItems: 'center', gap: 2, padding: 3,
        border: '1px solid var(--border)', borderRadius: 999, background: 'var(--surface)',
        ...style,
      }}
    >
      {!compact && <Translate size={16} weight="duotone" style={{ margin: '0 4px 0 6px', color: 'var(--text-muted)' }} aria-hidden="true" />}
      {UI_LANGUAGES.map(({ code, label }) => {
        const active = code === language
        return (
          <button
            key={code}
            type="button"
            lang={code}
            aria-pressed={active}
            onClick={() => setLanguage(code)}
            style={{
              minHeight: 32, padding: compact ? '0 9px' : '0 12px', border: 'none', borderRadius: 999,
              background: active ? '#2a8dbf' : 'transparent',
              color: active ? '#fff' : 'var(--text)',
              fontWeight: active ? 700 : 500, fontSize: '0.85rem', cursor: 'pointer', whiteSpace: 'nowrap',
            }}
          >
            {label}
          </button>
        )
      })}
    </div>
  )
}
