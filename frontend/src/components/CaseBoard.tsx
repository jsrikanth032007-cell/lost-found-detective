import React, { useMemo, useState } from 'react'
import { resolveMediaUrl } from '../api'
import {
  CheckCircle,
  Lock,
  MapPin,
  QrCode,
  ShieldAlert,
  Sparkles,
  Tag,
  Clock,
} from 'lucide-react'
import type { ItemPublic, MatchPublic } from '../types'

interface CaseBoardProps {
  matches: MatchPublic[]
  items: ItemPublic[]
  onOpenClaim: (match: MatchPublic) => void
}

function stampClass(status: string): string {
  switch (status) {
    case 'Handed over':
      return 'border-emerald-700 text-emerald-800 bg-emerald-50 dark:border-emerald-400 dark:text-emerald-300 dark:bg-emerald-950/50'
    case 'Verified':
      return 'border-blue-700 text-blue-800 bg-blue-50 dark:border-sky-400 dark:text-sky-300 dark:bg-sky-950/50'
    case 'Escalated':
      return 'border-red-700 text-red-800 bg-red-50 dark:border-rose-400 dark:text-rose-300 dark:bg-rose-950/50'
    case 'Verification Ready':
    case 'Matched':
      return 'border-amber-700 text-amber-900 bg-amber-50 dark:border-amber-400 dark:text-amber-300 dark:bg-amber-950/50'
    default:
      return 'border-stone-500 text-stone-700 bg-stone-100 dark:border-slate-500 dark:text-slate-300 dark:bg-slate-800'
  }
}

const SIGNAL_META: { key: keyof MatchPublic['signal_breakdown']; label: string; weight: string; color: string }[] = [
  { key: 'text_embedding', label: 'Semantic Text', weight: '35%', color: 'bg-blue-600 dark:bg-sky-400' },
  { key: 'image_attributes', label: 'Visual Attributes', weight: '25%', color: 'bg-amber-600 dark:bg-amber-400' },
  { key: 'location_proximity', label: 'Campus Zone', weight: '20%', color: 'bg-emerald-600 dark:bg-emerald-400' },
  { key: 'time_plausibility', label: 'Time Plausibility', weight: '10%', color: 'bg-purple-600 dark:bg-purple-400' },
  { key: 'category', label: 'Category', weight: '10%', color: 'bg-rose-600 dark:bg-rose-400' },
]

export const CaseBoard: React.FC<CaseBoardProps> = ({ matches, items, onOpenClaim }) => {
  const [filterStatus, setFilterStatus] = useState<string>('all')
  const [poolFilter, setPoolFilter] = useState<'all' | 'lost' | 'found'>('all')

  const visibleMatches = useMemo(
    () =>
      matches.filter((m) => {
        if (m.status === 'Rejected') return false
        if (filterStatus === 'all') return true
        return m.status === filterStatus
      }),
    [matches, filterStatus]
  )

  const filteredItems = useMemo(
    () => items.filter((i) => (poolFilter === 'all' ? true : i.kind === poolFilter)),
    [items, poolFilter]
  )

  return (
    <div className="space-y-8">
      {/* Section 1: Active Detective Matches */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-serif text-xl font-bold text-stone-900 dark:text-slate-100">
              Active Case Matches
            </h2>
            <p className="text-xs text-stone-600 dark:text-slate-400">
              Multi-signal forensic pairings pinned by the Matcher &amp; Verifier agents.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {['all', 'Verification Ready', 'Verified', 'Handed over', 'Escalated'].map((st) => (
              <button
                key={st}
                aria-pressed={filterStatus === st}
                onClick={() => setFilterStatus(st)}
                className={`px-2.5 py-1 rounded-full text-xs font-mono transition cursor-pointer ${
                  filterStatus === st
                    ? 'bg-stone-900 text-amber-100 dark:bg-amber-500 dark:text-slate-950 font-bold'
                    : 'bg-white/80 dark:bg-slate-800 text-stone-700 dark:text-slate-300 border border-stone-300 dark:border-slate-700'
                }`}
              >
                {st === 'all' ? 'All Cases' : st}
              </button>
            ))}
          </div>
        </div>

        {visibleMatches.length === 0 ? (
          <div className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 p-8 text-center border border-amber-900/15 dark:border-slate-800">
            <p className="text-sm text-stone-600 dark:text-slate-400">
              No matches in this filter yet. Click <strong>Run Demo</strong> or submit a Lost/Found report!
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-5">
            {visibleMatches.map((match) => {
              const scorePct = Math.round(match.score * 100)
              return (
                <article
                  key={match.id}
                  className="pin-card relative rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/20 dark:border-slate-800 p-4 sm:p-5"
                >
                  {/* Red Pushpin */}
                  <div
                    aria-hidden="true"
                    className="absolute -top-2 left-1/2 -translate-x-1/2 w-5 h-5 rounded-full bg-red-600 border-2 border-red-200 shadow-md flex items-center justify-center"
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-white/80" />
                  </div>

                  {/* Top Case Strip */}
                  <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-4 border-b border-dashed border-stone-300 dark:border-slate-700">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-mono text-xs font-bold px-2 py-0.5 rounded bg-stone-900 text-amber-200 dark:bg-slate-800 dark:text-amber-300">
                        FILE #{match.id}
                      </span>
                      <span className="font-mono text-xs font-bold text-stone-800 dark:text-slate-200">
                        Match Score: {scorePct}% ({match.confidence})
                      </span>
                      <span className={`evidence-stamp px-2 py-0.5 rounded text-[10px] font-bold ${stampClass(match.status)}`}>
                        {match.status}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      {match.pickup_code && (
                        <span className="font-mono text-xs px-2 py-1 rounded bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-300 font-bold">
                          QR: {match.pickup_code}
                        </span>
                      )}
                      {match.status === 'Verification Ready' || match.status === 'Pending' ? (
                        <button
                          onClick={() => onOpenClaim(match)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-amber-600 hover:bg-amber-700 text-white shadow-sm transition cursor-pointer"
                        >
                          <Sparkles className="w-3.5 h-3.5" />
                          Verify &amp; Claim
                        </button>
                      ) : match.status === 'Verified' || match.status === 'Handed over' ? (
                        <button
                          onClick={() => onOpenClaim(match)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-700 hover:bg-emerald-800 text-white shadow-sm transition cursor-pointer"
                        >
                          <QrCode className="w-3.5 h-3.5" />
                          {match.status === 'Handed over' ? 'View Closed Pass' : 'QR Pickup Pass'}
                        </button>
                      ) : match.status === 'Escalated' ? (
                        <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-mono bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300">
                          <ShieldAlert className="w-3.5 h-3.5" />
                          Staff Review
                        </span>
                      ) : null}
                    </div>
                  </div>

                  {/* Lost <-> Found Pair Cards */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
                    {[
                      { label: 'LOST REPORT', item: match.lost_item, tone: 'border-l-4 border-l-blue-600' },
                      { label: 'FOUND SUBMISSION', item: match.found_item, tone: 'border-l-4 border-l-amber-600' },
                    ].map(({ label, item, tone }) => (
                      <div
                        key={item.id}
                        className={`rounded-xl bg-stone-50/90 dark:bg-slate-800/70 border border-stone-200 dark:border-slate-700 p-3 flex gap-3 ${tone}`}
                      >
                        {item.image_url && (
                          <img
                            src={resolveMediaUrl(item.image_url)}
                            alt={item.title}
                            className="w-24 h-20 object-cover rounded-lg border border-stone-300 dark:border-slate-600 shrink-0 bg-white"
                          />
                        )}
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-stone-500 dark:text-slate-400">
                              {label} • {item.case_code}
                            </span>
                            {item.redactions.length > 0 && (
                              <span
                                title={item.redactions.join(', ')}
                                className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-stone-900 text-amber-300 text-[9px] font-mono"
                              >
                                <Lock className="w-2.5 h-2.5" />
                                PII REDACTED
                              </span>
                            )}
                          </div>
                          <h3 className="font-semibold text-sm text-stone-900 dark:text-slate-100 truncate">
                            {item.title}
                          </h3>
                          <p className="text-xs text-stone-600 dark:text-slate-300 line-clamp-2">
                            {item.public_description}
                          </p>
                          <div className="flex flex-wrap items-center gap-2 pt-1 text-[11px] font-mono text-stone-500 dark:text-slate-400">
                            <span className="inline-flex items-center gap-1">
                              <MapPin className="w-3 h-3" />
                              {item.campus_zone_name}
                            </span>
                            <span className="inline-flex items-center gap-1">
                              <Tag className="w-3 h-3" />
                              {item.brand}
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  {/* 5-Signal Confidence Breakdown Bars */}
                  <div className="rounded-xl bg-amber-50/60 dark:bg-slate-800/40 border border-amber-900/10 dark:border-slate-700/70 p-3 space-y-2.5">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-mono font-bold text-stone-700 dark:text-slate-200">
                        5-SIGNAL CONFIDENCE BREAKDOWN
                      </span>
                      <span className="font-mono text-[11px] text-stone-500 dark:text-slate-400">
                        Threshold ≥ 55%
                      </span>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-5 gap-2.5">
                      {SIGNAL_META.map((sig) => {
                        const val = Math.round((match.signal_breakdown[sig.key] ?? 0) * 100)
                        const exp = match.explanations[sig.key]
                        return (
                          <div key={sig.key} title={exp} className="space-y-1">
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="font-medium text-stone-700 dark:text-slate-300 truncate">
                                {sig.label} <span className="opacity-60">({sig.weight})</span>
                              </span>
                              <span className="font-mono font-bold text-stone-900 dark:text-slate-100">{val}%</span>
                            </div>
                            <div
                              role="progressbar"
                              aria-label={`${sig.label} confidence score`}
                              aria-valuenow={val}
                              aria-valuemin={0}
                              aria-valuemax={100}
                              className="h-2 rounded-full bg-stone-200 dark:bg-slate-700 overflow-hidden"
                            >
                              <div className={`h-full rounded-full ${sig.color}`} style={{ width: `${val}%` }} />
                            </div>
                          </div>
                        )
                      })}
                    </div>
                    <p className="text-[11px] font-mono text-stone-600 dark:text-slate-400 pt-0.5">
                      {match.explanations.summary}
                    </p>
                  </div>
                </article>
              )
            })}
          </div>
        )}
      </section>

      {/* Section 2: Full Evidence Pinboard Pool */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-serif text-lg font-bold text-stone-900 dark:text-slate-100">
              All Campus Evidence Reports ({filteredItems.length})
            </h2>
            <p className="text-xs text-stone-600 dark:text-slate-400">
              Privacy shield active: personal contacts &amp; secret attributes remain hidden until verified.
            </p>
          </div>
          <div className="flex gap-1.5">
            {(['all', 'lost', 'found'] as const).map((k) => (
              <button
                key={k}
                aria-pressed={poolFilter === k}
                onClick={() => setPoolFilter(k)}
                className={`px-3 py-1 rounded-lg text-xs font-mono uppercase cursor-pointer ${
                  poolFilter === k
                    ? 'bg-stone-900 text-amber-100 dark:bg-amber-500 dark:text-slate-950 font-bold'
                    : 'bg-white/80 dark:bg-slate-800 text-stone-700 dark:text-slate-300 border border-stone-300 dark:border-slate-700'
                }`}
              >
                {k}
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {filteredItems.map((item) => (
            <div
              key={item.id}
              className="pin-card rounded-xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-3.5 flex flex-col gap-2.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`font-mono text-[10px] font-bold px-2 py-0.5 rounded uppercase ${
                    item.kind === 'lost'
                      ? 'bg-blue-100 text-blue-800 dark:bg-blue-950 dark:text-blue-300'
                      : 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300'
                  }`}
                >
                  {item.kind} • {item.case_code}
                </span>
                <span className={`evidence-stamp px-1.5 py-0.5 rounded text-[9px] font-bold ${stampClass(item.status)}`}>
                  {item.status}
                </span>
              </div>

              {item.image_url && (
                <img
                  src={resolveMediaUrl(item.image_url)}
                  alt={item.title}
                  className="w-full h-32 object-cover rounded-lg border border-stone-200 dark:border-slate-700 bg-white"
                />
              )}

              <div>
                <h3 className="font-semibold text-sm text-stone-900 dark:text-slate-100 line-clamp-1">
                  {item.title}
                </h3>
                <p className="text-xs text-stone-600 dark:text-slate-300 line-clamp-2 mt-1">
                  {item.public_description}
                </p>
              </div>

              <div className="flex flex-wrap gap-1 mt-auto">
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-stone-100 dark:bg-slate-800 text-stone-700 dark:text-slate-300">
                  {item.category.replace('_', ' ')}
                </span>
                {item.colours.slice(0, 2).map((c) => (
                  <span
                    key={c}
                    className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-stone-100 dark:bg-slate-800 text-stone-700 dark:text-slate-300"
                  >
                    {c}
                  </span>
                ))}
                {item.redactions.length > 0 && (
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-stone-900 text-amber-300 inline-flex items-center gap-1">
                    <CheckCircle className="w-2.5 h-2.5" />
                    Redacted
                  </span>
                )}
              </div>

              <div className="flex items-center justify-between text-[11px] font-mono text-stone-500 dark:text-slate-400 pt-1 border-t border-stone-200/70 dark:border-slate-800">
                <span className="inline-flex items-center gap-1 truncate">
                  <MapPin className="w-3 h-3 shrink-0" />
                  {item.campus_zone_name}
                </span>
                <span className="inline-flex items-center gap-1 shrink-0">
                  <Clock className="w-3 h-3" />
                  {new Date(item.event_time).toLocaleDateString()}
                </span>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}

