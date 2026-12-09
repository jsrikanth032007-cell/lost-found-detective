import React, { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Lock, MapPin, QrCode, ShieldAlert, X } from 'lucide-react'
import { api } from '../api'
import type { HandoverOutput, MatchPublic, PublicQuestion, VerifyAnswersResult } from '../types'

interface ClaimModalProps {
  match: MatchPublic
  onClose: () => void
  onUpdated: () => void
}

export const ClaimModal: React.FC<ClaimModalProps> = ({ match, onClose, onUpdated }) => {
  const [loading, setLoading] = useState(true)
  const [questions, setQuestions] = useState<PublicQuestion[]>([])
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [attemptsUsed, setAttemptsUsed] = useState(match.attempts_used)
  const [maxAttempts, setMaxAttempts] = useState(match.max_attempts || 3)
  const [status, setStatus] = useState(match.status)
  const [gradeResult, setGradeResult] = useState<VerifyAnswersResult | null>(null)
  const [handover, setHandover] = useState<HandoverOutput | null>(null)
  const [contacts, setContacts] = useState<Record<string, string> | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  useEffect(() => {
    let active = true
    const init = async () => {
      setLoading(true)
      setError(null)
      try {
        if (match.status === 'Verified' || match.status === 'Handed over') {
          const savedToken = window.sessionStorage.getItem(`lfd_claim_token_${match.id}`)
          const ho = await api.getHandover(match.id, savedToken)
          if (!active) return
          setHandover(ho.handover)
          setContacts(ho.unlocked_contacts)
          setStatus(ho.handover.status)
        } else {
          const started = await api.startVerification(match.id)
          if (!active) return
          setQuestions(started.questions)
          setAttemptsUsed(started.attempts_used)
          setMaxAttempts(started.max_attempts)
          setStatus(started.status)
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : 'Unable to load verification session')
      } finally {
        if (active) setLoading(false)
      }
    }
    init()
    return () => {
      active = false
    }
  }, [match.id, match.status])

  const handleSubmitAnswers = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const payload = questions.map((q) => ({
        question_id: q.id,
        answer: answers[q.id] || '',
      }))
      const res = await api.submitVerification(match.id, payload)
      setGradeResult(res)
      setAttemptsUsed(res.attempts_used)
      if (res.passed && res.handover) {
        if (res.claim_token) {
          window.sessionStorage.setItem(`lfd_claim_token_${match.id}`, res.claim_token)
        }
        setHandover(res.handover)
        setContacts(res.unlocked_contacts || null)
        setStatus('Verified')
      } else if (res.escalated) {
        setStatus('Escalated')
      }
      onUpdated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Verification failed')
    } finally {
      setSubmitting(false)
    }
  }

  const handleConfirmHandover = async () => {
    setConfirming(true)
    setError(null)
    try {
      const res = await api.confirmHandover(match.id)
      setStatus(res.status)
      if (handover) {
        setHandover({ ...handover, status: res.status })
      }
      onUpdated()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not confirm handover')
    } finally {
      setConfirming(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="claim-modal-title"
      className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-3 sm:p-5"
    >
      <div className="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/20 dark:border-slate-700 shadow-2xl p-5 space-y-4">
        <div className="flex items-start justify-between gap-3 border-b border-stone-200 dark:border-slate-800 pb-3">
          <div>
            <span className="font-mono text-[11px] font-bold uppercase text-amber-800 dark:text-amber-400">
              Verifier &amp; Handover Protocol • Match #{match.id}
            </span>
            <h2 id="claim-modal-title" className="font-serif text-xl font-bold text-stone-900 dark:text-slate-100">
              {match.found_item.title}
            </h2>
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="p-1.5 rounded-lg hover:bg-stone-200 dark:hover:bg-slate-800 text-stone-600 dark:text-slate-400 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="p-3 rounded-xl bg-red-100 dark:bg-red-950/60 border border-red-300 dark:border-red-800 text-xs text-red-800 dark:text-red-200"
          >
            {error}
          </div>
        )}

        {loading ? (
          <p className="text-sm font-mono text-stone-600 dark:text-slate-400 py-8 text-center">
            Loading verification dossier...
          </p>
        ) : handover ? (
          <div className="space-y-4">
            <div className="p-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-300 dark:border-emerald-800 flex flex-col sm:flex-row items-center gap-4">
              {handover.qr_svg ? (
                <img
                  data-testid="qr-pickup-image"
                  src={`data:image/svg+xml;utf8,${encodeURIComponent(handover.qr_svg)}`}
                  alt="QR Pickup Pass"
                  className="w-44 h-44 p-2 bg-white rounded-xl border border-stone-200 shrink-0"
                />
              ) : (
                <div className="w-44 h-44 p-3 bg-white dark:bg-slate-800 rounded-xl border border-stone-200 dark:border-slate-700 shrink-0 flex items-center justify-center text-center font-mono text-[11px] text-stone-500 dark:text-slate-400">
                  QR Pass Protected (Claimant Token Required)
                </div>
              )}
              <div className="space-y-2 text-center sm:text-left">
                <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-700 text-white text-xs font-mono font-bold">
                  <QrCode className="w-3.5 h-3.5" />
                  {handover.status}
                </div>
                <p className="font-mono text-lg font-bold text-stone-900 dark:text-slate-100">
                  Pickup Code: {handover.pickup_code}
                </p>
                <p className="text-xs text-stone-700 dark:text-slate-300 inline-flex items-center gap-1">
                  <MapPin className="w-3.5 h-3.5 text-red-600" />
                  Safe Meeting Point: <strong>{handover.safe_meeting_point}</strong>
                </p>
              </div>
            </div>

            {contacts && (
              <div className="p-3.5 rounded-xl bg-stone-100 dark:bg-slate-800 border border-stone-200 dark:border-slate-700 space-y-1.5 text-xs">
                <p className="font-mono font-bold uppercase text-stone-700 dark:text-slate-200">
                  Unlocked Verified Contacts
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <p className="text-stone-700 dark:text-slate-300">
                    Owner: <strong>{contacts.owner_name}</strong> ({contacts.owner_contact})
                  </p>
                  <p className="text-stone-700 dark:text-slate-300">
                    Finder: <strong>{contacts.finder_name}</strong> ({contacts.finder_contact})
                  </p>
                </div>
              </div>
            )}

            {status !== 'Handed over' ? (
              <button
                onClick={handleConfirmHandover}
                disabled={confirming}
                className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white font-semibold text-sm shadow transition cursor-pointer"
              >
                <CheckCircle2 className="w-4 h-4" />
                {confirming ? 'Recording Handover...' : 'Confirm Item Handed Over at Desk'}
              </button>
            ) : (
              <div className="p-3 rounded-xl bg-emerald-100 dark:bg-emerald-950/60 text-emerald-900 dark:text-emerald-200 text-xs font-mono text-center font-bold">
                CASE CLOSED • HANDED OVER &amp; AUDIT LOGGED
              </div>
            )}
          </div>
        ) : status === 'Escalated' ? (
          <div className="p-4 rounded-xl bg-red-50 dark:bg-red-950/50 border border-red-300 dark:border-red-800 space-y-2">
            <div className="flex items-center gap-2 text-red-800 dark:text-red-300 font-bold text-sm">
              <ShieldAlert className="w-5 h-5" />
              Verification Locked — Escalated to Campus Security Staff
            </div>
            <p className="text-xs text-red-700 dark:text-red-200">
              Maximum attempts ({attemptsUsed}/{maxAttempts}) or abuse protections triggered. A staff officer must
              review this match in the Staff Ops tab.
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmitAnswers} className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono bg-amber-50 dark:bg-slate-800/80 p-3 rounded-xl border border-amber-200 dark:border-slate-700">
              <span className="inline-flex items-center gap-1.5 text-stone-700 dark:text-slate-200">
                <Lock className="w-3.5 h-3.5 text-amber-700 dark:text-amber-400" />
                Contacts stay private until answers pass
              </span>
              <span className="font-bold text-stone-900 dark:text-amber-300">
                Attempts: {attemptsUsed} / {maxAttempts}
              </span>
            </div>

            {questions.map((q, idx) => (
              <div key={q.id} className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor={`verify-q-${q.id}`} className="text-xs font-semibold text-stone-800 dark:text-slate-200">
                    Q{idx + 1}. {q.prompt}
                  </label>
                  <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-stone-200 dark:bg-slate-800 text-stone-700 dark:text-slate-300 uppercase shrink-0">
                    {q.source === 'finder_secret' ? 'Finder Secret' : 'AI Evidence'}
                  </span>
                </div>
                <input
                  id={`verify-q-${q.id}`}
                  required
                  value={answers[q.id] || ''}
                  onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                  placeholder="Enter your answer..."
                  className="w-full px-3.5 py-2 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-sm text-stone-900 dark:text-slate-100"
                />
              </div>
            ))}

            {gradeResult && !gradeResult.passed && (
              <div className="p-3 rounded-xl bg-amber-100/90 dark:bg-amber-950/50 border border-amber-300 dark:border-amber-800 space-y-2 text-xs">
                <div className="flex items-center gap-1.5 font-bold text-amber-900 dark:text-amber-200">
                  <AlertTriangle className="w-4 h-4" />
                  {gradeResult.summary}
                </div>
                {gradeResult.abuse_flags.length > 0 && (
                  <p className="font-mono text-red-700 dark:text-red-300">
                    Abuse Flags: {gradeResult.abuse_flags.join(' • ')}
                  </p>
                )}
                <div className="space-y-1">
                  {gradeResult.per_question.map((pq) => (
                    <div key={pq.question_id} className="flex items-center justify-between text-[11px]">
                      <span className="truncate pr-2">{pq.reason}</span>
                      <span className={`font-mono font-bold ${pq.passed ? 'text-emerald-700' : 'text-red-700'}`}>
                        {Math.round(pq.score * 100)}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-xl bg-amber-600 hover:bg-amber-700 text-white font-semibold text-sm shadow transition cursor-pointer"
            >
              {submitting ? 'Verifier Grading...' : 'Submit Ownership Answers'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}

