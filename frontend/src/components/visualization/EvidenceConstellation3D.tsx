import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import type { ReasoningStageKey, ReasoningStep } from "../../types";
import { EvidenceConstellationFallback } from "./EvidenceConstellationFallback";
import "./constellation.css";

interface EvidenceConstellation3DProps {
  steps: ReasoningStep[];
  activeStage: ReasoningStageKey;
  onSelectStage: (stage: ReasoningStageKey) => void;
}

function isWebGLAvailable(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext("webgl") || canvas.getContext("experimental-webgl"))
    );
  } catch {
    return false;
  }
}

export default function EvidenceConstellation3D({
  steps,
  activeStage,
  onSelectStage,
}: EvidenceConstellation3DProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [webglSupported] = useState<boolean>(() => isWebGLAvailable());
  const [hoveredStage, setHoveredStage] = useState<ReasoningStageKey | null>(null);

  const activeStageRef = useRef(activeStage);
  const hoveredStageRef = useRef<ReasoningStageKey | null>(null);
  const onSelectRef = useRef(onSelectStage);

  useEffect(() => {
    activeStageRef.current = activeStage;
    hoveredStageRef.current = hoveredStage;
    onSelectRef.current = onSelectStage;
  }, [activeStage, hoveredStage, onSelectStage]);

  useEffect(() => {
    if (!webglSupported || !containerRef.current) return;

    const container = containerRef.current;
    const width = container.clientWidth || 480;
    const height = container.clientHeight || 290;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
    camera.position.set(0, 0.35, 6.4);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      return;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.domElement.className = "rt-constellation-canvas";
    container.appendChild(renderer.domElement);

    // Subtle ambient + directional lighting
    const ambient = new THREE.AmbientLight(0xdce8cf, 0.9);
    scene.add(ambient);
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.1);
    keyLight.position.set(4, 5, 6);
    scene.add(keyLight);

    const group = new THREE.Group();
    scene.add(group);

    // Central translucent geometric core
    const coreGeo = new THREE.OctahedronGeometry(0.75, 0);
    const coreMat = new THREE.MeshStandardMaterial({
      color: 0x8caf63,
      transparent: true,
      opacity: 0.24,
      roughness: 0.35,
      metalness: 0.15,
    });
    const coreMesh = new THREE.Mesh(coreGeo, coreMat);
    group.add(coreMesh);

    const coreWire = new THREE.LineSegments(
      new THREE.EdgesGeometry(coreGeo),
      new THREE.LineBasicMaterial({ color: 0xc5ed86, transparent: true, opacity: 0.55 })
    );
    coreMesh.add(coreWire);

    // 6 Stage nodes arranged in a balanced 3D constellation
    const radius = 2.05;
    const nodeMeshes: { stage: ReasoningStageKey; mesh: THREE.Mesh; line: THREE.Line }[] = [];

    const nodePositions = steps.map((step, index) => {
      const angle = (index / steps.length) * Math.PI * 2 - Math.PI / 2;
      const yOffset = Math.sin(index * 1.1) * 0.42;
      return {
        stage: step.stage,
        pos: new THREE.Vector3(
          Math.cos(angle) * radius,
          yOffset,
          Math.sin(angle) * radius * 0.65
        ),
      };
    });

    // Outer connecting ring
    const ringPoints = nodePositions.map((n) => n.pos);
    ringPoints.push(nodePositions[0]!.pos);
    const ringGeo = new THREE.BufferGeometry().setFromPoints(ringPoints);
    const ringLine = new THREE.Line(
      ringGeo,
      new THREE.LineBasicMaterial({ color: 0x64748b, transparent: true, opacity: 0.32 })
    );
    group.add(ringLine);

    nodePositions.forEach(({ stage, pos }) => {
      const geo = new THREE.SphereGeometry(0.22, 24, 24);
      const mat = new THREE.MeshStandardMaterial({
        color: 0x3b4f6b,
        emissive: 0x142033,
        roughness: 0.3,
        metalness: 0.2,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.copy(pos);
      mesh.userData = { stage };
      group.add(mesh);

      const spokeGeo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(0, 0, 0),
        pos,
      ]);
      const spokeMat = new THREE.LineBasicMaterial({
        color: 0x64748b,
        transparent: true,
        opacity: 0.4,
      });
      const line = new THREE.Line(spokeGeo, spokeMat);
      group.add(line);

      nodeMeshes.push({ stage, mesh, line });
    });

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2(-99, -99);

    const updatePointer = (clientX: number, clientY: number) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((clientY - rect.top) / rect.height) * 2 + 1;
    };

    const handlePointerMove = (e: PointerEvent) => {
      updatePointer(e.clientX, e.clientY);
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(nodeMeshes.map((n) => n.mesh));
      const hitStage = hits[0]?.object.userData.stage as ReasoningStageKey | undefined;
      setHoveredStage(hitStage ?? null);
    };

    const handlePointerLeave = () => {
      setHoveredStage(null);
    };

    const handleClick = (e: MouseEvent) => {
      updatePointer(e.clientX, e.clientY);
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(nodeMeshes.map((n) => n.mesh));
      const hitStage = hits[0]?.object.userData.stage as ReasoningStageKey | undefined;
      if (hitStage) {
        onSelectRef.current(hitStage);
      }
    };

    renderer.domElement.addEventListener("pointermove", handlePointerMove);
    renderer.domElement.addEventListener("pointerleave", handlePointerLeave);
    renderer.domElement.addEventListener("click", handleClick);

    const resizeObserver = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      const w = entry.contentRect.width;
      const h = entry.contentRect.height;
      if (w > 0 && h > 0) {
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      }
    });
    resizeObserver.observe(container);

    let rafId = 0;
    const animate = () => {
      rafId = window.requestAnimationFrame(animate);

      // Slow idle rotation; pause when user hovers a node
      if (!hoveredStageRef.current) {
        group.rotation.y += 0.0022;
      }
      coreMesh.rotation.y -= 0.003;

      nodeMeshes.forEach(({ stage, mesh, line }) => {
        const isActive = stage === activeStageRef.current;
        const isHovered = stage === hoveredStageRef.current;
        const targetScale = isActive ? 1.32 : isHovered ? 1.18 : 1.0;
        mesh.scale.lerp(new THREE.Vector3(targetScale, targetScale, targetScale), 0.14);

        const mat = mesh.material as THREE.MeshStandardMaterial;
        const lineMat = line.material as THREE.LineBasicMaterial;
        if (isActive) {
          mat.color.setHex(0xc5ed86);
          mat.emissive.setHex(0x496c3d);
          lineMat.color.setHex(0xc5ed86);
          lineMat.opacity = 0.95;
        } else if (isHovered) {
          mat.color.setHex(0xa8d375);
          mat.emissive.setHex(0x335029);
          lineMat.color.setHex(0xa8d375);
          lineMat.opacity = 0.75;
        } else {
          mat.color.setHex(0x4b6280);
          mat.emissive.setHex(0x142033);
          lineMat.color.setHex(0x64748b);
          lineMat.opacity = 0.35;
        }
      });

      renderer.render(scene, camera);
    };
    animate();

    return () => {
      window.cancelAnimationFrame(rafId);
      resizeObserver.disconnect();
      renderer.domElement.removeEventListener("pointermove", handlePointerMove);
      renderer.domElement.removeEventListener("pointerleave", handlePointerLeave);
      renderer.domElement.removeEventListener("click", handleClick);
      renderer.dispose();
      if (renderer.domElement.parentNode === container) {
        container.removeChild(renderer.domElement);
      }
    };
  }, [webglSupported, steps]);

  if (!webglSupported) {
    return (
      <EvidenceConstellationFallback
        steps={steps}
        activeStage={activeStage}
        onSelectStage={onSelectStage}
        reasonLabel="WebGL Unavailable · 2D Fallback"
      />
    );
  }

  const hoveredStep = steps.find((s) => s.stage === hoveredStage);

  return (
    <div
      className="rt-constellation-shell"
      ref={containerRef}
      role="region"
      aria-label="RuleTrace Evidence Constellation 3D network"
    >
      <div className="rt-constellation-hud">
        <span className="rt-constellation-tag">RULETRACE EVIDENCE CONSTELLATION</span>
        <span className="rt-constellation-tag">Click a node to inspect stage</span>
      </div>
      {hoveredStep && (
        <div className="rt-constellation-tooltip">
          0{hoveredStep.order} · {hoveredStep.label}
        </div>
      )}
    </div>
  );
}
