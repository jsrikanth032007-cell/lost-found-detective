import React, { useMemo, useState } from 'react'
import {
  Bell,
  Check,
  CopyCheck,
  FileText,
  Link2,
  Mail,
  MessageCircle,
  ShieldAlert,
  XCircle,
} from 'lucide-react'
import { api } from '../api'
import type {
  AuditLogItem,
  DuplicateCandidate,
  ItemPublic,
  MatchPublic,
  NotificationItem,
  StaffStats,
} from '../types'

interface StaffDashboardProps {
  stats: StaffStats | null
  duplicates: DuplicateCandidate[]
  matches: MatchPublic[]
  items: ItemPublic[]
  notifications: NotificationItem[]
  auditLogs: AuditLogItem[]
  onRefresh: () => void
}

export const StaffDashboard: React.FC<StaffDashboardProps> = ({
  stats,
  duplicates,
  matches,
  items,
  notifications,
  auditLogs,
  onRefresh,
}) => {
  const [channelFilter, setChannelFilter] = useState<'all' | 'in_app' | 'email_smtp' | 'telegram'>('all')
  const [lostId, setLostId] = useState<string>('')
  const [foundId, setFoundId] = useState<string>('')
  const [actionMsg, setActionMsg] = useState<string | null>(null)

  const reviewMatches = useMemo(
    () => matches.filter((m) => m.status !== 'Handed over' && m.status !== 'Rejected'),
    [matches]
  )
  const lostPool = useMemo(
    () => items.filter((i) => i.kind === 'lost' && i.status !== 'Handed over'),
    [items]
  )
  const foundPool = useMemo(
    () => items.filter((i) => i.kind === 'found' && i.status !== 'Handed over'),
    [items]
  )
  const filteredNotifs = useMemo(
    () => notifications.filter((n) => (channelFilter === 'all' ? true : n.channel === channelFilter)),
    [notifications, channelFilter]
  )

  const handleOverride = async (matchId: number, action: 'approve_handover' | 'reject_match') => {
    setActionMsg(null)
    const note = action === 'approve_handover' ? 'Approved via Staff Ops Override' : 'Rejected by Campus Security'
    await api.staffOverride(matchId, action, note)
    setActionMsg(`Match #${matchId} ${action === 'approve_handover' ? 'approved for QR handover' : 'rejected'}.`)
    onRefresh()
  }

  const handleForceMatch = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!lostId || !foundId) return
    await api.staffForceMatch(Number(lostId), Number(foundId), 'Manual pairing from Staff Dashboard')
    setActionMsg(`Manually paired Lost #${lostId} with Found #${foundId}.`)
    setLostId('')
    setFoundId('')
    onRefresh()
  }

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      {stats && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            { label: 'Total Reports', val: stats.total_items },
            { label: 'Items Matched', val: stats.matched_count },
            { label: 'Verified Ready', val: stats.verified_count },
            { label: 'Handed Over', val: stats.handed_over_count },
            { label: 'Escalated', val: stats.escalated_count },
            {
              label: 'Avg Recovery',
              val: stats.average_recovery_hours !== null ? `${stats.average_recovery_hours}h` : '—',
            },
          ].map((card) => (
            <div
              key={card.label}
              className="pin-card rounded-xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-3.5"
            >
              <p className="font-mono text-[10px] uppercase text-stone-500 dark:text-slate-400">{card.label}</p>
              <p className="font-serif text-2xl font-bold text-stone-900 dark:text-slate-100 mt-1">{card.val}</p>
            </div>
          ))}
        </div>
      )}

      {actionMsg && (
        <div className="p-3 rounded-xl bg-emerald-100 dark:bg-emerald-950/60 border border-emerald-300 dark:border-emerald-800 text-xs text-emerald-900 dark:text-emerald-200">
          {actionMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Duplicate Detection */}
        <section className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-4 space-y-3">
          <div className="flex items-center gap-2 border-b border-stone-200 dark:border-slate-800 pb-2">
            <CopyCheck className="w-4 h-4 text-amber-700 dark:text-amber-400" />
            <h3 className="font-serif font-bold text-base text-stone-900 dark:text-slate-100">
              Duplicate Report Detection ({duplicates.length})
            </h3>
          </div>
          {duplicates.length === 0 ? (
            <p className="text-xs text-stone-500 dark:text-slate-400">No duplicate reports detected.</p>
          ) : (
            <div className="space-y-2">
              {duplicates.map((d) => (
                <div
                  key={`${d.source_id}-${d.duplicate_id}`}
                  className="p-2.5 rounded-xl bg-amber-50/80 dark:bg-slate-800/70 border border-amber-200 dark:border-slate-700 text-xs flex items-center justify-between gap-2"
                >
                  <div>
                    <span className="font-mono font-bold uppercase text-amber-800 dark:text-amber-300">
                      {d.kind}: {d.source_code} ↔ {d.duplicate_code}
                    </span>
                    <p className="text-stone-700 dark:text-slate-300">{d.title}</p>
                  </div>
                  <span className="font-mono font-bold px-2 py-0.5 rounded bg-stone-900 text-amber-200">
                    {Math.round(d.similarity * 100)}% sim
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Manual Match Pairing */}
        <section className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-4 space-y-3">
          <div className="flex items-center gap-2 border-b border-stone-200 dark:border-slate-800 pb-2">
            <Link2 className="w-4 h-4 text-blue-700 dark:text-sky-400" />
            <h3 className="font-serif font-bold text-base text-stone-900 dark:text-slate-100">
              Manual Staff Pairing
            </h3>
          </div>
          <form onSubmit={handleForceMatch} className="space-y-2.5">
            <select
              aria-label="Select lost report for manual pairing"
              value={lostId}
              onChange={(e) => setLostId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs text-stone-900 dark:text-slate-100"
            >
              <option value="">Select Lost Report...</option>
              {lostPool.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.case_code} — {i.title}
                </option>
              ))}
            </select>
            <select
              aria-label="Select found item for manual pairing"
              value={foundId}
              onChange={(e) => setFoundId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-stone-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-xs text-stone-900 dark:text-slate-100"
            >
              <option value="">Select Found Item...</option>
              {foundPool.map((i) => (
                <option key={i.id} value={i.id}>
                  {i.case_code} — {i.title}
                </option>
              ))}
            </select>
            <button
              type="submit"
              disabled={!lostId || !foundId}
              className="px-4 py-2 rounded-xl bg-stone-900 dark:bg-amber-500 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-50 cursor-pointer"
            >
              Force Create Match
            </button>
          </form>
        </section>
      </div>

      {/* Staff Manual Overrides & Escalations */}
      <section className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-4 space-y-3">
        <div className="flex items-center gap-2 border-b border-stone-200 dark:border-slate-800 pb-2">
          <ShieldAlert className="w-4 h-4 text-red-700 dark:text-rose-400" />
          <h3 className="font-serif font-bold text-base text-stone-900 dark:text-slate-100">
            Manual Override &amp; Escalated Claims Queue ({reviewMatches.length})
          </h3>
        </div>
        <div className="space-y-2.5">
          {reviewMatches.map((m) => (
            <div
              key={m.id}
              className="p-3 rounded-xl bg-stone-50 dark:bg-slate-800/70 border border-stone-200 dark:border-slate-700 flex flex-wrap items-center justify-between gap-3 text-xs"
            >
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold">Match #{m.id}</span>
                  <span className="font-mono px-1.5 py-0.5 rounded bg-amber-100 text-amber-900 dark:bg-slate-700 dark:text-amber-300">
                    {m.status} ({Math.round(m.score * 100)}%)
                  </span>
                </div>
                <p className="text-stone-700 dark:text-slate-300">
                  {m.lost_item.case_code} ({m.lost_item.title}) ↔ {m.found_item.case_code} ({m.found_item.title})
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => handleOverride(m.id, 'approve_handover')}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white font-semibold cursor-pointer"
                >
                  <Check className="w-3.5 h-3.5" />
                  Approve QR
                </button>
                <button
                  onClick={() => handleOverride(m.id, 'reject_match')}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-red-700 hover:bg-red-800 text-white font-semibold cursor-pointer"
                >
                  <XCircle className="w-3.5 h-3.5" />
                  Reject
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Multi-channel Notification Feed */}
        <section className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-200 dark:border-slate-800 pb-2">
            <div className="flex items-center gap-2">
              <Bell className="w-4 h-4 text-emerald-700 dark:text-emerald-400" />
              <h3 className="font-serif font-bold text-base text-stone-900 dark:text-slate-100">
                Notifier Channel Log
              </h3>
            </div>
            <div className="flex gap-1">
              {(['all', 'in_app', 'email_smtp', 'telegram'] as const).map((ch) => (
                <button
                  key={ch}
                  aria-pressed={channelFilter === ch}
                  onClick={() => setChannelFilter(ch)}
                  className={`px-2 py-0.5 rounded text-[10px] font-mono uppercase cursor-pointer ${
                    channelFilter === ch
                      ? 'bg-stone-900 text-amber-100 dark:bg-amber-500 dark:text-slate-950 font-bold'
                      : 'bg-stone-100 dark:bg-slate-800 text-stone-600 dark:text-slate-300'
                  }`}
                >
                  {ch.replace('_', ' ')}
                </button>
              ))}
            </div>
          </div>
          <div className="max-h-72 overflow-y-auto space-y-2 pr-1">
            {filteredNotifs.map((n) => (
              <div
                key={n.id}
                className="p-2.5 rounded-xl bg-stone-50 dark:bg-slate-800/70 border border-stone-200 dark:border-slate-700 text-xs space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1 font-mono text-[10px] font-bold uppercase text-amber-800 dark:text-amber-300">
                    {n.channel === 'email_smtp' ? (
                      <Mail className="w-3 h-3" />
                    ) : n.channel === 'telegram' ? (
                      <MessageCircle className="w-3 h-3" />
                    ) : (
                      <Bell className="w-3 h-3" />
                    )}
                    {n.channel} • {n.recipient_role} ({n.recipient_mask})
                  </span>
                </div>
                <p className="font-semibold text-stone-800 dark:text-slate-100">{n.subject}</p>
                <p className="text-stone-600 dark:text-slate-300 whitespace-pre-line">{n.body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Audit Log */}
        <section className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-4 space-y-3">
          <div className="flex items-center gap-2 border-b border-stone-200 dark:border-slate-800 pb-2">
            <FileText className="w-4 h-4 text-stone-700 dark:text-slate-300" />
            <h3 className="font-serif font-bold text-base text-stone-900 dark:text-slate-100">
              Security Audit Trail
            </h3>
          </div>
          <div className="max-h-72 overflow-y-auto space-y-2 pr-1">
            {auditLogs.map((a) => (
              <div
                key={a.id}
                className="p-2.5 rounded-xl bg-stone-50 dark:bg-slate-800/70 border border-stone-200 dark:border-slate-700 text-xs flex items-start justify-between gap-2"
              >
                <div>
                  <span className="font-mono font-bold text-stone-900 dark:text-amber-300">{a.action}</span>
                  <p className="text-[11px] font-mono text-stone-500 dark:text-slate-400">
                    actor: {a.actor} • {a.entity_type} #{a.entity_id}
                  </p>
                </div>
                <span className="font-mono text-[10px] text-stone-400">
                  {new Date(a.created_at).toLocaleTimeString()}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}

