import { AnimationMixer, LoopOnce, Object3D } from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { loadCharacter } from './catalogue.js';
import { createStudio } from './studio.js';
import { createBoundsSampler } from './__character-bounds.mjs';

function requireCheck(condition, message) {
  if (!condition) throw new Error(message);
}

function canvas2d(width, height) {
  const canvas = document.createElement('canvas');
  Object.assign(canvas, { width, height });
  return canvas.getContext('2d', { willReadFrequently: true });
}

export async function imagePixels(url) {
  const response = await fetch(url);
  requireCheck(response.ok, 'Could not fetch portrait or rendered frame');
  const bitmap = await createImageBitmap(await response.blob(), { colorSpaceConversion: 'none' });
  try {
    const context = canvas2d(bitmap.width, bitmap.height);
    context.drawImage(bitmap, 0, 0);
    return context.getImageData(0, 0, bitmap.width, bitmap.height);
  } finally { bitmap.close(); }
}

export function foregroundPixels({ data, width, height }) {
  const corners = [0, 4 * (width - 1), 4 * width * (height - 1), 4 * (width * height - 1)];
  const background = [0, 1, 2].map(channel => corners.map(offset => data[offset + channel]).sort((a, b) => a - b)[1]);
  let count = 0;
  for (let offset = 0; offset < data.length; offset += 4) {
    if (background.some((value, channel) => Math.abs(value - data[offset + channel]) > 8)) count++;
  }
  return count;
}

async function loadGlb(path) {
  const gltf = await new GLTFLoader().loadAsync(path);
  requireCheck(gltf.scene instanceof Object3D && gltf.scene.children.length > 0, 'Invalid GLB: empty decoded scene');
  return gltf;
}

export async function checkDecodedAssets(projectUrl, modelName) {
  const [gltf, portrait, mask] = await Promise.all([
    loadGlb(`${projectUrl}/${modelName}`),
    imagePixels(`${projectUrl}/assets/portrait.png`),
    imagePixels(`${projectUrl}/assets/lamp-mask.png`),
  ]);
  requireCheck(portrait.width === mask.width && portrait.height === mask.height, 'Portrait and mask dimensions differ after decoding');
  let opaque = 0, active = 0, minWeight = 1, maxWeight = 0, nonuniform = false;
  for (let index = 0; index < mask.data.length; index += 4) {
    const [r, g, b, alpha] = mask.data.subarray(index, index + 4);
    const value = (r * alpha) / (255 * 255);
    requireCheck(alpha === 0 || (r === g && g === b), 'Lamp mask must be greyscale');
    if (portrait.data[index + 3] > 0) opaque++;
    if (value > 0) {
      active++;
      maxWeight = Math.max(value, maxWeight);
      requireCheck(portrait.data[index + 3] > 0, 'Lamp mask spills outside the visible portrait');
    }
    if (portrait.data[index + 3] > 0) minWeight = Math.min(value, minWeight);
    if (!nonuniform) {
      nonuniform = portrait.data.subarray(index, index + 4).some((channel, c) => channel !== portrait.data[c]);
    }
  }
  requireCheck(opaque > 0 && nonuniform && active > 0 && minWeight < maxWeight,
    'Portrait needs visible image content and a locally varying emission mask');

  const bounds = createBoundsSampler();
  bounds.sample(gltf.scene, 'decoded GLB rest', true);
  for (const clip of gltf.animations) {
    requireCheck(Number.isFinite(clip.duration) && clip.duration >= 0, 'Invalid GLB animation duration');
    const mixer = new AnimationMixer(gltf.scene);
    mixer.clipAction(clip).setLoop(LoopOnce, 1).play().clampWhenFinished = true;
    const frames = Math.max(1, Math.ceil(clip.duration * 60));
    for (let index = 0; index <= frames; index++) {
      mixer.setTime(clip.duration * index / frames);
      bounds.sample(gltf.scene, `GLB clip ${clip.name} at ${mixer.time.toFixed(3)}s`);
    }
    mixer.stopAllAction();
    mixer.uncacheRoot(gltf.scene);
  }
  return {
    portrait: { width: portrait.width, height: portrait.height, visiblePixels: opaque, activeMaskPixels: active },
    glbAnimationClips: gltf.animations.map(clip => clip.name), glbBounds: bounds.report(),
  };
}

function beginStudio() {
  const viewport = document.createElement('div');
  Object.assign(viewport.style, { width: '384px', height: '384px' });
  document.body.append(viewport);
  const studio = createStudio(viewport);
  const { canvas } = studio;
  const gl = canvas.getContext('webgl2');
  let counts;
  for (const [name, countIndex, instanceIndex] of [
    ['drawArrays', 2], ['drawElements', 1], ['drawArraysInstanced', 2, 3], ['drawElementsInstanced', 1, 4],
  ]) {
    const draw = gl[name].bind(gl);
    gl[name] = (...args) => {
      counts.drawCalls++;
      const instances = instanceIndex === undefined ? 1 : args[instanceIndex];
      if (args[0] === gl.TRIANGLES) counts.triangles += args[countIndex] / 3 * instances;
      if (args[0] === gl.TRIANGLE_STRIP || args[0] === gl.TRIANGLE_FAN) counts.triangles += Math.max(0, args[countIndex] - 2) * instances;
      draw(...args);
    };
  }
  function capture(root, view = 'front', includeImage = true) {
    studio.scene.add(root);
    try {
      requireCheck(['front', 'studio', 'inspect', 'side', 'top'].includes(view), `Invalid studio camera: ${view}`);
      counts = { triangles: 0, drawCalls: 0 };
      studio.render(view);
      requireCheck(!gl.isContextLost() && gl.drawingBufferWidth >= 256 && gl.drawingBufferHeight >= 256, 'Missing or lost WebGL output');
      requireCheck(counts.triangles > 0 && counts.drawCalls > 0, `${view}: no geometry drawn`);
      const width = gl.drawingBufferWidth, height = gl.drawingBufferHeight;
      const data = new Uint8Array(width * height * 4);
      gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, data);
      requireCheck(gl.getError() === gl.NO_ERROR && foregroundPixels({ data, width, height }) > 100, `${view}: empty or unreadable studio frame`);
      return { data, width, height, ...counts, png: includeImage ? canvas.toDataURL('image/png') : undefined };
    } finally { studio.scene.remove(root); }
  }
  return { capture, dispose() { studio.dispose(); viewport.remove(); } };
}

function changed(a, b) {
  let count = 0;
  for (let i = 0; i < a.data.length; i += 4) {
    if (Math.abs(a.data[i] - b.data[i]) + Math.abs(a.data[i + 1] - b.data[i + 1]) + Math.abs(a.data[i + 2] - b.data[i + 2]) > 9) count++;
  }
  return count;
}

function lightDelta(a, b) {
  const delta = [0, 0, 0];
  for (let i = 0; i < a.data.length; i += 4) {
    for (let channel = 0; channel < 3; channel++) delta[channel] += b.data[i + channel] - a.data[i + channel];
  }
  return delta;
}

const srgbToLinear = value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
const linearToSrgb = value => value <= .0031308 ? value * 12.92 : 1.055 * value ** (1 / 2.4) - .055;

async function portraitEvidence(projectUrl, tint) {
  const [portrait, mask] = await Promise.all(['portrait', 'lamp-mask'].map(name =>
    imagePixels(`${projectUrl}/assets/${name}.png`)));
  const images = {};
  const composited = canvas2d(portrait.width, portrait.height);
  for (const [label, weight] of [['off', 0], ['half', .5], ['peak', 1]]) {
    const pixels = new ImageData(portrait.data.slice(), portrait.width, portrait.height);
    for (let offset = 0; offset < pixels.data.length; offset += 4) {
      const emission = weight * mask.data[offset] * mask.data[offset + 3] / (255 * 255);
      for (let channel = 0; channel < 3; channel++) {
        const base = srgbToLinear(pixels.data[offset + channel] / 255);
        pixels.data[offset + channel] = 255 * linearToSrgb(Math.min(1, base + emission * tint[channel]));
      }
    }
    composited.putImageData(pixels, 0, 0);
    for (const size of [256, 64, 32]) {
      const context = canvas2d(size, size);
      const scale = size / Math.max(portrait.width, portrait.height);
      const width = portrait.width * scale, height = portrait.height * scale;
      context.imageSmoothingQuality = 'high';
      context.drawImage(composited.canvas, (size - width) / 2, (size - height) / 2, width, height);
      images[`portrait-${size}-${label}`] = context.canvas.toDataURL('image/png');
    }
  }
  return images;
}

function greyscale(frame) {
  const context = canvas2d(frame.width, frame.height);
  const image = context.createImageData(frame.width, frame.height);
  for (let y = 0; y < frame.height; y++) {
    for (let x = 0; x < frame.width; x++) {
      const src = 4 * ((frame.height - y - 1) * frame.width + x);
      const dest = 4 * (y * frame.width + x);
      const luminance = .2126 * srgbToLinear(frame.data[src] / 255) +
        .7152 * srgbToLinear(frame.data[src + 1] / 255) + .0722 * srgbToLinear(frame.data[src + 2] / 255);
      image.data.fill(Math.round(255 * linearToSrgb(luminance)), dest, dest + 3);
      image.data[dest + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
  return context.canvas.toDataURL('image/png');
}

const centre = { x: 0, y: 0 };
const hz = 60;

async function createInstance(factory, instanceId, instances) {
  const signal = new AbortController();
  const character = await factory({ instanceId, signal: signal.signal });
  instances.push({ character, signal });
  requireCheck(character?.root instanceof Object3D && character.root.parent === null &&
    typeof character.update === 'function' && typeof character.dispose === 'function',
  'Factory must return a detached Three.js root, update and dispose');
  let time = 0;
  return { root: character.root, step({
    elapsedSeconds = time + 1 / hz, resumed = false, reducedMotion = false,
    gaze = centre, blinkRevision = 0, acknowledgeRevision = 0,
    intensity = 0, steadyEquivalent = intensity, lampRevision = 0, startedAtSeconds = 0, tint, travelPhase,
  } = {}) {
    requireCheck(elapsedSeconds >= time, 'Checker frame time went backwards');
    const deltaSeconds = resumed ? 0 : Math.min(.05, elapsedSeconds - time);
    time = elapsedSeconds;
    const frame = { elapsedSeconds, deltaSeconds, resumed, reducedMotion, gaze: { ...gaze },
      blinkRevision, acknowledgeRevision, lamp: { intensity, steadyEquivalent, revision: lampRevision, startedAtSeconds,
        ...(tint === undefined ? {} : { tint }), ...(travelPhase === undefined ? {} : { travelPhase }) } };
    const result = character.update(frame);
    requireCheck(!result?.then, 'Factory update must be synchronous');
  }, time: () => time };
}

export async function checkFrames(id) {
  const { createCharacter } = await loadCharacter(id);
  const instances = [];
  const images = {};
  const performance = {};
  const studio = beginStudio();
  try {
    const a = await createInstance(createCharacter, `gate:${id}:a`, instances);
    const b = await createInstance(createCharacter, `gate:${id}:b`, instances);
    requireCheck(a.root !== b.root, 'Factory instances share a root');
    const bounds = createBoundsSampler();
    const captureA = (view, includeImage) => studio.capture(a.root, view, includeImage);
    const step = (label, state, rest = false) => {
      a.step(state);
      return bounds.sample(a.root, label, rest);
    };
    step('runtime rest', { elapsedSeconds: 0, resumed: true }, true);
    for (const [view, label] of [['front', 'front'], ['studio', 'studio'], ['inspect', 'inspection'], ['side', 'side'], ['top', 'top']]) {
      const { png, triangles, drawCalls } = captureA(view);
      images[label] = png;
      performance[label] = { triangles, drawCalls };
    }

    const pulse = {};
    for (const [variant, tint] of [['default', undefined], ['neutral-white', '#ffffff']]) {
      const start = a.time();
      const samples = [];
      for (let frame = 0; frame <= 96; frame++) {
        const t = frame / hz;
        step(`${variant} pulse at ${t}s`, { elapsedSeconds: start + t, lampRevision: tint ? 2 : 1,
          startedAtSeconds: start, tint, intensity: Math.max(0, Math.min(1, t / .6, (1.6 - t) / .6)) });
        if ([0, 18, 36, 60, 78, 96].includes(frame)) samples.push(captureA('front'));
      }
      const [off, half, peak, hold, fall, end] = samples;
      const gains = [lightDelta(off, half), lightDelta(half, peak)].map(delta => delta.reduce((sum, value) => sum + value, 0));
      requireCheck(changed(off, half) > 4 && changed(half, peak) > 4 && gains.every(gain => gain > 0), `${variant} lamp did not brighten at off, half and peak`);
      requireCheck(changed(peak, hold) < changed(half, peak) && changed(off, end) < changed(off, fall),
        `${variant} lamp did not hold peak and return toward off`);
      pulse[variant] = { timesSeconds: [0, .3, .6, 1, 1.3, 1.6],
        halfRgbDelta: lightDelta(off, half), peakRgbDelta: lightDelta(off, peak), holdDifference: changed(peak, hold) };
      for (const [label, frame] of [['off', off], ['midpoint', half], ['peak', peak]]) {
        images[`${variant}-${label}`] = frame.png;
        if (!tint) images[`greyscale-${label}`] = greyscale(frame);
      }
    }

    // Start the expression study on a fresh clock to avoid the 4–9 s idle blink window.
    const motion = await createInstance(createCharacter, `gate:${id}:motion`, instances);
    const single = await createInstance(createCharacter, `gate:${id}:single-gesture`, instances);
    const shot = (view = 'front', includeImage = false) => studio.capture(motion.root, view, includeImage);
    motion.step({ elapsedSeconds: 0, resumed: true });
    single.step({ elapsedSeconds: 0, resumed: true });
    bounds.sample(motion.root, 'expression rest');
    const neutral = shot();
    const gestureReport = {};
    let maximum = { distance: -1 };
    let blinkRevision = 0, acknowledgeRevision = 0;
    for (const [kind, gaze] of [['blink', centre], ['acknowledge', centre], ['gaze-left', { x: -1, y: 0 }],
      ['gaze-right', { x: 1, y: 0 }], ['gaze-up', { x: 0, y: 1 }], ['gaze-down', { x: 0, y: -1 }]]) {
      const gesture = kind === 'blink' || kind === 'acknowledge';
      if (kind === 'blink') blinkRevision++;
      if (kind === 'acknowledge') acknowledgeRevision++;
      const singleToken = { blinkRevision, acknowledgeRevision };
      const start = motion.time();
      if (gesture) single.step({ elapsedSeconds: start, resumed: true,
        blinkRevision: blinkRevision - (kind === 'blink' ? 1 : 0),
        acknowledgeRevision: acknowledgeRevision - (kind === 'acknowledge' ? 1 : 0) });
      let visibleChange = 0, repeatDifference = 0, final;
      for (let frame = 1; frame <= 90; frame++) {
        const t = frame / hz;
        // Repeat gesture tokens while the action is in flight.
        if (frame === 4 && kind === 'blink') blinkRevision++;
        if (frame === 4 && kind === 'acknowledge') acknowledgeRevision++;
        motion.step({ elapsedSeconds: start + t, gaze, blinkRevision, acknowledgeRevision });
        if (gesture) single.step({ elapsedSeconds: start + t, gaze, ...singleToken });
        const distance = bounds.sample(motion.root, `${kind} at ${t.toFixed(3)}s`);
        if (distance > maximum.distance + .0001) {
          maximum = { distance, kind, seconds: t, views: Object.fromEntries(
            ['front', 'side', 'top'].map(view => [view, shot(view, true).png])) };
        }
        if (frame % 6 === 0) {
          final = shot();
          visibleChange = Math.max(visibleChange, changed(neutral, final));
          if (gesture) repeatDifference = Math.max(repeatDifference, changed(final, studio.capture(single.root, 'front', false)));
        }
      }
      requireCheck(visibleChange > 4, `No visible ${kind} response`);
      if (gesture) {
        requireCheck(repeatDifference < Math.max(5, visibleChange / 5), `${kind} repeat did not coalesce`);
        // Compare against a resumed, settled pose with the same inputs.
        motion.step({ gaze, blinkRevision, acknowledgeRevision, resumed: true });
        const settledDifference = changed(final, shot());
        requireCheck(settledDifference < Math.max(5, visibleChange / 5), `${kind} did not settle`);
        gestureReport[kind] = { visibleChange, settledDifference, repeatDifference };
      } else gestureReport[kind] = { visibleChange };
      motion.step({ elapsedSeconds: motion.time() + 1 / hz, blinkRevision, acknowledgeRevision, resumed: true });
      bounds.sample(motion.root, `settled after ${kind}`);
    }
    const { views, ...maximumGesture } = maximum;
    images['maximum-gesture'] = views.front;
    images['maximum-gesture-side'] = views.side;
    images['maximum-gesture-top'] = views.top;

    // A started gesture followed by a visibility-style resume must adopt current inputs.
    const resumeGaze = { x: .75, y: .25 };
    motion.step({ gaze: centre, blinkRevision: blinkRevision + 1, acknowledgeRevision });
    motion.step({ elapsedSeconds: motion.time() + 20, resumed: true, gaze: resumeGaze, blinkRevision: blinkRevision + 5,
      acknowledgeRevision: acknowledgeRevision + 5, intensity: .5 });
    bounds.sample(motion.root, 'resume');
    const resumed = shot();
    for (let frame = 1; frame <= 24; frame++) {
      motion.step({ gaze: resumeGaze, blinkRevision: blinkRevision + 5, acknowledgeRevision: acknowledgeRevision + 5, intensity: .5 });
      bounds.sample(motion.root, 'post-resume');
      if (frame % 6 === 0) requireCheck(changed(resumed, shot()) < 5, 'Resume replayed a stale gesture or failed to settle immediately');
    }
    motion.step({ gaze: resumeGaze, blinkRevision: blinkRevision + 5, acknowledgeRevision: acknowledgeRevision + 5, intensity: 0 });
    requireCheck(changed(resumed, shot()) > 4, 'Resume did not apply the current light');
    images.resumed = shot('front', true).png;

    const reduced = { gaze: resumeGaze, reducedMotion: true, steadyEquivalent: .5 };
    step('reduced motion', { ...reduced, resumed: true, intensity: 0 });
    const steady = captureA('front');
    for (let sample = 1; sample <= 60; sample++) {
      step('reduced motion with competing input', { ...reduced, intensity: 1, travelPhase: sample / 60,
        blinkRevision: sample, acknowledgeRevision: sample });
      if (sample % 12 === 0) {
        requireCheck(changed(steady, captureA('front', false)) < 5,
          'Reduced motion moved or followed live intensity instead of steady equivalent');
      }
    }
    step('reduced motion alternate tint', { ...reduced, tint: '#0055ff' });
    requireCheck(changed(steady, captureA('front', false)) > 4, 'Lamp did not respond to the supplied tint');
    step('reduced motion off', { ...reduced, intensity: 1, steadyEquivalent: 0 });
    const unlit = captureA('front');
    requireCheck(changed(steady, unlit) > 4, 'Reduced motion did not follow steady equivalent');
    images['reduced-motion'] = steady.png;

    b.step({ elapsedSeconds: a.time(), resumed: true, gaze: { x: -1, y: 0 }, intensity: .25 });
    const bBefore = studio.capture(b.root);
    step('instance A starts separate gaze and light', { gaze: { x: 1, y: 0 }, intensity: 1, blinkRevision: 61, acknowledgeRevision: 60 });
    for (let frame = 1; frame <= 60; frame++) {
      step('travel phase and instance A gesture', { gaze: { x: 1, y: 0 }, intensity: 1, travelPhase: frame / 60,
        blinkRevision: 61, acknowledgeRevision: 60 });
      if ([6, 12, 18, 30, 60].includes(frame)) {
        requireCheck(changed(bBefore, studio.capture(b.root)) < 5, 'Updating A changed the light or pose of B');
      }
    }
    const aBefore = captureA('front');
    for (let frame = 1; frame <= 30; frame++) {
      b.step({ gaze: { x: 0, y: -1 }, intensity: 0, acknowledgeRevision: 1 });
    }
    requireCheck(changed(bBefore, studio.capture(b.root)) > 4, 'Instance B did not respond to its own inputs');
    requireCheck(changed(aBefore, captureA('front')) < 5, 'Updating B changed the light or pose of A');

    // Derive an evidence tint from the observed default-tint emission; keep the
    // base portrait and registered mask as the source images at every size.
    const peak = pulse.default.peakRgbDelta.map(value => Math.max(0, value));
    const tint = peak.map(channel => channel / Math.max(...peak));
    Object.assign(images, await portraitEvidence(`/projects/${id}`, tint));
    return { images, bounds: bounds.report(), maximumGesture, performance, pulse, portraitEvidenceTint: tint,
      gestureReport, reducedMotion: true, resume: true, isolation: true };
  } finally {
    try {
      for (const { character, signal } of instances) {
        signal.abort();
        character?.dispose?.();
      }
    } finally { studio.dispose(); }
  }
}
