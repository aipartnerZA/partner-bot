import {
  Color, DataTexture, Group, LinearFilter, MathUtils, MeshPhysicalMaterial, MeshStandardMaterial,
  Raycaster, SRGBColorSpace, Vector3,
} from 'three';
import { joinContours, Surface } from './surfaces.mjs';

const { clamp, lerp, smoothstep } = MathUtils;
const turn = 2 * Math.PI;
const glaze = new Color('#dfd3b9');
const glazePool = new Color('#90745a');
const clay = new Color('#784931');
const footClay = new Color('#9e553a');
const shadowClay = new Color('#3a2921');
const shellBottom = .062;
const shellTop = .9;
const face = .455;
const eyes = [
  { side: 'L', center: [-.166, .595], width: .22, top: .036, bottom: .042, slant: .007,
    box: [-.301, -.03, .528, .659], bead: [-.162, .587, .346], radius: [.090, .054, .039],
    pitch: -.17, yaw: -.077, lid: [-.166, .616, .389], lidWidth: .120, lidTilt: .006 },
  { side: 'R', center: [.148, .587], width: .18, top: .034, bottom: .038, slant: -.006,
    box: [.033, .266, .527, .653], bead: [.149, .578, .347], radius: [.073, .049, .039],
    pitch: -.19, yaw: -.049, lid: [.148, .595, .390], lidWidth: .100, lidTilt: -.004 },
];

const chip = {
  center: [-.268, .197], box: [-.358, -.177, .129, .270],
  contour: [
    [.047, .001], [.038, .017], [.017, .025], [-.005, .020], [-.019, .029],
    [-.035, .022], [-.050, .006], [-.040, -.010], [-.045, -.023], [-.023, -.027],
    [-.006, -.019], [.012, -.022], [.028, -.014],
  ],
};
const lamp = { center: [.240, .291], box: [.137, .350, .205, .401] };

const ceramic = (name, roughness, clearcoat, extra = {}) => new MeshPhysicalMaterial({
  name, roughness, clearcoat, clearcoatRoughness: .36, vertexColors: true, ...extra,
});
const matte = (name, roughness, extra = {}) => new MeshStandardMaterial({
  name, roughness, vertexColors: true, ...extra,
});

function group(name, position = [0, 0, 0]) {
  const node = new Group();
  node.name = name;
  node.position.set(...position);
  return node;
}

function thumbImpression(x, y) {
  const dx = x + .043;
  const dy = y - .485;
  const u = dx * .93 + dy * .37;
  const v = dy * .93 - dx * .37;
  const radius = Math.hypot(u / .200, v / .133) + .06 * Math.sin(u * 28 + v * 19);
  return 1 - smoothstep(radius, .05, 1.12);
}

function kilnSurface(x, y, z) {
  // An elliptical bevel at the crown blends into a tighter horizontal radius at the foot.
  const radius = lerp(.029, .085, smoothstep(y, .13, .76));
  const rx = x - clamp(x, -.47 + radius, .47 - radius);
  const ry = y - clamp(y, shellBottom + .024, shellTop - .085);
  const rz = z - clamp(z, -face + radius, face - radius);
  const length = Math.max(1, Math.hypot(rx / radius, ry / (ry > 0 ? .085 : .024), rz / radius));
  x += rx / length - rx;
  y += ry / length - ry;
  z += rz / length - rz;

  const taper = lerp(.968, 1, smoothstep(y, .08, .47)) - .012 * smoothstep(y, .64, .87);
  x = x * taper + .0035 * Math.sin((.50 - y) * 4.8);
  x *= 1 - .012 * smoothstep(Math.abs(z), .13, .43) * smoothstep(Math.abs(x), .29, .46);
  if (z > 0) {
    const frontWeight = smoothstep(z, .23, face);
    const sideWeight = 1 - .69 * smoothstep(Math.abs(x), .21, .45);
    const bend = y - (.012 * x + .011 * Math.sin(x * 6 + .3));
    const overhang = .019 * Math.exp(-((bend - .695) ** 2) / .0026);
    const gutter = .026 * Math.exp(-((bend - .590) ** 2) / .0023);
    const wobble = .0017 * Math.sin(x * 14 + y * 10) * Math.sin(y * 13 - .6);
    z += frontWeight * (-.016 + sideWeight * (overhang - gutter) + wobble);
  } else {
    z += .044 * thumbImpression(x, y) * smoothstep(-z, .25, face);
  }
  return [x, y, z];
}

function porcelain([x, y, z]) {
  const bend = y - (.012 * x + .011 * Math.sin(x * 6 + .3));
  const front = smoothstep(z, .26, .43);
  const underHood = front * Math.exp(-((bend - .637) ** 2) / .00043);
  const worked = Math.sin(36 * x + 16 * y + 19 * z) * Math.sin(27 * y - 21 * z);
  const broad = Math.sin((x * 2.1 + y + z) * 9);
  const rearPool = .09 * smoothstep(-z, .3, .42) * thumbImpression(x, y);
  return glaze.clone().lerp(glazePool, .43 * underHood + .10 * (1 - smoothstep(y, .067, .17)))
    .multiplyScalar(1 + .042 * worked + .028 * broad - rearPool);
}

const frontPoint = (x, y, depth = 0) => {
  const point = kilnSurface(x, y, face);
  point[2] -= depth;
  return point;
};

function porcelainNormal(point, axis, sign) {
  // Keep grid seams and the eyes' stitched patches from affecting the porcelain shading.
  const tangent = (direction) => {
    const before = [...point];
    const after = [...point];
    before[direction] -= .0001;
    after[direction] += .0001;
    return new Vector3(...kilnSurface(...after)).sub(new Vector3(...kilnSurface(...before)));
  };
  return tangent((axis + 1) % 3).cross(tangent((axis + 2) % 3)).normalize().multiplyScalar(sign);
}

function eyeContour(eye) {
  const [cx, cy] = eye.center;
  return Array.from({ length: 32 }, (_, i) => {
    const a = turn * i / 32;
    const c = Math.cos(a);
    const s = Math.sin(a);
    return [cx + eye.width / 2 * c, cy + s * (s > 0 ? eye.top : eye.bottom) * (.69 + .31 * Math.abs(s)) + eye.slant * c];
  });
}

function spyholeContour() {
  // Corner rolls are small enough that each of the three clay planes reads from head on.
  const corners = [[.319, .249], [.230, .371], [.163, .236]];
  const points = [];
  for (let i = 0; i < corners.length; i++) {
    const prev = corners[(i + 2) % 3];
    const cur = corners[i];
    const next = corners[(i + 1) % 3];
    const start = cur.map((v, j) => lerp(v, prev[j], .081));
    const end = cur.map((v, j) => lerp(v, next[j], .081));
    for (const t of [0, .25, .5, .75, 1]) {
      points.push(cur.map((v, j) => lerp(lerp(start[j], v, t), lerp(v, end[j], t), t)));
    }
    for (const t of [.25, .5, .75]) {
      points.push(end.map((v, j) => lerp(v, lerp(next[j], cur[j], .081), t)));
    }
  }
  return points;
}

function makeOpenings() {
  return [
    ...eyes.map(eye => ({ ...eye, contour: eyeContour(eye), kind: 'eye' })),
    { ...chip, contour: chip.contour.map(([x, y]) => [x + chip.center[0], y + chip.center[1]]), kind: 'chip' },
    { ...lamp, contour: spyholeContour(), kind: 'lamp' },
  ];
}

function knots(anchors, step) {
  return anchors.flatMap((position, i) => {
    if (i === 0) return [position];
    const count = Math.ceil((position - anchors[i - 1]) / step);
    return Array.from({ length: count }, (_, j) => j === count - 1
      ? position : lerp(anchors[i - 1], position, (j + 1) / count));
  });
}

function rim(surface, opening, scaleX, scaleY, depth, color, offsetY = 0) {
  const [cx, cy] = opening.center;
  return opening.contour.map(([x, y], i) => {
    const px = lerp(cx, x, scaleX);
    const py = lerp(cy, y, scaleY) + offsetY;
    const point = frontPoint(px, py, typeof depth === 'function' ? depth(x, y) : depth);
    return { x: px, y: py, index: surface.vertex(point, color(point, i)) };
  });
}

function shell(openings) {
  const skin = new Surface();
  const smoothNormals = [];
  const axes = [
    knots([-.47, -.445, -.418, -.385, -.358, -.301, -.177, -.03, .033, .137, .266, .350, .385, .418, .445, .47], .033),
    knots([shellBottom, .072, .086, .129, .205, .270, .401, .527, .528, .653, .659, .705, .815, .850, .878, .893, .900], .033),
    knots([-face, -.432, -.400, -.370, .370, .400, .432, face], .042),
  ];
  const [xs, ys, zs] = axes;
  const vertexIndices = new Map();
  const vertex = (ix, iy, iz) => {
    const key = `${ix},${iy},${iz}`;
    if (!vertexIndices.has(key)) {
      const boxPoint = [xs[ix], ys[iy], zs[iz]];
      const point = kilnSurface(...boxPoint);
      const index = skin.vertex(point, porcelain(point));
      const coordinates = [ix, iy, iz];
      const axis = coordinates.findLastIndex((id, i) => id === 0 || id === axes[i].length - 1);
      smoothNormals[index] = porcelainNormal(boxPoint, axis, coordinates[axis] === 0 ? -1 : 1);
      vertexIndices.set(key, index);
    }
    return vertexIndices.get(key);
  };

  const patches = openings.map(opening => {
    const [left, right, bottom, top] = opening.box;
    return { opening, left: xs.indexOf(left), right: xs.indexOf(right), bottom: ys.indexOf(bottom), top: ys.indexOf(top) };
  });
  const frontZ = zs.length - 1;
  const grid = (nu, nv, point, reverse = false, cut = false) => {
    for (let v = 0; v < nv - 1; v++) {
      for (let u = 0; u < nu - 1; u++) {
        if (cut && patches.some(p => u >= p.left && u < p.right && v >= p.bottom && v < p.top)) continue;
        skin.quad(point(u, v), point(u + 1, v), point(u + 1, v + 1), point(u, v + 1), reverse);
      }
    }
  };
  grid(xs.length, ys.length, (x, y) => vertex(x, y, frontZ), false, true);
  grid(xs.length, ys.length, (x, y) => vertex(x, y, 0), true);
  grid(zs.length, ys.length, (z, y) => vertex(0, y, z));
  grid(zs.length, ys.length, (z, y) => vertex(xs.length - 1, y, z), true);
  grid(xs.length, zs.length, (x, z) => vertex(x, 0, z));
  grid(xs.length, zs.length, (x, z) => vertex(x, ys.length - 1, z), true);

  for (const { opening, left, right, bottom, top } of patches) {
    const perimeter = [];
    const edge = (x, y) => perimeter.push({ x: xs[x], y: ys[y], index: vertex(x, y, frontZ) });
    for (let x = left; x < right; x++) edge(x, bottom);
    for (let y = bottom; y < top; y++) edge(right, y);
    for (let x = right; x > left; x--) edge(x, top);
    for (let y = top; y > bottom; y--) edge(left, y);

    const isEye = opening.kind === 'eye';
    const mouth = rim(skin, opening, 1, 1, 0, (p, i) => {
      const color = porcelain(p);
      if (isEye) color.lerp(glazePool, .32 * smoothstep(p[1], opening.center[1], opening.center[1] + .039));
      if (opening.kind === 'chip') color.lerp(new Color('#ece0c9'), .26 + .18 * Math.sin(i * 3));
      return color;
    });
    let patchEdge = perimeter;
    if (isEye) {
      const [cx, cy] = opening.center;
      const [xMin, xMax, yMin, yMax] = opening.box;
      // Lay extra rows across the curved gutter instead of stretching flat triangles to the rim.
      for (const fraction of [.60, .30]) {
        const row = opening.contour.map(([x, y]) => {
          const dx = x - cx;
          const dy = y - cy;
          const side = dx < 0 ? cx - xMin : xMax - cx;
          const height = dy < 0 ? cy - yMin : yMax - cy;
          const radius = 1 / Math.max(Math.abs(dx) / side, Math.abs(dy) / height);
          const px = cx + dx * lerp(1, radius, fraction);
          const py = cy + dy * lerp(1, radius, fraction);
          const p = frontPoint(px, py);
          const index = skin.vertex(p, porcelain(p));
          smoothNormals[index] = porcelainNormal([px, py, face], 2, 1);
          return { x: px, y: py, index };
        });
        if (patchEdge === perimeter) joinContours(skin, perimeter, row, opening.center);
        else skin.band(patchEdge.map(p => p.index), row.map(p => p.index));
        patchEdge = row;
      }
      skin.band(patchEdge.map(p => p.index), mouth.map(p => p.index));
    } else {
      joinContours(skin, perimeter, mouth, opening.center);
    }
    for (const { x, y, index } of mouth) smoothNormals[index] = porcelainNormal([x, y, face], 2, 1);
    const rollX = opening.kind === 'lamp' ? .955 : .98;
    const rollY = opening.kind === 'lamp' ? .955 : .92;
    const rolled = rim(skin, opening, rollX, rollY, isEye ? .005 : .003, (p) => porcelain(p)
      .lerp(glazePool, isEye ? .32 : .18));
    skin.band(mouth.map(p => p.index), rolled.map(p => p.index));
    opening.edge = rolled.map(({ index }) => skin.positions.slice(index * 3, index * 3 + 3));
  }
  const mesh = skin.mesh('PorcelainShell', ceramic('Oat porcelain glaze', .48, .23));
  const normals = mesh.geometry.getAttribute('normal');
  smoothNormals.forEach((n, index) => normals.setXYZ(index, n.x, n.y, n.z));
  return mesh;
}

function well(opening) {
  const surface = new Surface();
  const [cx, cy] = opening.center;
  const lip = surfaceRing(surface, opening.edge, (p) => glazePool.clone().lerp(clay, p[1] > cy ? .54 : .21));
  // The throat opens out behind the hood, leaving room above the moving shutter.
  const throat = rim(surface, opening, 1.13, 1.60, .019, (p) => clay.clone().lerp(shadowClay, p[1] > cy ? .75 : .45), .014);
  const pocket = rim(surface, opening, 1.17, 1.84, .069, () => shadowClay.clone().multiplyScalar(.69), .014);
  const bottom = rim(surface, opening, .94, 1.58, .123, () => shadowClay.clone().multiplyScalar(.43), .011);
  const loops = [lip, ...[throat, pocket, bottom].map(loop => loop.map(p => p.index))];
  for (let i = 1; i < loops.length; i++) surface.band(loops[i - 1], loops[i]);
  surface.cap(loops.at(-1), surface.vertex(frontPoint(cx, cy, .124), shadowClay.clone().multiplyScalar(.4)));
  return surface.mesh(`EyeWell_${opening.side}`, matte('Fired clay inside eye wells', .86));
}

function surfaceRing(surface, points, color, uv) {
  return points.map((p, i) => surface.vertex(p, color(p, i), uv));
}

function foot() {
  const surface = new Surface();
  const profiles = [
    [0, .434, .416, .060], [.007, .451, .432, .065], [.020, .464, .443, .066],
    [.040, .466, .447, .064], [.052, .464, .445, .059], [.064, .456, .439, .055],
    [.071, .443, .428, .052], [.079, .421, .407, .049],
  ];
  const loops = profiles.map(([y, x, z, r], row) => {
    const points = [];
    for (let corner = 0; corner < 4; corner++) {
      const start = corner * Math.PI / 2;
      const sx = Math.sign(Math.cos(start + .15));
      const sz = Math.sign(Math.sin(start + .15));
      for (let i = 0; i <= 9; i++) {
        const a = start + Math.PI / 2 * i / 9;
        const scallop = .0015 * Math.sin(a * 7 + .8) * Math.sin(row * .8);
        points.push([.004 + sx * (x - r) + (r + scallop) * Math.cos(a), y,
          .002 + sz * (z - r) + (r + scallop) * Math.sin(a)]);
      }
    }
    return surfaceRing(surface, points, ([px, , pz], i) => {
      const trimmed = [.77, .94, 1, .95, 1.04, .75, .84, .85][row];
      const fleck = 1 + .055 * Math.sin(i * 2.51 + row * .76) + .04 * Math.sin(px * 30 + pz * 35);
      return footClay.clone().multiplyScalar(trimmed * fleck);
    });
  });
  for (let i = 1; i < loops.length; i++) surface.band(loops[i], loops[i - 1]);
  surface.cap(loops[0], surface.vertex([0, 0, 0], clay));
  surface.cap(loops.at(-1), surface.vertex([0, .079, 0], clay), true);
  return surface.mesh('TerracottaFoot', matte('Unglazed terracotta foot', .89));
}

function bead(eye) {
  const surface = new Surface();
  const [rx, ry, rz] = eye.radius;
  const ink = new Color('#292521');
  const warmGrey = new Color('#a49989');
  const firedEdge = new Color('#5a4c40');
  const segments = 36;
  const rings = [
    [0, .33], [0, .66], [0, .89], [0, .98], [0, 1.06],
    [.15], [.30], [.45], [.59], [.73], [.84], [.93],
  ];
  const loops = rings.map(([latitude, pupil], row) => {
    const indices = [];
    for (let i = 0; i < segments; i++) {
      const a = turn * i / segments;
      const c = Math.cos(a);
      const s = Math.sin(a);
      const pupilAngle = Math.asin(1 / Math.hypot(rx * c / .024, ry * s / .021)) * (1 + .03 * Math.sin(3 * a));
      const theta = pupil ? pupilAngle * pupil : lerp(pupilAngle * 1.06, Math.PI, latitude);
      const color = pupil && pupil < 1
        ? ink.clone().lerp(firedEdge, smoothstep(pupil, .87, 1) * .75)
        : warmGrey.clone().lerp(firedEdge, (pupil ? .47 : .10) + .04 * Math.sin(4 * a + row));
      indices.push(surface.vertex([rx * c * Math.sin(theta), ry * s * Math.sin(theta), rz * Math.cos(theta)], color));
    }
    return indices;
  });
  surface.cap(loops[0], surface.vertex([0, 0, rz], ink));
  for (let i = 1; i < loops.length; i++) surface.band(loops[i], loops[i - 1]);
  surface.cap(loops.at(-1), surface.vertex([0, 0, -rz], warmGrey), true);
  return surface.mesh(`CeramicBead_${eye.side}`, ceramic('Warm grey bead with fired pupil', .38, .19, {
    specularIntensity: .72,
  }));
}

function lid(eye) {
  const front = new Surface();
  const rows = [0, .005, .012, .026, .048, .065];
  const segments = 24;
  const lidGlaze = new Color('#a68b70');
  const clayEdge = new Color('#62422e');
  const loop = back => rows.map((y, row) => Array.from({ length: segments + 1 }, (_, i) => {
    const t = i / segments * 2 - 1;
    const x = t * eye.lidWidth * (1 - .10 * y / rows.at(-1));
    const edge = eye.lidTilt * t - .005 * (1 - t * t);
    const z = .014 - .028 * t * t - .20 * y + (row === 0 ? -.004 : 0) - back;
    const color = lidGlaze.clone().lerp(clayEdge, [.55, .34, .24, .36, .57, .69][row]);
    return front.vertex([x, y + edge, z], color.multiplyScalar(1 + .065 * Math.sin(t * 8 + row)));
  }));
  const a = loop(0);
  const b = loop(.005);
  for (let row = 0; row < rows.length - 1; row++) {
    for (let i = 0; i < segments; i++) {
      front.quad(a[row][i], a[row][i + 1], a[row + 1][i + 1], a[row + 1][i]);
      front.quad(b[row][i], b[row][i + 1], b[row + 1][i + 1], b[row + 1][i], true);
    }
    front.quad(a[row][0], a[row + 1][0], b[row + 1][0], b[row][0]);
    front.quad(a[row][segments], a[row + 1][segments], b[row + 1][segments], b[row][segments], true);
  }
  for (let i = 0; i < segments; i++) {
    front.quad(a[0][i], a[0][i + 1], b[0][i + 1], b[0][i], true);
    front.quad(a.at(-1)[i], a.at(-1)[i + 1], b.at(-1)[i + 1], b.at(-1)[i]);
  }
  const mesh = front.mesh(`EyeLid_${eye.side}`, ceramic('Ceramic shutter glaze', .60, .12));
  mesh.position.set(...eye.lid);
  mesh.userData.travelAxis = '+Y opens';
  return mesh;
}

function chipRelief(opening) {
  const surface = new Surface();
  const edge = surfaceRing(surface, opening.edge, (_, i) => glazePool.clone().lerp(clay, .48 + .23 * Math.sin(i * 2)));
  const split = rim(surface, opening, .88, .82, (_, y) => .010 + .003 * Math.sin(y * 91),
    (_, i) => clay.clone().lerp(glazePool, .15 + .14 * Math.sin(i * 3.2)));
  const bed = rim(surface, opening, .44, .52, .016, (_, i) => clay.clone().multiplyScalar(.75 + .22 * Math.sin(i * 1.65)));
  surface.band(edge, split.map(p => p.index));
  surface.band(split.map(p => p.index), bed.map(p => p.index));
  surface.cap(bed.map(p => p.index), surface.vertex(frontPoint(...opening.center, .014), clay));
  return surface.mesh('ExposedClayChip', matte('Fractured umber body clay', .96));
}

function localizedCrazing(shell) {
  const surface = new Surface();
  const raycaster = new Raycaster(new Vector3(), new Vector3(0, 0, -1));
  const cracks = [
    [[-.302, .222], [-.314, .236], [-.313, .250], [-.329, .262], [-.331, .280]],
    [[-.313, .250], [-.295, .258], [-.292, .271]],
    [[-.329, .262], [-.346, .264], [-.354, .277]],
    [[-.345, .264], [-.355, .250], [-.371, .249]],
    [[-.314, .237], [-.332, .238], [-.344, .222], [-.365, .219], [-.380, .225]],
    [[-.318, .201], [-.337, .201], [-.345, .189], [-.368, .181], [-.374, .163]],
    [[-.345, .189], [-.354, .196], [-.373, .193]],
    [[-.287, .174], [-.304, .160], [-.305, .142], [-.319, .132]],
    [[-.305, .142], [-.286, .132], [-.282, .116]],
    [[-.222, .197], [-.204, .210], [-.201, .228], [-.184, .236]],
    [[-.201, .228], [-.216, .238], [-.220, .252]],
  ];
  for (const [branch, path] of cracks.entries()) {
    const points = path.flatMap(([x, y], i) => {
      if (i === 0) return [[x, y]];
      const [px, py] = path[i - 1];
      return [[lerp(px, x, .5) + .0012 * Math.sin(branch + i), lerp(py, y, .5)], [x, y]];
    });
    const rows = points.map(([x, y], i) => {
      const before = points[Math.max(0, i - 1)];
      const after = points[Math.min(points.length - 1, i + 1)];
      const dx = after[0] - before[0];
      const dy = after[1] - before[1];
      const width = (.0011 + .0003 * Math.sin(branch * 4 + i)) / Math.hypot(dx, dy);
      const fade = (1 - i / (points.length - 1)) ** .50;
      return [-1, 0, 1].map((side) => {
        const p = frontPoint(x - side * dy * width, y + side * dx * width);
        raycaster.ray.origin.set(p[0], p[1], 1);
        const hit = raycaster.intersectObject(shell, false)[0];
        if (hit) p[2] = hit.point.z + .0004;
        const c = porcelain(p);
        if (side === 0) c.lerp(clay, .44 * fade);
        return surface.vertex(p, c);
      });
    });
    for (let i = 1; i < rows.length; i++) {
      for (let j = 0; j < 2; j++) {
        surface.quad(rows[i - 1][j], rows[i][j], rows[i][j + 1], rows[i - 1][j + 1]);
      }
    }
  }
  return surface.mesh('LocalizedGlazeCrazing', ceramic('Fine glaze crazing beside chip', .58, .10));
}

function reflectedMask() {
  const width = 32;
  const data = new Uint8Array(width * 4);
  for (let i = 0; i < width; i++) {
    const u = i / (width - 1);
    const grey = Math.round(255 * smoothstep(u, .03, 1) ** 1.36);
    data.set([grey, grey, grey, 255], 4 * i);
  }
  const map = new DataTexture(data, width, 1);
  map.name = 'Spyhole bevel depth falloff';
  map.colorSpace = SRGBColorSpace;
  map.magFilter = map.minFilter = LinearFilter;
  map.needsUpdate = true;
  return map;
}

function optics(opening) {
  const origin = frontPoint(...opening.center);
  const plugDepth = .035;
  const neckScale = .70;
  const lip = opening.edge.map(([x, y, z]) => [x - origin[0], y - origin[1], z - origin[2]]);
  const [cx, cy] = opening.center;
  const shape = (scale, depth, relief = 0) => opening.contour.map(([x, y], i) => {
    const [px, py] = frontPoint(lerp(cx, x, scale), lerp(cy, y, scale));
    return [px - origin[0], py - origin[1], -depth + relief * Math.sin(i * .63)];
  });

  const reflector = new Surface();
  const reveal = new Color('#8d593b');
  const gradedColour = (strength, tone) => ([x, y], i) => tone.clone().multiplyScalar(strength *
    (1 + .13 * Math.sin(x * 25 - y * 26) + .04 * Math.cos(i * 1.8)));
  const bevelRings = [
    surfaceRing(reflector, lip, gradedColour(1.14, reveal), [0, .5]),
    surfaceRing(reflector, shape(.925, .010, .0006), gradedColour(1, reveal), [.22, .5]),
    surfaceRing(reflector, shape(.79, .024, .0005), gradedColour(.89, reveal), [.66, .5]),
    surfaceRing(reflector, shape(neckScale, plugDepth), gradedColour(.69, reveal), [1, .5]),
  ];
  for (let i = 1; i < bevelRings.length; i++) reflector.band(bevelRings[i - 1], bevelRings[i]);
  const bevel = reflector.mesh('LampReflectBevel', matte('Spyhole fired-clay reflection', .77, {
    emissiveMap: reflectedMask(),
  }));

  const glass = new Surface();
  const edge = new Color('#5e351f');
  const amber = new Color('#7a4829');
  const plugRings = [
    surfaceRing(glass, shape(neckScale, 0), gradedColour(.76, edge)),
    surfaceRing(glass, shape(.659, -.0015, .00022), gradedColour(.97, amber)),
    surfaceRing(glass, shape(.40, -.003, .00025), gradedColour(.96, amber)),
  ];
  for (let i = 1; i < plugRings.length; i++) glass.band(plugRings[i - 1], plugRings[i]);
  glass.cap(plugRings.at(-1), glass.vertex([0, 0, .0034], amber.clone().multiplyScalar(1.10)));
  const plug = glass.mesh('LampPlug', ceramic('Frosted amber plug', .55, .17));
  plug.position.z = -plugDepth;
  plug.userData = { opticalChannel: 'emitter', defaultTint: '#ffae68', relativeEmission: 1 };
  bevel.userData = { opticalChannel: 'reflection', defaultTint: '#ffae68', relativeEmission: .28 };

  const lampGroup = group('Lamp', origin);
  lampGroup.add(bevel, plug);
  return lampGroup;
}

export function buildKiln() {
  const openings = makeOpenings();
  const root = group('Kiln');
  const body = group('Body');
  const face = group('Face');
  const shellMesh = shell(openings);
  body.add(shellMesh, foot());
  root.add(body, face);
  for (const opening of openings) {
    if (opening.kind === 'eye') {
      const pivot = group(`EyePivot_${opening.side}`, opening.bead);
      pivot.rotation.set(opening.pitch, opening.yaw, 0, 'YXZ');
      pivot.add(bead(opening));
      face.add(well(opening), pivot, lid(opening));
    } else if (opening.kind === 'chip') {
      body.add(chipRelief(opening), localizedCrazing(shellMesh));
    } else {
      face.add(optics(opening));
    }
  }
  return root;
}
