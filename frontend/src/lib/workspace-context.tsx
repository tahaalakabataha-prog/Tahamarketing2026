import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'

/**
 * Workspace Intelligence — session-scoped context.
 * Holds:
 *  - form draft (survives navigation + refresh)
 *  - last successful result (survives navigation + refresh within same browser session)
 *  - execution status lifecycle (idle → analyzing → executing → completed / failed)
 *  - last run timestamp
 *
 * Zero backend changes: this is a pure client-side aggregation layer.
 */

export type ExecutionStatus =
  | 'idle'
  | 'analyzing'
  | 'executing'
  | 'completed'
  | 'needs_review'
  | 'failed'

export type WorkspaceResult = {
  marketing_draft?: { product: string; audience: string; sales_message: string; ideas?: Array<{name:string; headline:string; idea:string; cta:string}>; review?: {checklist:string[]; status:string}; copy_by_channel?: Record<string,string>; title: string; slogan: string; details: string; channel: string; design: string; next_step: string; notice: string }
  request_text: string
  normalized_request: Record<string, unknown>
  pipeline: {
    stages: string[]
    selected_services: string[]
    executed_services: string[]
    primary_intent?: string
    task_type?: string
    reasoning?: string[]
  }
  analysis: { customer_summary: string; market_summary: string; confidence: number }
  recommendations: {
    decision: string
    services: string[]
    campaign: string[]
    pricing: string[]
    next_actions: string[]
    confidence: number
  }
  growth_plan: {
    summary: string
    decision: string
    sales: { sales_summary?: string; sales_playbook?: string[]; pipeline_actions?: string[] }
    campaign: { campaign_summary?: string; campaign_angles?: string[]; launch_sequence?: string[] }
    content: { content_summary?: string; messaging_pillars?: string[]; content_plan?: string[] }
    confidence: number
  }
  next_steps: string[]
  executed_processes: Array<{
    process_id: string
    name: string
    state: string
    completed_capabilities: string[]
    failed_capabilities: string[]
    execution_sequence: string[]
  }>
  service_results: Record<string, unknown>
  business_process?: {
    process_id: string
    run_id?: string
    name: string
    state: string
    completed_capabilities: string[]
    failed_capabilities: string[]
    execution_sequence: string[]
  }
  errors: Array<{ service_key: string; error_type: string; message: string }>
}

export type WorkspaceFormDraft = {
  objective: string
  sector: string
  customer_description: string
}

const DEFAULT_FORM: WorkspaceFormDraft = {
  objective: '',
  sector: '',
  customer_description: '',
}

const FORM_KEY = 'tmb-workspace-form'
const RESULT_KEY = 'tmb-workspace-last-result'
const STATUS_KEY = 'tmb-workspace-last-status'
const RUN_AT_KEY = 'tmb-workspace-last-run-at'

type WorkspaceContextValue = {
  form: WorkspaceFormDraft
  updateForm: (patch: Partial<WorkspaceFormDraft>) => void
  resetForm: () => void
  lastResult: WorkspaceResult | null
  setLastResult: (result: WorkspaceResult | null) => void
  status: ExecutionStatus
  setStatus: (status: ExecutionStatus) => void
  lastRunAt: string | null
  markRunStart: () => void
  markRunEnd: (kind: 'completed' | 'failed' | 'needs_review') => void
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null)

function readJson<T>(key: string, fallback: T): T {
  if (typeof window === 'undefined') return fallback
  try {
    const raw = window.localStorage.getItem(key)
    if (!raw) return fallback
    return JSON.parse(raw) as T
  } catch {
    return fallback
  }
}

function writeJson(key: string, value: unknown) {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch {
    /* storage may be unavailable; ignore silently */
  }
}

function clearKey(key: string) {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.removeItem(key)
  } catch {
    /* ignore */
  }
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [form, setForm] = useState<WorkspaceFormDraft>(() =>
    readJson<WorkspaceFormDraft>(FORM_KEY, DEFAULT_FORM),
  )
  const [lastResult, setLastResultState] = useState<WorkspaceResult | null>(() =>
    readJson<WorkspaceResult | null>(RESULT_KEY, null),
  )
  const [status, setStatusState] = useState<ExecutionStatus>(() =>
    readJson<ExecutionStatus>(STATUS_KEY, lastResultInitial()),
  )
  const [lastRunAt, setLastRunAt] = useState<string | null>(() =>
    readJson<string | null>(RUN_AT_KEY, null),
  )

  // Persist form
  useEffect(() => { writeJson(FORM_KEY, form) }, [form])
  useEffect(() => {
    if (lastResult) writeJson(RESULT_KEY, lastResult)
    else clearKey(RESULT_KEY)
  }, [lastResult])
  useEffect(() => { writeJson(STATUS_KEY, status) }, [status])
  useEffect(() => {
    if (lastRunAt) writeJson(RUN_AT_KEY, lastRunAt)
    else clearKey(RUN_AT_KEY)
  }, [lastRunAt])

  const updateForm = useCallback((patch: Partial<WorkspaceFormDraft>) => {
    setForm((current) => ({ ...current, ...patch }))
  }, [])

  const resetForm = useCallback(() => setForm(DEFAULT_FORM), [])
  const setLastResult = useCallback((r: WorkspaceResult | null) => setLastResultState(r), [])
  const setStatus = useCallback((s: ExecutionStatus) => setStatusState(s), [])

  const markRunStart = useCallback(() => {
    setStatusState('analyzing')
    // brief transition to "executing" so the timeline animates naturally
    window.setTimeout(() => setStatusState((current) => (current === 'analyzing' ? 'executing' : current)), 320)
  }, [])

  const markRunEnd = useCallback((kind: 'completed' | 'failed' | 'needs_review') => {
    setStatusState(kind)
    setLastRunAt(new Date().toISOString())
  }, [])

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      form, updateForm, resetForm,
      lastResult, setLastResult,
      status, setStatus,
      lastRunAt, markRunStart, markRunEnd,
    }),
    [form, updateForm, resetForm, lastResult, setLastResult, status, setStatus, lastRunAt, markRunStart, markRunEnd],
  )

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
}

function lastResultInitial(): ExecutionStatus {
  const cached = readJson<WorkspaceResult | null>(RESULT_KEY, null)
  return cached ? 'completed' : 'idle'
}

export function useWorkspace() {
  const ctx = useContext(WorkspaceContext)
  if (!ctx) throw new Error('useWorkspace must be used within WorkspaceProvider')
  return ctx
}
