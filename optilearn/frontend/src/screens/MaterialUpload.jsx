import { useState, useRef, useCallback, useMemo } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { uploadMaterial, listMaterials } from '../api/client'
import { FileText } from '@phosphor-icons/react'
import SubjectComboInput from '../components/SubjectComboInput'
import Spinner from '../components/Spinner'
import { t, timeAgo, tk } from '../i18n'

const ALLOWED = ['.pdf', '.txt', '.png', '.jpg', '.jpeg', '.webp']
const ACCEPT = '.pdf,.txt,.png,.jpg,.jpeg,.webp,application/pdf,text/plain,image/png,image/jpeg,image/webp'

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1048576) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1048576).toFixed(1)} MB`
}

const relativeTime = timeAgo
const SUBJECT_REQUIRED = tk('Subject is required. Choose an existing subject or press Add to confirm a new one.')

export default function MaterialUpload({ embedded = false }) {
  const qc = useQueryClient()
  const fileInputRef = useRef(null)

  const [dragOver, setDragOver] = useState(false)
  const [selectedFile, setSelectedFile] = useState(null)
  const [title, setTitle] = useState('')
  const [subject, setSubject] = useState('')
  const [error, setError] = useState('')
  const [uploadProgress, setUploadProgress] = useState(null)
  const [materialSearch, setMaterialSearch] = useState('')

  const { data: materials, isLoading } = useQuery({
    queryKey: ['materials'],
    queryFn: listMaterials,
    refetchInterval: 15000,
  })

  const mutation = useMutation({
    mutationFn: uploadMaterial,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['materials'] })
      setSelectedFile(null)
      setTitle('')
      setSubject('')
      setError('')
      setUploadProgress(null)
    },
    onError: (err) => {
      setError(err.message)
      setUploadProgress(null)
    },
  })

  const filteredMaterials = useMemo(() => {
    const q = materialSearch.trim().toLowerCase()
    const rows = materials || []
    if (!q) return rows
    return rows.filter((material) => [
      material.title,
      material.subject,
      material.uploaded_by_username,
      material.uploaded_by_display_name,
      material.uploaded_by,
    ].some((value) => String(value || '').toLowerCase().includes(q)))
  }, [materials, materialSearch])

  function validateFile(file) {
    if (!file) return t('No file selected.')
    const ext = '.' + file.name.split('.').pop().toLowerCase()
    if (!ALLOWED.includes(ext)) return t('File type not supported. Allowed: {types}', { types: ALLOWED.join(', ') })
    if (file.size > 50 * 1024 * 1024) return t('File too large — max 50 MB.')
    return null
  }

  function handleFile(file) {
    const err = validateFile(file)
    if (err) { setError(err); return }
    setError('')
    setSelectedFile(file)
    if (!title) setTitle(file.name.replace(/\.[^.]+$/, '').replace(/[-_]/g, ' '))
  }

  const onDrop = useCallback((e) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files[0]
    if (file) handleFile(file)
  }, [title])

  function handleSubmit(e) {
    e.preventDefault()
    if (!selectedFile) { setError(t('Please select a file.')); return }
    if (!title.trim()) { setError(t('Title is required.')); return }
    if (!subject.trim()) { setError(t(SUBJECT_REQUIRED)); return }
    setError('')
    setUploadProgress(t('Uploading…'))
    mutation.mutate({ file: selectedFile, title: title.trim(), subject: subject.trim() || undefined })
  }

  const inputStyle = {
    width: '100%', padding: '10px 14px', borderRadius: 'var(--radius-md)',
    border: '1px solid var(--color-border)', background: 'var(--color-surface-2)',
    color: 'var(--color-text)', fontSize: '1rem', boxSizing: 'border-box',
  }
  const card = {
    background: 'var(--color-surface)', border: '1px solid var(--color-border)',
    borderRadius: 'var(--radius-lg)', padding: '20px 16px', marginBottom: 24,
  }
  const sectionHead = { fontSize: '1rem', fontWeight: 700, marginBottom: 16, marginTop: 0 }

  const content = (
    <>
      {!embedded && (
        <header style={{ padding: '14px 20px', borderBottom: '1px solid var(--color-border)', background: 'var(--color-surface)', display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ fontWeight: 700, fontSize: '1.05rem' }}>{t('Upload Teaching Materials')}</span>
        </header>
      )}

      <main style={{ maxWidth: embedded ? 1040 : 800, margin: '0 auto', padding: embedded ? 0 : '24px 16px', width: '100%', boxSizing: 'border-box' }}>
        {embedded && (
          <section style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 20 }}>
            <FileText size={24} weight="duotone" color="var(--color-text)" />
            <h1 style={{ margin: 0, fontSize: '1.3rem', color: 'var(--color-text)' }}>{t('Upload Teaching Materials')}</h1>
          </section>
        )}

        {/* Upload form */}
        <section style={card}>
          <h2 style={sectionHead}>{t('Add New Material')}</h2>
          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>

            {/* Drop zone — uses <label> so tap-to-browse works natively on iOS/Android */}
            <label
              htmlFor="material-file-input"
              onDragOver={e => { e.preventDefault(); setDragOver(true) }}
              onDragLeave={() => setDragOver(false)}
              onDrop={onDrop}
              style={{
                display: 'block',
                border: `2px dashed ${dragOver ? 'var(--color-primary)' : 'var(--color-border)'}`,
                borderRadius: 'var(--radius-lg)',
                padding: '32px 20px',
                textAlign: 'center',
                cursor: 'pointer',
                background: dragOver ? 'var(--color-surface-2)' : 'transparent',
                transition: 'all 0.15s',
              }}
            >
              {selectedFile ? (
                <div>
                  <div style={{ fontSize: '1.1rem', fontWeight: 600, color: 'var(--color-primary)' }}>{selectedFile.name}</div>
                  <div style={{ fontSize: '0.85rem', color: 'var(--color-text-muted)', marginTop: 4 }}>{formatSize(selectedFile.size)}</div>
                </div>
              ) : (
                <div>
                  <div style={{ marginBottom: 8, display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}><FileText size={30} /></div>
                  <div style={{ color: 'var(--color-text-muted)', fontSize: '0.95rem' }}>{t('Tap to browse, or drag & drop')}</div>
                  <div style={{ color: 'var(--color-text-hint)', fontSize: '0.8rem', marginTop: 6 }}>{t('PDF, TXT, PNG, JPG, WEBP — max 50 MB')}</div>
                </div>
              )}
              <input
                id="material-file-input"
                ref={fileInputRef}
                type="file"
                accept={ACCEPT}
                style={{ display: 'none' }}
                onChange={e => { if (e.target.files[0]) handleFile(e.target.files[0]); e.target.value = '' }}
              />
            </label>

            <div>
              <label style={{ display: 'block', fontSize: '0.85rem', color: 'var(--color-text-muted)', marginBottom: 6 }}>{t('Title *')}</label>
              <input style={inputStyle} value={title} onChange={e => setTitle(e.target.value)} placeholder={t('e.g. Grade 3 Fractions Worksheet')} required />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '0.85rem', color: 'var(--color-text-muted)', marginBottom: 6 }}>{t('Subject *')}</label>
              <SubjectComboInput value={subject} onChange={setSubject} required error={error === t(SUBJECT_REQUIRED) ? error : ''} />
            </div>

            {error && <p style={{ color: 'var(--color-danger)', margin: 0, fontSize: '0.9rem' }}>{error}</p>}
            {uploadProgress && <p style={{ color: 'var(--color-primary)', margin: 0, fontSize: '0.9rem' }}>{uploadProgress}</p>}
            {mutation.isSuccess && <p style={{ color: 'var(--color-success)', margin: 0, fontSize: '0.9rem' }}>{t('Uploaded and indexed successfully.')}</p>}

            <button
              type="submit"
              disabled={mutation.isPending}
              style={{
                padding: '12px', minHeight: 44,
                background: mutation.isPending ? 'var(--color-primary-dim)' : 'var(--color-primary)',
                color: '#fff', border: 'none', borderRadius: 'var(--radius-md)',
                fontSize: '1rem', fontWeight: 600, cursor: mutation.isPending ? 'default' : 'pointer',
                alignSelf: 'flex-start',
              }}
            >
              {mutation.isPending ? t('Uploading…') : t('Upload Material')}
            </button>
          </form>
        </section>

        {/* Materials list */}
        <section style={card}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap', marginBottom: 16 }}>
            <h2 style={{ ...sectionHead, marginBottom: 0 }}>{t('Uploaded Materials')}</h2>
            <input
              value={materialSearch}
              onChange={(e) => setMaterialSearch(e.target.value)}
              placeholder={t('Search title or teacher...')}
              style={{ ...inputStyle, maxWidth: 320, minHeight: 42, fontSize: '0.9rem' }}
            />
          </div>
          {isLoading ? (
            <div style={{ display: 'flex', justifyContent: 'center', padding: 20 }}><Spinner /></div>
          ) : !materials?.length ? (
            <p style={{ color: 'var(--color-text-hint)' }}>{t('No materials uploaded yet.')}</p>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.875rem', minWidth: 720 }}>
                <thead>
                  <tr style={{ borderBottom: '1px solid var(--color-border)' }}>
                    {[tk('Title'), tk('Subject'), tk('Uploaded by'), tk('Indexed'), tk('Uploaded')].map(h => (
                      <th key={h} style={{ padding: '8px 12px', textAlign: 'left', color: 'var(--color-text-muted)', fontWeight: 600 }}>{t(h)}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filteredMaterials.length === 0 ? (
                    <tr><td colSpan={5} style={{ padding: '18px 12px', textAlign: 'center', color: 'var(--color-text-muted)' }}>{t('No materials match your search.')}</td></tr>
                  ) : filteredMaterials.map((m, i) => (
                    <tr key={m.id} style={{ borderBottom: i < filteredMaterials.length - 1 ? '1px solid var(--color-border)' : 'none' }}>
                      <td style={{ padding: '10px 12px', fontWeight: 600 }}>{m.title}</td>
                      <td style={{ padding: '10px 12px', color: 'var(--color-text-muted)' }}>{m.subject || '—'}</td>
                      <td style={{ padding: '10px 12px', color: 'var(--color-text-muted)', whiteSpace: 'nowrap' }}>{m.uploaded_by_username || m.uploaded_by_display_name || '-'}</td>
                      <td style={{ padding: '10px 12px' }}>
                        <span style={{
                          padding: '2px 8px', borderRadius: 'var(--radius-sm)', fontSize: '0.78rem', fontWeight: 600,
                          background: m.faiss_indexed ? '#14532d' : 'var(--color-surface-2)',
                          color: m.faiss_indexed ? '#4ade80' : 'var(--color-text-muted)',
                        }}>
                          {m.faiss_indexed ? t('Yes') : t('No')}
                        </span>
                      </td>
                      <td style={{ padding: '10px 12px', color: 'var(--color-text-muted)' }}>{relativeTime(m.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

      </main>
    </>
  )

  if (embedded) return content
  return <div className="page-shell">{content}</div>
}
