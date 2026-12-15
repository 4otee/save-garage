// Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
// The APPROXIMATE 3D body preview for the Body sliders section (GitHub #465). app.js imports it only when the preview
// first opens. It builds a deliberately stylized humanoid from three.js primitives (no GTA VI body mesh, no download,
// no licensing risk) and scales each part of it from the slider amounts, so it reads as a rough guide and never as the
// exact in-game body. It uses three.js 0.170.0 (ui/vendor/three, MIT, unmodified) through the page's import map.
//
// NOT EXACT. The game's body comes from its own rig and blend shapes, which can only be made in the game; this figure
// is an honest approximation. The viewer never claims otherwise, and the section's banner says so.
//
// MAPPING. app.js hands setRegions() a flat {name: amount} dict keyed by the slider names ("Weight: belly",
// "Muscle: biceps", "Chest: volume", "Butt: shape", "Hip: height", "Thigh: upper width", ...), the same names the
// sliders carry. Weight axes run -1 to +1, Muscle 0 to 1, Butt: shape 0.1 to 1, Thigh: upper width 0 to 1. A name that
// is missing (an untouched slider, or an "Other: control ..." one) is left at its base, never guessed. Each named
// region scales the matching part's girth, bulk or size; chest and hips also shift a little in height.
//
// API (one BodyPreview per view): new BodyPreview(host, {quality}); setFigure(who) picks Lucia's or Jason's base
// proportions; setRegions(regions) morphs and draws; rotate(dx, dy), zoom(f), reset(), setSpin(on), resize(),
// dispose(). The figure is drawn on demand (a change, a drag, a turntable frame), so an idle preview costs nothing.
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';

const clamp = (v, lo, hi) => (Number.isFinite(v) ? (v < lo ? lo : v > hi ? hi : v) : lo);
const SKIN = {lucia: 0xe6b59a, jason: 0xd69c78};

// base proportions per character, in rough metres (the figure stands about 1.8 tall). Jason is broader in the
// shoulders and chest and narrower in the hips; Lucia is narrower in the shoulders, wider in the hips and carries a
// chest. Everything else is shared; the sliders move it from here.
const BASE = {
  lucia: {skin: SKIN.lucia, scale: 0.95, shoulder: 0.19, shoulderR: 0.085, torsoUpperR: 0.135, torsoLowerR: 0.125,
    hip: 0.17, pelvisR: 0.15, chestR: 0.072, chestOut: 0.5, armR: 0.052, foreR: 0.046, thighR: 0.095, calfR: 0.062, neckR: 0.05},
  jason: {skin: SKIN.jason, scale: 1.0, shoulder: 0.24, shoulderR: 0.1, torsoUpperR: 0.165, torsoLowerR: 0.145,
    hip: 0.15, pelvisR: 0.15, chestR: 0.055, chestOut: 0.2, armR: 0.062, foreR: 0.052, thighR: 0.1, calfR: 0.07, neckR: 0.062},
};

export class BodyPreview {
  constructor(host, {quality = 'web'} = {}) {
    this.host = host;
    this.quality = quality;
    this.who = 'lucia';
    this.spin = false;
    this.parts = {};
    this._raf = 0;
    this._pending = false;

    const simple = quality === 'simple';
    const w = Math.max(1, host.clientWidth || 320), h = Math.max(1, host.clientHeight || 320);
    const renderer = this.renderer = new THREE.WebGLRenderer({antialias: !simple, alpha: true, powerPreference: 'low-power'});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, simple ? 1 : quality === 'hd' ? 2 : 1.75));
    renderer.setSize(w, h, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.shadowMap.enabled = !simple;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.domElement.style.cssText = 'width:100%;height:100%;display:block';
    host.append(renderer.domElement);

    const scene = this.scene = new THREE.Scene();
    const camera = this.camera = new THREE.PerspectiveCamera(32, w / h, 0.1, 100);
    this.target = new THREE.Vector3(0, 0.95, 0);
    this._home = {theta: 0.5, phi: 1.32, dist: 4.1};

    const hemi = new THREE.HemisphereLight(0xffffff, 0x404654, 1.0);
    scene.add(hemi);
    const key = this.key = new THREE.DirectionalLight(0xffffff, 1.6);
    key.position.set(2.2, 3.4, 2.6);
    if (!simple) { key.castShadow = true; key.shadow.mapSize.set(simple ? 256 : 1024, simple ? 256 : 1024);
      key.shadow.camera.near = 0.5; key.shadow.camera.far = 12;
      const d = 2; Object.assign(key.shadow.camera, {left: -d, right: d, top: d * 1.5, bottom: -d * 1.5}); }
    scene.add(key);
    const fill = new THREE.DirectionalLight(0xdfe6ff, 0.5);
    fill.position.set(-2.6, 1.6, -1.8);
    scene.add(fill);

    if (!simple) {
      const floor = this.floor = new THREE.Mesh(new THREE.PlaneGeometry(10, 10),
        new THREE.ShadowMaterial({opacity: 0.22}));
      floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; floor.position.y = 0;
      scene.add(floor);
    }

    const controls = this.controls = new OrbitControls(camera, renderer.domElement);
    controls.enablePan = false;
    controls.enableDamping = false;
    controls.minDistance = 2.2;
    controls.maxDistance = 7;
    controls.minPolarAngle = 0.25;
    controls.maxPolarAngle = Math.PI - 0.25;
    controls.target.copy(this.target);
    controls.addEventListener('change', () => this._draw());

    this.figure = new THREE.Group();
    scene.add(this.figure);

    this._onResize = () => this.resize();
    this._ro = typeof ResizeObserver === 'function' ? new ResizeObserver(this._onResize) : null;
    this._ro?.observe(host);
    window.addEventListener('resize', this._onResize);

    // the context-loss handling the car views use: bubble an event so the page can switch to Simple and show it again.
    // Kept as a named handler so dispose() can remove it before its own forceContextLoss(), whose webglcontextlost is a
    // deliberate teardown, not a real loss to report (viewer3d.js does the same).
    this._onLost = e => {
      e.preventDefault();
      this._lost = true;
      if (this._dead) return;
      host.dispatchEvent(new CustomEvent('sg-3d-lost', {bubbles: true, detail: {quality: this.quality}}));
    };
    renderer.domElement.addEventListener('webglcontextlost', this._onLost);

    this.setFigure(this.who);
    this.reset();
  }

  // the stylized humanoid, rebuilt for a character's base proportions. One material; capsules, cylinders and spheres
  // grouped so each part can be scaled on its own
  setFigure(who) {
    this.who = who === 'jason' ? 'jason' : 'lucia';
    const b = BASE[this.who];
    for (const p of Object.values(this.parts)) { this.figure.remove(p.mesh); p.mesh.geometry.dispose(); }
    this.parts = {};
    this.figure.clear();
    this._mat?.dispose();
    const mat = this._mat = new THREE.MeshStandardMaterial({color: b.skin, roughness: 0.72, metalness: 0.02});
    this._base = b;

    const add = (name, geo, pos, baseScale = [1, 1, 1]) => {
      const mesh = new THREE.Mesh(geo, mat);
      mesh.castShadow = true;
      mesh.position.set(pos[0], pos[1], pos[2]);
      mesh.scale.set(baseScale[0], baseScale[1], baseScale[2]);
      this.figure.add(mesh);
      this.parts[name] = {mesh, home: {x: baseScale[0], y: baseScale[1], z: baseScale[2], py: pos[1], px: pos[0], pz: pos[2]}};
      return mesh;
    };
    const cap = (r, len) => new THREE.CapsuleGeometry(r, len, 6, 16);
    const cyl = (rt, rb, len) => new THREE.CylinderGeometry(rt, rb, len, 18, 1, false);
    const sph = r => new THREE.SphereGeometry(r, 18, 14);

    // head and neck
    add('head', sph(0.115), [0, 1.62, 0]);
    add('neck', cyl(b.neckR, b.neckR * 1.05, 0.12), [0, 1.5, 0]);
    // torso: an upper block (chest and ribs) and a lower block (belly and waist)
    add('torsoUpper', cap(b.torsoUpperR, 0.2), [0, 1.33, 0]);
    add('torsoLower', cap(b.torsoLowerR, 0.14), [0, 1.08, 0]);
    // chest (Lucia's bust, Jason's pecs): two rounded masses on the front of the upper torso
    add('chestL', sph(b.chestR), [-0.072, 1.37, b.torsoUpperR * b.chestOut + 0.02]);
    add('chestR', sph(b.chestR), [0.072, 1.37, b.torsoUpperR * b.chestOut + 0.02]);
    // shoulders
    add('shoulderL', sph(b.shoulderR), [-b.shoulder, 1.44, 0]);
    add('shoulderR', sph(b.shoulderR), [b.shoulder, 1.44, 0]);
    // arms
    add('upperArmL', cap(b.armR, 0.24), [-b.shoulder - 0.01, 1.24, 0]);
    add('upperArmR', cap(b.armR, 0.24), [b.shoulder + 0.01, 1.24, 0]);
    add('foreArmL', cap(b.foreR, 0.22), [-b.shoulder - 0.02, 0.97, 0]);
    add('foreArmR', cap(b.foreR, 0.22), [b.shoulder + 0.02, 0.97, 0]);
    // pelvis and hips
    add('pelvis', cap(b.pelvisR, 0.08), [0, 0.92, 0]);
    add('hipL', sph(b.pelvisR * 0.72), [-b.hip, 0.9, 0]);
    add('hipR', sph(b.pelvisR * 0.72), [b.hip, 0.9, 0]);
    // butt: two masses at the back of the pelvis
    add('buttL', sph(b.pelvisR * 0.56), [-0.07, 0.86, -b.pelvisR * 0.75]);
    add('buttR', sph(b.pelvisR * 0.56), [0.07, 0.86, -b.pelvisR * 0.75]);
    // legs
    add('thighL', cap(b.thighR, 0.26), [-0.085, 0.62, 0]);
    add('thighR', cap(b.thighR, 0.26), [0.085, 0.62, 0]);
    add('calfL', cap(b.calfR, 0.24), [-0.085, 0.24, 0]);
    add('calfR', cap(b.calfR, 0.24), [0.085, 0.24, 0]);
    add('footL', new THREE.BoxGeometry(0.09, 0.06, 0.2), [-0.085, 0.03, 0.04]);
    add('footR', new THREE.BoxGeometry(0.09, 0.06, 0.2), [0.085, 0.03, 0.04]);

    const s = b.scale;
    this.figure.scale.set(s, s, s);
    this._regions = this._regions || {};
    this.setRegions(this._regions);
  }

  // morph every region from the slider amounts. A missing name stays at 0 (base). Girth scales x and z; chest and hips
  // also shift a little in height, as their named sliders do in the game
  setRegions(regions) {
    this._regions = regions = regions || {};
    const w = n => clamp(regions[n] ?? 0, -1, 1);        // Weight / Chest / Hip axes
    const m = n => clamp(regions[n] ?? 0, 0, 1);         // Muscle axes
    const girth = (base, extra) => clamp(base * extra, 0.45, 2.4);
    const set = (name, xz, y = 1, dy = 0, dx = 0) => {
      const p = this.parts[name]; if (!p) return;
      p.mesh.scale.set(p.home.x * xz, p.home.y * y, p.home.z * xz);
      p.mesh.position.y = p.home.py + dy;
      p.mesh.position.x = p.home.px + (p.home.px < 0 ? -dx : dx);
    };

    // neck
    const neck = girth(1, (1 + 0.3 * w('Weight: neck')) * (1 + 0.25 * m('Muscle: neck')));
    set('neck', neck);
    // upper torso (chest, ribs, back)
    const upper = girth(1, (1 + 0.3 * ((w('Weight: chest') + w('Weight: back')) / 2)) * (1 + 0.2 * m('Muscle: back')));
    set('torsoUpper', upper);
    // lower torso (belly, waist, obliques); abs muscle pulls the waist in a touch
    const lower = girth(1, (1 + 0.45 * w('Weight: belly') + 0.2 * w('Weight: obliques')) * (1 - 0.07 * m('Muscle: belly')));
    set('torsoLower', lower);
    // chest masses: Chest volume and muscle set the size, Chest height and lift shift them up or down
    const chestSz = clamp(1 + 0.6 * w('Chest: volume') + 0.32 * m('Muscle: chest') + 0.18 * w('Weight: chest'), 0.25, 2.4);
    const chestDy = 0.05 * w('Chest: height') + 0.03 * w('Chest: lift');
    set('chestL', chestSz, chestSz, chestDy); set('chestR', chestSz, chestSz, chestDy);
    // shoulders
    const sh = girth(1, (1 + 0.35 * w('Weight: shoulder')) * (1 + 0.3 * m('Muscle: shoulder')));
    set('shoulderL', sh); set('shoulderR', sh);
    // arms: upper arm takes the strongest of its muscle sliders (biceps, triceps, whole upper arm)
    const armBulk = Math.max(m('Muscle: upper arm'), m('Muscle: biceps'), m('Muscle: triceps'));
    const upArm = girth(1, (1 + 0.4 * w('Weight: upper arm')) * (1 + 0.38 * armBulk));
    set('upperArmL', upArm); set('upperArmR', upArm);
    const fore = girth(1, (1 + 0.35 * w('Weight: forearm')) * (1 + 0.32 * m('Muscle: forearm')));
    set('foreArmL', fore); set('foreArmR', fore);
    // pelvis and hips: width from Weight hip and muscle, height from Hip height
    const hipXZ = girth(1, (1 + 0.4 * w('Weight: hip')) * (1 + 0.2 * m('Muscle: hip')));
    const hipDy = 0.04 * w('Hip: height');
    set('pelvis', hipXZ, 1, hipDy);
    set('hipL', hipXZ, 1, hipDy, 0.03 * (hipXZ - 1)); set('hipR', hipXZ, 1, hipDy, 0.03 * (hipXZ - 1));
    // butt: Butt shape (0.1 to 1, absent is base), Weight butt and Muscle butt
    const buttSz = clamp(1 + 0.5 * Math.max(0, regions['Butt: shape'] ?? 0) + 0.45 * w('Weight: butt') + 0.35 * m('Muscle: butt'), 0.3, 2.4);
    set('buttL', buttSz, buttSz, hipDy); set('buttR', buttSz, buttSz, hipDy);
    // thighs: Weight, Muscle and Thigh upper width
    const thigh = girth(1, (1 + 0.4 * w('Weight: thigh')) * (1 + 0.35 * m('Muscle: thigh')) * (1 + 0.3 * m('Thigh: upper width')));
    set('thighL', thigh); set('thighR', thigh);
    const calf = girth(1, (1 + 0.35 * w('Weight: calf')) * (1 + 0.3 * m('Muscle: calf')));
    set('calfL', calf); set('calfR', calf);

    this._draw();
  }

  // draw once, on the next frame (a change, a drag or a turntable step; nothing while idle)
  _draw() {
    if (this._dead || this._pending) return;
    this._pending = true;
    this._raf = requestAnimationFrame(() => {
      this._pending = false;
      if (this._dead) return;
      if (this.spin) { this.figure.rotation.y += 0.01; this._draw(); }
      this.renderer.render(this.scene, this.camera);
    });
  }

  _orbit() {
    const off = this.camera.position.clone().sub(this.target);
    return {off, sph: new THREE.Spherical().setFromVector3(off)};
  }
  rotate(dx = 0, dy = 0) {
    const {off, sph} = this._orbit();
    sph.theta -= dx;
    sph.phi = clamp(sph.phi - dy, this.controls.minPolarAngle + 0.02, this.controls.maxPolarAngle - 0.02);
    off.setFromSpherical(sph);
    this.camera.position.copy(this.target).add(off);
    this.controls.update(); this._draw();
  }
  zoom(f = 1) {
    const {off} = this._orbit();
    off.setLength(clamp(off.length() * f, this.controls.minDistance, this.controls.maxDistance));
    this.camera.position.copy(this.target).add(off);
    this.controls.update(); this._draw();
  }
  reset() {
    const {theta, phi, dist} = this._home;
    const off = new THREE.Vector3().setFromSpherical(new THREE.Spherical(dist, phi, theta));
    this.camera.position.copy(this.target).add(off);
    this.camera.lookAt(this.target);
    this.figure.rotation.y = 0;
    this.controls.target.copy(this.target);
    this.controls.update(); this._draw();
  }
  setSpin(on) { this.spin = !!on; if (this.spin) this._draw(); return this.spin; }
  setQuality(q) { this.quality = q; }

  resize() {
    if (this._dead) return;
    const w = Math.max(1, this.host.clientWidth || 1), h = Math.max(1, this.host.clientHeight || 1);
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this._draw();
  }

  dispose() {
    this._dead = true;
    cancelAnimationFrame(this._raf);
    this._ro?.disconnect();
    window.removeEventListener('resize', this._onResize);
    this.controls.dispose();
    for (const p of Object.values(this.parts)) p.mesh.geometry.dispose();
    this._mat?.dispose();
    if (this.floor) { this.floor.geometry.dispose(); this.floor.material.dispose(); }
    this.key?.shadow?.map?.dispose();
    this.renderer.domElement.removeEventListener('webglcontextlost', this._onLost);
    this.renderer.dispose();
    if (!this._lost) this.renderer.forceContextLoss();   // release the WebGL context; a lost one has nothing left to give
    this.renderer.domElement.remove();
  }
}
