"use strict";

// Usage: node tools/convert-cad.cjs PATH_TO_OCCT_JS DIRECTORY_WITH_STEP_FILES OUTPUT.glb
const fs = require("node:fs");
const path = require("node:path");

const [converter, directory, output] = process.argv.slice(2);
if (!converter || !directory || !output) {
  throw new Error("Specify the OCCT module, the STEP directory and the output GLB path.");
}

async function convert() {
  const occt = await require(path.resolve(converter))();
  const document = {
    asset: {version: "2.0", generator: "FDA pump STEP converted with OCCT"},
    scene: 0, scenes: [{nodes: [0, 1]}], nodes: [], meshes: [],
    buffers: [], bufferViews: [], accessors: [],
  };
  const chunks = [];
  let offset = 0;

  function accessor(array, type, componentType, target, limits) {
    const bytes = Buffer.from(array.buffer, array.byteOffset, array.byteLength);
    const bufferView = document.bufferViews.length;
    document.bufferViews.push({buffer: 0, byteOffset: offset, byteLength: bytes.length, target});
    const count = type === "VEC3" ? array.length / 3 : array.length;
    chunks.push(bytes);
    offset += bytes.length;
    return document.accessors.push({bufferView, componentType, count, type, ...limits}) - 1;
  }

  for (const part of ["housing", "rotor"]) {
    const data = fs.readFileSync(path.join(directory, `pump_${part}.stp`));
    const result = occt.ReadStepFile(data, {
      linearUnit: "millimeter", linearDeflectionType: "absolute_value",
      linearDeflection: 0.5, angularDeflection: 0.3,
    });
    if (!result.success || !result.meshes.length) throw new Error(`Invalid STEP file for ${part}`);
    const primitives = result.meshes.map(mesh => {
      // Uniform viewport scale. The simulation uses measurements independently of this transform.
      const positions = Float32Array.from(mesh.attributes.position.array, value => value / 1000);
      const min = [Infinity, Infinity, Infinity];
      const max = [-Infinity, -Infinity, -Infinity];
      for (let i = 0; i < positions.length; i++) {
        const axis = i % 3;
        min[axis] = Math.min(min[axis], positions[i]);
        max[axis] = Math.max(max[axis], positions[i]);
      }
      const attributes = {POSITION: accessor(positions, "VEC3", 5126, 34962, {min, max})};
      if (mesh.attributes.normal) {
        const normals = Float32Array.from(mesh.attributes.normal.array);
        attributes.NORMAL = accessor(normals, "VEC3", 5126, 34962);
      }
      const indices = accessor(Uint32Array.from(mesh.index.array), "SCALAR", 5125, 34963);
      return {attributes, indices};
    });
    document.nodes.push({name: part, mesh: document.meshes.length});
    document.meshes.push({name: part, primitives});
  }

  const binary = Buffer.concat(chunks);
  document.buffers.push({byteLength: binary.length});
  const source = Buffer.from(JSON.stringify(document));
  const json = Buffer.concat([source, Buffer.alloc((4 - source.length % 4) % 4, 0x20)]);
  const header = Buffer.alloc(12);
  header.write("glTF");
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(12 + 8 + json.length + 8 + binary.length, 8);
  const chunkHeader = (length, type) => {
    const bytes = Buffer.alloc(8);
    bytes.writeUInt32LE(length, 0);
    bytes.writeUInt32LE(type, 4);
    return bytes;
  };
  fs.writeFileSync(output, Buffer.concat([
    header, chunkHeader(json.length, 0x4e4f534a), json,
    chunkHeader(binary.length, 0x004e4942), binary,
  ]));
  console.log(`Converted two STEP components to ${output}`);
}

convert().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
