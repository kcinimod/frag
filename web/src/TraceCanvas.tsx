import { useEffect, useRef, useState } from 'react';
import {
  Background, BaseEdge, Handle, Position, ReactFlow, ReactFlowProvider, useReactFlow,
  type Edge, type EdgeProps, type Node, type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import type { TraceStage } from './traceRuns';

type StageStatus = TraceStage['status'] | 'interrupted';

export type CanvasStage = {
  id: string;
  title: string;
  status: StageStatus;
  statusLabel: string;
  duration?: string;
  estimated: boolean;
  selected: boolean;
  active: boolean;
  highlighted: boolean;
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
type CanvasNode = StageNode | Node<Record<string, never>, 'entry' | 'group'>;
type ProgressEdge = Edge<{ status: StageStatus; active: boolean; turn?: number }, 'progress'>;

const cardHeight = 100;
const stageGap = 130;

function StageCard({ data }: NodeProps<StageNode>) {
  return <div className="trace-node" data-status={data.status}>
    <Handle type="target" id="left" position={Position.Left} isConnectable={false} />
    <Handle type="target" id="right" position={Position.Right} isConnectable={false} />
    <Handle type="target" id="top" position={Position.Top} isConnectable={false} />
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

function Dash({ id, data, sourceX, sourceY, targetX, targetY, sourcePosition }: EdgeProps<ProgressEdge>) {
  const start = `M ${sourceX} ${sourceY}`;
  const finish = `L ${targetX} ${targetY}`;
  let path = `${start} ${finish}`;
  if (data?.turn !== undefined) {
    path = `${start} H ${data.turn} V ${targetY} ${finish}`;
  } else if (sourcePosition === Position.Bottom && targetX !== sourceX) {
    const bend = (sourceY + targetY) / 2;
    path = `${start} V ${bend} H ${targetX} ${finish}`;
  }
  return <g className="trace-connector" data-status={data?.status} data-active={data?.active} aria-hidden="true">
    <BaseEdge id={id} path={path} className="trace-dashes" interactionWidth={0} />
  </g>;
}

const nodeTypes = { stage: StageCard, entry: EntryPoint };
const edgeTypes = { progress: Dash };

type CanvasProps = {
  stages: CanvasStage[];
  followId?: string;
  followRequest: number;
  inspectedId?: string;
  onMove: () => void;
  onViewportChange: () => void;
  select: (id: string) => void;
  hover: (id: string) => void;
  leave: () => void;
  toggle: (id: string) => void;
};

type Card = { id: string; x: number; y: number };
type LayoutControls = Pick<CanvasProps, 'select' | 'hover' | 'leave' | 'toggle'> & { reveal: (id: string) => void };

function layoutGraph(stages: CanvasStage[], width: number, controls: LayoutControls) {
  const nodes: CanvasNode[] = [];
  const edges: ProgressEdge[] = [];
  const compact = width < 500;
  const inset = compact ? 12 : 24;
  const cardWidth = Math.min(compact ? 128 : 184, Math.max(100, width - 2 * inset));
  const columns = Math.max(1, Math.floor((width - 2 * inset + stageGap) / (cardWidth + stageGap)));
  const columnX = (column: number) => inset + column * (cardWidth + stageGap);
  const cardSize = { width: cardWidth, height: cardHeight };

  function connect(source: Card, target: CanvasStage, sourceHandle: string, targetHandle: string, turn?: number) {
    edges.push({ id: `${source.id}:${target.id}`, type: 'progress', source: source.id, target: target.id,
      sourceHandle, targetHandle, ariaLabel: `Progress to ${target.title}`,
      data: { status: target.status, active: target.active, turn } });
  }

  function place(siblings: CanvasStage[], top: number, parent?: Card): { bottom: number; right: number } {
    let y = top;
    let right = inset;
    let previous: Card | undefined;
    let rightward = true;

    for (let start = 0; start < siblings.length; start += columns) {
      const row = siblings.slice(start, start + columns);
      const cards = row.map((stage, index) => {
        const x = columnX(rightward ? index : columns - 1 - index);
        right = Math.max(right, x + cardWidth);
        nodes.push({ id: stage.id, type: 'stage', position: { x, y },
          style: cardSize, measured: cardSize, data: { ...stage, ...controls } });
        return { id: stage.id, x, y };
      });

      for (let index = 0; index < cards.length; index++) {
        const target = row[index];
        const card = cards[index];
        if (previous) {
          if (index === 0 && card.x === previous.x && card.y - previous.y === cardHeight + stageGap) {
            connect(previous, target, 'bottom', 'top');
          } else if (index === 0) {
            const side = rightward ? 'left' : 'right';
            const turn = rightward ? card.x - inset / 2 : card.x + cardWidth + inset / 2;
            connect(previous, target, side, side, turn);
          } else connect(previous, target, rightward ? 'right' : 'left', rightward ? 'left' : 'right');
        } else if (parent) connect(parent, target, 'bottom', 'top');
        else if (target.status !== 'finished') {
          const entry = { id: `entry:${card.id}`, x: 3, y: y + cardHeight / 2 };
          const entrySize = { width: 1, height: 1 };
          nodes.push({ id: entry.id, type: 'entry', position: { x: entry.x, y: entry.y }, data: {},
            style: entrySize, measured: entrySize });
          connect(entry, target, 'right', 'left');
        }
        previous = card;
      }

      y += cardHeight + stageGap;
      for (let index = 0; index < row.length; index++) {
        const children = row[index].children;
        if (!children.length) continue;
        const branchTop = y;
        const branch = place(children, branchTop, cards[index]);
        y = branch.bottom;
        right = Math.max(right, branch.right);
        const groupSize = { width: branch.right - inset + 16, height: y - branchTop - stageGap + 20 };
        nodes.unshift({ id: `group:${cards[index].id}`, type: 'group', position: { x: inset - 8, y: branchTop - 10 },
          style: groupSize, measured: groupSize,
          className: 'trace-recovery-group', data: {}, zIndex: -1 });
      }
      rightward = !rightward;
    }
    return { bottom: y, right };
  }

  place(stages, inset + 32);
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

function TraceViewport({ stages, followId, followRequest, inspectedId, onMove, onViewportChange,
  select, hover, leave, toggle }: CanvasProps) {
  const canvas = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [ready, setReady] = useState(false);
  const { getViewport, setCenter, zoomIn, zoomOut, fitView } = useReactFlow<CanvasNode, ProgressEdge>();
  const lastReveal = useRef('');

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
    if (!node || !ready || !size.width || !size.height) return;
    const { x, y, zoom } = getViewport();
    const width = Number(node.style?.width);
    const { x: left, y: top } = node.position;
    const right = x + (left + width) * zoom;
    const bottom = y + (top + cardHeight) * zoom;
    if (x + left * zoom >= 4 && y + top * zoom >= 4 && right <= size.width - 4 && bottom <= size.height - 4) return;
    void setCenter(left + width / 2, top + cardHeight / 2, { zoom });
  }

  const { nodes, edges } = layoutGraph(stages, size.width, { select, hover, leave, toggle, reveal });

  useEffect(() => {
    const id = followId ?? inspectedId;
    const node = nodes.find(item => item.id === id);
    const key = node && `${node.id}:${node.position.x}:${node.position.y}:${size.width}:${size.height}:${followRequest}`;
    if (!key || !ready) { lastReveal.current = ''; return; }
    if (key === lastReveal.current) return;
    lastReveal.current = key;
    reveal(node.id);
  });

  return <div className="trace-canvas" ref={canvas}>
    <ReactFlow nodes={size.width ? nodes : []} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
      forceColorMode="dark" deleteKeyCode={null} nodesDraggable={false} nodesConnectable={false}
      nodesFocusable={false} edgesFocusable={false} elementsSelectable={false}
      panOnDrag minZoom={.2} zoomOnScroll={false} zoomOnDoubleClick={false} preventScrolling={false}
      onInit={() => setReady(true)} onMoveStart={event => { if (event) onMove(); }}
      onMove={onViewportChange}>
      <Background gap={18} size={1} color="#48627f" />
    </ReactFlow>
    <div className="trace-viewport-controls" role="group" aria-label="Graph viewport">
      <button type="button" aria-label="Zoom in" onClick={() => { onMove(); void zoomIn(); }}>+</button>
      <button type="button" aria-label="Zoom out" onClick={() => { onMove(); void zoomOut(); }}>−</button>
      <button type="button" onClick={() => { onMove(); void fitView({ padding: .12, maxZoom: 1 }); }}>Fit view</button>
    </div>
  </div>;
}
