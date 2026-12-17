import { useRef, useState } from 'react';

type ClarificationTurn = { question: string; reason: 'issuer' | 'year' | 'quarter' | 'operation' };

export type TraceQuestion = {
  question: string;
} & ({ scope: 'filing'; source_id: string; mode: 'filing' } |
  { scope: 'collection'; mode: 'auto' | 'one-pass' | 'bounded'; clarification_context?: ClarificationTurn[] });

export type TraceStage = {
  id: string;
  kind: string;
  parent_id?: string;
  status: 'running' | 'finished' | 'failed' | 'skipped';
  start_ms?: number;
  duration_ms?: number;
  input?: Record<string, unknown>;
  output?: Record<string, unknown>;
  evidence_refs?: string[];
};

export const annualRoutes = [
  ['annual_parser_observation', 'annual_model_observation'],
  ['annual_disclosure_review', 'annual_disclosure_reuse'],
];

export function isAnnualRoute(kind: string) {
  return annualRoutes.some(routes => routes.includes(kind));
}

export function discoveryAgentRole(kind: string) {
  const prefix = 'discovery_agent_';
  return kind.startsWith(prefix) ? kind.slice(prefix.length) : undefined;
}

type TraceEvent = { version: 1; run_id: string; sequence: number } & (
  ({ type: 'run-start'; question_truncated?: boolean } & TraceQuestion) |
  { type: 'stage-start' | 'stage-finish' | 'stage-skip'; stage: TraceStage } |
  { type: 'terminal'; total_ms: number; outcome?: unknown; error?: string; omitted_stages?: number; outcome_truncated?: boolean }
);

export type TraceRun = TraceQuestion & {
  version: 1;
  id: string;
  sequence: number;
  origin: 'explorer' | 'inspector';
  status: 'running' | 'completed' | 'failed' | 'interrupted';
  stages: TraceStage[];
  currentStageId?: string;
  totalMs?: number;
  outcome?: unknown;
  outcomeTruncated?: boolean;
  error?: string;
  detailsOmitted?: boolean;
  omittedStages?: number;
  questionTruncated?: boolean;
  clarificationDismissed?: boolean;
};

const storageKey = 'frag.trace-runs.v1';
const maximumRuns = 10;
const maximumStoredCharacters = 2_000_000;

function loadRuns(): TraceRun[] {
  try {
    const value = JSON.parse(sessionStorage.getItem(storageKey) ?? '[]');
    if (Array.isArray(value)) {
      return value.filter((run): run is TraceRun => run?.version === 1 &&
        typeof run.id === 'string' && Array.isArray(run.stages)).slice(0, maximumRuns)
        .map(run => run.status === 'running' ? { ...run, status: 'interrupted' } : run);
    }
  } catch {
    // A blocked or expired storage area does not prevent asking a question.
  }
  return [];
}

function saveRuns(runs: TraceRun[]) {
  try {
    let serialized = JSON.stringify(runs);
    if (serialized.length > maximumStoredCharacters) {
      serialized = JSON.stringify(runs.map(run => ({
        ...run,
        detailsOmitted: true,
        stages: run.stages.map(stage => ({
          ...stage,
          input: ['resolve_request', 'discovery_agent_recognition_task'].includes(stage.kind) ? stage.input :
            typeof stage.input?.return_to_stage === 'string' ? { return_to_stage: stage.input.return_to_stage } : undefined,
          output: stage.kind === 'resolve_request' ? stage.output :
            discoveryAgentRole(stage.kind) && stage.output ? {
              status: stage.output.status,
              reason: stage.output.reason,
            } : undefined,
        })),
      })));
    }
    if (serialized.length <= maximumStoredCharacters) sessionStorage.setItem(storageKey, serialized);
  } catch {
    // The current tab can continue with its in-memory runs if storage is unavailable.
  }
}

export function traceHref(id: string) {
  return `/traces?run=${encodeURIComponent(id)}`;
}

export function questionPath(question: TraceQuestion) {
  return question.scope === 'filing'
    ? `/api/sources/${encodeURIComponent(question.source_id)}/lookup`
    : '/api/collection/lookup';
}

function questionRequest(question: TraceQuestion, trace: 'stream' | 'completed'): RequestInit {
  return {
    method: 'POST', cache: 'no-store',
    headers: { 'X-Frag-Ask': '1', 'Content-Type': 'application/json' },
    body: JSON.stringify({ question: question.question, mode: question.mode, trace,
      clarification_context: question.scope === 'collection' ? question.clarification_context : undefined }),
  };
}

export function pendingClarification(run: TraceRun | undefined): ClarificationTurn[] {
  if (run?.scope !== 'collection' || run.clarificationDismissed) return [];
  const status = (run.outcome as { status?: string } | undefined)?.status;
  const clarification = run.stages.find(stage => stage.kind === 'resolve_request')?.output?.clarification;
  const context = run.clarification_context ?? [];
  if (status === 'clarify' && !run.questionTruncated &&
      (clarification === 'issuer' || clarification === 'year' || clarification === 'quarter' ||
       clarification === 'operation')) {
    return [...context, { question: run.question, reason: clarification }];
  }
  if (run.status === 'interrupted' || run.status === 'failed' || status === 'model_unavailable' ||
      status === 'model_timeout' || status === 'invalid_plan' || status === 'question_too_long') return context;
  return [];
}

function applyEvent(run: TraceRun | undefined, event: TraceEvent, origin: TraceRun['origin']): TraceRun {
  if (event.version !== 1) throw new Error('This trace version is unavailable.');
  if (!run && event.type === 'run-start') {
    const question: TraceQuestion = event.scope === 'filing'
      ? { scope: 'filing', source_id: event.source_id, mode: 'filing', question: event.question }
      : { scope: 'collection', mode: event.mode, question: event.question };
    return { ...question, version: 1, id: event.run_id, sequence: event.sequence, origin,
      questionTruncated: event.question_truncated, status: 'running', stages: [] };
  }
  if (!run || event.run_id !== run.id || event.type === 'run-start' ||
      event.sequence !== run.sequence + 1 || run.status !== 'running') {
    throw new Error('The trace stream was interrupted.');
  }
  const next = { ...run, sequence: event.sequence };
  if (event.type === 'terminal') {
    return {
      ...next, totalMs: event.total_ms, outcome: event.outcome, outcomeTruncated: event.outcome_truncated,
      error: event.error, omittedStages: event.omitted_stages,
      status: event.error ? 'failed' : 'completed',
    };
  }
  const stage = event.stage;
  const existing = run.stages.find(candidate => candidate.id === stage.id);
  const merged = { ...existing, ...stage };
  const stages = existing ? run.stages.map(candidate => candidate.id === stage.id ? merged : candidate)
    : [...run.stages, merged];
  const active = stages.filter(candidate => candidate.status === 'running').at(-1);
  return { ...next, stages, currentStageId: active?.id ?? stage.id };
}

async function readEvents(stream: ReadableStream<Uint8Array>, handleEvent: (event: TraceEvent) => void) {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  try {
    for (;;) {
      const { done, value } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split('\n');
      pending = lines.pop() ?? '';
      for (const line of lines) {
        if (line.trim()) handleEvent(JSON.parse(line));
      }
      if (done) {
        if (pending.trim()) handleEvent(JSON.parse(pending));
        break;
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}

export function useTraceRuns() {
  const [runs, setRuns] = useState(loadRuns);
  const retained = useRef(runs);
  const active = useRef(false);
  const [pending, setPending] = useState<TraceQuestion>();
  const [streamError, setStreamError] = useState('');

  function retain(run: TraceRun) {
    const others = retained.current.filter(item => item.id !== run.id);
    const position = retained.current.findIndex(item => item.id === run.id);
    others.splice(Math.max(position, 0), 0, run);
    const updated = others.slice(0, maximumRuns);
    retained.current = updated;
    setRuns(updated);
    saveRuns(updated);
  }

  async function stream(question: TraceQuestion, onStart: (id: string) => void) {
    if (active.current) return;
    active.current = true;
    setPending(question);
    setStreamError('');
    const received: { run?: TraceRun } = {};
    try {
      const response = await fetch(questionPath(question), questionRequest(question, 'stream'));
      if (!response.ok) {
        const problem = await response.json().catch(() => null);
        throw new Error(problem?.error ?? 'The question could not start.');
      }
      if (!response.body) throw new Error('The trace stream is unavailable.');
      await readEvents(response.body, event => {
        const starting = !received.run;
        received.run = applyEvent(received.run, event, 'explorer');
        if (starting && received.run.scope === 'collection' && question.scope === 'collection') {
          received.run = { ...received.run, clarification_context: question.clarification_context };
        }
        retain(received.run);
        if (starting) onStart(received.run.id);
      });
      if (!received.run) throw new Error('The question could not start.');
    } catch (error) {
      if (!received.run) setStreamError(error instanceof Error && !(error instanceof SyntaxError)
        ? error.message : 'The question could not start.');
    } finally {
      if (received.run?.status === 'running') retain({ ...received.run, status: 'interrupted' });
      active.current = false;
      setPending(undefined);
    }
  }

  async function complete<T>(question: TraceQuestion) {
    const response = await fetch(questionPath(question), questionRequest(question, 'completed'));
    const data = await response.json().catch(() => null);
    if (!data) throw new Error(`Request failed (${response.status}).`);
    const { explorer_trace: trace, ...answer } = data;
    let run: TraceRun | undefined;
    if (trace?.version === 1 && Array.isArray(trace.events)) {
      try {
        for (const event of trace.events) run = applyEvent(run, event, 'inspector');
      } catch {
        if (run?.status === 'running') run = { ...run, status: 'interrupted' };
      }
      if (run) {
        run = response.ok ? { ...run, outcome: run.outcome ?? answer, status: 'completed' }
          : { ...run, error: answer.error, status: 'failed' };
        retain(run);
      }
    }
    return { answer: response.ok ? answer as T : undefined, id: run?.id,
      error: response.ok ? '' : answer.error ?? `Request failed (${response.status}).` };
  }

  function clear() {
    if (active.current) return;
    retained.current = [];
    setRuns([]);
    try { sessionStorage.removeItem(storageKey); } catch { /* Storage can be disabled. */ }
  }

  function dismissClarification(id: string) {
    const run = retained.current.find(item => item.id === id);
    if (run) retain({ ...run, clarificationDismissed: true });
  }

  return { runs, pending, streamError, stream, complete, clear, dismissClarification };
}

export type TraceRuns = ReturnType<typeof useTraceRuns>;
