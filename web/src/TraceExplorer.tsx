import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import type { CanvasStage } from './TraceCanvas';
import { discoveryAgentRole, isAnnualRoute, pendingClarification, traceHref, type TraceQuestion, type TraceRun, type TraceRuns, type TraceStage } from './traceRuns';

const TraceCanvas = lazy(() => import('./TraceCanvas'));

const stageTitles: Record<string, string> = {
  load_scope: 'Load evidence scope',
  resolve_request: 'Resolve request',
  acquire_filing: 'Find or acquire filing',
  retrieve_evidence: 'Retrieve evidence',
  prepare_annual_evidence: 'Prepare annual evidence',
  annual_parser_observation: 'Parser observation',
  annual_model_observation: 'Model observation',
  annual_disclosure_review: 'Review disclosures',
  annual_disclosure_reuse: 'Reuse verified disclosures',
  check_evidence: 'Check evidence',
  propose_plan: 'Propose plan',
  validate_execute: 'Validate and execute',
  return_outcome: 'Return outcome',
  recover_context: 'Recover context',
  recovery_search: 'Search for evidence',
  recovery_get_parent: 'Fetch parent context',
  recovery_get_source: 'Fetch source context',
  recovery_calculate: 'Calculate growth',
  recovery_recheck: 'Recheck evidence',
};

const stageStatuses = {
  running: 'Running', finished: 'Finished', failed: 'Failed', skipped: 'Skipped', interrupted: 'Interrupted',
};
const agentTitles = new Map([
  ['request', 'Request agent'],
  ['filing', 'Filing agent'],
  ['statement', 'Statement agent'],
  ['period', 'Period agent'],
  ['monetary', 'Monetary unit agent'],
  ['consolidation', 'Consolidation agent'],
  ['recognition', 'Revenue recognition agent'],
  ['revenue_recognition', 'Revenue recognition agent'],
  ['recognition_coverage', 'Screen recognition policies'],
  ['breakdown', 'Revenue breakdown agent'],
  ['revenue_breakdown', 'Revenue breakdown agent'],
  ['qualification', 'Revenue qualification agent'],
  ['revenue_qualification', 'Revenue qualification agent'],
  ['comparable', 'Comparability agent'],
  ['cross_reference', 'Cross-reference agent'],
]);
const agentOutcomes = new Map([
  ['selected', 'Selected'], ['reused', 'Reused'], ['no_evidence', 'No evidence'],
  ['unresolved', 'Unresolved'], ['supported', 'Evidence found'],
]);
const runStatuses = { running: 'Running', completed: 'Completed', failed: 'Failed', interrupted: 'Interrupted' };
function titleFor(stage: TraceStage) {
  const role = discoveryAgentRole(stage.kind);
  if (role === 'recognition_task') {
    const labels = stage.input?.streams;
    if (Array.isArray(labels) && labels.length) {
      return stage.input?.scope === 'shared policy' ? `Shared recognition policy · ${labels.join(', ')}`
        : `Review recognition · ${labels[0]}`;
    }
    return 'Review recognition';
  }
  return role ? agentTitles.get(role) ?? `${fieldLabel(role)} agent` : stageTitles[stage.kind] ?? fieldLabel(stage.kind);
}

function statusLabel(stage: TraceStage, status: keyof typeof stageStatuses) {
  const outcome = stage.output?.status;
  if (!discoveryAgentRole(stage.kind) || status !== 'finished' || typeof outcome !== 'string') return stageStatuses[status];
  if (discoveryAgentRole(stage.kind) === 'recognition_task') return fieldLabel(outcome);
  if (outcome === 'completed' && stage.evidence_refs?.length) return 'Evidence found';
  return agentOutcomes.get(outcome) ?? fieldLabel(outcome);
}

function displayStatus(stage: TraceStage, running: boolean): keyof typeof stageStatuses {
  const outcome = stage.output?.status;
  if (stage.status === 'finished' && discoveryAgentRole(stage.kind) && (outcome === 'skipped' || outcome === 'failed')) {
    return outcome;
  }
  return !running && stage.status === 'running' ? 'interrupted' : stage.status;
}
const modeLabel = (mode: TraceQuestion['mode']) => ({ filing: 'Selected filing',
  'one-pass': 'One pass', bounded: 'Bounded recovery', auto: 'Collection' })[mode];

function timeLabel(value: number) {
  if (value > 0 && value < .001) return '<0.001 ms';
  return `${Number(value.toFixed(3))} ms`;
}

function fieldLabel(key: string) {
  const label = key.replaceAll('_', ' ');
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function object(value: unknown): Record<string, unknown> | undefined {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? value as Record<string, unknown> : undefined;
}

function excerptLink(href: unknown): href is string {
  return typeof href === 'string' && /^\/api\/(?:sources\/.+\/citations|collection\/citations)\//.test(href);
}

function TraceValue({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span className="muted">Unavailable</span>;
  if (Array.isArray(value)) {
    if (!value.length) return <span className="muted">None</span>;
    if (value.every(item => !object(item) && !Array.isArray(item))) return value.map(String).join(', ');
    return <ol className="trace-items">{value.map((item, index) => (
      <li key={index}><TraceValue value={item} /></li>
    ))}</ol>;
  }
  const record = object(value);
  if (!record) return <span className="trace-value">{String(value)}</span>;
  if (excerptLink(record.href)) {
    return <a href={record.href} target="_blank" rel="noopener noreferrer">{String(record.title ?? 'Filing excerpt')}</a>;
  }
  const entries = Object.entries(record);
  return entries.length ? <dl className="trace-fields">{entries.map(([key, field]) => (
    <div className="pair" key={key}>
      <dt>{fieldLabel(key)}</dt><dd><TraceValue value={field} /></dd>
    </div>
  ))}</dl> : <span className="muted">None</span>;
}

function StagePayload({ label, payload }: { label: string; payload?: Record<string, unknown> }) {
  return <section className="trace-payload">
    <h3>{label}</h3>
    {payload ? <>
      <TraceValue value={payload} />
      <details><summary>View JSON</summary><pre>{JSON.stringify(payload, null, 2)}</pre></details>
    </> : <p className="muted">No {label.toLowerCase()} recorded.</p>}
  </section>;
}

type FlowStage = { stage: TraceStage; children: FlowStage[] };

function flattenFlow(nodes: FlowStage[]): TraceStage[] {
  return nodes.flatMap(({ stage, children }) => [stage, ...flattenFlow(children)]);
}

function groupEvidenceRetrieval(run: TraceRun): TraceRun & { retrievalAlias?: { from: string; to: string } } {
  const scopeIndex = run.stages.findIndex(stage => stage.kind === 'load_scope' && !stage.parent_id);
  if (run.scope !== 'collection' || scopeIndex < 1) return run;

  const scope = run.stages[scopeIndex];
  const retrieval = run.stages[scopeIndex + 1];
  if (retrieval && (retrieval.kind !== 'retrieve_evidence' || retrieval.parent_id)) return run;
  if (!retrieval && scope.status === 'finished' && run.status !== 'running') return run;

  const status = retrieval?.status ?? (scope.status === 'finished' ? 'running' : scope.status);
  const duration = retrieval?.start_ms !== undefined && retrieval.duration_ms !== undefined && scope.start_ms !== undefined
    ? retrieval.start_ms + retrieval.duration_ms - scope.start_ms
    : retrieval?.duration_ms;
  const grouped: TraceStage = {
    id: scope.id,
    kind: 'retrieve_evidence',
    status,
    start_ms: scope.start_ms,
    duration_ms: retrieval ? duration : status === 'running' ? undefined : scope.duration_ms,
    input: scope.input ? { evidence_scope: scope.input, ...retrieval?.input } : retrieval?.input,
    output: scope.output ? {
      evidence_scope: { ...scope.output, status: scope.status, duration_ms: scope.duration_ms },
      ...retrieval?.output,
    } : retrieval?.output,
    evidence_refs: [...new Set([...(scope.evidence_refs ?? []), ...(retrieval?.evidence_refs ?? [])])],
  };
  const stages = run.stages.filter(stage => stage !== retrieval).map(stage => {
    if (stage === scope) return grouped;
    return retrieval && stage.parent_id === retrieval.id ? { ...stage, parent_id: grouped.id } : stage;
  });
  return {
    ...run,
    stages,
    retrievalAlias: retrieval && { from: retrieval.id, to: grouped.id },
    currentStageId: retrieval && run.currentStageId === retrieval.id ? grouped.id : run.currentStageId,
  };
}

function positionDetails(popup: HTMLElement, anchor: HTMLElement) {
  const bounds = anchor.getBoundingClientRect();
  const { clientWidth: width, clientHeight: height } = document.documentElement;
  const margin = 12;
  const gap = 6;
  const area = anchor.closest('.ask-trace')?.getBoundingClientRect();
  const areaLeft = Math.max(0, area?.left ?? 0);
  const areaRight = Math.min(width, area?.right ?? width);
  const right = areaRight - bounds.right - margin - gap;
  const left = bounds.left - areaLeft - margin - gap;
  const below = height - bounds.bottom - margin - gap;
  const above = bounds.top - margin - gap;
  const beside = Math.max(right, left) >= 320;
  const placeRight = right >= 320;
  const placeBelow = below >= 260 || below >= above;
  const verticalSpace = placeBelow ? below : above;
  const centered = !beside && verticalSpace < 180;
  const popupWidth = Math.min(576, beside ? (placeRight ? right : left) : areaRight - areaLeft - 2 * margin);
  const popupHeight = Math.min(520, beside || centered ? height - 2 * margin : verticalSpace);
  popup.style.width = `${popupWidth}px`;
  popup.style.maxHeight = `${popupHeight}px`;

  const clamp = (value: number, limit: number) => Math.max(margin, Math.min(value, limit));
  const popupLeft = beside ? (placeRight ? bounds.right + gap : bounds.left - gap - popupWidth) : bounds.left;
  const popupTop = beside ? bounds.top : centered ? (height - popup.offsetHeight) / 2
    : placeBelow ? bounds.bottom + gap : bounds.top - gap - popup.offsetHeight;
  popup.style.left = `${Math.max(areaLeft + margin, Math.min(popupLeft, areaRight - popupWidth - margin))}px`;
  popup.style.top = `${clamp(popupTop, height - popup.offsetHeight - margin)}px`;
}

function TraceFlow({ run, visible, sourceLinks }: {
  run: ReturnType<typeof groupEvidenceRetrieval>;
  visible: boolean;
  sourceLinks: ReactNode;
}) {
  const [inspected, setInspected] = useState<string>();
  const [panelOpen, setPanelOpen] = useState(false);
  const [hovered, setHovered] = useState<string>();
  const [following, setFollowing] = useState(true);
  const [evidence, setEvidence] = useState<string>();
  const [collapsed, setCollapsed] = useState<string[]>([]);
  const [estimate, setEstimate] = useState<number>();
  const container = useRef<HTMLDivElement>(null);
  const popup = useRef<HTMLElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef<string | undefined>(undefined);
  const closeTimer = useRef<number | undefined>(undefined);
  const reposition = useRef<(() => void) | undefined>(undefined);
  const current = run.stages.find(stage => stage.id === run.currentStageId);
  const outcome = object(run.outcome);
  const answered = outcome?.status === 'answered' || outcome?.status === 'calculated' ||
    outcome?.status === 'undefined_zero_baseline' || outcome?.status === 'provisional_growth' ||
    outcome?.status === 'provisional';
  const reversed = [...run.stages].reverse();
  const lastExecuted = reversed.find(stage => stage.status !== 'skipped' && stage.kind !== 'return_outcome');
  const stopped = run.status === 'completed' && !answered
    ? run.stages.find(stage => stage.status === 'skipped' && stage.kind !== 'return_outcome' &&
      !isAnnualRoute(stage.kind) && !discoveryAgentRole(stage.kind))
    : undefined;
  const stopStage = stopped && (run.stages.find(stage => stage.id === stopped.parent_id) ??
    reversed.find(stage => stage.status === 'finished' && stage.kind !== 'return_outcome'));
  const finalStage = reversed.find(stage => stage.status === 'failed' && (!answered || !discoveryAgentRole(stage.kind))) ?? stopStage ??
    reversed.find(stage => stage.kind === (answered ? 'return_outcome' : 'check_evidence') && stage.status === 'finished') ?? lastExecuted;
  const selected = run.stages.find(stage => stage.id === (hovered ?? inspected)) ??
    (run.status === 'running' ? current : finalStage);
  const popupId = panelOpen || hovered !== undefined ? selected?.id : undefined;
  const anchor = run.status === 'running' && current?.status === 'running' ? current.start_ms : undefined;

  useEffect(() => {
    if (anchor === undefined) { setEstimate(undefined); return; }
    const receivedAt = performance.now();
    const tick = () => setEstimate(anchor + performance.now() - receivedAt);
    tick();
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const timer = window.setInterval(tick, reducedMotion ? 1000 : 125);
    return () => window.clearInterval(timer);
  }, [anchor]);

  const isRunning = run.status === 'running';
  const latestMeasurement = Math.max(0, ...run.stages.map(stage => (stage.start_ms ?? 0) + (stage.duration_ms ?? 0)));
  const estimatedServerTime = Math.max(latestMeasurement, estimate ?? 0);
  const currentParents = new Set<string>();
  let activeId = current?.id;
  for (let parent = current?.parent_id; parent; parent = run.stages.find(stage => stage.id === parent)?.parent_id) {
    currentParents.add(parent);
    if (collapsed.includes(parent)) activeId = parent;
  }
  const stagesByParent = new Map<string | undefined, TraceStage[]>();
  for (const stage of run.stages) {
    const siblings = stagesByParent.get(stage.parent_id);
    if (siblings) siblings.push(stage);
    else stagesByParent.set(stage.parent_id, [stage]);
  }
  function visibleFlow(parent?: string): FlowStage[] {
    return (stagesByParent.get(parent) ?? []).map(stage => ({
      stage, children: collapsed.includes(stage.id) ? [] : visibleFlow(stage.id),
    }));
  }
  const flow = visibleFlow();
  const visibleStages = flattenFlow(flow);
  const selectedIndex = visibleStages.findIndex(stage => stage.id === selected?.id);
  const canFollow = isRunning && (!following || inspected !== undefined);

  function describeStages(stages: FlowStage[]): CanvasStage[] {
    return stages.map(({ stage, children }) => {
      const running = isRunning && stage.status === 'running';
      const status = displayStatus(stage, isRunning);
      const duration = stage.duration_ms ?? (running && stage.start_ms !== undefined
        ? Math.max(0, estimatedServerTime - stage.start_ms) : undefined);
      const returnTo = stage.input?.return_to_stage;
      const retrievalAlias = run.retrievalAlias;
      return {
        id: stage.id, kind: stage.kind, title: titleFor(stage), status, statusLabel: statusLabel(stage, status),
        agentOutcome: discoveryAgentRole(stage.kind) && status === 'finished' && typeof stage.output?.status === 'string'
          ? stage.output.status : undefined,
        duration: duration === undefined ? undefined : timeLabel(duration), estimated: running,
        selected: selected?.id === stage.id, active: running && stage.id === activeId,
        returnTo: typeof returnTo === 'string' ? (retrievalAlias?.from === returnTo ? retrievalAlias.to : returnTo) : undefined,
        highlighted: !!evidence && !!stage.evidence_refs?.includes(evidence),
        expanded: stagesByParent.has(stage.id) ? !collapsed.includes(stage.id) : undefined,
        children: describeStages(children),
      };
    });
  }

  function selectStage(id: string) {
    cancelHoverClose();
    setHovered(undefined);
    setInspected(id);
    setFollowing(false);
    setPanelOpen(true);
  }

  function cancelHoverClose() {
    window.clearTimeout(closeTimer.current);
  }

  function hoverStage(id: string) {
    if (panelOpen) return;
    cancelHoverClose();
    setHovered(id);
  }

  function scheduleHoverClose() {
    if (panelOpen) return;
    cancelHoverClose();
    closeTimer.current = window.setTimeout(() => {
      if (!popup.current?.contains(document.activeElement)) setHovered(undefined);
    }, 200);
  }

  function stageButton(id: string) {
    return container.current?.querySelector<HTMLButtonElement>(`[data-stage-id="${CSS.escape(id)}"]`);
  }

  function toggleStage(id: string) {
    const expanded = !collapsed.includes(id);
    if (expanded) {
      for (let ancestor = selected?.parent_id; ancestor; ancestor = run.stages.find(stage => stage.id === ancestor)?.parent_id) {
        if (ancestor === id) { setInspected(id); break; }
      }
    }
    setCollapsed(expanded ? [...collapsed, id] : collapsed.filter(item => item !== id));
  }

  useLayoutEffect(() => {
    const box = popup.current;
    const node = popupId && stageButton(popupId);
    if (!visible || !box || !node) return;
    const place = () => positionDetails(box, node);
    const resize = new ResizeObserver(place);
    resize.observe(box);
    resize.observe(node);
    reposition.current = place;
    place();
    window.addEventListener('resize', place);
    window.addEventListener('scroll', place, true);
    return () => {
      resize.disconnect();
      reposition.current = undefined;
      window.removeEventListener('resize', place);
      window.removeEventListener('scroll', place, true);
    };
  }, [popupId, visible]);

  useEffect(() => {
    if (!visible) setHovered(undefined);
    return () => window.clearTimeout(closeTimer.current);
  }, [visible]);

  useEffect(() => {
    if (!visible) return;
    if (panelOpen) {
      closeButton.current?.focus({ preventScroll: true });
    } else if (returnFocus.current) {
      const id = returnFocus.current;
      returnFocus.current = undefined;
      const target = stageButton(id);
      target?.scrollIntoView({ block: 'nearest' });
      target?.focus({ preventScroll: true });
    }
  }, [panelOpen, visible]);

  function closePanel() {
    cancelHoverClose();
    if (panelOpen || popup.current?.contains(document.activeElement)) stageButton(popupId ?? '')?.focus({ preventScroll: true });
    if (panelOpen) returnFocus.current = popupId;
    setPanelOpen(false);
    setHovered(undefined);
  }

  useEffect(() => {
    if (!visible || !popupId) return;
    function dismiss(event: KeyboardEvent) {
      if (event.key !== 'Escape' || event.defaultPrevented) return;
      event.preventDefault();
      event.stopPropagation();
      closePanel();
    }
    window.addEventListener('keydown', dismiss, true);
    return () => window.removeEventListener('keydown', dismiss, true);
  }, [visible, popupId, panelOpen]);

  return <>
    <section className="panel trace-run" aria-label="Trace run">
      <div className="section-head">
        <h2>{run.question}{run.questionTruncated && '…'}</h2>
        <span className="trace-status" role="status">{runStatuses[run.status]}
          {isRunning && current && ` · ${titleFor(current)}`}</span>
      </div>
      <p className="muted trace-run-meta">{run.scope === 'collection' && run.mode !== 'auto' && 'Collection · '}{modeLabel(run.mode)}
        {run.totalMs !== undefined && ` · ${timeLabel(run.totalMs)} total server time`}
        {typeof outcome?.status === 'string' && ` · ${fieldLabel(outcome.status)}`}</p>
      {sourceLinks}
      {run.detailsOmitted && <p className="muted">Some stage details were omitted from session history.</p>}
      {!!run.omittedStages && <p className="muted">{run.omittedStages} stages omitted from the trace.</p>}
      {run.status === 'interrupted' && <p role="status">Connection ended before the final outcome. Received stages are available below.</p>}
      {run.error && <p className="error" role="alert">{run.error}</p>}
      <div ref={container} className="trace-grid">
        <section className="trace-flow" aria-labelledby="trace-flow-title">
          <div className="section-head"><h3 id="trace-flow-title">Execution flow</h3>
            <button type="button" className="trace-follow" aria-disabled={!canFollow} tabIndex={canFollow ? undefined : -1}
              onClick={() => {
                if (!canFollow) return;
                setInspected(undefined);
                setFollowing(true);
                setCollapsed(collapsed.filter(id => !currentParents.has(id)));
              }}>Follow live</button>
          </div>
          <Suspense fallback={<div className="trace-canvas" aria-busy="true" />}>
            <TraceCanvas stages={describeStages(flow)} isRunning={isRunning}
              inspectedId={panelOpen ? selected?.id : undefined}
              onMove={() => setFollowing(false)} onViewportChange={() => reposition.current?.()}
              select={selectStage} hover={hoverStage} leave={scheduleHoverClose} toggle={toggleStage} />
          </Suspense>
        </section>
        {popupId && selected && <section ref={popup} className="trace-inspector" aria-label="Stage details"
          onPointerEnter={cancelHoverClose} onPointerLeave={scheduleHoverClose}
          onFocusCapture={cancelHoverClose} onBlur={event => {
            if (!event.currentTarget.contains(event.relatedTarget)) scheduleHoverClose();
          }}>
            <div className="trace-detail-head">
              <div className="section-head">
                <h3>{titleFor(selected)}</h3>
                <button type="button" className="trace-close" aria-label="Close stage details" ref={closeButton}
                  onClick={closePanel}>×</button>
              </div>
              <p>{statusLabel(selected, displayStatus(selected, isRunning))}</p>
              <p className="muted">{selected.start_ms !== undefined && `Starts at ${timeLabel(selected.start_ms)}`}
                {selected.duration_ms !== undefined && ` · ${timeLabel(selected.duration_ms)} measured`}</p>
              <div className="trace-step-buttons">
                <button type="button" disabled={selectedIndex <= 0}
                  onClick={() => selectStage(visibleStages[selectedIndex - 1].id)}>Previous stage</button>
                <button type="button" disabled={selectedIndex < 0 || selectedIndex + 1 >= visibleStages.length}
                  onClick={() => selectStage(visibleStages[selectedIndex + 1].id)}>Next stage</button>
              </div>
            </div>
            {!!selected.evidence_refs?.length && <details className="trace-evidence" open>
              <summary>Evidence references</summary>
              <ul>{selected.evidence_refs.map(id => <li key={id}><button type="button" aria-pressed={id === evidence}
                onClick={() => setEvidence(id === evidence ? undefined : id)}>{id}</button></li>)}</ul>
            </details>}
            <StagePayload label="Input" payload={selected.input} />
            <StagePayload label="Output" payload={selected.output} />
        </section>}
      </div>
    </section>
  </>;
}

export function TraceExplorer({ visible, trace, runId, navigate, openLiveTrace, renderAnswer, renderSources }: {
  visible: boolean;
  trace: TraceRuns;
  runId: string | null;
  navigate: (href: string) => void;
  openLiveTrace: (id: string) => void;
  renderAnswer: (run: TraceRun) => ReactNode;
  renderSources: (run: TraceRun) => ReactNode;
}) {
  const [view, setView] = useState<'chat' | 'trace'>('chat');
  const [question, setQuestion] = useState('');
  const conversation = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLInputElement>(null);
  const latest = trace.runs[0];
  const clarification = pendingClarification(latest);
  const run = runId ? trace.runs.find(item => item.id === runId) : latest;
  const starting = trace.pending && !trace.runs.some(item => item.status === 'running');
  useEffect(() => {
    const log = conversation.current;
    if (visible && log) log.scrollTop = log.scrollHeight;
  }, [latest?.id, latest?.status, visible]);

  return <div className="trace-explorer ask-workspace" data-view={view} hidden={!visible}>
    <div className="ask-mobile-nav" role="group" aria-label="Ask workspace view">
      <button type="button" aria-pressed={view === 'chat'} aria-controls="ask-chat-panel"
        onClick={() => setView('chat')}>Chat</button>
      <button type="button" aria-pressed={view === 'trace'} aria-controls="ask-trace-panel"
        onClick={() => setView('trace')}>Trace</button>
    </div>
    <div className="ask-trace" id="ask-trace-panel" aria-label="Live trace">
      {run ? <TraceFlow key={run.id} run={groupEvidenceRetrieval(run)} visible={visible} sourceLinks={renderSources(run)} /> :
        <section className="panel ask-trace-empty">
          <h2>{runId ? 'Trace unavailable' : 'Live trace'}</h2>
          <p>{runId ? 'Choose a retained question in Chat.' : 'Submit a question to see the stages used to answer it.'}</p>
        </section>}
    </div>
    <section className="panel ask-chat" id="ask-chat-panel" aria-labelledby="ask-chat-title">
      <header className="section-head">
        <h2 id="ask-chat-title">Chat</h2>
        {trace.runs.length > 0 && <button type="button" disabled={!!trace.pending} onClick={() => {
          trace.clear();
          setQuestion('');
          navigate('/traces');
        }}>New chat</button>}
      </header>
      <div className="ask-messages" ref={conversation} role="log" aria-label="Conversation">
        {!trace.runs.length && !starting && <p className="muted">Include a company name or ticker and a fiscal year.</p>}
        {trace.runs.slice().reverse().map(item => <article key={item.id} className="ask-turn"
          aria-current={item.id === run?.id ? 'true' : undefined}>
          <p className="ask-question">{item.question}{item.questionTruncated && '…'}</p>
          <div className="ask-answer">
            {item.error ? <p role="alert">{item.error}</p> : item.outcome !== undefined ? renderAnswer(item) :
              <p className="muted">{item.status === 'interrupted' ? 'Connection interrupted.' : 'Checking filing evidence…'}</p>}
            {item.outcomeTruncated && <p className="muted">Some answer details exceed the trace limit.</p>}
            {renderSources(item)}
            <a href={traceHref(item.id)} onClick={event => {
              if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
              event.preventDefault();
              navigate(traceHref(item.id));
              setView('trace');
            }}>View trace<span className="visually-hidden"> for {item.question}</span></a>
          </div>
        </article>)}
        {starting && <p role="status">Starting…</p>}
        {trace.streamError && <p className="error" role="alert">{trace.streamError}</p>}
      </div>
      {latest && clarification.length > 0 && <div className="section-head" aria-label="Pending clarification">
        <span>Reply to continue this question.</span>
        <button type="button" disabled={!!trace.pending} onClick={() => {
          trace.dismissClarification(latest.id);
          setQuestion('');
          composer.current?.focus();
        }}>
          Ask a different question
        </button>
      </div>}
      <form className="ask-composer" onSubmit={event => {
        event.preventDefault();
        if (!question.trim() || trace.pending) return;
        const request: TraceQuestion = { question: question.trim(), scope: 'collection', mode: 'auto',
          clarification_context: clarification.length ? clarification : undefined };
        navigate('/traces');
        void trace.stream(request, id => { setQuestion(''); openLiveTrace(id); });
      }}>
        <label className="visually-hidden" htmlFor="ask-question">Question</label>
        <input id="ask-question" ref={composer} value={question}
          placeholder={clarification.length ? 'Reply to the clarification' : 'NVIDIA Q2 FY2024 revenue'} required
          autoComplete="off" disabled={!!trace.pending} onChange={event => setQuestion(event.target.value)} />
        <button className="primary" type="submit" disabled={!!trace.pending || !question.trim()}>Ask</button>
      </form>
    </section>
  </div>;
}
