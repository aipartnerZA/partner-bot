import { Box3, Matrix4, Mesh, Vector3 } from 'three';

function requireCheck(condition, message) {
  if (!condition) throw new Error(message);
}

const epsilon = .0001;

export function createBoundsSampler() {
  const aggregate = new Box3();
  const box = new Box3();
  const point = new Vector3();
  const matrix = new Matrix4();
  const instance = new Mesh();
  let samples = 0, vertexCount = 0, rest;
  function sample(root, label, isRest = false) {
    root.updateMatrixWorld(true);
    box.makeEmpty();
    let index = 0, maxDisplacement = 0;
    const initial = [];
    root.traverse(object => {
      object.skeleton?.update();
      const positions = object.geometry?.getAttribute('position');
      if (!positions) return;
      requireCheck(!object.isBatchedMesh, 'Cannot measure per-vertex bounds for BatchedMesh');
      const materials = Array.isArray(object.material) ? object.material : [object.material];
      requireCheck(!materials.some(material => material?.displacementMap &&
        (material.displacementScale !== 0 || material.displacementBias !== 0)),
      'Cannot measure shader displacement from a material displacement map');
      for (let copy = 0; copy < (object.isInstancedMesh ? object.count : 1); copy++) {
        let geometryOwner = object;
        matrix.copy(object.matrixWorld);
        if (object.isInstancedMesh) {
          object.getMatrixAt(copy, matrix).premultiply(object.matrixWorld);
          if (object.morphTexture) {
            instance.geometry = object.geometry;
            instance.updateMorphTargets();
            object.getMorphAt(copy, instance);
            geometryOwner = instance;
          }
        }
        requireCheck(geometryOwner.getVertexPosition || !geometryOwner.morphTargetInfluences?.length,
          'Cannot measure a morph target on a non-mesh object');
        for (let vertex = 0; vertex < positions.count; vertex++) {
          if (geometryOwner.getVertexPosition) geometryOwner.getVertexPosition(vertex, point);
          else point.fromBufferAttribute(positions, vertex);
          point.applyMatrix4(matrix);
          const { x, y, z } = point;
          if (!(Math.abs(x) <= .5 + epsilon && y >= -epsilon && y <= 1 + epsilon && Math.abs(z) <= .5 + epsilon)) {
            throw new Error(`${label}: animated vertex [${x}, ${y}, ${z}] outside the unit cube in ${object.name || object.type}`);
          }
          box.expandByPoint(point);
          if (isRest) initial.push(x, y, z);
          if (rest && rest.length >= index + 3) {
            maxDisplacement = Math.max(maxDisplacement, Math.hypot(x - rest[index], y - rest[index + 1], z - rest[index + 2]));
          }
          index += 3;
        }
      }
    });
    requireCheck(index > 0, `${label}: no vertices to measure`);
    if (isRest) {
      requireCheck(root.position.length() <= epsilon && Math.abs(box.min.y) <= epsilon,
        `${label}: root pivot and resting geometry must be at floor centre`);
      const size = box.getSize(new Vector3()).toArray();
      requireCheck(size.every(axis => axis >= .86 - epsilon && axis <= .96 + epsilon),
        `${label}: resting dimensions must occupy 0.86–0.96 on each axis (found ${size.join(', ')})`);
      rest = initial;
    }
    if (rest) requireCheck(index === rest.length, `${label}: vertex count changed during pose sampling`);
    aggregate.union(box);
    samples++;
    vertexCount = index / 3;
    return maxDisplacement;
  }
  return { sample, report: () => ({ samples, verticesPerSample: vertexCount, min: aggregate.min.toArray(), max: aggregate.max.toArray() }) };
}

