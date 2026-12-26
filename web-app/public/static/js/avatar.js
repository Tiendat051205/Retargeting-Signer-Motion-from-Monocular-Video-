import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

export async function createAvatar(container, modelUrl, onProgress = () => {}) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 30);
  camera.position.set(0, 1.38, 2.45);
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;
  renderer.domElement.setAttribute('aria-label', 'Nhân vật 3D thực hiện ký hiệu bằng tay');
  renderer.domElement.setAttribute('role', 'img');
  container.prepend(renderer.domElement);

  scene.add(new THREE.HemisphereLight(0xfffbef, 0xb8bbaa, 2.2));
  const key = new THREE.DirectionalLight(0xfff1df, 3.1);
  key.position.set(3, 5, 4);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xe4ecff, 1.2);
  fill.position.set(-3, 2, 3);
  scene.add(fill);
  const rim = new THREE.DirectionalLight(0xffffff, 1.5);
  rim.position.set(1, 3, -2);
  scene.add(rim);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.set(0, 1.28, 0);
  controls.enableDamping = true;
  controls.enablePan = false;
  controls.minDistance = 1.8;
  controls.maxDistance = 3.5;
  controls.minPolarAngle = Math.PI * 0.28;
  controls.maxPolarAngle = Math.PI * 0.57;
  controls.minAzimuthAngle = -Math.PI * 0.36;
  controls.maxAzimuthAngle = Math.PI * 0.36;
  controls.update();

  function resize() {
    const width = container.clientWidth;
    const height = container.clientHeight;
    if (!width || !height) return;
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  }
  const observer = new ResizeObserver(resize);
  observer.observe(container);
  resize();

  let gltf;
  try {
    gltf = await new Promise((resolve, reject) => {
      new GLTFLoader().load(modelUrl, resolve, (event) => {
        if (event.total) onProgress(Math.round(event.loaded / event.total * 100));
      }, reject);
    });
  } catch (error) {
    observer.disconnect();
    controls.dispose();
    renderer.dispose();
    renderer.domElement.remove();
    throw error;
  }
  scene.add(gltf.scene);
  gltf.scene.traverse((object) => {
    // Animated finger positions can extend beyond the bind-pose bounds.
    if (object.isSkinnedMesh) object.frustumCulled = false;
  });
  const mixer = new THREE.AnimationMixer(gltf.scene);
  const result = { mixer, clips: gltf.animations, onFrame: () => {} };
  let frameId;
  let previousTime = performance.now();
  function render(now) {
    const delta = Math.min((now - previousTime) / 1000, 0.1);
    previousTime = now;
    mixer.update(delta);
    controls.update();
    renderer.render(scene, camera);
    result.onFrame();
    frameId = requestAnimationFrame(render);
  }
  frameId = requestAnimationFrame(render);

  result.setView = (view) => {
    camera.position.set(view === 'angle' ? -1.0 : 0, 1.38, view === 'angle' ? 2.23 : 2.45);
    controls.target.set(0, 1.28, 0);
    controls.update();
  };
  result.dispose = () => {
    cancelAnimationFrame(frameId);
    observer.disconnect();
    controls.dispose();
    mixer.stopAllAction();
    gltf.scene.traverse((object) => {
      object.geometry?.dispose();
      const materials = Array.isArray(object.material) ? object.material : [object.material];
      for (const material of materials) material?.dispose();
    });
    renderer.dispose();
    renderer.domElement.remove();
  };
  return result;
}
