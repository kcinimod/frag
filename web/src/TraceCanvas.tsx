import { useEffect, useRef, useState } from 'react';
import {
  Background, BaseEdge, Handle, Position, ReactFlow, ReactFlowProvider,
  getNodesBounds, getViewportForBounds, useReactFlow,
  type Edge, type EdgeProps, type Node, type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { annualRoutes, discoveryAgentRole, isAnnualRoute, type TraceStage } from './traceRuns';

type StageStatus = TraceStage['status'] | 'interrupted';

export type CanvasStage = {
  id: string;
  kind: string;
  title: string;
  status: StageStatus;
  statusLabel: string;
  agentOutcome?: string;
  duration?: string;
  estimated: boolean;
  selected: boolean;
  active: boolean;
  highlighted: boolean;
  returnTo?: string;
  expanded?: boolean;
  children: CanvasStage[];
};

type StageNode = Node<CanvasStage & {
  select: (id: string) => void;
  hover: (id: string) => void;
  leave: () => void;
  toggle: (id: string) => void;
  reveal: (id: string) => void;
}, 'stage'>;
type CanvasNode = StageNode | Node<Record<string, never>, 'entry' | 'group' | 'join'>;
type ProgressEdge = Edge<{
  active?: boolean;
  taken: boolean;
  status: StageStatus;
  route?: 'branch' | 'bypass' | 'return';
  turn?: number;
}, 'progress'>;

const cardHeight = 100;
const columns = 5;
const columnGap = 36;
const stageGap = 64;
const minZoom = .01;

function StageCard({ data }: NodeProps<StageNode>) {
  return <div className="trace-node" data-status={data.status}
    data-agent={discoveryAgentRole(data.kind)} data-agent-outcome={data.agentOutcome}>
    <Handle type="target" id="left" position={Position.Left} isConnectable={false} />
    <Handle type="target" id="right" position={Position.Right} isConnectable={false} />
    <Handle type="target" id="top" position={Position.Top} isConnectable={false} />
    <Handle type="target" id="bottom" position={Position.Bottom} isConnectable={false} />
    <Handle type="source" id="left" position={Position.Left} isConnectable={false} />
    <Handle type="source" id="right" position={Position.Right} isConnectable={false} />
    <Handle type="source" id="bottom" position={Position.Bottom} isConnectable={false} />
    <button type="button" className="trace-stage nodrag nopan" data-stage-id={data.id}
      aria-label={`${data.title} ${data.statusLabel}`} aria-pressed={data.selected}
      aria-description={data.duration && `${data.duration}${data.estimated ? ' estimated' : ' measured'}`}
      onFocus={event => { if (event.currentTarget.matches(':focus-visible')) data.reveal(data.id); }}
      onPointerEnter={event => { if (event.pointerType !== 'touch') data.hover(data.id); }}
      onPointerLeave={event => { if (event.pointerType !== 'touch') data.leave(); }}
      onClick={() => data.select(data.id)}>
      <span className="trace-stage-name">{data.title}</span>
      <span className="trace-stage-status">{data.statusLabel}</span>
      {data.duration && <span className="trace-duration">{data.duration}{data.estimated && ' est.'}</span>}
      {data.highlighted && <span className="trace-stage-evidence">Evidence linked</span>}
    </button>
    {data.expanded !== undefined && <button type="button" className="trace-expand nodrag nopan"
      aria-expanded={data.expanded} aria-label={`${data.expanded ? 'Collapse' : 'Expand'} ${data.title}`}
      onClick={() => data.toggle(data.id)}>{data.expanded ? '−' : '+'}</button>}
  </div>;
}

function EntryPoint() {
  return <Handle type="source" id="right" position={Position.Right} isConnectable={false} />;
}

function BranchJoin() {
  return <>
    <Handle type="target" id="top" position={Position.Top} isConnectable={false} />
    <Handle type="source" id="bottom" position={Position.Bottom} isConnectable={false} />
  </>;
}

function Dash({ id, data, sourceX, sourceY, targetX, targetY, sourcePosition }: EdgeProps<ProgressEdge>) {
  const start = `M ${sourceX} ${sourceY}`;
  const finish = `L ${targetX} ${targetY}`;
  let path = `${start} ${finish}`;
  if (data?.route === 'return' && data.turn !== undefined) {
    const gutter = data.turn;
    const lower = sourceY + 20;
    const upper = targetY - 20;
    path = `${start} Q ${sourceX} ${lower} ${sourceX + 12} ${lower} H ${gutter - 12}` +
      ` Q ${gutter} ${lower} ${gutter} ${lower - 12} V ${upper + 12}` +
      ` Q ${gutter} ${upper} ${gutter - 12} ${upper} H ${targetX + 12}` +
      ` Q ${targetX} ${upper} ${targetX} ${targetY}`;
  } else if (data?.route === 'branch') {
    const bend = (sourceY + targetY) / 2;
    path = `${start} C ${sourceX} ${bend} ${targetX} ${bend} ${targetX} ${targetY}`;
  } else if (data?.route === 'bypass') {
    const lower = sourceY + 22;
    path = data.turn === undefined
      ? `${start} V ${lower} H ${targetX} ${finish}`
      : `${start} V ${lower} H ${data.turn} V ${targetY - 22} H ${targetX} ${finish}`;
  } else if (data?.turn !== undefined) {
    path = `${start} H ${data.turn} V ${targetY} ${finish}`;
  } else if (sourcePosition === Position.Bottom && targetX !== sourceX) {
    const bend = (sourceY + targetY) / 2;
    path = `${start} V ${bend} H ${targetX} ${finish}`;
  }
  const arrowId = `arrow:${id}`;
  return <g className="trace-connector" data-status={data?.status} data-taken={data?.taken} data-active={data?.active}
    data-route={data?.route} aria-hidden="true">
    {data?.route === 'return' && <defs>
      <marker id={arrowId} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7"
        markerUnits="userSpaceOnUse" orient="auto">
        <path d="M0 0 L8 4 L0 8 Z" className="trace-arrow" />
      </marker>
    </defs>}
    <BaseEdge id={id} path={path} className="trace-dashes" interactionWidth={0}
      markerEnd={data?.route === 'return' ? `url(#${arrowId})` : undefined} />
  </g>;
}

const nodeTypes = { stage: StageCard, entry: EntryPoint, join: BranchJoin };
const edgeTypes = { progress: Dash };

type CanvasProps = {
  stages: CanvasStage[];
  isRunning: boolean;
  inspectedId?: string;
  onMove: () => void;
  onViewportChange: () => void;
  select: (id: string) => void;
  hover: (id: string) => void;
  leave: () => void;
  toggle: (id: string) => void;
};

type Card = { id: string; x: number; y: number; status: StageStatus; active?: boolean; join?: boolean };
type LayoutControls = Pick<CanvasProps, 'select' | 'hover' | 'leave' | 'toggle'> & { reveal: (id: string) => void };

function layoutGraph(stages: CanvasStage[], width: number, controls: LayoutControls) {
  const nodes: CanvasNode[] = [];
  const edges: ProgressEdge[] = [];
  const compact = width < 500;
  const inset = compact ? 12 : 24;
  const cardWidth = Math.min(184, Math.max(128, (width - 2 * inset - (columns - 1) * columnGap) / columns));
  const layoutWidth = 2 * inset + columns * cardWidth + (columns - 1) * columnGap;
  const columnX = (column: number) => inset + column * (cardWidth + columnGap);
  const cardSize = { width: cardWidth, height: cardHeight };
  const pointSize = { width: 1, height: 1 };
  const cards = new Map<string, Card>();
  const returns: { source: Card; targetId: string }[] = [];
  const bypasses: { source: Card; target: Card }[] = [];

  function connect(source: Card, target: Card, sourceHandle: string, targetHandle: string,
    options?: Pick<NonNullable<ProgressEdge['data']>, 'route' | 'turn'>) {
    edges.push({ id: `${source.id}:${target.id}`, type: 'progress', source: source.id, target: target.id,
      sourceHandle, targetHandle,
      data: { status: options?.route === 'return' || target.join ? source.status : target.status,
        active: target.active, taken: source.status !== 'skipped' && target.status !== 'skipped', ...options } });
  }

  function addCard(stage: CanvasStage, x: number, y: number) {
    nodes.push({ id: stage.id, type: 'stage', position: { x, y },
      style: cardSize, measured: cardSize, data: { ...stage, ...controls } });
    const card = { id: stage.id, x, y, status: stage.status, active: stage.active };
    cards.set(card.id, card);
    if (stage.returnTo && stage.status !== 'skipped') returns.push({ source: card, targetId: stage.returnTo });
    return card;
  }

  function placeAnnualRoutes(stage: CanvasStage, parent: Card, top: number) {
    const gap = compact ? 22 : 64;
    const laneWidth = 2 * cardWidth + gap;
    const left = Math.max(inset, Math.min(parent.x - (cardWidth + gap) / 2, layoutWidth - inset - laneWidth));
    let previous = parent;
    let right = inset;
    for (const [index, routes] of annualRoutes.entries()) {
      const lanes = routes.map(kind => stage.children.find(child => child.kind === kind));
      if (!lanes.some(Boolean)) continue;
      const taken = lanes.find(child => child && child.status !== 'skipped');
      let bottom = top + cardHeight;
      const laneEnds = lanes.flatMap((child, lane) => {
        if (!child) return [];
        const card = addCard(child, left + lane * (cardWidth + gap), top);
        connect(previous, card, 'bottom', 'top', { route: 'branch' });
        right = Math.max(right, card.x + cardWidth);
        if (!child.children.length) return [{ source: card, tail: card }];
        const branch = place(child.children, top + cardHeight + 36, card, card.x);
        bottom = Math.max(bottom, branch.bottom - 36);
        return [{ source: branch.lastTaken ?? card, tail: branch.tail ?? card }];
      });
      // Each pair converges before the next decision so a skipped lane never feeds a taken one.
      const join: Card = { id: `join:${parent.id}:${index}`, x: left + laneWidth / 2, y: bottom + 32,
        status: taken?.status ?? previous.status, join: true };
      nodes.push({ id: join.id, type: 'join', position: { x: join.x, y: join.y }, data: {},
        style: pointSize, measured: pointSize });
      for (const { source, tail } of laneEnds) {
        connect(tail, join, 'bottom', 'top', { route: 'branch' });
        if (source.id !== tail.id && source.status !== 'skipped') bypasses.push({ source, target: join });
      }
      if (!taken) {
        connect(previous, join, 'bottom', 'top', { route: 'branch' });
      }
      previous = join;
      top = join.y + 32;
    }
    return { previous, bottom: top, right };
  }

  function place(siblings: CanvasStage[], top: number, parent?: Card, laneX?: number): {
    bottom: number; right: number; lastTaken?: Card; tail?: Card;
  } {
    const rowGap = laneX === undefined ? stageGap : 36;
    const rowColumns = laneX === undefined ? columns : 1;
    let y = top;
    let right = inset;
    let previous: Card | undefined;
    let lastTaken = parent;
    let rightward = true;

    const hasAnnualRoutes = (stage: CanvasStage) => stage.kind === 'prepare_annual_evidence' &&
      stage.children.some(child => isAnnualRoute(child.kind));
    for (let start = 0; start < siblings.length;) {
      let row = siblings.slice(start, start + rowColumns);
      const annualIndex = row.findIndex(hasAnnualRoutes);
      if (annualIndex >= 0) row = row.slice(0, annualIndex + 1);
      start += row.length;
      const rowCards = row.map((stage, index) => {
        const x = laneX ?? columnX(rightward ? index : rowColumns - 1 - index);
        right = Math.max(right, x + cardWidth);
        return addCard(stage, x, y);
      });

      for (let index = 0; index < rowCards.length; index++) {
        const target = row[index];
        const card = rowCards[index];
        if (previous) {
          if (previous.join) {
            connect(previous, card, 'bottom', 'top', { route: 'branch' });
          } else if (index === 0 && card.x === previous.x && card.y - previous.y === cardHeight + rowGap) {
            connect(previous, card, 'bottom', 'top');
          } else if (index === 0) {
            const side = rightward ? 'left' : 'right';
            const turn = rightward ? card.x - inset / 2 : card.x + cardWidth + inset / 2;
            connect(previous, card, side, side, { turn });
          } else connect(previous, card, rightward ? 'right' : 'left', rightward ? 'left' : 'right');
        } else if (parent) connect(parent, card, 'bottom', 'top');
        else if (target.status !== 'finished') {
          const entry = { id: `entry:${card.id}`, x: 3, y: y + cardHeight / 2, status: card.status };
          nodes.push({ id: entry.id, type: 'entry', position: { x: entry.x, y: entry.y }, data: {},
            style: pointSize, measured: pointSize });
          connect(entry, card, 'right', 'left');
        }
        if (card.status !== 'skipped') {
          if (previous?.status === 'skipped' && lastTaken) bypasses.push({ source: lastTaken, target: card });
          lastTaken = card;
        }
        previous = card;
      }

      y += cardHeight + rowGap;
      for (let index = 0; index < row.length; index++) {
        const stage = row[index];
        const card = rowCards[index];
        const children = hasAnnualRoutes(stage) ? stage.children.filter(child => !isAnnualRoute(child.kind)) : stage.children;
        if (!children.length) continue;
        const branchTop = y;
        const branch = place(children, branchTop, card, laneX);
        y = branch.bottom;
        right = Math.max(right, branch.right);
        const groupLeft = laneX ?? inset;
        const groupSize = { width: branch.right - groupLeft + 16, height: y - branchTop - rowGap + 20 };
        nodes.unshift({ id: `group:${card.id}`, type: 'group', position: { x: groupLeft - 8, y: branchTop - 10 },
          style: groupSize, measured: groupSize,
          className: 'trace-recovery-group', data: {}, zIndex: -1 });
      }
      if (annualIndex >= 0) {
        const branch = placeAnnualRoutes(row[annualIndex], rowCards[annualIndex], y);
        previous = branch.previous;
        if (previous.status !== 'skipped') lastTaken = previous;
        y = branch.bottom;
        right = Math.max(right, branch.right);
      }
      rightward = !rightward;
    }
    return { bottom: y, right, lastTaken, tail: previous };
  }

  const { right } = place(stages, inset + 32);
  let gutter = right + 32;
  for (const { source, target } of bypasses) {
    const wrapped = source.y !== target.y || !!source.join;
    connect(source, target, 'bottom', wrapped ? 'top' : 'bottom',
      { route: 'bypass', ...(wrapped ? { turn: gutter } : {}) });
    if (wrapped) gutter += 12;
  }
  for (const { source, targetId } of returns) {
    const target = cards.get(targetId);
    if (!target || target.id === source.id) continue;
    connect(source, target, 'bottom', 'top', { route: 'return', turn: gutter });
    gutter += 12;
  }
  if (gutter > right + 32) {
    nodes.push({ id: 'return-gutter', type: 'group', position: { x: gutter, y: inset + 32 }, data: {},
      style: pointSize, measured: pointSize });
  }
  const stageNodes = new Map(nodes.map(node => [node.id, node]));
  const ordered = (items: CanvasStage[]): CanvasNode[] => items.flatMap(stage => {
    const node = stageNodes.get(stage.id);
    return node ? [node, ...ordered(stage.children)] : [];
  });
  return { nodes: [...nodes.filter(node => node.type !== 'stage'), ...ordered(stages)], edges };
}

export default function TraceCanvas(props: CanvasProps) {
  return <ReactFlowProvider><TraceViewport {...props} /></ReactFlowProvider>;
}

function TraceViewport({ stages, isRunning, inspectedId, onMove, onViewportChange,
  select, hover, leave, toggle }: CanvasProps) {
  const canvas = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [ready, setReady] = useState(false);
  const { getViewport, setCenter, setViewport, zoomIn, zoomOut } = useReactFlow<CanvasNode, ProgressEdge>();
  const lastReveal = useRef('');
  const lastFit = useRef('');
  const wasRunning = useRef(false);

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    const resize = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width > 0 && height > 0) setSize({ width, height });
    });
    resize.observe(element);
    return () => resize.disconnect();
  }, []);

  function reveal(id: string) {
    const node = nodes.find(item => item.id === id);
    if (isRunning || !node || !ready || !size.width || !size.height) return;
    const { x, y, zoom } = getViewport();
    const width = Number(node.style?.width);
    const { x: left, y: top } = node.position;
    const right = x + (left + width) * zoom;
    const bottom = y + (top + cardHeight) * zoom;
    if (x + left * zoom >= 4 && y + top * zoom >= 4 && right <= size.width - 4 && bottom <= size.height - 4) return;
    void setCenter(left + width / 2, top + cardHeight / 2, { zoom });
  }

  const { nodes, edges } = layoutGraph(stages, size.width, { select, hover, leave, toggle, reveal });
  const bounds = getNodesBounds(nodes);

  function fitGraph() {
    if (!ready || !nodes.length || !size.width || !size.height) return;
    void setViewport(getViewportForBounds(bounds, size.width, size.height, minZoom, 1, .12));
  }

  useEffect(() => {
    if (!ready || !nodes.length || !size.width || !size.height) return;
    const key = `${bounds.x}:${bounds.y}:${bounds.width}:${bounds.height}:${size.width}:${size.height}`;
    const started = isRunning && !wasRunning.current;
    const shouldFit = isRunning || wasRunning.current || !lastFit.current;
    wasRunning.current = isRunning;
    if (!shouldFit || (!started && lastFit.current === key)) return;
    lastFit.current = key;
    fitGraph();
  });

  useEffect(() => {
    const node = nodes.find(item => item.id === inspectedId);
    const key = !isRunning && node && `${node.id}:${node.position.x}:${node.position.y}:${size.width}:${size.height}`;
    if (!key || !ready) { lastReveal.current = ''; return; }
    if (key === lastReveal.current) return;
    lastReveal.current = key;
    reveal(node.id);
  });

  return <div className="trace-canvas" ref={canvas}>
    <ReactFlow nodes={size.width ? nodes : []} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
      forceColorMode="dark" deleteKeyCode={null} nodesDraggable={false} nodesConnectable={false}
      nodesFocusable={false} edgesFocusable={false} elementsSelectable={false}
      panOnDrag={!isRunning} zoomOnPinch={!isRunning} minZoom={minZoom}
      panActivationKeyCode={isRunning ? null : undefined} zoomActivationKeyCode={isRunning ? null : undefined}
      zoomOnScroll={false} zoomOnDoubleClick={false} preventScrolling={false}
      onInit={() => setReady(true)} onMoveStart={event => { if (event) onMove(); }}
      onMove={onViewportChange}>
      <Background gap={18} size={1} color="#48627f" />
    </ReactFlow>
    <div className="trace-viewport-controls" role="group" aria-label="Graph viewport">
      <button type="button" aria-label="Zoom in" disabled={isRunning} onClick={() => { onMove(); void zoomIn(); }}>+</button>
      <button type="button" aria-label="Zoom out" disabled={isRunning} onClick={() => { onMove(); void zoomOut(); }}>−</button>
      <button type="button" onClick={fitGraph}>Fit view</button>
    </div>
  </div>;
}
