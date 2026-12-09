/*
 * Interface language: English, Sinhala or Tamil.
 *
 * Text is written in English in the code and wrapped in t():
 *   t('Sign in')                      -> 'පිවිසෙන්න' when Sinhala is chosen
 *   t('Hello, {name}', { name })      -> placeholders are filled after translating
 * The Sinhala and Tamil text lives in si.json and ta.json, keyed by the English, and is
 * loaded only when that language is chosen. Anything missing falls back to English.
 * cldr.si.json and cldr.ta.json add language and weekday names from Unicode CLDR
 * (scripts/ui_translations.py languages), because browsers cannot be relied on for them.
 *
 * t() can be called anywhere, including outside components. The provider re-renders the
 * app when the language changes; a component that keeps translated text in useMemo or
 * state must list the language as a dependency (useUiLanguage().language).
 */
import { createContext, Fragment, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'

export const UI_LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'si', label: 'සිංහල' },
  { code: 'ta', label: 'தமிழ்' },
]

const STORAGE_KEY = 'optilearn-ui-language'
// Set once someone picks a language with the switch; until then a student's own
// language (Sinhala or Tamil) is used when they sign in.
const CHOSEN_KEY = 'optilearn-ui-language-chosen'

const loaders = {
  si: () => Promise.all([import('./si.json'), import('./cldr.si.json')]),
  ta: () => Promise.all([import('./ta.json'), import('./cldr.ta.json')]),
}

let currentLanguage = 'en'
let currentDictionary = {}
let currentCldr = null // { languages: {code: name}, weekdays: [...], weekdaysShort: [...] }

function fill(text, vars) {
  if (!vars) return text
  return text.replace(/\{(\w+)\}/g, (match, name) => (name in vars && vars[name] != null ? String(vars[name]) : match))
}

/** Translate English UI text into the current interface language. */
export function t(text, vars) {
  if (typeof text !== 'string') return text
  const translated = currentLanguage === 'en' ? text : currentDictionary[text] || text
  return fill(translated, vars)
}

/**
 * Translate a sentence that contains elements, such as a bold word:
 *   tj("Your teacher's words will appear in {language}", { language: <strong>{name}</strong> })
 * The translation decides where each element goes. Returns an array for JSX.
 */
export function tj(text, parts) {
  const translated = currentLanguage === 'en' ? text : currentDictionary[text] || text
  return translated.split(/(\{\w+\})/).filter(Boolean).map((piece, i) => {
    const name = /^\{(\w+)\}$/.exec(piece)?.[1]
    return name && parts && name in parts ? <Fragment key={i}>{parts[name]}</Fragment> : piece
  })
}

/**
 * Mark English text for translation without translating it yet: for lists defined once at
 * module level, which are translated with t() where they are shown.
 */
export function tk(text) {
  return text
}

/**
 * English, Sinhala or Tamil plural: t() of `one` when count is 1, otherwise of `other`.
 * Both forms take {count}. Sinhala and Tamil keep their own forms in the dictionaries.
 */
export function tn(count, one, other, vars) {
  return t(count === 1 ? one : other, { count, ...vars })
}

/** "Just now", "5 minutes ago", "2 days ago"... in the interface language. */
export function timeAgo(value) {
  if (!value) return '—'
  const diff = Date.now() - new Date(value).getTime()
  if (!(diff >= 60000)) return t('Just now')
  if (diff < 3600000) return tn(Math.floor(diff / 60000), '{count} minute ago', '{count} minutes ago')
  if (diff < 86400000) return tn(Math.floor(diff / 3600000), '{count} hour ago', '{count} hours ago')
  return tn(Math.floor(diff / 86400000), '{count} day ago', '{count} days ago')
}

const LEVELS = { beginner: tk('Beginner'), intermediate: tk('Intermediate'), advanced: tk('Advanced') }

/** A mastery level ('beginner', 'intermediate', 'advanced') in the interface language. */
export function levelLabel(level) {
  const key = LEVELS[String(level || '').toLowerCase()]
  return key ? t(key) : level
}

/** The current interface language code, for code outside React. */
export function uiLanguage() {
  return currentLanguage
}

/** Locale for dates and numbers: Sri Lankan Sinhala or Tamil, else the browser's own. */
export function uiLocale() {
  if (currentLanguage === 'si') return 'si-LK'
  if (currentLanguage === 'ta') return 'ta-LK'
  return undefined
}

// Month names come from si.json and ta.json, not from CLDR: CLDR's Sinhala months are the
// traditional ones (දුරුතු, නවම්, මැදින්...) rather than the ජනවාරි, පෙබරවාරි... schools use,
// and its Tamil ones are Indian spellings (பிப்ரவரி, அக்டோபர்) rather than Sri Lankan ones.
const MONTHS = [tk('January'), tk('February'), tk('March'), tk('April'), tk('May'), tk('June'), tk('July'),
  tk('August'), tk('September'), tk('October'), tk('November'), tk('December')]

/** Month name (0 = January) in the interface language. */
export function monthName(monthIndex) {
  if (currentLanguage !== 'en') return t(MONTHS[monthIndex])
  return new Date(2024, monthIndex, 1).toLocaleDateString('en-US', { month: 'long' })
}

/** Short weekday name (0 = Sunday) in the interface language. */
export function weekdayShort(dayIndex) {
  if (currentCldr) return currentCldr.weekdaysShort[dayIndex]
  // 7 January 2024 was a Sunday.
  return new Date(2024, 0, 7 + dayIndex).toLocaleDateString('en-US', { weekday: 'short' })
}

function weekdayFor(date, style) {
  return (style === 'long' ? currentCldr.weekdays : currentCldr.weekdaysShort)[date.getDay()]
}

const pad2 = (n) => String(n).padStart(2, '0')

// Sinhala dates follow the CLDR Sinhala patterns: "2026 ජනවාරි 5, සඳුදා", "ජනවාරි 5 සඳුදා",
// "2026 ජනවාරි 5, 14.07". Built here because desktop Chrome has no Sinhala locale data.
function formatSinhala(date, options) {
  const o = options || { year: 'numeric', month: 'numeric', day: 'numeric' }
  const day = []
  if (o.year) day.push(String(date.getFullYear()))
  if (o.month) day.push(o.month === 'numeric' || o.month === '2-digit' ? String(date.getMonth() + 1) : t(MONTHS[date.getMonth()]))
  if (o.day) day.push(String(date.getDate()))
  let text = day.join(' ')
  if (o.weekday) {
    const weekday = weekdayFor(date, o.weekday)
    text = !text ? weekday : o.year ? `${text}, ${weekday}` : `${text} ${weekday}`
  }
  if (o.hour) {
    const time = `${pad2(date.getHours())}.${pad2(date.getMinutes())}`
    text = text ? `${text}, ${time}` : time
  }
  return text
}

/**
 * Format a date (and time) for the interface language. options are Intl options, e.g.
 * { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' }. English keeps the
 * browser's own format, as before.
 */
export function formatDate(value, options) {
  const date = value instanceof Date ? value : new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  try {
    if (currentLanguage === 'si' && currentCldr) return formatSinhala(date, options)
    const parts = new Intl.DateTimeFormat(uiLocale(), options).formatToParts(date)
    if (!currentCldr) return parts.map((p) => p.value).join('')
    return parts
      .map((p) => {
        if (p.type === 'month' && !/^\d/.test(p.value)) return t(MONTHS[date.getMonth()])
        if (p.type === 'weekday') return weekdayFor(date, options?.weekday)
        return p.value
      })
      .join('')
  } catch {
    return date.toLocaleString()
  }
}

/**
 * A language's name in the interface language (Unicode CLDR, shipped in cldr.*.json).
 * English keeps the name the server sent.
 */
export function languageName(code, englishName) {
  if (!code || !currentCldr) return englishName || code
  return currentCldr.languages[String(code).toLowerCase()] || englishName || code
}

/**
 * Grade levels are stored as '7th', 'K' and 'Pre-K'; show them the way Sri Lankan
 * schools name them ("Grade 7", "7 ශ්‍රේණිය", "தரம் 7").
 */
export function gradeLabel(grade) {
  if (!grade) return grade
  const number = /^(\d+)(st|nd|rd|th)?$/i.exec(String(grade).trim())
  if (number) return t('Grade {n}', { n: number[1] })
  if (grade === 'K') return t('Kindergarten')
  if (grade === 'Pre-K') return t('Pre-school')
  return grade
}

function readStored() {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    return UI_LANGUAGES.some((l) => l.code === stored) ? stored : 'en'
  } catch {
    return 'en'
  }
}

async function loadLanguage(code) {
  if (code === 'en') return [{}, null]
  const modules = await loaders[code]()
  return modules.map((module) => module.default || module)
}

const I18nContext = createContext({ language: 'en', setLanguage: () => {}, adoptLanguage: () => {} })

export function I18nProvider({ children }) {
  const [language, setLanguageState] = useState('en')
  const [ready, setReady] = useState(() => readStored() === 'en')
  const applyId = useRef(0)

  const apply = useCallback(async (code) => {
    const id = ++applyId.current
    let dictionary = {}
    let cldr = null
    try {
      [dictionary, cldr] = await loadLanguage(code)
    } catch {
      code = 'en' // the chunk failed to load (offline and not cached): stay in English
    }
    if (id !== applyId.current) return
    currentLanguage = code
    currentDictionary = dictionary
    currentCldr = cldr
    document.documentElement.lang = code
    setLanguageState(code)
    setReady(true)
  }, [])

  useEffect(() => {
    const stored = readStored()
    if (stored !== 'en') apply(stored)
    else document.documentElement.lang = 'en'
  }, [apply])

  const setLanguage = useCallback((code) => {
    try {
      localStorage.setItem(STORAGE_KEY, code)
      localStorage.setItem(CHOSEN_KEY, '1')
    } catch { /* private mode: still switch for this visit */ }
    apply(code)
  }, [apply])

  // A student whose language is Sinhala or Tamil gets that interface on first sign-in,
  // unless someone on this device already chose one with the switch.
  const adoptLanguage = useCallback((code) => {
    if (!loaders[code]) return
    try {
      if (localStorage.getItem(CHOSEN_KEY)) return
      localStorage.setItem(STORAGE_KEY, code)
    } catch { /* ignore */ }
    if (code !== currentLanguage) apply(code)
  }, [apply])

  const value = useMemo(() => ({ language, setLanguage, adoptLanguage }), [language, setLanguage, adoptLanguage])

  // Wait for a saved Sinhala or Tamil choice to load, so the first screen is not English.
  if (!ready) return null
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

/** Re-render this component when the interface language changes; returns t. */
export function useT() {
  useContext(I18nContext)
  return t
}

export function useUiLanguage() {
  return useContext(I18nContext)
}
