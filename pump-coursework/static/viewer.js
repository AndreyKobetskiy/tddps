import * as THREE from "three";
import {OrbitControls} from "./vendor/examples/jsm/controls/OrbitControls.js";
import {GLTFLoader} from "./vendor/examples/jsm/loaders/GLTFLoader.js";

const CUT_X = 1.05;
const CUT_Z = 0.94;
const MATERIALS = {
  housing: 0x57b8b2, rotor: 0xe9aa50, highlight: 0xcdf9ed,
};

export async function createViewer(container, selectPart) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.02, 30);
  const renderer = new THREE.WebGLRenderer({antialias: true, alpha: true});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.localClippingEnabled = true;
  renderer.domElement.setAttribute("aria-label", "Корпус и ротор эталонного насоса");
  container.append(renderer.domElement);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0.20, -0.02, 0.30);
  camera.position.set(1.46, 1.0, 1.78);
  controls.minDistance = 0.7;
  controls.maxDistance = 4;
  controls.enableDamping = true;
  controls.enablePan = false;
  controls.update();

  const whiteLight = new THREE.DirectionalLight(0xffefda, 2.4);
  whiteLight.position.set(1, 2, 1.8);
  const blueLight = new THREE.DirectionalLight(0x9fe5ff, 2.5);
  blueLight.position.set(-1.5, 0.2, -1.2);
  const floor = new THREE.GridHelper(3, 24, 0x3f6474, 0x2a4652);
  floor.position.set(.2, -.37, .25);
  const fill = new THREE.HemisphereLight(0xbde9ef, 0x29414a, 2.0);
  scene.add(whiteLight, blueLight, floor, fill);

  function resize() {
    const width = container.clientWidth;
    const height = container.clientHeight;
    camera.aspect = width / Math.max(height, 1);
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  }
  new ResizeObserver(resize).observe(container);
  resize();

  const gltf = await new GLTFLoader().loadAsync("/static/pump.glb");
  const housing = gltf.scene.getObjectByName("housing");
  const rotor = gltf.scene.getObjectByName("rotor");
  if (!housing || !rotor) throw new Error("Missing CAD components");
  const planes = [
    new THREE.Plane(new THREE.Vector3(-1, 0, 0), CUT_X),
    new THREE.Plane(new THREE.Vector3(0, 0, -1), CUT_Z),
  ];
  const shellMaterial = new THREE.MeshStandardMaterial({
    color: MATERIALS.housing, roughness: .34, metalness: .35,
    transparent: true, opacity: .31, depthWrite: false, side: THREE.DoubleSide,
    clippingPlanes: planes,
  });
  const rotorMaterial = new THREE.MeshStandardMaterial({
    color: MATERIALS.rotor, roughness: .32, metalness: .5, side: THREE.DoubleSide,
  });
  const surfaces = [];
  for (const [part, material, tag] of [[housing, shellMaterial, "housing"], [rotor, rotorMaterial, "rotor"]]) {
    part.traverse(mesh => {
      if (!mesh.isMesh) return;
      mesh.material = material;
      mesh.userData.part = tag;
      surfaces.push(mesh);
    });
  }
  scene.add(gltf.scene);

  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  let glass = true;
  let rpm = 0;
  let damage = 0;
  let selected = "rotor";
  const rotorColor = new THREE.Color(MATERIALS.rotor);
  const rotorHighlight = new THREE.Color(0xffc36e);
  const damageColor = new THREE.Color(0xf65032);
  rotorMaterial.emissive.setHex(0x8d1c12);
  let hovered;
  function shadeRotor() {
    rotorMaterial.color.copy(selected === "rotor" ? rotorHighlight : rotorColor).lerp(damageColor, damage);
    rotorMaterial.emissiveIntensity = .55 * damage;
  }
  function pick(event) {
    if (event.buttons) return;
    const bounds = renderer.domElement.getBoundingClientRect();
    pointer.set((event.clientX - bounds.left) / bounds.width * 2 - 1,
                1 - (event.clientY - bounds.top) / bounds.height * 2);
    raycaster.setFromCamera(pointer, camera);
    const hits = raycaster.intersectObjects(surfaces, false)
      .filter(({point}) => point.x <= CUT_X && point.z <= CUT_Z);
    const hit = glass ? hits.find(item => item.object.userData.part === "rotor") || hits[0] : hits[0];
    renderer.domElement.style.cursor = hit ? "crosshair" : "grab";
    if (!hit) {
      hovered = null;
      return;
    }
    let part = hit.object.userData.part;
    if (part === "housing") {
      if (hit.point.x > .43) part = "outlet";
      else if (hit.point.z > .33) part = "inlet";
    }
    if (part !== hovered) {
      hovered = part;
      selectPart(part);
    }
  }
  renderer.domElement.addEventListener("pointermove", pick);
  renderer.domElement.addEventListener("click", pick);
  renderer.domElement.addEventListener("pointerleave", () => { hovered = null; });

  let previous = performance.now();
  renderer.setAnimationLoop(now => {
    const dt = Math.min((now - previous) / 1000, .1);
    previous = now;
    // Slow the visible rotor animation to avoid aliasing at shaft speed.
    rotor.rotation.z += rpm * Math.PI / (30 * 40) * dt;
    controls.update();
    renderer.render(scene, camera);
  });

  return {
    setState(speed, severity) {
      rpm = speed;
      damage = severity;
      shadeRotor();
    },
    setGlass(value) {
      glass = value;
      shellMaterial.transparent = value;
      shellMaterial.opacity = value ? .31 : 1;
      shellMaterial.depthWrite = !value;
      shellMaterial.needsUpdate = true;
    },
    select(part) {
      selected = part;
      shadeRotor();
      shellMaterial.color.setHex(part === "rotor" ? MATERIALS.housing : MATERIALS.highlight);
    },
  };
}
