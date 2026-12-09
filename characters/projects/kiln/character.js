import { Euler, MathUtils } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const modelUrl = new URL('./assets/kiln.glb', import.meta.url);
const { clamp, lerp, smoothstep } = MathUtils;

const attentionMove = .160;
const attentionHoldEnd = attentionMove + .220;
const attentionEnd = attentionHoldEnd + .320;
const blink = { close: .075, holdEnd: .110, end: .260 };
const acknowledgement = { close: .230, holdEnd: .410, end: .690 };
const apricot = '#ffae68';
const plugGain = .85;
const bevelGain = plugGain * .28;

function blinkClock(instanceId) {
  let seed = 2166136261;
  for (const char of String(instanceId)) {
    seed = Math.imul(seed ^ char.codePointAt(0), 16777619);
  }
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return 4 + 5 * (seed / 0x100000000);
  };
}

function disposeModel(root) {
  const geometries = new Set(), materials = new Set(), textures = new Set(), images = new Set();
  root.traverse(node => {
    if (!node.isMesh) return;
    geometries.add(node.geometry);
    for (const material of [node.material].flat()) materials.add(material);
  });
  for (const material of materials) {
    for (const value of Object.values(material)) {
      if (value?.isTexture) textures.add(value);
    }
    material.dispose();
  }
  for (const texture of textures) {
    if (typeof texture.image?.close === 'function') images.add(texture.image);
    texture.dispose();
  }
  for (const image of images) image.close();
  for (const geometry of geometries) geometry.dispose();
}

function channel(root, name) {
  const node = root.getObjectByName(name);
  if (!node) throw new Error(`Kiln GLB is missing ${name}.`);
  return node;
}

function eyeRig(root, side, closedDrop, attentionLift, steadyLift) {
  const pivot = channel(root, `EyePivot_${side}`);
  const lid = channel(root, `EyeLid_${side}`);
  const restRotation = new Euler().setFromQuaternion(pivot.quaternion, 'YXZ');
  const restHeight = lid.position.y;
  const restDepth = lid.position.z;

  return (x, y, attention, closure, reducedMotion) => {
    pivot.rotation.set(restRotation.x - .36 * y - .10 * attention, restRotation.y + .27 * x,
      restRotation.z, restRotation.order);
    const openHeight = restHeight + (reducedMotion ? steadyLift : attentionLift * attention);
    lid.position.y = lerp(openHeight, restHeight - closedDrop, closure);
    // Sweep forward under the hood as the shutter crosses the bead's convex face.
    lid.position.z = restDepth + lerp(.002 * Math.abs(x), .016, closure);
  };
}

function lampMaterial(root, name) {
  const material = channel(root, name).material;
  if (!material?.emissive) throw new Error(`Kiln GLB has no emissive material on ${name}.`);
  material.emissive.set(apricot);
  material.emissiveIntensity = 0;
  return material;
}

function shutterAmount(gesture, now) {
  const age = now - gesture.start;
  const { close, holdEnd, end } = gesture.timing;
  if (age < close) return lerp(gesture.from, 1, smoothstep(age, 0, close));
  return 1 - smoothstep(age, holdEnd, end);
}

export async function createCharacter({ instanceId, signal }) {
  signal?.throwIfAborted();
  const response = await fetch(modelUrl.href, { signal });
  if (!response.ok) throw new Error(`Could not load Kiln GLB (HTTP ${response.status}).`);
  const bytes = await response.arrayBuffer();
  signal?.throwIfAborted();

  // Each parse owns its scene, including mutable materials and the embedded texture.
  const { scene: root } = await new GLTFLoader().parseAsync(bytes, new URL('.', modelUrl).href);
  try {
    // Embedded image decoding can finish after the host has cancelled the load.
    signal?.throwIfAborted();
    const leftEye = eyeRig(root, 'L', .052, .002, 0);
    const rightEye = eyeRig(root, 'R', .038, .024, .011);
    const plug = lampMaterial(root, 'LampPlug');
    const bevel = lampMaterial(root, 'LampReflectBevel');
    const nextBlinkDelay = blinkClock(instanceId);

    let disposed = false;
    let gazeX = 0, gazeY = 0, attention = 0;
    let targetX = 0, targetY = 0, gazeMove;
    let gesture, nextBlinkAt;
    let seenBlink, seenAcknowledgement;
    let lampTint = apricot;

    function update(frame) {
      if (disposed) return;
      const { elapsedSeconds: now, reducedMotion, blinkRevision, acknowledgeRevision } = frame;
      const x = clamp(frame.gaze.x, -1, 1);
      const y = clamp(frame.gaze.y, -1, 1);
      const wantsBlink = blinkRevision !== seenBlink;
      const wantsAcknowledgement = acknowledgeRevision !== seenAcknowledgement;
      seenBlink = blinkRevision;
      seenAcknowledgement = acknowledgeRevision;

      if (frame.resumed || reducedMotion || nextBlinkAt === undefined) {
        gazeX = targetX = x;
        gazeY = targetY = y;
        attention = 0;
        gazeMove = gesture = undefined;
        nextBlinkAt = reducedMotion ? undefined : now + nextBlinkDelay();
      } else {
        if (gesture && now - gesture.start >= gesture.timing.end) {
          if (gesture.timing === acknowledgement && gazeMove) {
            // Continue from the gaze sample that was held through the closure.
            gazeMove.start += gesture.start + gesture.timing.end - gazeMove.sampledAt;
          }
          gesture = undefined;
        }
        if (wantsAcknowledgement && gesture?.timing !== acknowledgement) {
          gesture = { timing: acknowledgement, start: now, from: gesture ? shutterAmount(gesture, now) : 0 };
          nextBlinkAt = now + nextBlinkDelay();
        } else if (!gesture && (wantsBlink || now >= nextBlinkAt)) {
          gesture = { timing: blink, start: now, from: 0 };
          nextBlinkAt = now + nextBlinkDelay();
        }

        if (gesture?.timing !== acknowledgement) {
          if (x !== targetX || y !== targetY) {
            targetX = x;
            targetY = y;
            gazeMove = { start: now, fromX: gazeX, fromY: gazeY, fromAttention: attention,
              curious: x !== 0 || y !== 0 };
          }
          if (gazeMove) {
            const age = now - gazeMove.start;
            gazeMove.sampledAt = now;
            const turn = smoothstep(age, 0, attentionMove);
            gazeX = lerp(gazeMove.fromX, targetX, turn);
            gazeY = lerp(gazeMove.fromY, targetY, turn);
            // The heavier lid leads the turn, then the upward accent releases.
            const lift = smoothstep(age, 0, .120);
            const release = smoothstep(age, attentionHoldEnd, attentionEnd);
            attention = lerp(gazeMove.fromAttention, gazeMove.curious ? 1 : 0, lift) * (1 - release);
            if (age >= attentionEnd) gazeMove = undefined;
          }
        }
      }

      const closure = gesture ? shutterAmount(gesture, now) : 0;
      leftEye(gazeX, gazeY, attention, closure, reducedMotion);
      rightEye(gazeX, gazeY, attention, closure, reducedMotion);

      const tint = frame.lamp.tint ?? apricot;
      if (tint !== lampTint) {
        lampTint = tint;
        plug.emissive.set(tint);
        bevel.emissive.set(tint);
      }
      const power = clamp(reducedMotion ? frame.lamp.steadyEquivalent : frame.lamp.intensity, 0, 1);
      plug.emissiveIntensity = plugGain * power;
      bevel.emissiveIntensity = bevelGain * power;
    }

    return {
      root,
      update,
      dispose() {
        if (disposed) return;
        disposed = true;
        disposeModel(root);
      },
    };
  } catch (error) {
    disposeModel(root);
    throw error;
  }
}
