import React from 'react'
import { Activity, Bot, CheckCircle2, Eye, BellRing, QrCode, SearchCode } from 'lucide-react'
import type { AgentTraceEvent } from '../types'

interface AgentTimelineProps {
  events: AgentTraceEvent[]
}

const AGENT_STYLES: Record<string, { badge: string; icon: React.ReactNode }> = {
  Orchestrator: {
    badge: 'bg-stone-800 text-amber-200 dark:bg-slate-700 dark:text-amber-300',
    icon: <Activity className="w-3.5 h-3.5" />,
  },
  Intake: {
    badge: 'bg-blue-100 text-blue-800 dark:bg-blue-950 dark:text-blue-300',
    icon: <Eye className="w-3.5 h-3.5" />,
  },
  Matcher: {
    badge: 'bg-amber-100 text-amber-900 dark:bg-amber-950 dark:text-amber-300',
    icon: <SearchCode className="w-3.5 h-3.5" />,
  },
  Verifier: {
    badge: 'bg-purple-100 text-purple-900 dark:bg-purple-950 dark:text-purple-300',
    icon: <CheckCircle2 className="w-3.5 h-3.5" />,
  },
  Notifier: {
    badge: 'bg-emerald-100 text-emerald-900 dark:bg-emerald-950 dark:text-emerald-300',
    icon: <BellRing className="w-3.5 h-3.5" />,
  },
  Handover: {
    badge: 'bg-rose-100 text-rose-900 dark:bg-rose-950 dark:text-rose-300',
    icon: <QrCode className="w-3.5 h-3.5" />,
  },
}

export const AgentTimeline: React.FC<AgentTimelineProps> = ({ events }) => {
  return (
    <aside className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 border border-amber-900/15 dark:border-slate-800 p-4 flex flex-col max-h-[680px]">
      <div className="flex items-center justify-between border-b border-stone-200 dark:border-slate-800 pb-3 mb-3">
        <div className="flex items-center gap-2">
          <Bot className="w-4 h-4 text-red-700 dark:text-amber-400" />
          <h2 className="font-serif font-bold text-base text-stone-900 dark:text-slate-100">
            Agent Activity Log
          </h2>
        </div>
        <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-stone-100 dark:bg-slate-800 text-stone-600 dark:text-slate-400">
          {events.length} events
        </span>
      </div>

      <div aria-live="polite" className="overflow-y-auto space-y-2.5 pr-1 flex-1">
        {events.length === 0 ? (
          <p className="text-xs font-mono text-stone-500 dark:text-slate-400 py-6 text-center">
            Waiting for multi-agent pipeline activity...
          </p>
        ) : (
          events.map((ev, idx) => {
            const style = AGENT_STYLES[ev.agent_name] || AGENT_STYLES.Orchestrator
            const ts = ev.created_at || ev.timestamp
            const timeLabel = ts ? new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : ''
            return (
              <div
                key={ev.id ? `ev-${ev.id}` : `ws-${idx}-${ev.state}`}
                className="relative pl-4 border-l-2 border-amber-700/30 dark:border-slate-700 pb-2"
              >
                <span className="absolute -left-[5px] top-1.5 w-2 h-2 rounded-full bg-red-600 dark:bg-amber-400" />
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-mono font-bold ${style.badge}`}>
                    {style.icon}
                    {ev.agent_name}
                  </span>
                  <span className="font-mono text-[10px] text-stone-400 dark:text-slate-500">
                    {timeLabel}
                  </span>
                </div>
                <p className="font-mono text-[10px] uppercase tracking-wider text-amber-800 dark:text-amber-400 mb-0.5">
                  {ev.state}
                </p>
                <p className="text-xs text-stone-700 dark:text-slate-300 leading-relaxed">
                  {ev.message}
                </p>
              </div>
            )
          })
        )}
      </div>
    </aside>
  )
}

