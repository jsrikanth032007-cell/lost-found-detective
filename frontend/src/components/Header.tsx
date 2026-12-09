import React from 'react'
import { Moon, Play, Radio, Search, Shield, Sun, FilePlus2, ClipboardList } from 'lucide-react'

export type ActiveTab = 'board' | 'report_lost' | 'report_found' | 'staff'

interface HeaderProps {
  activeTab: ActiveTab
  onSelectTab: (tab: ActiveTab) => void
  darkMode: boolean
  onToggleDark: () => void
  wsConnected: boolean
  aiMode: string
  demoRunning: boolean
  onRunDemo: () => void
  matchCount: number
  escalatedCount: number
}

export const Header: React.FC<HeaderProps> = ({
  activeTab,
  onSelectTab,
  darkMode,
  onToggleDark,
  wsConnected,
  aiMode,
  demoRunning,
  onRunDemo,
  matchCount,
  escalatedCount,
}) => {
  const tabs: { id: ActiveTab; label: string; icon: React.ReactNode; badge?: number }[] = [
    { id: 'board', label: 'Case Board', icon: <ClipboardList className="w-4 h-4" />, badge: matchCount },
    { id: 'report_lost', label: 'Report Lost', icon: <FilePlus2 className="w-4 h-4" /> },
    { id: 'report_found', label: 'Report Found', icon: <Search className="w-4 h-4" /> },
    { id: 'staff', label: 'Staff Ops', icon: <Shield className="w-4 h-4" />, badge: escalatedCount || undefined },
  ]

  return (
    <header className="sticky top-0 z-30 border-b border-amber-900/15 dark:border-slate-800 bg-[#fbf6ec]/95 dark:bg-slate-950/95 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-3 sm:px-6 py-3 flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-700 dark:bg-amber-500 text-white dark:text-slate-950 flex items-center justify-center shadow-md font-serif text-xl font-bold">
              🔎
            </div>
            <div>
              <h1 className="font-serif text-lg sm:text-xl font-extrabold tracking-tight text-stone-900 dark:text-slate-100 leading-tight">
                Lost &amp; Found Detective
              </h1>
              <p className="font-mono text-[11px] uppercase tracking-wider text-amber-800 dark:text-amber-400">
                Multi-Agent Campus Evidence Bureau
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 flex-wrap">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono border ${
                wsConnected
                  ? 'bg-emerald-100/80 text-emerald-800 border-emerald-300 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800'
                  : 'bg-amber-100 text-amber-800 border-amber-300 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800'
              }`}
            >
              <Radio className={`w-3 h-3 ${wsConnected ? 'animate-pulse' : ''}`} />
              {wsConnected ? 'WS LIVE' : 'WS SYNC'}
            </span>

            <span className="hidden sm:inline-flex items-center px-2.5 py-1 rounded-full text-[11px] font-mono bg-stone-200/80 text-stone-700 border border-stone-300 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700">
              AI: {aiMode}
            </span>

            <button
              onClick={onRunDemo}
              disabled={demoRunning}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-red-700 hover:bg-red-800 disabled:opacity-60 text-white shadow-sm transition cursor-pointer"
            >
              <Play className="w-3.5 h-3.5 fill-current" />
              {demoRunning ? 'Running Agents...' : 'Run Demo'}
            </button>

            <button
              onClick={onToggleDark}
              aria-label="Toggle theme"
              aria-pressed={darkMode}
              className="p-2 rounded-lg border border-stone-300 dark:border-slate-700 bg-white/80 dark:bg-slate-900 text-stone-700 dark:text-slate-200 hover:bg-stone-100 dark:hover:bg-slate-800 transition cursor-pointer"
            >
              {darkMode ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        <nav role="tablist" aria-label="Case Board sections" className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
          {tabs.map((tab) => {
            const active = activeTab === tab.id
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={active}
                onClick={() => onSelectTab(tab.id)}
                className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs sm:text-sm font-medium whitespace-nowrap transition cursor-pointer ${
                  active
                    ? 'bg-stone-900 text-amber-50 dark:bg-amber-500 dark:text-slate-950 shadow-sm'
                    : 'text-stone-700 dark:text-slate-300 hover:bg-amber-900/10 dark:hover:bg-slate-800'
                }`}
              >
                {tab.icon}
                <span>{tab.label}</span>
                {tab.badge !== undefined && tab.badge > 0 && (
                  <span
                    className={`px-1.5 py-0.5 rounded-full text-[10px] font-mono font-bold ${
                      active
                        ? 'bg-amber-500 text-stone-950 dark:bg-slate-950 dark:text-amber-300'
                        : 'bg-amber-200/80 text-amber-900 dark:bg-slate-800 dark:text-amber-300'
                    }`}
                  >
                    {tab.badge}
                  </span>
                )}
              </button>
            )
          })}
        </nav>
      </div>
    </header>
  )
}

