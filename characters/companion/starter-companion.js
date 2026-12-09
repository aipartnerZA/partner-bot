// Geometry and expression artwork adapted from Wes's partnerbot-lowpoly.html.
import * as THREE from '../node_modules/three/build/three.module.js';

const WHITE = new THREE.Color('#fff');
const clamp = THREE.MathUtils.clamp;
const linear = x => x;
const out = x => 1 - (1 - x) ** 3;
const back = x => 1 + 2.8 * (x - 1) ** 3 + 1.8 * (x - 1) ** 2;
const inOut = x => x < .5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2;

function lowE(rx, ry, rz, n, w, h){           // faceted superellipsoid
  const g = new THREE.SphereGeometry(1, w, h), p = g.attributes.position;
  for(let i=0;i<p.count;i++){
    const x=p.getX(i), y=p.getY(i), z=p.getZ(i);
    const d = Math.pow(Math.pow(Math.abs(x),n)+Math.pow(Math.abs(y),n)+Math.pow(Math.abs(z),n), 1/n);
    p.setXYZ(i, x/d*rx, y/d*ry, z/d*rz);
  }
  const f = g.toNonIndexed(); g.dispose(); f.computeVertexNormals(); return f;
}
function radial(){
  const c=document.createElement('canvas'); c.width=c.height=64; const x=c.getContext('2d');
  const g=x.createRadialGradient(32,32,0,32,32,32);
  g.addColorStop(0,'rgba(255,255,255,1)'); g.addColorStop(.35,'rgba(255,255,255,.4)'); g.addColorStop(1,'rgba(255,255,255,0)');
  x.fillStyle=g; x.fillRect(0,0,64,64);
  const t=new THREE.CanvasTexture(c); t.colorSpace=THREE.SRGBColorSpace; t.generateMipmaps=false; t.minFilter=THREE.LinearFilter; return t;
}

const EXP = {
  neutral:       {e:{roll:0,w:177,h:187,lid:0,tilt:0,bot:0,y:0,gap:135,spark:.7,tear:0,cheek:0,pup:.5,py:0,browA:0,browY:-8,browT:0,scan:0},          p:{hover:0,tiltX:0,arm:0}},
  excited:       {e:{roll:0,w:197,h:201,lid:0,tilt:0,bot:.28,y:-10,gap:140,spark:1.2,tear:0,cheek:1,pup:.62,py:-.04,browA:1,browY:-14,browT:-.12,scan:0}, p:{hover:.1,tiltX:-.06,arm:.5}},
  concentrating: {e:{roll:-.08,w:190,h:146,lid:.34,tilt:.16,bot:0,y:8,gap:131,spark:.2,tear:0,cheek:0,pup:.36,py:0,browA:1,browY:-6,browT:.4,scan:1},     p:{hover:-.02,tiltX:.12,arm:.1}},
  sad:           {e:{roll:.32,w:175,h:182,lid:.2,tilt:-.12,bot:0,y:26,gap:139,spark:1.1,tear:1,cheek:0,pup:.62,py:.1,browA:1,browY:-12,browT:-.7,scan:0}, p:{hover:-.14,tiltX:.2,arm:-.3}}
};

const THEMES = [
  ['Studio','#ffffff','#ffffff',.4,0], ['Ocean','#00c8ff','#3a5bff',.9,1], ['Sunset','#ff7a2f','#ff2d87',.9,1],
  ['Neon','#ff2bd6','#19f0ff',.9,1], ['Mint','#20f0a0','#00c2c2',.9,1], ['Ultra','#8b5cff','#3b82ff',.9,1], ['Alarm','#ff2b2b','#ff9a1f',.9,1]
];

export const expressionNames = Object.freeze(Object.keys(EXP));
export const lightingNames = Object.freeze(THEMES.map(([name]) => name));

export function createStarterCompanion() {
  const root = new THREE.Group(), environment = new THREE.Group();
  const base = new THREE.HemisphereLight(0xffffff, 0xb8bcc8, .9);
  const key = new THREE.DirectionalLight(0xffffff, 1.45); key.position.set(3, 7, 4);
  const lightA = new THREE.DirectionalLight(0xffffff, .4); lightA.position.set(-4, 3, 3); lightA.name = 'fill-a';
  const lightB = new THREE.DirectionalLight(0xffffff, .4); lightB.position.set(4, 2.5, -2); lightB.name = 'fill-b';
  environment.add(base, key, lightA, lightB);

  const E = { ...EXP.neutral.e, blink: 0 };
  const P = { ...EXP.neutral.p, hop: 0 };
  const V = { color: new THREE.Color('#19e6ff'), glow: 1.2, flash: 0, pulse: false };
  const T = { tint: 0, ca: lightA.color, cb: lightB.color, ia: .4 };
  const gaze = { x: 0, y: 0 };
  const RT = radial();
  const flat = (color, size, y, x = 0, z = 0) => {
    const material = new THREE.MeshBasicMaterial({ map: RT, color, transparent: true, depthWrite: false });
    const mesh = new THREE.Mesh(new THREE.PlaneGeometry(size, size), material);
    mesh.rotation.x = -Math.PI / 2; mesh.position.set(x, y, z); root.add(mesh);
    return mesh;
  };
  const poolA = flat(0xffffff, 10, .005, -1.8, 1.2), poolB = flat(0xffffff, 10, .005, 1.8, -1.2);
  const blob = flat(0x000000, 3.4, .01);
  const under = flat(V.color, 3, .02);

  const RX=1, RY=.85, RZ=.85, N=3.2;
  const surf = (x,y) => RZ*Math.pow(Math.max(0, 1-Math.pow(Math.abs(x)/RX,N)-Math.pow(Math.abs(y)/RY,N)), 1/N);
  const bot = new THREE.Group(), rig = new THREE.Group();
  bot.name = 'body'; bot.add(rig); root.add(bot);

  const ink   = new THREE.MeshLambertMaterial({color:0x2b3150, emissive:0x000000});
  const cream = new THREE.MeshLambertMaterial({color:0xf3efe6});

  const shell = new THREE.Mesh(lowE(RX,RY,RZ,N,14,10), ink);
  shell.name = 'shell'; rig.add(shell);

  // Face: bent plane (16x10) with 320×180 canvas texture.
  const FC=.12, FW=1.7, FH=FW*180/320;
  const fg = new THREE.PlaneGeometry(FW,FH,16,10), fp = fg.attributes.position;
  for(let i=0;i<fp.count;i++) fp.setZ(i, surf(fp.getX(i), fp.getY(i)+FC)+.012);
  const fc = document.createElement('canvas'); fc.width=320; fc.height=180; const fx = fc.getContext('2d');
  // one scratch canvas PER eye: sharing one lets the browser's deferred drawImage show the right eye's pixels on the left
  const tcs = [0,1].map(()=>{ const c=document.createElement('canvas'); c.width=c.height=320; return {c, x:c.getContext('2d')}; });
  const faceTex = new THREE.CanvasTexture(fc); faceTex.colorSpace=THREE.SRGBColorSpace; faceTex.minFilter=THREE.LinearFilter; faceTex.generateMipmaps=false;
  const face = new THREE.Mesh(fg, new THREE.MeshBasicMaterial({map:faceTex, transparent:true, depthWrite:false}));
  face.name = 'face'; face.position.y = FC; rig.add(face);

  // floating mitts
  const mitts = [-1,1].map(s=>{
    const m = new THREE.Mesh(lowE(.19,.17,.17,2.4,8,6), cream); m.userData.s = s; rig.add(m); return m;
  });

  // glow sprites (2 only, small = cheap fill-rate)
  const mkHalo = () => { const s = new THREE.Sprite(new THREE.SpriteMaterial({map:RT, color:V.color.clone(), transparent:true, depthWrite:false})); rig.add(s); return s; };
  const haloBig = mkHalo(); haloBig.position.set(0,0,-.2);

  const TS=320, TH=160;
  function oct(c,w,h,k){ c.beginPath(); c.moveTo(-w/2+k,-h/2); c.lineTo(w/2-k,-h/2); c.lineTo(w/2,-h/2+k); c.lineTo(w/2,h/2-k);
    c.lineTo(w/2-k,h/2); c.lineTo(-w/2+k,h/2); c.lineTo(-w/2,h/2-k); c.lineTo(-w/2,-h/2+k); c.closePath(); }
  function dia(c,x,y,r){ c.beginPath(); c.moveTo(x,y-r); c.lineTo(x+r*.8,y); c.lineTo(x,y+r); c.lineTo(x-r*.8,y); c.closePath(); c.fill(); }
  function eye(sgn, light, hex, t){
    const tc=tcs[sgn<0?0:1].c, tx=tcs[sgn<0?0:1].x;
    const w=E.w, h=Math.max(10, E.h*(1-.94*E.blink));
    tx.clearRect(0,0,TS,TS); tx.save(); tx.translate(TH,TH); tx.rotate(sgn*E.roll);
    const g = tx.createLinearGradient(0,-h/2,0,h/2); g.addColorStop(0,light); g.addColorStop(1,hex);
    const k = Math.min(w,h)*.3;   // chamfer must follow the blinked height or the shape self-intersects (bow-tie)
    tx.fillStyle='rgba(12,16,34,.5)'; oct(tx,w+16,h+16,k+4); tx.fill();
    tx.fillStyle = g; oct(tx,w,h,k); tx.fill();
    // pupil carved out of the glow (follows pointer, scans when concentrating)
    const pw=w*E.pup, ph=h*E.pup*1.05, px=gaze.x*w*.16+Math.sin(t*1.7)*w*.14*E.scan, py=gaze.y*h*.1+E.py*h;
    tx.globalCompositeOperation='destination-out'; tx.globalAlpha=.9;
    tx.save(); tx.translate(px,py); oct(tx,pw,ph,Math.min(pw,ph)*.3); tx.fill(); tx.restore(); tx.globalAlpha=1;
    // highlights
    tx.globalCompositeOperation='source-over'; tx.fillStyle='#fff';
    const r=Math.max(0, w*.12*(.55+E.spark*.6)*(1-E.blink));
    dia(tx, px-pw*.22, py-ph*.24, r); dia(tx, px+pw*.22, py+ph*.22, r*.4);
    // keep highlights/pupil inside the eye silhouette (matters while blinking)
    tx.globalCompositeOperation='destination-in'; tx.fillStyle='#000'; oct(tx,w+16,h+16,k+4); tx.fill();
    // lids + happy cheek-cut
    tx.globalCompositeOperation='destination-out'; tx.fillStyle='#000';
    if(E.lid>.001 || Math.abs(E.tilt)>.001){
      const L = lx => -h/2 + h*(E.lid + E.tilt*(-sgn*lx/(w/2))), X=w/2+40;
      tx.beginPath(); tx.moveTo(-X,-h/2-40); tx.lineTo(X,-h/2-40); tx.lineTo(X,L(X)); tx.lineTo(-X,L(-X)); tx.closePath(); tx.fill();
    }
    if(E.bot>.001){ tx.beginPath(); tx.ellipse(0,h/2+h*.1,w*.62,h*E.bot*1.1,0,0,6.283); tx.fill(); }
    tx.restore(); return tc;
  }
  function drawFace(t){
    const light = '#fff5cd', hex = '#8ddbd3';
    fx.clearRect(0,0,320,180); fx.save(); fx.scale(.5,.5);
    const gx = gaze.x*10, gy = gaze.y*6;
    [-1,1].forEach(s=>{
      const ec = eye(s, light, hex, t);
      const cx = 320 + s*E.gap + gx, cy = 190 + E.y + gy, w=E.w, h=E.h;
      fx.drawImage(ec, cx-TH, cy-TH);
      if(E.browA>.01){                                             // slanted brow bars
        const by = cy - h/2 + h*E.lid*.55 - 26 + E.browY, ix = cx - s*w*.38, ox = cx + s*w*.38, dy = E.browT*34;
        fx.globalAlpha = E.browA;
        [[13,'rgba(12,16,34,.5)'],[9,'#ffffff']].forEach(([r,c])=>{ fx.fillStyle=c; fx.beginPath();
          fx.moveTo(ix,by+dy-r); fx.lineTo(ox,by-dy-r); fx.lineTo(ox,by-dy+r); fx.lineTo(ix,by+dy+r); fx.closePath(); fx.fill(); });
        fx.globalAlpha = 1;
      }
      if(E.cheek>.01){ fx.globalAlpha=E.cheek*.6; fx.fillStyle='#ff8fb0'; fx.fillRect(cx+s*8-26, cy+h*.5+24, 52, 14); fx.globalAlpha=1; }
      if(E.tear>.01){
        const f=((t*.7)+(s>0?.4:0))%1; fx.globalAlpha=E.tear*(1-f); fx.fillStyle='#cfeeff';
        fx.fillRect(cx+s*w*.3-7, cy+h*.5+6+f*40, 14, 18); fx.globalAlpha=1;
      }
    });
    fx.restore(); faceTex.needsUpdate = true;
  }

  let time = 0, curExp = 'neutral', excitedAt = -Infinity, flashAt = -Infinity;
  let nextBlink = 3.1, lastFace = -Infinity, wasReduced = null;
  const changes = new Map();

  // One tween per property group. A new value starts from the currently displayed value.
  function tween(target, values, duration, ease = linear) {
    const start = Object.fromEntries(Object.keys(values).map(key => [key, target[key]]));
    changes.set(target, { start, values, at: time, duration, ease });
  }

  function setExpression(name) {
    if (!Object.hasOwn(EXP, name)) return false;
    const { e, p } = EXP[name];
    curExp = name;
    excitedAt = name === 'excited' ? time : -Infinity;
    tween(E, e, .5, back);
    tween(P, p, .7, out);
    return true;
  }

  function setLighting(name) {
    const theme = THEMES.find(([key]) => key === name);
    if (!theme) return false;
    const [, a, b, ia, tint] = theme;
    const channels = hex => { const { r, g, b } = new THREE.Color(hex); return { r, g, b }; };
    tween(T.ca, channels(a), 1.3, inOut);
    tween(T.cb, channels(b), 1.3, inOut);
    tween(T, { tint, ia }, 1.3);
    return true;
  }

  function setTint(hex) {
    if (typeof hex !== 'string' || !/^#[0-9a-f]{6}$/i.test(hex)) return false;
    const { r, g, b } = new THREE.Color(hex);
    tween(V.color, { r, g, b }, .6, out);
    return true;
  }

  function setGlow(value) {
    if (!Number.isFinite(value)) return false;
    tween(V, { glow: clamp(value, .3, 3) }, .3);
    return true;
  }

  const tmp = new THREE.Color(), bodyC = new THREE.Color(), hsl = {};

  function update(t, { gazeX = 0, gazeY = 0, reducedMotion = false } = {}) {
    const elapsed = Math.max(0, t - time);
    time = t;
    for (const [target, { start, values, at, duration, ease }] of changes) {
      const phase = reducedMotion ? 1 : clamp((t - at) / duration, 0, 1);
      for (const [key, value] of Object.entries(values)) target[key] = THREE.MathUtils.lerp(start[key], value, ease(phase));
      if (phase === 1) changes.delete(target);
    }
    if (reducedMotion) {
      gaze.x = gaze.y = E.blink = P.hop = V.flash = 0;
      excitedAt = flashAt = -Infinity;
      nextBlink = t + 3.1;
    } else {
      const follow = 1 - Math.exp(-5 * elapsed);
      gaze.x = THREE.MathUtils.lerp(gaze.x, clamp(gazeX, -1, 1), follow);
      gaze.y = THREE.MathUtils.lerp(gaze.y, clamp(gazeY, -1, 1), follow);
      const blinkAge = t - nextBlink;
      E.blink = blinkAge < 0 ? 0 : Math.max(0, 1 - Math.abs(blinkAge / .07 - 1));
      if (blinkAge >= .14) nextBlink = t + 1.8 + Math.random() * 3.2;
      const hopAge = t - excitedAt - .15;
      P.hop = hopAge >= 0 && hopAge < 1.32 ? .28 * (1 - (1 - Math.sin(Math.PI * (hopAge % .44) / .44)) ** 2) : 0;
      const flashAge = t - flashAt;
      V.flash = flashAge < .1 ? flashAge / .1 : (1 - clamp((flashAge - .1) / 1.3, 0, 1)) ** 3;
    }
    const pulse = reducedMotion ? 1 : V.pulse ? .4 + .6 * (.5 + .5 * Math.sin(t * 5)) : .95 + .05 * Math.sin(t * 2);
    const eff = V.glow * pulse + V.flash * 5;
    const stageTime = reducedMotion ? 0 : t;
    const by = 1.25 + P.hover + P.hop + Math.sin(stageTime * 1.6) * .07;
    bot.position.y = by;
    rig.rotation.set(P.tiltX, gaze.x * .22, 0);
    mitts.forEach((m, i) => {
      const s = m.userData.s, wave = !reducedMotion && curExp === 'excited' ? Math.sin(t * 9 + i * 2) * .12 : 0;
      m.position.set(s * (1.28 + .04 * Math.sin(stageTime * 1.3)), -.2 + P.arm * .8 + Math.sin(stageTime * 1.7) * .05 + wave, .22);
    });
    // the body is the indicator: colour, pulse and flash all land on the shell
    V.color.getHSL(hsl, THREE.SRGBColorSpace);
    bodyC.setHSL(hsl.h, hsl.s, Math.min(hsl.l,.5), THREE.SRGBColorSpace);
    const em = Math.min(.9, .04+.09*eff);
    tmp.copy(V.color).lerp(WHITE, Math.min(.8, Math.max(0,(eff-2)*.15)));
    ink.color.copy(bodyC); ink.emissive.copy(tmp).multiplyScalar(em);
    cream.color.set(0xf3efe6).lerp(bodyC,.4); cream.emissive.copy(tmp).multiplyScalar(em*.6);
    haloBig.material.color.copy(V.color); haloBig.material.opacity = Math.min(.6, .04+.06*eff); haloBig.scale.setScalar(4.4+.5*eff);
    under.material.color.copy(V.color); under.material.opacity = Math.min(.9,.12+.08*eff);
    const us = 2.8+.3*eff - (by-1.25)*.6; under.scale.set(us/3,us/3,1);
    blob.scale.setScalar(1-(by-1.25)*.3); blob.material.opacity = .28 - (by-1.25)*.12;

    lightA.intensity = T.ia; lightB.intensity = T.ia;
    poolA.material.color.copy(T.ca); poolB.material.color.copy(T.cb);
    poolA.material.opacity = poolB.material.opacity = T.tint*.45;

    if (reducedMotion || wasReduced !== reducedMotion || t - lastFace >= 1 / 30) {
      drawFace(stageTime);
      lastFace = t;
    }
    wasReduced = reducedMotion;
  }

  function dispose() {
    root.removeFromParent(); environment.removeFromParent();
    const materials = new Set();
    root.traverse(object => {
      object.geometry?.dispose();
      if (object.material) materials.add(object.material);
    });
    for (const material of materials) material.dispose();
    RT.dispose(); faceTex.dispose();
    changes.clear();
  }

  return {
    root, environment, update, setExpression, setLighting, setTint, setGlow,
    setPulse: enabled => { V.pulse = Boolean(enabled); },
    flash: () => { flashAt = time; },
    dispose,
  };
}
