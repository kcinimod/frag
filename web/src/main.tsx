import { TraceExplorer } from './TraceExplorer';
import { traceHref, useTraceRuns, type TraceRun } from './traceRuns';
import { useEffect, useId, useRef, useState, type FormEvent, type MouseEvent } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

type Locator = {
  line: number;
  character: number;
  table?: number;
  row?: number;
  cell?: number;
  column?: number;
};

type Disclosure = {
  interpretation: string;
  locator: { start: Locator; end_exclusive: Locator };
};

type RevenueFact = {
  fact_id: string;
  company: string | null;
  metric_label: string;
  raw_amount: string | null;
  normalized_amount: string | null;
  currency: string | null;
  scale: number | null;
  status: 'verified' | 'provisional';
  applicable_notes: (Disclosure & { id?: string; number: number | null; title: string })[];
  comparative: boolean;
  reporting_period: { fiscal_year: number; start: string; end: string };
  parent_table_id: string;
  locators: Record<string, Locator | null>;
  unresolved_requirements: string[];
};

type Source = {
  source_id: string;
  source_hash: string;
  company: string | null;
  accession: string | null;
  form: string | null;
  filing_date: string | null;
  source_url: string | null;
  byte_count: number;
  parser_version: string | null;
  facts: RevenueFact[];
  comparison?: {
    status: 'compatible' | 'unresolved';
    basis: string | null;
    detail?: string;
    fact_ids?: string[];
    evidence: (Disclosure & { id: string })[];
    scope_caveats: string[];
    unresolved_requirements: string[];
  };
  diagnostics?: { code: string; message: string; fiscal_year?: number }[];
  unresolved_requirements: string[];
  provenance: {
    kind: 'local_original' | 'synthetic' | 'sec_download';
    input_path: string | null;
    upload_name?: string;
    preserved_at: string;
  };
};

const fields = [
  ['company', 'Company'], ['accession', 'Accession'], ['form', 'Form'],
  ['filing_date', 'Filing date'], ['source_url', 'Source URL'],
] as const;

function provenanceLabel(source: Source) {
  if (source.provenance.kind === 'sec_download') return 'Downloaded from SEC EDGAR';
  return source.provenance.kind === 'synthetic' ? 'Synthetic input' : 'Declared local original';
}

function sourceCompany(source: Source) {
  return source.company ?? source.facts.find(fact => fact.status === 'verified')?.company;
}

function savedSourceTitle(source: Source) {
  const inputName = source.provenance.upload_name ?? source.source_hash.slice(0, 12);
  if (source.provenance.kind === 'synthetic') return source.company ?? inputName;
  const name = sourceCompany(source) ?? inputName;
  const current = source.facts.find(fact => fact.status === 'verified' && !fact.comparative);
  return current ? `${name} \u00b7 FY${current.reporting_period.fiscal_year}` : name;
}

async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    throw new Error(problem?.error ?? `Request failed (${response.status}).`);
  }
  return response.json();
}

type GrowthIssue = {
  code: 'absent' | 'unverified' | 'incompatible';
  role: 'prior' | 'current' | null;
  fiscal_year: number | null;
  detail: string;
};

type GrowthDisclosureGap = {
  source_id: string;
  fiscal_year: number;
  message: string;
  disclosure_stop?: { message: string };
};

function GrowthDisclosures({ gaps }: { gaps?: GrowthDisclosureGap[] }) {
  return gaps?.map(gap => (
    <div key={`${gap.source_id}:${gap.fiscal_year}`}>
      <p>FY{gap.fiscal_year} · {gap.message}</p>
      {gap.disclosure_stop && gap.disclosure_stop.message !== gap.message &&
        <p>{gap.disclosure_stop.message}</p>}
    </div>
  ));
}

type GrowthResult = {
  prior_year: number;
  current_year: number;
  percent: { unit: 'percent'; value: string } | null;
  absolute_change: { currency: string; value: string } | null;
  formula: string;
  operands: (RevenueFact & { role: 'prior' | 'current' })[];
  issues: GrowthIssue[];
  trace: { operation: string; inputs: string[]; result: string }[];
  citations: { id: string; title: string; href?: string }[];
  comparison_basis: string | null;
  scope_caveats: string[];
  evidence_version: string | null;
  disclosure_gaps?: GrowthDisclosureGap[];
};

function GrowthCalculator({ source }: { source: Source }) {
  const comparativeYears = source.facts.filter(fact => fact.comparative).map(fact => fact.reporting_period.fiscal_year);
  const priorYear = comparativeYears.length ? Math.max(...comparativeYears) : undefined;
  const currentYear = source.facts.find(fact => !fact.comparative)?.reporting_period.fiscal_year;
  const [prior, setPrior] = useState(String(priorYear ?? (currentYear ? currentYear - 1 : 2022)));
  const [current, setCurrent] = useState(String(currentYear ?? (priorYear ? priorYear + 1 : 2023)));
  const [result, setResult] = useState<GrowthResult>();
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const path = `/api/sources/${encodeURIComponent(source.source_id)}/growth`;

  function editYear(setYear: (year: string) => void, year: string) {
    setYear(year);
    setResult(undefined);
    setError('');
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setResult(undefined);
    setError('');
    try {
      const query = new URLSearchParams({ prior, current });
      setResult(await api<GrowthResult>(`${path}?${query}`));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Revenue growth calculation failed.');
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="growth-title">
      <h3 id="growth-title">Revenue growth</h3>
      <form onSubmit={submit}>
        <fieldset className="growth-years" disabled={pending}>
          <label>Prior fiscal year<input type="number" min="1" max="9999" required value={prior}
            onChange={event => editYear(setPrior, event.target.value)} /></label>
          <label>Current fiscal year<input type="number" min="1" max="9999" required value={current}
            onChange={event => editYear(setCurrent, event.target.value)} /></label>
        </fieldset>
        <button type="submit" disabled={pending}>Calculate revenue growth</button>
      </form>
      {pending && <p role="status">Calculating revenue growth…</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {result && <GrowthAnswer result={result} path={path} />}
    </section>
  );
}

function GrowthAnswer({ result, path, linkAmount = false, provisional = false }: {
  result: GrowthResult; path?: string; linkAmount?: boolean; provisional?: boolean;
}) {
  const citationQuery = new URLSearchParams({
    prior: String(result.prior_year), current: String(result.current_year),
  });
  const citations = result.citations.map(citation => ({
    title: citation.title,
    href: citation.href ?? (path ? `${path}/citations/${encodeURIComponent(citation.id)}?${citationQuery}` : ''),
  }));
  const hasLinkedAmount = linkAmount && !!(result.percent || result.absolute_change);
  const operands = result.operands.filter(fact => fact.normalized_amount !== null &&
    (fact.status === 'verified' || (fact.status === 'provisional' && provisional)));
  const operandRows = operands.map(fact => (
    <p key={fact.fact_id}>
      {fact.role} · FY{fact.reporting_period.fiscal_year} · {fact.currency} {fact.normalized_amount}
      {fact.status === 'provisional' && ' · Provisional'}
      {' · '}<span className="mono">{fact.fact_id}</span>
    </p>
  ));
  return (
    <div className="growth-result" aria-live="polite">
      {provisional && <p><strong>Provisional</strong></p>}
      {result.percent && (hasLinkedAmount
        ? <EvidenceAmount value={`${result.percent.value}%`} citations={citations} />
        : <p className="growth-value">{result.percent.value}%</p>)}
      {result.absolute_change && (
        <>
          <p>Percentage undefined because prior revenue is zero.</p>
          {hasLinkedAmount ? <EvidenceAmount value={`Absolute revenue change · ${result.absolute_change.currency} ${result.absolute_change.value}`}
            citations={citations} /> : <p>Absolute revenue change · {result.absolute_change.currency} {result.absolute_change.value}</p>}
        </>
      )}
      {result.issues.map(issue => (
        <p key={issue.role ?? 'comparison'}>{issue.detail}</p>
      ))}
      <GrowthDisclosures gaps={result.disclosure_gaps} />
      {result.trace.length > 0 && (
        <>
          <p>FY{result.prior_year} to FY{result.current_year} · {result.formula}</p>
          {result.comparison_basis && <p>{result.comparison_basis}</p>}
          {result.scope_caveats.map(caveat => <p key={caveat}>{caveat}</p>)}
          <details>
            <summary>Operation trace and operands</summary>
            <p>Evidence version · {result.evidence_version}</p>
            {operandRows}
            <ol>{result.trace.map(step => (
              <li key={step.operation}>{step.operation} ({step.inputs.join(', ')}) = {step.result}</li>
            ))}</ol>
          </details>
        </>
      )}
      {result.trace.length === 0 && operands.length > 0 && (
        <>
          <h4>Supported observations</h4>
          {operandRows}
        </>
      )}
      {!hasLinkedAmount && citations.length > 0 && (
        <>
          <h4>Original filing evidence</h4>
          <ul>{citations.map(citation => (
            <li key={citation.href}>
              <a href={citation.href}
                target="_blank" rel="noopener noreferrer">{citation.title}</a>
            </li>
          ))}</ul>
        </>
      )}
    </div>
  );
}

type QuestionModelFailure = {
  status: 'model_unavailable' | 'model_timeout' | 'invalid_plan' | 'question_too_long';
  message: string;
};

type RevenueAnswer =
  | { status: 'answered'; fiscal_year: number; fact: RevenueFact; citations: { id: string; title: string }[];
      fiscal_year_inference?: string; revenue_reconciliation?: string }
  | { status: 'evidence_unavailable'; fiscal_year: number; message: string; citations: { id: string; title: string }[];
      fiscal_year_inference?: string; revenue_reconciliation?: string }
  | (GrowthResult & { status: 'calculated' | 'undefined_zero_baseline' | 'unavailable'; operation: 'growth' })
  | { status: 'clarify'; message: string }
  | QuestionModelFailure;

type CitationLink = { title: string; href: string };

function LookupCitations({ citations }: { citations: CitationLink[] }) {
  if (citations.length === 0) return null;

  return (
    <div className="lookup-citations">
      <p><strong>Original filing evidence</strong></p>
      <ul>
        {citations.map(({ title, href }) => (
          <li key={href}>
            <a href={href} target="_blank" rel="noopener noreferrer">
              {title.replace(/^(Note (\d+) · )Note \2\s*:\s*/i, '$1')}
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

function EvidenceAmount({ value, citations }: { value: string; citations: CitationLink[] }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const evidence = useRef<HTMLElement>(null);
  const answer = useRef<HTMLAnchorElement>(null);
  const links = citations.filter(item => /^\/api\/(?:collection|sources\/[^/]+\/(?:growth|lookup))\/citations\//.test(item.href));
  useEffect(() => { if (open) evidence.current?.focus(); }, [open]);
  if (!links.length) return <p className="growth-value">{value}</p>;
  if (links.length === 1) return <p className="growth-value">
    <a href={links[0].href} target="_blank" rel="noopener noreferrer" aria-label={`${value} · Open original evidence`}>{value}</a>
  </p>;
  return <>
    <p className="growth-value"><a ref={answer} href={`#${id}`} aria-controls={id} aria-expanded={open}
      aria-label={`${value} · Open original evidence`} onClick={event => {
        event.preventDefault();
        setOpen(true);
        evidence.current?.focus();
      }}>{value}</a></p>
    <section className="ask-evidence" ref={evidence} id={id} tabIndex={-1} hidden={!open} aria-label="Evidence for this answer">
      <LookupCitations citations={links} />
      <button type="button" onClick={() => { setOpen(false); answer.current?.focus(); }}>Close evidence</button>
    </section>
  </>;
}

function followLink(event: MouseEvent<HTMLAnchorElement>, navigate: () => void) {
  if (event.button !== 0 || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
  event.preventDefault();
  navigate();
}

function FilingOutcome({ result, sourceId }: { result: RevenueAnswer; sourceId: string }) {
  const sourcePath = `/api/sources/${encodeURIComponent(sourceId)}`;
  const path = `${sourcePath}/lookup`;
  const citations = result?.status === 'answered' || result?.status === 'evidence_unavailable'
    ? result.citations.map(citation => ({title: citation.title,
      href: `${path}/citations/${result.fiscal_year}/${encodeURIComponent(citation.id)}`})) : [];
  return (
    <>
      {result?.status === 'answered' && (
        <>
          <p><strong>FY{result.fiscal_year} reported consolidated revenue</strong></p>
          <EvidenceAmount value={revenueAmount(result.fact)} citations={citations} />
        </>
      )}
      {result && 'operation' in result && <GrowthAnswer result={result} path={`${sourcePath}/growth`} linkAmount />}
      {result && 'message' in result && <p>{result.message}</p>}
      {result && 'fiscal_year_inference' in result && result.fiscal_year_inference && (
        <p>{result.fiscal_year_inference}</p>
      )}
      {result && 'revenue_reconciliation' in result && result.revenue_reconciliation && (
        <p>{result.revenue_reconciliation}</p>
      )}
      {result?.status === 'evidence_unavailable' && <LookupCitations citations={citations} />}
    </>
  );
}

type CollectionResult =
  | { status: 'answered'; request: { company: string; fiscal_year: number; fiscal_quarter?: number };
      fact: Pick<RevenueFact, 'currency' | 'normalized_amount' | 'reporting_period'>;
      citations: CitationLink[]; unresolved_requirements?: string[] }
  | { status: 'provisional'; fiscal_year: number; provisional_observation: Pick<RevenueFact,
      'company' | 'currency' | 'normalized_amount'>; message: string; citations: (CitationLink & { id: string })[];
      disclosure_stop?: { message: string } }
  | { status: 'conflicting_evidence'; message: string;
      alternatives: { fact: RevenueFact; citation: CitationLink }[] }
  | (GrowthResult & { status: 'calculated' | 'undefined_zero_baseline' | 'provisional_growth'; request: { company: string } })
  | { status: 'clarify' | 'evidence_unavailable'; message: string;
      budget_limit?: 'time' | 'calls';
      disclosure_stop?: { message: string };
      observations?: { fact: RevenueFact & { basis: string }; citation: CitationLink }[];
      comparisons?: { source_id: string; scope_caveats: string[] }[];
      disclosure_gaps?: GrowthDisclosureGap[];
      issues?: { detail: string; requirements?: string[] }[]; citations?: CitationLink[] }
  | QuestionModelFailure;

function CollectionOutcome({ result }: { result: CollectionResult }) {
  return (
    <>
      {result?.status === 'answered' && (
        <>
          <p><strong>{result.request.company} {result.request.fiscal_quarter && `Q${result.request.fiscal_quarter} `}
            FY{result.request.fiscal_year} reported consolidated revenue</strong></p>
          {result.request.fiscal_quarter && <p>{result.fact.reporting_period.start} through {result.fact.reporting_period.end}</p>}
          <EvidenceAmount value={revenueAmount(result.fact)} citations={result.citations} />
          {!!result.unresolved_requirements?.length && (
            <p>Unavailable disclosures · {result.unresolved_requirements.join(', ')}.</p>
          )}
        </>
      )}
      {result?.status === 'provisional' && (
        <>
          <p><strong>{result.provisional_observation.company} FY{result.fiscal_year} reported consolidated revenue</strong></p>
          <p>Provisional · Reported in the filing.</p>
          <EvidenceAmount value={revenueAmount(result.provisional_observation)}
            citations={result.citations.filter(citation => citation.id === 'revenue')} />
        </>
      )}
      {(result?.status === 'calculated' || result?.status === 'undefined_zero_baseline' ||
        result?.status === 'provisional_growth') && (
        <>
          <p><strong>{result.request.company} reported consolidated revenue growth</strong></p>
          <GrowthAnswer result={result} linkAmount provisional={result.status === 'provisional_growth'} />
        </>
      )}
      {result && 'message' in result && <p>{result.message}</p>}
      {result && 'disclosure_stop' in result && result.disclosure_stop &&
        result.disclosure_stop.message !== result.message && <p>{result.disclosure_stop.message}</p>}
      {result?.status === 'provisional' && <LookupCitations citations={result.citations} />}
      {result?.status === 'evidence_unavailable' && (
        <>
          {result.budget_limit && <p>Recovery reached its {result.budget_limit === 'calls' ? 'call' : 'time'} limit.</p>}
          {result.issues?.map((issue, index) => (
            <p key={index}>{issue.detail}{issue.requirements?.length
              ? ` Missing evidence · ${issue.requirements.join(', ')}.` : ''}</p>
          ))}
          <GrowthDisclosures gaps={result.disclosure_gaps} />
          {!!result.observations?.length && (
            <ul>{result.observations.map(({ fact, citation }) => (
              <li key={fact.fact_id}>
                {fact.status === 'provisional' && 'Reported in the filing · Provisional · '}
                {revenueAmount(fact)} · {fact.basis}{' '}
                <a href={citation.href} target="_blank" rel="noopener noreferrer">{citation.title}</a>
              </li>
            ))}</ul>
          )}
          {result.comparisons?.flatMap(comparison => comparison.scope_caveats.map(caveat => (
            <p key={`${comparison.source_id}:${caveat}`}>{caveat}</p>
          )))}
          <LookupCitations citations={result.citations ?? []} />
        </>
      )}
      {result?.status === 'conflicting_evidence' && (
        <ul>{result.alternatives.map(({ fact, citation }) => (
          <li key={fact.fact_id}>{revenueAmount(fact)} ·{' '}
            <a href={citation.href} target="_blank" rel="noopener noreferrer">{citation.title}</a>
          </li>
        ))}</ul>
      )}
    </>
  );
}

function SourceDetail({ source }: { source: Source }) {
  const diagnostics = source.diagnostics ?? [];
  const comparisonIds = source.comparison?.fact_ids;
  const comparisonYears = source.facts
    .filter(fact => comparisonIds?.includes(fact.fact_id) ?? (source.comparison?.status === 'compatible'))
    .map(fact => fact.reporting_period.fiscal_year)
    .sort((a, b) => a - b);
  return (
    <section className="panel detail" aria-labelledby="detail-title">
      <h2 id="detail-title">{sourceCompany(source) ?? 'Source record'}</h2>
      <p className="status">{provenanceLabel(source)} · Source preserved</p>
      <dl>
        <dt>Source ID</dt><dd className="mono">{source.source_id}</dd>
        <dt>SHA-256</dt><dd className="mono">{source.source_hash}</dd>
        <dt>Original size</dt><dd>{source.byte_count.toLocaleString()} bytes</dd>
        <dt>First input</dt>
        <dd>{source.provenance.kind === 'sec_download'
          ? source.source_url ?? 'Unknown'
          : source.provenance.upload_name ?? source.provenance.input_path ?? 'Unknown'}</dd>
        <dt>Preserved at</dt><dd>{new Date(source.provenance.preserved_at).toLocaleString()}</dd>
      </dl>
      <h3>Filing metadata</h3>
      <p className="muted">These fields show metadata supplied at ingest.</p>
      <dl>
        {fields.map(([key, label]) => (
          <div className="pair" key={key}><dt>{label}</dt><dd>{source[key] ?? 'Unknown'}</dd></div>
        ))}
      </dl>
      <h3>Reported consolidated revenue</h3>
      <dl>
        <dt>Parser version</dt><dd className="mono">{source.parser_version ?? 'Unavailable'}</dd>
        <dt>Open requirements</dt>
        <dd>{formatRequirements(source.unresolved_requirements)}</dd>
      </dl>
      {source.parser_version === null && <p className="muted">Revenue extraction is unavailable for this saved source.</p>}
      {diagnostics.length > 0 && (
        <ul>{diagnostics.map(diagnostic => (
          <li key={`${diagnostic.code}-${diagnostic.fiscal_year ?? 'source'}`}>{diagnostic.message}</li>
        ))}</ul>
      )}
      {source.facts.map(fact => <RevenueDetail fact={fact} key={fact.fact_id}
        evidenceHref={fact.status === 'verified' && fact.locators.value && source.facts.filter(item =>
          item.status === 'verified' && item.reporting_period.fiscal_year === fact.reporting_period.fiscal_year).length === 1
          ? `/api/sources/${encodeURIComponent(source.source_id)}/lookup/citations/${fact.reporting_period.fiscal_year}/revenue`
          : undefined} />)}
      {source.comparison && source.facts.length > 0 && (
        <section aria-labelledby="comparison-title">
          <h3 id="comparison-title">{comparisonYears.length === 2
            ? `FY${comparisonYears[0]} and FY${comparisonYears[1]} comparison` : 'Revenue comparison'}</h3>
          <p>{source.comparison.basis ?? source.comparison.detail ?? 'Comparison is unresolved.'}</p>
          {source.comparison.unresolved_requirements.length > 0 && (
            <p>Open requirements · {formatRequirements(source.comparison.unresolved_requirements)}</p>
          )}
          {source.comparison.scope_caveats.map(caveat => <p key={caveat}>{caveat}</p>)}
          {source.comparison.evidence.map(evidence => (
            <DisclosureDetail key={evidence.id} disclosure={evidence} />
          ))}
        </section>
      )}
      <GrowthCalculator key={source.source_id} source={source} />
    </section>
  );
}

function formatRequirements(requirements: string[]) {
  return requirements.map(requirement => requirement.replaceAll('_', ' ')).join(', ') || 'None';
}

function DisclosureDetail({ disclosure, title }: { disclosure: Disclosure; title?: string }) {
  const { start, end_exclusive } = disclosure.locator;
  const lastLine = end_exclusive.line - 1;
  const range = start.line === end_exclusive.line
    ? `line ${start.line}, characters ${start.character}–${end_exclusive.character - 1}`
    : lastLine === start.line ? `line ${start.line}` : `lines ${start.line}–${lastLine}`;
  return (
    <p>
      {title && <strong>{title} · </strong>}
      {disclosure.interpretation}{' '}
      <span className="muted">HTML {range}</span>
    </p>
  );
}

const locatorLabels: Record<string, string> = {
  table: 'Statement table', statement_heading: 'Statement heading', metric_label: 'Metric label',
  annual_header: 'Annual period header', year_header: 'Fiscal year header', value: 'Revenue cell',
  unit_header: 'Scale disclosure', currency_symbol: 'Statement currency marker',
  currency_measure: 'Currency measure', inline_context: 'Inline XBRL context', inline_fact: 'Inline XBRL fact',
};

function revenueAmount(fact: Pick<RevenueFact, 'currency' | 'normalized_amount'>) {
  const [integer, fraction] = (fact.normalized_amount ?? '').split('.');
  return fact.normalized_amount
    ? `${fact.currency} ${integer.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}${fraction ? `.${fraction}` : ''}`
    : 'Unknown amount';
}

function RevenueDetail({ fact, evidenceHref }: { fact: RevenueFact; evidenceHref?: string }) {
  const { fiscal_year: year, start, end } = fact.reporting_period;
  return (
    <details className="fact">
      <summary>FY{year} · {revenueAmount(fact)} · {fact.status === 'verified' ? 'Verified' : 'Provisional'}</summary>
      {evidenceHref && <p><a href={evidenceHref} target="_blank" rel="noopener noreferrer">Open original revenue cell</a></p>}
      <dl>
        <dt>Original label and amount</dt><dd>{fact.metric_label} · {fact.raw_amount || 'Unknown'}</dd>
        <dt>Currency</dt><dd>{fact.currency ?? 'Unknown'}</dd>
        <dt>Scale multiplier</dt><dd>{fact.scale?.toLocaleString() ?? 'Unknown'}</dd>
        <dt>Annual reporting period</dt><dd>{start} through {end}</dd>
        <dt>Reporting basis</dt><dd>As reported in the filing{fact.comparative && ' · Comparative'}</dd>
        <dt>Fact ID</dt><dd className="mono">{fact.fact_id}</dd>
        <dt>Table ID</dt><dd className="mono">{fact.parent_table_id}</dd>
        <dt>Open requirements</dt>
        <dd>{formatRequirements(fact.unresolved_requirements)}</dd>
        {Object.entries(fact.locators).map(([key, location]) => (
          <div className="pair" key={key}>
            <dt>{locatorLabels[key] ?? key}</dt>
            <dd>{location ? [
              location.table && `Table ${location.table}`,
              location.row && `row ${location.row}`,
              location.cell && `cell ${location.cell}`,
              location.column && `column ${location.column}`,
              `line ${location.line}`, `character ${location.character}`,
            ].filter(Boolean).join(', ') : 'Unavailable'}</dd>
          </div>
        ))}
      </dl>
      {fact.applicable_notes?.map(note => (
        <DisclosureDetail
          key={note.id ?? note.number ?? note.title} disclosure={note}
          title={note.number === null ? note.title : `Note ${note.number} · ${note.title}`}
        />
      ))}
    </details>
  );
}

function SourcesPanel({ open, selectedId, completedRunId, sourceHref, navigate, close }: {
  open: boolean;
  selectedId: string | null;
  completedRunId?: string;
  sourceHref: (id: string) => string;
  navigate: (href: string) => void;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [sources, setSources] = useState<Source[]>([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const selected = sources.find(source => source.source_id === selectedId);

  useEffect(() => {
    const panel = dialog.current;
    if (open && panel && !panel.open) panel.showModal();
    else if (!open && panel?.open) panel.close();
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setLoading(true);
    setError('');
    api<{ sources: Source[] }>('/api/sources', { signal: controller.signal }).then(result => {
      if (!controller.signal.aborted) setSources(result.sources);
    }).catch((problem: unknown) => {
      if (!controller.signal.aborted) setError(problem instanceof Error ? problem.message : String(problem));
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [open, completedRunId]);

  return <dialog ref={dialog} className="source-drawer" aria-labelledby="sources-title"
    onCancel={event => { event.preventDefault(); close(); }}>
    <header className="section-head source-drawer-header">
      <h2 id="sources-title">Sources</h2>
      <button type="button" autoFocus onClick={close}>Close sources</button>
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    {loading && <p className="muted" role="status">Loading sources...</p>}
    {!loading && !error && sources.length === 0 && <p className="muted">Ask a question to find and save a filing.</p>}
    <div className="source-drawer-body">
      {!!sources.length && <nav aria-label="Saved filings"><ul className="sources">
        {sources.map(source => <li key={source.source_id}>
          <a href={sourceHref(source.source_id)} aria-current={source.source_id === selectedId ? 'page' : undefined}
            onClick={event => followLink(event, () => navigate(sourceHref(source.source_id)))}>
            <strong>{savedSourceTitle(source)}</strong>
            <span>{provenanceLabel(source)}</span>
          </a>
        </li>)}
      </ul></nav>}
      {selected ? <SourceDetail key={selected.source_id} source={selected} /> :
        !loading && !error && selectedId && <p role="status">This saved filing is unavailable.</p>}
    </div>
  </dialog>;
}

function sourceIdsForRun(run: TraceRun): string[] {
  const result = run.outcome as {
    source_id?: string;
    source?: { source_id?: string };
    fact?: { source_id?: string };
    citations?: { source_id?: string }[];
    operands?: { source_id?: string }[];
  } | undefined;
  const ids = [
    run.scope === 'filing' ? run.source_id : undefined,
    result?.source_id, result?.source?.source_id, result?.fact?.source_id,
    ...((result?.citations ?? []).map(item => item.source_id)),
    ...((result?.operands ?? []).map(item => item.source_id)),
    run.stages.find(stage => stage.kind === 'acquire_filing')?.output?.source_id,
  ];
  return [...new Set(ids.filter((id): id is string => typeof id === 'string' && id.length > 0))];
}

function App() {
  const trace = useTraceRuns();
  const [route, setRoute] = useState(() => new URL(window.location.href));
  const runId = route.searchParams.get('run');
  const selectedId = route.searchParams.get('source');
  const sourcesOpen = route.pathname === '/sources' || route.searchParams.has('source') || route.searchParams.has('sources');
  const latest = trace.runs[0];

  useEffect(() => {
    document.title = 'FRAG - Ask';
    function restoreRoute() { setRoute(new URL(window.location.href)); }
    window.addEventListener('popstate', restoreRoute);
    return () => window.removeEventListener('popstate', restoreRoute);
  }, []);

  function navigate(href: string, replace = false) {
    if (replace) history.replaceState(null, '', href);
    else if (href !== location.pathname + location.search) history.pushState(null, '', href);
    setRoute(new URL(window.location.href));
  }

  function sourceHref(id?: string) {
    const url = new URL(runId ? traceHref(runId) : '/', location.origin);
    url.searchParams.set(id ? 'source' : 'sources', id ?? '1');
    return url.pathname + url.search;
  }

  function openLiveTrace(id: string) {
    const url = new URL(location.href);
    if (url.searchParams.has('run')) return;
    url.pathname = '/traces';
    url.searchParams.set('run', id);
    navigate(url.pathname + url.search, true);
  }

  function renderSources(run: TraceRun) {
    const ids = sourceIdsForRun(run);
    return ids.length > 0 && <div className="ask-source-links">
      {ids.map((id, index) => <a key={id} href={sourceHref(id)}
        onClick={event => followLink(event, () => navigate(sourceHref(id)))}>
        {ids.length === 1 ? 'Open source filing' : `Open source filing ${index + 1}`}
      </a>)}
    </div>;
  }

  return <main className="trace-page">
    <header className="masthead">
      <span>FRAG</span>
      <nav aria-label="Workspace">
        <a href={sourceHref()} onClick={event => followLink(event, () => navigate(sourceHref()))}>Sources</a>
      </nav>
      <h1>Ask</h1>
    </header>
    <TraceExplorer visible trace={trace} runId={runId} navigate={navigate} openLiveTrace={openLiveTrace}
      renderSources={renderSources} renderAnswer={item => item.scope === 'filing'
        ? <FilingOutcome result={item.outcome as RevenueAnswer} sourceId={item.source_id} />
        : <CollectionOutcome result={item.outcome as CollectionResult} />} />
    <SourcesPanel open={sourcesOpen} selectedId={selectedId}
      completedRunId={latest?.status === 'completed' ? latest.id : undefined}
      sourceHref={sourceHref} navigate={navigate}
      close={() => navigate(runId ? traceHref(runId) : '/', true)} />
  </main>;
}

createRoot(document.getElementById('root')!).render(<App />);
