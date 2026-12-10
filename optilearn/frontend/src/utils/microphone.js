/**
 * Microphone checks shared by the Live Translator (student) and the Live Class
 * teacher panel, so both explain a failure the same way and none fails silently.
 *
 * Why a microphone can be unavailable in a browser:
 * - Plain http:// on a network address is not a secure context, so browsers hide
 *   navigator.mediaDevices. The fix is the HTTPS address (port 8443 by default,
 *   started by the desktop app); /api/network/status reports it when it is up.
 * - Some browsers have no getUserMedia at all, e.g. the built-in browser of
 *   a QR-scanner or social app. Chrome or Safari works.
 * - Android in-app WebViews often refuse microphone access without showing a
 *   prompt, which looks like "blocked" to the page.
 * - Another app may already be using the microphone (NotReadableError).
 */
import { t } from '../i18n'

/** 'insecure' when the page is plain http on a network address, 'unsupported' when the
 *  browser has no microphone API, or '' when getUserMedia can be tried. */
export function microphoneSupportIssue() {
  // isSecureContext is missing only in very old browsers, which also lack getUserMedia.
  if (window.isSecureContext === false) return 'insecure'
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function') {
    return window.isSecureContext ? 'unsupported' : 'insecure'
  }
  return ''
}

/** The secure address of this same page, or '' when the server has no HTTPS port running. */
export async function fetchSecurePageUrl() {
  try {
    const res = await fetch('/api/network/status', { cache: 'no-store' })
    if (!res.ok) return ''
    const data = await res.json()
    const port = Number(data?.https_port)
    if (!port) return ''
    const { hostname, pathname, search } = window.location
    return `https://${hostname}:${port}${pathname}${search}`
  } catch (_) {
    return ''
  }
}

/** Message for a page that needs the HTTPS address. Returns { text, url }. */
export function insecureMessage(url) {
  if (url) {
    return {
      text: t('The microphone works only on the secure address. Open the link below. If the browser shows a warning, tap "Advanced", then "Proceed". You may need to sign in again.'),
      url,
    }
  }
  return { text: t('The microphone works only on the secure (https) address. Ask your teacher for it.'), url: '' }
}

export function unsupportedMessage() {
  return { text: t('This browser cannot use the microphone. Open this page in Chrome or Safari.'), url: '' }
}

/** Message for a getUserMedia or audio-setup failure, by the error's name. */
export function microphoneErrorMessage(err) {
  switch (err?.name) {
    case 'NotAllowedError':
    case 'PermissionDeniedError':
    case 'SecurityError':
      return { text: t('Microphone access was blocked. Allow the microphone for this site in your browser settings. If no request appeared, open this page in Chrome or Safari.'), url: '' }
    case 'NotFoundError':
    case 'DevicesNotFoundError':
    case 'OverconstrainedError':
      return { text: t('No microphone was found on this device. Please connect a microphone, then continue.'), url: '' }
    case 'NotReadableError':
    case 'TrackStartError':
    case 'AbortError':
      return { text: t('Another app is using the microphone. Close it, then try again.'), url: '' }
    default:
      return { text: t('The microphone could not start. Please try again, or open this page in Chrome or Safari.'), url: '' }
  }
}

/**
 * getUserMedia that never leaves the page silent: some in-app browsers neither prompt
 * nor answer. After waitHintMs, onSlow() runs so the page can explain what to do;
 * the request itself is not cancelled, so a late "Allow" still works.
 */
export async function requestMicrophone({ onSlow, waitHintMs = 8000 } = {}) {
  const timer = onSlow ? setTimeout(onSlow, waitHintMs) : null
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: true })
  } finally {
    if (timer) clearTimeout(timer)
  }
}

export function waitingForPermissionMessage() {
  return { text: t('Waiting for microphone permission. If no request appeared, open this page in Chrome or Safari.'), url: '' }
}
