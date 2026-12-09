import { BufferGeometry, Float32BufferAttribute, Mesh } from 'three';

export class Surface {
  positions = [];
  colors = [];
  uv = [];
  indices = [];

  vertex(point, color, uv) {
    const index = this.positions.length / 3;
    this.positions.push(...point);
    this.colors.push(color.r, color.g, color.b);
    if (uv) this.uv.push(...uv);
    return index;
  }

  triangle(a, b, c, reverse = false) {
    if (reverse) this.indices.push(a, c, b);
    else this.indices.push(a, b, c);
  }

  quad(a, b, c, d, reverse = false) {
    this.triangle(a, b, c, reverse);
    this.triangle(a, c, d, reverse);
  }

  band(outer, inner) {
    for (let i = 0; i < outer.length; i++) {
      const next = (i + 1) % outer.length;
      this.quad(outer[i], outer[next], inner[next], inner[i]);
    }
  }

  cap(loop, center, reverse = false) {
    for (let i = 0; i < loop.length; i++) {
      this.triangle(loop[i], loop[(i + 1) % loop.length], center, reverse);
    }
  }

  mesh(name, material) {
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new Float32BufferAttribute(this.positions, 3));
    geometry.setAttribute('color', new Float32BufferAttribute(this.colors, 3));
    if (this.uv.length) geometry.setAttribute('uv', new Float32BufferAttribute(this.uv, 2));
    geometry.setIndex(this.indices);
    geometry.computeVertexNormals();
    const mesh = new Mesh(geometry, material);
    mesh.name = name;
    return mesh;
  }
}

// Stitch two nested, star-shaped contours without adding T-junctions to either boundary.
export function joinContours(surface, outer, inner, [cx, cy]) {
  const sorted = (loop) => loop.map(({ x, y, index }) => {
    const angle = Math.atan2(y - cy, x - cx);
    return { angle: angle < 0 ? angle + 2 * Math.PI : angle, index };
  }).sort((a, b) => a.angle - b.angle);
  const a = sorted(outer);
  const b = sorted(inner);
  const angle = (loop, step) => loop[step % loop.length].angle + (step >= loop.length ? 2 * Math.PI : 0);
  let i = 0;
  let j = 0;
  while (i < a.length || j < b.length) {
    const ai = a[i % a.length].index;
    const bj = b[j % b.length].index;
    if (j === b.length || (i < a.length && angle(a, i + 1) < angle(b, j + 1))) {
      surface.triangle(ai, a[(i + 1) % a.length].index, bj);
      i++;
    } else {
      surface.triangle(ai, b[(j + 1) % b.length].index, bj);
      j++;
    }
  }
}
