// Build the single offline module used by both the stage and portrait renderer.
import { build } from 'esbuild'
import { copyFileSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'
const here = dirname(fileURLToPath(import.meta.url))
const dir = resolve(here, '../../web/vendor')
mkdirSync(dir, {recursive:true})
await build({
  stdin: {
    contents: `
      export { Scene, OrthographicCamera, PerspectiveCamera, WebGLRenderer, Group, Mesh,
        Vector2, Vector3, Color, Box3, SphereGeometry, PlaneGeometry, CircleGeometry,
        CapsuleGeometry, CylinderGeometry, ConeGeometry, LatheGeometry, CubicBezierCurve3,
        TubeGeometry, Shape, ExtrudeGeometry, MeshStandardMaterial, MeshBasicMaterial,
        HemisphereLight, DirectionalLight, PointLight, TorusGeometry, CanvasTexture,
        SRGBColorSpace, DoubleSide, AdditiveBlending, Euler, Quaternion, MathUtils,
        BufferAttribute, BufferGeometry, Sprite, SpriteMaterial, BoxGeometry, CatmullRomCurve3,
        NormalBlending, Clock, NoToneMapping, Raycaster, Matrix4, MultiplyBlending, ShaderMaterial, LinearFilter } from 'three';
      export { DecalGeometry } from 'three/addons/geometries/DecalGeometry.js';
      export { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
      export { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
    `,
    resolveDir:here,
  },
  bundle:true, minify:true, format:'esm', legalComments:'inline',
  target:'es2022', outfile:resolve(dir,'scene.js')
})
copyFileSync(resolve(here,'node_modules/three/LICENSE'),resolve(dir,'THREE-LICENSE.txt'))
await build({
  entryPoints:[resolve(here,'node_modules/qrcode-generator/dist/qrcode.mjs')],
  bundle:true, minify:true, format:'esm', target:'es2022', outfile:resolve(dir,'qr.js'),
  banner:{js:'/*! QR Code Generator for JavaScript | Copyright (c) 2009 Kazuhiko Arase | MIT | See QR-LICENSE.txt */'}
})
