import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { clone as cloneSkeleton } from "three/addons/utils/SkeletonUtils.js";

const WIDTH = 1280;
const HEIGHT = 720;

export class Background3D {
  private readonly renderer: THREE.WebGLRenderer;
  private readonly scene: THREE.Scene;
  private readonly camera: THREE.PerspectiveCamera;
  private mixers: THREE.AnimationMixer[] = [];
  private ready = false;

  constructor(canvas: HTMLCanvasElement) {
    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(WIDTH, HEIGHT, false);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.15;
    this.renderer.setClearColor(0x000000, 0);

    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(50, WIDTH / HEIGHT, 0.1, 100);
    this.camera.position.set(0, 1.55, 5.8);
    this.camera.lookAt(0, 0.95, 0);

    this.scene.add(new THREE.AmbientLight(0xffffff, 1.1));

    const key = new THREE.DirectionalLight(0xfff1e0, 2.3);
    key.position.set(4, 7, 6);
    this.scene.add(key);

    const rim = new THREE.DirectionalLight(0x6a7cff, 1.5);
    rim.position.set(-5, 3, -4);
    this.scene.add(rim);
  }

  async load(url: string): Promise<void> {
    const loader = new GLTFLoader();
    const gltf = await loader.loadAsync(url);
    const root = gltf.scene;

    root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(root);
    const size = box.getSize(new THREE.Vector3());
    const scale = 2.0 / Math.max(size.y, 0.0001);
    root.scale.setScalar(scale);
    root.updateMatrixWorld(true);

    const box2 = new THREE.Box3().setFromObject(root);
    const center = box2.getCenter(new THREE.Vector3());
    root.position.x -= center.x;
    root.position.z -= center.z;
    root.position.y -= box2.min.y;

    const clip = gltf.animations[0];
    const placements = [-2.65, 2.65];
    placements.forEach((x, index) => {
      const group = new THREE.Group();
      group.position.x = x;
      const model = index === 0 ? root : cloneSkeleton(root);
      group.add(model);
      this.scene.add(group);

      if (clip) {
        const mixer = new THREE.AnimationMixer(model);
        const action = mixer.clipAction(clip);
        action.play();
        mixer.timeScale = 0.8;
        this.mixers.push(mixer);
      }
    });

    this.ready = true;
  }

  get isReady(): boolean {
    return this.ready;
  }

  render(dt: number): void {
    if (!this.ready) return;
    for (const mixer of this.mixers) mixer.update(dt);
    this.renderer.render(this.scene, this.camera);
  }

  setVisible(visible: boolean): void {
    this.renderer.domElement.style.display = visible ? "block" : "none";
  }
}
