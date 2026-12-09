import React, { useState } from 'react'
import { Camera, CheckCircle2, Lock, MapPin, Send, Upload } from 'lucide-react'
import { api } from '../api'
import type { CampusZoneNode, ItemKind, ItemPublic, MatchPublic } from '../types'

interface ReportFormProps {
  kind: ItemKind
  zones: CampusZoneNode[]
  onSubmitted: (result: { item: ItemPublic; matches: MatchPublic[] }) => void
}

export const ReportForm: React.FC<ReportFormProps> = ({ kind, zones, onSubmitted }) => {
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [campusZone, setCampusZone] = useState(zones[0]?.id || 'main_library')
  const [eventTime, setEventTime] = useState(() => {
    const now = new Date()
    now.setMinutes(now.getMinutes() - now.getTimezoneOffset())
    return now.toISOString().slice(0, 16)
  })
  const [reporterName, setReporterName] = useState('')
  const [reporterContact, setReporterContact] = useState('')
  const [secretQuestion, setSecretQuestion] = useState('')
  const [secretAnswer, setSecretAnswer] = useState('')
  const [photo, setPhoto] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [successInfo, setSuccessInfo] = useState<{ item: ItemPublic; matchCount: number } | null>(null)

  const handlePhotoChange = (file: File | null) => {
    setPhoto(file)
    if (file) {
      setPreviewUrl(URL.createObjectURL(file))
    } else {
      setPreviewUrl(null)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setSuccessInfo(null)
    setSubmitting(true)
    try {
      const fd = new FormData()
      fd.append('kind', kind)
      fd.append('title', title)
      fd.append('description', description)
      fd.append('campus_zone', campusZone)
      if (eventTime) {
        fd.append('event_time', new Date(eventTime).toISOString())
      }
      fd.append('reporter_name', reporterName || 'Campus Member')
      fd.append('reporter_contact', reporterContact || 'student@campus.edu')
      if (kind === 'found' && secretQuestion.trim()) {
        fd.append('finder_secret_question', secretQuestion.trim())
        fd.append('finder_secret_answer', secretAnswer.trim())
      }
      if (photo) {
        fd.append('photo', photo)
      }

      const res = await api.createItem(fd)
      setSuccessInfo({ item: res.item, matchCount: res.matches.length })
      setTitle('')
      setDescription('')
      setSecretQuestion('')
      setSecretAnswer('')
      handlePhotoChange(null)
      onSubmitted({ item: res.item, matches: res.matches })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit report')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
      <form
        onSubmit={handleSubmit}
        className="lg:col-span-2 pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-5 space-y-4"
      >
        <div className="flex items-center justify-between border-b border-stone-200 dark:border-slate-800 pb-3">
          <div>
            <span
              className={`font-mono text-[11px] font-bold px-2 py-0.5 rounded uppercase ${
                kind === 'lost'
                  ? 'bg-blue-100 text-blue-800 dark:bg-blue-950 dark:text-blue-300'
                  : 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300'
              }`}
            >
              {kind === 'lost' ? 'Missing Evidence Intake' : 'Found Item Intake'}
            </span>
            <h2 className="font-serif text-xl font-bold text-stone-900 dark:text-slate-100 mt-1">
              {kind === 'lost' ? 'Report a Lost Item' : 'Submit a Found Item'}
            </h2>
          </div>
          <span className="inline-flex items-center gap-1 text-[11px] font-mono text-emerald-700 dark:text-emerald-400">
            <Lock className="w-3.5 h-3.5" />
            Auto PII Redaction
          </span>
        </div>

        {error && (
          <div
            role="alert"
            className="p-3 rounded-xl bg-red-100 dark:bg-red-950/60 border border-red-300 dark:border-red-800 text-xs text-red-800 dark:text-red-200"
          >
            {error}
          </div>
        )}

        {successInfo && (
          <div
            role="status"
            aria-live="polite"
            className="p-3 rounded-xl bg-emerald-100/90 dark:bg-emerald-950/60 border border-emerald-300 dark:border-emerald-800 text-xs text-emerald-900 dark:text-emerald-200 flex items-center gap-2"
          >
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>
              Filed <strong>{successInfo.item.case_code}</strong> ({successInfo.item.category}). Matcher evaluated
              campus pool and surfaced <strong>{successInfo.matchCount}</strong> candidate(s).
            </span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="sm:col-span-2">
            <label htmlFor="report-title" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
              Item Title *
            </label>
            <input
              id="report-title"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={
                kind === 'lost'
                  ? 'e.g., Navy Bellroy Wallet or Black Sony Earbuds'
                  : 'e.g., Found Blue HydroFlask with Stickers'
              }
              className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
          </div>

          <div className="sm:col-span-2">
            <label htmlFor="report-description" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
              Detailed Description &amp; Distinctive Marks *
            </label>
            <textarea
              id="report-description"
              required
              rows={4}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Include colours, brand, stickers, scratches, visible text, or contents. Any card/ID numbers or contacts in text are automatically redacted before listing."
              className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
          </div>

          <div>
            <label htmlFor="report-zone" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
              Campus Zone *
            </label>
            <select
              id="report-zone"
              value={campusZone}
              onChange={(e) => setCampusZone(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-amber-500"
            >
              {zones.map((z) => (
                <option key={z.id} value={z.id}>
                  {z.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="report-time" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
              {kind === 'lost' ? 'Approximate Time Lost' : 'Time Found'}
            </label>
            <input
              id="report-time"
              type="datetime-local"
              value={eventTime}
              onChange={(e) => setEventTime(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-amber-500"
            />
          </div>

          <div>
            <label htmlFor="report-name" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
              Your Name (Private until verified)
            </label>
            <input
              id="report-name"
              value={reporterName}
              onChange={(e) => setReporterName(e.target.value)}
              placeholder="Alex Rivera"
              className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100"
            />
          </div>

          <div>
            <label htmlFor="report-contact" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
              Email or Telegram (Private until verified)
            </label>
            <input
              id="report-contact"
              value={reporterContact}
              onChange={(e) => setReporterContact(e.target.value)}
              placeholder="alex@campus.edu or @alex_r"
              className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100"
            />
          </div>

          {kind === 'found' && (
            <>
              <div>
                <label htmlFor="secret-question" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
                  Finder Secret Question (Optional)
                </label>
                <input
                  id="secret-question"
                  value={secretQuestion}
                  onChange={(e) => setSecretQuestion(e.target.value)}
                  placeholder="e.g., What wallpaper is on the lockscreen?"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100"
                />
              </div>
              <div>
                <label htmlFor="secret-answer" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1">
                  Secret Answer
                </label>
                <input
                  id="secret-answer"
                  value={secretAnswer}
                  onChange={(e) => setSecretAnswer(e.target.value)}
                  placeholder="e.g., Golden retriever puppy"
                  className="w-full px-3.5 py-2.5 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100"
                />
              </div>
            </>
          )}

          {/* Camera / Image Upload */}
          <div className="sm:col-span-2">
            <label htmlFor="evidence-photo" className="block text-xs font-mono font-bold uppercase text-stone-700 dark:text-slate-300 mb-1.5">
              Evidence Photo (Camera or Upload)
            </label>
            <label htmlFor="evidence-photo" className="flex flex-col sm:flex-row items-center justify-center gap-3 p-4 rounded-xl border-2 border-dashed border-amber-700/35 dark:border-slate-700 bg-amber-50/40 dark:bg-slate-950/60 hover:bg-amber-50 dark:hover:bg-slate-800/60 cursor-pointer transition">
              <input
                id="evidence-photo"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                className="hidden"
                onChange={(e) => handlePhotoChange(e.target.files?.[0] || null)}
              />
              {previewUrl ? (
                <div className="flex items-center gap-3">
                  <img src={previewUrl} alt="Evidence preview" className="w-20 h-16 object-cover rounded-lg border" />
                  <span className="text-xs font-mono text-stone-700 dark:text-slate-300">
                    {photo?.name} (Click to replace)
                  </span>
                </div>
              ) : (
                <div className="flex items-center gap-2 text-xs font-mono text-stone-600 dark:text-slate-400">
                  <Camera className="w-4 h-4 text-amber-700 dark:text-amber-400" />
                  <Upload className="w-4 h-4 text-amber-700 dark:text-amber-400" />
                  <span>Tap to capture photo or choose image for Gemini Vision OCR</span>
                </div>
              )}
            </label>
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl text-sm font-semibold bg-stone-900 hover:bg-stone-800 dark:bg-amber-500 dark:hover:bg-amber-400 text-white dark:text-slate-950 shadow-md disabled:opacity-60 transition cursor-pointer"
        >
          <Send className="w-4 h-4" />
          {submitting ? 'Running Intake & Matcher Agents...' : `Submit ${kind === 'lost' ? 'Lost' : 'Found'} Report`}
        </button>
      </form>

      {/* Campus Zone Graph Visual */}
      <div className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-4 space-y-3">
        <div className="flex items-center gap-2 border-b border-stone-200 dark:border-slate-800 pb-2">
          <MapPin className="w-4 h-4 text-red-700 dark:text-amber-400" />
          <h3 className="font-serif font-bold text-base text-stone-900 dark:text-slate-100">
            Campus Zone Graph
          </h3>
        </div>
        <p className="text-xs text-stone-600 dark:text-slate-400">
          Click a zone pin to select it. Matcher computes shortest-path campus hop distance.
        </p>

        <svg
          role="img"
          aria-label="Interactive Campus Zone Graph"
          viewBox="0 0 100 100"
          className="w-full h-56 rounded-xl bg-amber-50/70 dark:bg-slate-950 border border-stone-200 dark:border-slate-800"
        >
          {zones.map((z) =>
            z.neighbors.map((nId) => {
              const target = zones.find((t) => t.id === nId)
              if (!target || z.id > target.id) return null
              return (
                <line
                  key={`${z.id}-${target.id}`}
                  x1={z.x}
                  y1={z.y}
                  x2={target.x}
                  y2={target.y}
                  stroke="currentColor"
                  className="text-amber-800/25 dark:text-sky-400/25"
                  strokeWidth="0.8"
                  strokeDasharray="2 1.5"
                />
              )
            })
          )}
          {zones.map((z) => {
            const selected = z.id === campusZone
            return (
              <g
                key={z.id}
                role="button"
                tabIndex={0}
                aria-label={`Select ${z.name}`}
                aria-pressed={selected}
                onClick={() => setCampusZone(z.id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    setCampusZone(z.id)
                  }
                }}
                className="cursor-pointer focus:outline-none"
              >
                <circle
                  cx={z.x}
                  cy={z.y}
                  r={selected ? 4.4 : 3}
                  className={
                    selected
                      ? 'fill-red-600 stroke-white dark:fill-amber-400'
                      : 'fill-stone-700 hover:fill-amber-600 dark:fill-slate-400'
                  }
                  strokeWidth="1"
                />
                <text
                  x={z.x}
                  y={z.y - 5}
                  textAnchor="middle"
                  fontSize="3.2"
                  className="fill-stone-800 dark:fill-slate-300 font-mono"
                >
                  {z.name.split(' ').slice(0, 2).join(' ')}
                </text>
              </g>
            )
          })}
        </svg>

        {zones.find((z) => z.id === campusZone) && (
          <div className="rounded-xl bg-stone-100 dark:bg-slate-800/80 p-3 text-xs space-y-1">
            <p className="font-mono font-bold text-stone-800 dark:text-slate-100">
              Selected: {zones.find((z) => z.id === campusZone)?.name}
            </p>
            <p className="text-stone-600 dark:text-slate-400">
              Handover Desk: {zones.find((z) => z.id === campusZone)?.safe_desk}
            </p>
          </div>
        )}
      </div>
    </div>
  )
}

