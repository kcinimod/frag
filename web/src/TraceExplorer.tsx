import { useEffect, useState, type ReactNode } from 'react';
import { traceHref, type TraceQuestion, type TraceRun, type TraceRuns, type TraceStage } from './traceRuns';

const stageTitles: Record<string, string> = {
  load_scope: 'Load evidence scope',
  resolve_request: 'Resolve request',
  retrieve_evidence: 'Retrieve evidence',
  check_evidence: 'Check evidence',
  propose_plan: 'Propose plan',
  validate_execute: 'Validate and execute',
  return_outcome: 'Return outcome',
  recover_context: 'Recover context',
  recovery_search: 'Search for evidence',
  recovery_get_parent: 'Fetch parent context',
  recovery_get_source: 'Fetch source context',
  recovery_calculate: 'Calculate growth',
};

const stageStatuses = {
  running: 'Running', finished: 'Finished', failed: 'Failed', skipped: 'Skipped', interrupted: 'Interrupted',
};
const runStatuses = { running: 'Running', completed: 'Completed', failed: 'Failed', interrupted: 'Interrupted' };
const titleFor = (stage: TraceStage) => stageTitles[stage.kind] ?? fieldLabel(stage.kind);
const modeLabel = (mode: TraceQuestion['mode']) => ({ filing: 'Selected filing',
  'one-pass': 'One pass', bounded: 'Bounded recovery' })[mode];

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

function TraceFlow({ run, answer }: { run: TraceRun; answer: ReactNode }) {
  const [inspected, setInspected] = useState<string>();
  const [evidence, setEvidence] = useState<string>();
  const [collapsed, setCollapsed] = useState<string[]>([]);
  const [estimate, setEstimate] = useState<number>();
  const current = run.stages.find(stage => stage.id === run.currentStageId);
  const outcome = object(run.outcome);
  const reversed = [...run.stages].reverse();
  const lastExecuted = reversed.find(stage => stage.status !== 'skipped' && stage.kind !== 'return_outcome');
  const stopped = run.status === 'completed'
    ? run.stages.find(stage => stage.status === 'skipped' && stage.kind !== 'return_outcome')
    : undefined;
  const stopStage = stopped && (run.stages.find(stage => stage.id === stopped.parent_id) ??
    reversed.find(stage => stage.status === 'finished' && stage.kind !== 'return_outcome'));
  const answered = outcome?.status === 'answered' || outcome?.status === 'calculated' ||
    outcome?.status === 'undefined_zero_baseline';
  const finalStage = reversed.find(stage => stage.status === 'failed') ?? stopStage ??
    reversed.find(stage => stage.kind === (answered ? 'return_outcome' : 'check_evidence') && stage.status === 'finished') ?? lastExecuted;
  const selected = run.stages.find(stage => stage.id === inspected) ??
    (run.status === 'running' ? current : finalStage);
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
  const canFollow = isRunning && inspected !== undefined;

  function renderStages(nodes: FlowStage[], nested = false): ReactNode {
    if (!nodes.length) return null;
    return <ol className="trace-stage-list" role="list">{nodes.map(({ stage, children }, index) => {
      const hasChildren = stagesByParent.has(stage.id);
      const expanded = !collapsed.includes(stage.id);
      const running = isRunning && stage.status === 'running';
      const status = !isRunning && stage.status === 'running' ? 'interrupted' : stage.status;
      const label = stageStatuses[status];
      const duration = stage.duration_ms ?? (running && stage.start_ms !== undefined
        ? Math.max(0, estimatedServerTime - stage.start_ms) : undefined);
      const highlighted = !!evidence && !!stage.evidence_refs?.includes(evidence);

      return <li key={stage.id}>
        {(nested || index > 0 || status !== 'finished') && (
          <span className="trace-connector" data-status={status} data-active={running && stage.id === activeId}
            aria-hidden="true">
            <span className="trace-connector-fill" />
          </span>
        )}
        <div className="trace-node" data-status={status}>
          <button type="button" className="trace-stage"
            aria-label={`${titleFor(stage)} ${label}`} aria-pressed={selected?.id === stage.id}
            aria-description={duration === undefined ? undefined : `${timeLabel(duration)}${running ? ' estimated' : ' measured'}`}
            onClick={() => setInspected(stage.id)}>
            <span className="trace-stage-name">{titleFor(stage)}{highlighted && <small>Evidence linked</small>}</span>
            <span className="trace-stage-status">{label}</span>
            {duration !== undefined && <span className="trace-duration">{timeLabel(duration)}{running && ' est.'}</span>}
          </button>
          {hasChildren && <button className="trace-expand" type="button" aria-expanded={expanded}
            aria-label={`${expanded ? 'Collapse' : 'Expand'} ${titleFor(stage)}`}
            onClick={() => {
              if (expanded) setInspected(stage.id);
              setCollapsed(expanded ? [...collapsed, stage.id] : collapsed.filter(id => id !== stage.id));
            }}>{expanded ? '−' : '+'}</button>}
        </div>
        {renderStages(children, true)}
      </li>;
    })}</ol>;
  }

  return <>
    <section className="panel trace-run" aria-label="Trace run">
      <div className="section-head">
        <h2>{run.question}{run.questionTruncated && '…'}</h2>
        <span className="trace-status" role="status">{runStatuses[run.status]}
          {isRunning && current && ` · ${titleFor(current)}`}</span>
      </div>
      <p className="muted trace-run-meta">{run.scope === 'collection' && 'Collection · '}{modeLabel(run.mode)}
        {run.totalMs !== undefined && ` · ${timeLabel(run.totalMs)} total server time`}
        {typeof outcome?.status === 'string' && ` · ${fieldLabel(outcome.status)}`}</p>
      {run.detailsOmitted && <p className="muted">Some stage details were omitted from session history.</p>}
      {!!run.omittedStages && <p className="muted">{run.omittedStages} stages omitted from the trace.</p>}
      {run.status === 'interrupted' && <p role="status">Connection ended before the final outcome. Received stages are available below.</p>}
      {run.error && <p className="error" role="alert">{run.error}</p>}
      <div className="trace-grid">
        <section className="trace-flow" aria-labelledby="trace-flow-title">
          <div className="section-head"><h3 id="trace-flow-title">Execution flow</h3>
            <button type="button" className="trace-follow" aria-disabled={!canFollow} tabIndex={canFollow ? undefined : -1}
              onClick={() => {
                if (!canFollow) return;
                setInspected(undefined);
                setCollapsed(collapsed.filter(id => !currentParents.has(id)));
              }}>Follow live</button>
          </div>
          {renderStages(flow)}
        </section>
        <section className="trace-inspector" aria-label="Stage details">
          {selected ? <>
            <div className="trace-detail-head">
              <h3>{titleFor(selected)}</h3>
              <p className="muted">{selected.start_ms !== undefined && `Starts at ${timeLabel(selected.start_ms)}`}
                {selected.duration_ms !== undefined && ` · ${timeLabel(selected.duration_ms)} measured`}</p>
              <div className="trace-step-buttons">
                <button type="button" disabled={selectedIndex <= 0}
                  onClick={() => setInspected(visibleStages[selectedIndex - 1]?.id)}>Previous stage</button>
                <button type="button" disabled={selectedIndex < 0 || selectedIndex + 1 >= visibleStages.length}
                  onClick={() => setInspected(visibleStages[selectedIndex + 1]?.id)}>Next stage</button>
              </div>
            </div>
            {!!selected.evidence_refs?.length && <details className="trace-evidence" open>
              <summary>Evidence references</summary>
              <ul>{selected.evidence_refs.map(id => <li key={id}><button type="button" aria-pressed={id === evidence}
                onClick={() => setEvidence(id === evidence ? undefined : id)}>{id}</button></li>)}</ul>
            </details>}
            <StagePayload label="Input" payload={selected.input} />
            <StagePayload label="Output" payload={selected.output} />
          </> : <p className="muted">Stages appear here as the question runs.</p>}
        </section>
      </div>
    </section>
    {(run.outcome !== undefined || run.error) && <section className="panel trace-answer" aria-labelledby="trace-answer">
      <h2 id="trace-answer">Answer</h2>
      {run.error ? <p>{run.error}</p> : answer}
      {run.outcomeTruncated && <p className="muted">Some answer details exceed the trace limit.</p>}
      {run.outcomeTruncated && Object.entries(outcome ?? {}).map(([key, value]) =>
        key.endsWith('_omitted') && typeof value === 'number' && <p className="muted" key={key}>{fieldLabel(key)} · {value}</p>)}
    </section>}
  </>;
}

export function TraceExplorer({ visible, trace, runId, sources, selectedId, navigate, openLiveTrace, inspectorHref, renderAnswer }: {
  visible: boolean;
  trace: TraceRuns;
  runId: string | null;
  sources: { id: string; title: string }[];
  selectedId: string | null;
  navigate: (href: string) => void;
  openLiveTrace: (id: string) => void;
  inspectorHref: string;
  renderAnswer: (run: TraceRun) => ReactNode;
}) {
  const [scope, setScope] = useState<TraceQuestion['scope']>('collection');
  const [filing, setFiling] = useState('');
  const [question, setQuestion] = useState('');
  const [mode, setMode] = useState<'one-pass' | 'bounded'>('one-pass');
  const sourceId = sources.find(source => source.id === filing)?.id ??
    sources.find(source => source.id === selectedId)?.id ?? sources[0]?.id ?? '';
  const run = trace.runs.find(item => item.id === runId);
  const starting = trace.pending && !trace.runs.some(item =>
    item.status === 'running' && item.origin === 'explorer' && item.stages.length > 0);

  return <div className="trace-explorer" hidden={!visible}>
    <section className="panel" aria-labelledby="trace-ask">
      <h2 id="trace-ask">Ask</h2>
      <form className="trace-ask-form" onSubmit={event => {
        event.preventDefault();
        if (!question.trim() || (scope === 'filing' && !sourceId)) return;
        navigate('/traces');
        const request: TraceQuestion = scope === 'filing'
          ? { question, scope, mode: 'filing', source_id: sourceId }
          : { question, scope, mode };
        void trace.stream(request, openLiveTrace);
      }}>
        <label>Evidence scope<select value={scope} onChange={event => setScope(event.target.value as TraceQuestion['scope'])}
          disabled={!!trace.pending}>
          <option value="collection">Collection</option><option value="filing">Selected filing</option>
        </select></label>
        {scope === 'filing' ? <label>Saved filing<select value={sourceId} onChange={event => setFiling(event.target.value)}
          disabled={!!trace.pending || !sources.length}>
          {!sources.length && <option value="">No saved filings</option>}
          {sources.map(source => <option key={source.id} value={source.id}>{source.title}</option>)}
        </select></label> : <label>Retrieval mode<select value={mode} disabled={!!trace.pending}
          onChange={event => setMode(event.target.value as typeof mode)}>
          <option value="one-pass">One pass</option><option value="bounded">Bounded recovery</option>
        </select></label>}
        <label>Question<input value={question} maxLength={300} required autoComplete="off" disabled={!!trace.pending}
          onChange={event => setQuestion(event.target.value)} /></label>
        <button className="primary" type="submit" disabled={!!trace.pending || !question.trim() || (scope === 'filing' && !sourceId)}>Ask</button>
      </form>
      {scope === 'filing' && !sources.length && <p className="muted">Preserve a filing in{' '}
        <a href={inspectorHref} onClick={event => { event.preventDefault(); navigate(inspectorHref); }}>Source inspector</a> to ask it a question.</p>}
      {starting && <p role="status">Starting…</p>}
      {trace.streamError && <p className="error" role="alert">{trace.streamError}</p>}
    </section>
    {run ? (!starting || run.status !== 'running') &&
      <TraceFlow key={run.id} run={run} answer={renderAnswer(run)} /> : runId && (
      <section className="panel" role="status"><h2>Trace unavailable</h2><p>Choose a retained run from Recent traces.</p></section>
    )}
    <section className="panel trace-history" aria-labelledby="trace-history">
      <div className="section-head"><h2 id="trace-history">Recent traces</h2>
        <button type="button" disabled={!!trace.pending || !trace.runs.length} onClick={trace.clear}>Clear traces</button></div>
      {trace.runs.length ? <ul>{trace.runs.map(item => <li key={item.id}>
        <a href={traceHref(item.id)} aria-current={item.id === runId ? 'page' : undefined} onClick={event => {
          if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault(); navigate(traceHref(item.id));
        }}>{item.question}{item.questionTruncated && '…'}</a>
        <span className="muted">{modeLabel(item.mode)} · {runStatuses[item.status]}</span>
      </li>)}</ul> : <p className="muted">No recent traces.</p>}
    </section>
  </div>;
}
