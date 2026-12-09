import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { api, getAgentWebSocketUrl, HAS_EXTERNAL_BACKEND } from './api'
import { AgentTimeline } from './components/AgentTimeline'
import { CaseBoard } from './components/CaseBoard'
import { Header, type ActiveTab } from './components/Header'
import { ReportForm } from './components/ReportForm'

const ClaimModal = lazy(() => import('./components/ClaimModal').then((m) => ({ default: m.ClaimModal })))
const StaffDashboard = lazy(() =>
  import('./components/StaffDashboard').then((m) => ({ default: m.StaffDashboard }))
)
import type {
  AgentTraceEvent,
  AuditLogItem,
  CampusZoneNode,
  DuplicateCandidate,
  ItemPublic,
  MatchPublic,
  NotificationItem,
  StaffStats,
} from './types'

export default function App() {
  const [activeTab, setActiveTab] = useState<ActiveTab>('board')
  const [darkMode, setDarkMode] = useState(false)
  const [wsConnected, setWsConnected] = useState(false)
  const [demoRunning, setDemoRunning] = useState(false)
  const [banner, setBanner] = useState<string | null>(null)

  const [zones, setZones] = useState<CampusZoneNode[]>([])
  const [items, setItems] = useState<ItemPublic[]>([])
  const [matches, setMatches] = useState<MatchPublic[]>([])
  const [traces, setTraces] = useState<AgentTraceEvent[]>([])
  const [stats, setStats] = useState<StaffStats | null>(null)
  const [duplicates, setDuplicates] = useState<DuplicateCandidate[]>([])
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([])
  const [selectedMatch, setSelectedMatch] = useState<MatchPublic | null>(null)

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode)
  }, [darkMode])

  const loadAll = useCallback(async () => {
    try {
      const [g, itms, mtchs, trcs, st, dups, notifs, aud] = await Promise.all([
        api.getCampusGraph(),
        api.listItems(),
        api.listMatches(),
        api.getTraces(),
        api.getStaffStats(),
        api.getDuplicates(),
        api.getNotifications(),
        api.getAuditLogs(),
      ])
      setZones(g.zones)
      setItems(itms)
      setMatches(mtchs)
      setTraces(trcs)
      setStats(st)
      setDuplicates(dups)
      setNotifications(notifs)
      setAuditLogs(aud)
    } catch (err) {
      console.error('Failed to sync case board:', err)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const wsConnectedRef = useRef(false)
  wsConnectedRef.current = wsConnected

  // WebSocket live agent stream (with polling fallback only when WS is inactive)
  useEffect(() => {
    let ws: WebSocket | null = null
    let timer: number | null = null
    let closed = false

    const isServerlessBackend = !HAS_EXTERNAL_BACKEND && window.location.hostname.endsWith('.vercel.app')
    const connect = () => {
      if (closed || isServerlessBackend) return
      ws = new WebSocket(getAgentWebSocketUrl())
      ws.onopen = () => setWsConnected(true)
      ws.onclose = () => {
        setWsConnected(false)
        if (!closed && (window.location.hostname === '127.0.0.1' || window.location.hostname === 'localhost')) {
          timer = window.setTimeout(connect, 2500)
        }
      }
      ws.onerror = () => {
        setWsConnected(false)
      }
      ws.onmessage = (msg) => {
        try {
          const ev = JSON.parse(msg.data) as AgentTraceEvent
          setTraces((prev) => [ev, ...prev].slice(0, 60))
        } catch {
          // ignore malformed event
        }
      }
    }
    connect()

    const pollTimer = window.setInterval(() => {
      if (!closed && !wsConnectedRef.current) {
        api.getTraces().then(setTraces).catch(() => {})
      }
    }, 5000)

    return () => {
      closed = true
      if (timer) window.clearTimeout(timer)
      window.clearInterval(pollTimer)
      ws?.close()
    }
  }, [])

  const handleRunDemo = async () => {
    setDemoRunning(true)
    setBanner(null)
    try {
      const res = await api.runDemo()
      setActiveTab('board')
      setBanner(res.message)
      await loadAll()
    } catch (err) {
      setBanner(err instanceof Error ? err.message : 'Demo run failed')
    } finally {
      setDemoRunning(false)
    }
  }

  return (
    <div className="min-h-screen corkboard-bg text-stone-900 dark:text-slate-100">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3 focus:py-2 focus:rounded-lg focus:bg-stone-900 focus:text-amber-100 focus:text-xs focus:font-bold"
      >
        Skip to main content
      </a>

      <Header
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        darkMode={darkMode}
        onToggleDark={() => setDarkMode((d) => !d)}
        wsConnected={wsConnected}
        aiMode={stats?.ai_mode || 'Deterministic Mock'}
        demoRunning={demoRunning}
        onRunDemo={handleRunDemo}
        matchCount={matches.filter((m) => m.status !== 'Rejected').length}
        escalatedCount={stats?.escalated_count || 0}
      />

      <main id="main-content" tabIndex={-1} className="max-w-7xl mx-auto px-3 sm:px-6 py-5 space-y-5 focus:outline-none">
        {banner && (
          <div
            role="status"
            aria-live="polite"
            className="pin-card rounded-xl bg-amber-100 dark:bg-amber-950/70 border border-amber-400 dark:border-amber-700 px-4 py-2.5 text-xs sm:text-sm font-medium text-amber-950 dark:text-amber-100 flex items-center justify-between gap-3"
          >
            <span>{banner}</span>
            <button
              onClick={() => setBanner(null)}
              className="font-mono text-xs underline cursor-pointer shrink-0"
            >
              Dismiss
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 xl:grid-cols-4 gap-6 items-start">
          <div className="xl:col-span-3 space-y-6">
            {activeTab === 'board' && (
              <CaseBoard
                matches={matches}
                items={items}
                onOpenClaim={(m) => setSelectedMatch(m)}
              />
            )}

            {activeTab === 'report_lost' && (
              <ReportForm
                kind="lost"
                zones={zones}
                onSubmitted={async () => {
                  await loadAll()
                }}
              />
            )}

            {activeTab === 'report_found' && (
              <ReportForm
                kind="found"
                zones={zones}
                onSubmitted={async () => {
                  await loadAll()
                }}
              />
            )}

            {activeTab === 'staff' && (
              <Suspense
                fallback={
                  <div className="pin-card rounded-2xl bg-[#fffdf8] dark:bg-slate-900 p-8 text-center text-xs font-mono">
                    Loading Staff Ops...
                  </div>
                }
              >
                <StaffDashboard
                  stats={stats}
                  duplicates={duplicates}
                  matches={matches}
                  items={items}
                  notifications={notifications}
                  auditLogs={auditLogs}
                  onRefresh={loadAll}
                />
              </Suspense>
            )}
          </div>

          <div className="xl:col-span-1 xl:sticky xl:top-32">
            <AgentTimeline events={traces} />
          </div>
        </div>
      </main>

      {selectedMatch && (
        <Suspense fallback={null}>
          <ClaimModal
            match={selectedMatch}
            onClose={() => setSelectedMatch(null)}
            onUpdated={loadAll}
          />
        </Suspense>
      )}
    </div>
  )
}

