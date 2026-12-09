import { languageName, t, uiLanguage, uiLocale } from '../i18n'
/**
 * Grouped language <select> that respects the group field on each language
 * object returned by /api/feature1/languages.
 *
 * Groups:
 *   common   — Common languages for Sri Lankan classrooms (Sinhala, Tamil,
 *              Arabic, Hindi, Telugu), shown first in that order
 *   other    — Every other language, alphabetically sorted
 *
 * Falls back to a flat list when group information is absent (e.g. the
 * FALLBACK_LANGUAGES constant in HomeScreen that has no group field).
 *
 * Props:
 *   languages       array of language objects from the API
 *   value           controlled value
 *   onChange        change handler
 *   style           inline style for the <select>
 *   disabled        boolean
 *   includeAutoDetect  prepend an "Auto-detect" option (value="auto")
 *   format          "flag" (default) → "🇱🇰 Sinhala"
 *                   "code"           → "SI Sinhala"  (used in teacher views)
 */
export default function LanguageSelect({
  languages = [],
  value,
  onChange,
  style,
  disabled,
  includeAutoDetect,
  format = 'flag',
}) {
  const common = languages.filter(l => l.group === 'common')
  let other  = languages.filter(l => l.group === 'other')
  // In Sinhala or Tamil, list the other languages in that language's alphabetical order.
  if (uiLanguage() !== 'en') {
    other = [...other].sort((a, b) => languageName(a.code, a.name).localeCompare(languageName(b.code, b.name), uiLocale()))
  }
  const hasGroups = common.length > 0 || other.length > 0

  function label(l) {
    const name = languageName(l.code, l.name)
    if (format === 'code') return `${l.code.toUpperCase()} ${name}`
    return l.flag ? `${l.flag} ${name}` : name
  }

  return (
    <select value={value} onChange={onChange} style={style} disabled={disabled}>
      {includeAutoDetect && (
        <option value="auto">{t('Auto-detect')}</option>
      )}
      {hasGroups ? (
        <>
          {common.length > 0 && (
            <optgroup label={t('Common languages')}>
              {common.map(l => (
                <option key={l.code} value={l.code}>{label(l)}</option>
              ))}
            </optgroup>
          )}
          {other.length > 0 && (
            <optgroup label={t('All languages')}>
              {other.map(l => (
                <option key={l.code} value={l.code}>{label(l)}</option>
              ))}
            </optgroup>
          )}
        </>
      ) : (
        languages.map(l => (
          <option key={l.code} value={l.code}>{label(l)}</option>
        ))
      )}
    </select>
  )
}
