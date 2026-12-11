// Owner: Vishal | Module: Bidder
import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { useReducedMotion } from "../../../shared/hooks/useReducedMotion";
import type {
  BidderParticipationDTO,
  BidderSummaryDTO,
  RelationshipObservationDTO,
} from "../../../shared/types/contracts";

interface GraphNode {
  id: string;
  label: string;
  kind: "center" | "company" | "tender";
  weight: number;
  x: number;
  y: number;
  z: number;
}

interface GraphEdge {
  sourceId: string;
  targetId: string;
  kind: "relationship" | "tender";
  weight: number;
}

interface BidderNetworkGraphProps {
  centerBidder: BidderSummaryDTO | null;
  observations: RelationshipObservationDTO[];
  participations: BidderParticipationDTO[];
  minSharedWeight: number;
  onSelectEntity?: (entityId: string) => void;
}

const TOKEN_HEX = {
  paper: 0xdce3e4,
  ink: 0x14202b,
  teal: 0x1f7a7a,
  review: 0xc58b12,
  alert: 0xd8432f,
  line: 0xa9b8be,
};

function canCreateWebGLContext(): boolean {
  if (typeof document === "undefined") return false;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") || canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

export const BidderNetworkGraph: React.FC<BidderNetworkGraphProps> = ({
  centerBidder,
  observations,
  participations,
  minSharedWeight,
  onSelectEntity,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const reducedMotion = useReducedMotion();
  const [webglReady, setWebglReady] = useState<boolean>(() => canCreateWebGLContext());
  const [hoveredLabel, setHoveredLabel] = useState<string | null>(null);

  const { nodes, edges } = useMemo(() => {
    if (!centerBidder) {
      return { nodes: [] as GraphNode[], edges: [] as GraphEdge[] };
    }

    const builtNodes: GraphNode[] = [
      {
        id: centerBidder.bidder_id,
        label: centerBidder.bidder_display_name || centerBidder.bidder_id,
        kind: "center",
        weight: 1,
        x: 0,
        y: 0,
        z: 0,
      },
    ];
    const builtEdges: GraphEdge[] = [];
    const seenIds = new Set<string>([centerBidder.bidder_id]);

    // Map relationship observations (companies)
    const filteredObs = observations
      .filter((obs) => {
        const w = obs.relationship_weight_or_confidence ?? 0.5;
        return w * 10 >= minSharedWeight;
      })
      .slice(0, 14);

    filteredObs.forEach((obs, idx) => {
      const targetId = obs.related_entity_key || obs.observation_id;
      if (seenIds.has(targetId)) return;
      seenIds.add(targetId);

      const angle = (idx / Math.max(1, filteredObs.length)) * Math.PI * 2;
      const radius = 3.6;
      builtNodes.push({
        id: targetId,
        label: targetId,
        kind: "company",
        weight: obs.relationship_weight_or_confidence ?? 0.5,
        x: Math.cos(angle) * radius,
        y: Math.sin(angle * 1.3) * 1.1,
        z: Math.sin(angle) * radius,
      });
      builtEdges.push({
        sourceId: centerBidder.bidder_id,
        targetId,
        kind: "relationship",
        weight: obs.relationship_weight_or_confidence ?? 0.5,
      });
    });

    // Map observed tenders from participations
    const uniqueTenders = participations
      .filter((p) => Boolean(p.tender_id))
      .slice(0, 8);

    uniqueTenders.forEach((p, idx) => {
      const tId = `tender:${p.tender_id}`;
      if (seenIds.has(tId)) return;
      seenIds.add(tId);

      const angle = (idx / Math.max(1, uniqueTenders.length)) * Math.PI * 2 + 0.35;
      const radius = 2.2;
      builtNodes.push({
        id: tId,
        label: `Tender ${p.tender_id}`,
        kind: "tender",
        weight: 0.6,
        x: Math.cos(angle) * radius,
        y: Math.cos(angle * 2) * 1.4,
        z: Math.sin(angle) * radius,
      });
      builtEdges.push({
        sourceId: centerBidder.bidder_id,
        targetId: tId,
        kind: "tender",
        weight: 0.6,
      });
    });

    return { nodes: builtNodes, edges: builtEdges };
  }, [centerBidder, observations, participations, minSharedWeight]);

  useEffect(() => {
    const host = containerRef.current;
    if (!host || !webglReady || nodes.length === 0) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    } catch {
      setWebglReady(false);
      return;
    }

    const width = Math.max(280, host.clientWidth);
    const height = 360;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.setClearColor(TOKEN_HEX.paper, 1);

    host.innerHTML = "";
    host.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    camera.position.set(0, 2.2, 8.8);
    camera.lookAt(0, 0, 0);

    const group = new THREE.Group();
    scene.add(group);

    const nodeById = new Map<string, GraphNode>();
    nodes.forEach((n) => nodeById.set(n.id, n));

    const meshes: THREE.Mesh[] = [];
    const sphereGeoCenter = new THREE.SphereGeometry(0.32, 20, 20);
    const sphereGeoNode = new THREE.SphereGeometry(0.18, 16, 16);

    nodes.forEach((n) => {
      const color =
        n.kind === "center"
          ? TOKEN_HEX.ink
          : n.kind === "tender"
            ? TOKEN_HEX.review
            : n.weight >= 0.75
              ? TOKEN_HEX.alert
              : TOKEN_HEX.teal;

      const material = new THREE.MeshBasicMaterial({ color });
      const mesh = new THREE.Mesh(
        n.kind === "center" ? sphereGeoCenter : sphereGeoNode,
        material
      );
      mesh.position.set(n.x, n.y, n.z);
      mesh.userData = { nodeId: n.id, label: n.label, kind: n.kind };
      group.add(mesh);
      meshes.push(mesh);
    });

    edges.forEach((edge) => {
      const src = nodeById.get(edge.sourceId);
      const dst = nodeById.get(edge.targetId);
      if (!src || !dst) return;
      const lineGeo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(src.x, src.y, src.z),
        new THREE.Vector3(dst.x, dst.y, dst.z),
      ]);
      const color =
        edge.kind === "tender"
          ? TOKEN_HEX.line
          : edge.weight >= 0.75
            ? TOKEN_HEX.alert
            : TOKEN_HEX.ink;
      const lineMat = new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.7 });
      group.add(new THREE.Line(lineGeo, lineMat));
    });

    // Pause rendering when scrolled off-screen
    let isVisible = true;
    const observer = new IntersectionObserver(
      (entries) => {
        isVisible = entries[0]?.isIntersecting ?? true;
      },
      { threshold: 0.05 }
    );
    observer.observe(host);

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();

    const handlePointerMove = (e: MouseEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(meshes);
      if (hits.length > 0) {
        const hitData = hits[0].object.userData as { label?: string };
        setHoveredLabel(hitData.label ?? null);
        renderer.domElement.style.cursor = "pointer";
      } else {
        setHoveredLabel(null);
        renderer.domElement.style.cursor = "default";
      }
    };

    const handleClick = (e: MouseEvent) => {
      if (!onSelectEntity) return;
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(meshes);
      if (hits.length > 0) {
        const hitData = hits[0].object.userData as { nodeId?: string; kind?: string };
        if (hitData.kind === "company" && hitData.nodeId) {
          onSelectEntity(hitData.nodeId);
        }
      }
    };

    renderer.domElement.addEventListener("mousemove", handlePointerMove);
    renderer.domElement.addEventListener("click", handleClick);

    const handleResize = () => {
      if (!host) return;
      const newW = Math.max(280, host.clientWidth);
      camera.aspect = newW / height;
      camera.updateProjectionMatrix();
      renderer.setSize(newW, height);
    };
    window.addEventListener("resize", handleResize);

    let rafId = 0;
    const renderLoop = () => {
      rafId = requestAnimationFrame(renderLoop);
      if (!isVisible) return;
      if (!reducedMotion) {
        group.rotation.y += 0.0025;
      }
      renderer.render(scene, camera);
    };
    renderer.render(scene, camera);
    rafId = requestAnimationFrame(renderLoop);

    return () => {
      cancelAnimationFrame(rafId);
      observer.disconnect();
      window.removeEventListener("resize", handleResize);
      renderer.domElement.removeEventListener("mousemove", handlePointerMove);
      renderer.domElement.removeEventListener("click", handleClick);
      sphereGeoCenter.dispose();
      sphereGeoNode.dispose();
      renderer.dispose();
    };
  }, [nodes, edges, webglReady, reducedMotion, onSelectEntity]);

  if (!centerBidder) {
    return (
      <div className="border border-line bg-panel p-8 text-sm text-slate">
        Select a company below to inspect its supplier and tender relationship graph.
      </div>
    );
  }

  // Static SVG fallback when WebGL is unavailable
  if (!webglReady) {
    return (
      <div className="border border-line bg-paper p-4 space-y-2">
        <div className="flex items-center justify-between text-xs text-slate">
          <span>Static relationship graph (WebGL unavailable)</span>
          <span>{nodes.length} nodes</span>
        </div>
        <svg viewBox="-5 -3 10 6" className="h-[320px] w-full bg-paper">
          {edges.map((edge, idx) => {
            const src = nodes.find((n) => n.id === edge.sourceId);
            const dst = nodes.find((n) => n.id === edge.targetId);
            if (!src || !dst) return null;
            return (
              <line
                key={idx}
                x1={src.x}
                y1={src.y}
                x2={dst.x}
                y2={dst.y}
                stroke={edge.weight >= 0.75 ? "var(--alert)" : "var(--line)"}
                strokeWidth="0.04"
              />
            );
          })}
          {nodes.map((node) => (
            <circle
              key={node.id}
              cx={node.x}
              cy={node.y}
              r={node.kind === "center" ? 0.28 : 0.16}
              fill={
                node.kind === "center"
                  ? "var(--ink)"
                  : node.kind === "tender"
                    ? "var(--review)"
                    : "var(--teal)"
              }
              onClick={() => node.kind === "company" && onSelectEntity?.(node.id)}
            >
              <title>{node.label}</title>
            </circle>
          ))}
        </svg>
      </div>
    );
  }

  return (
    <div className="border border-line bg-paper">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-panel px-4 py-2 text-xs text-slate">
        <div className="flex flex-wrap items-center gap-4">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-ink" /> Selected company
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-teal" /> Related company
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-review" /> Shared tender
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-alert" /> High-weight pairing
          </span>
        </div>
        <span className="tabular-nums text-ink">
          {hoveredLabel ? hoveredLabel : `${nodes.length} nodes · ${edges.length} links`}
        </span>
      </div>
      <div ref={containerRef} className="h-[360px] w-full overflow-hidden" />
    </div>
  );
};
