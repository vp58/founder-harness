export const theme={
 name:"Dog Town", one:"dog", many:"dogs", group:"pack", tint:"Coat",
 icon:'<svg viewBox="0 0 32 32" fill="currentColor"><ellipse cx="5" cy="13" rx="3" ry="5"/><ellipse cx="12" cy="7" rx="3" ry="5"/><ellipse cx="21" cy="7" rx="3" ry="5"/><ellipse cx="28" cy="14" rx="3" ry="5"/><path d="M6 24Q16 3 26 24Q28 32 16 28Q4 32 6 24"/></svg>',
 places:["Working Dogs","Nap Mats","Dog Park","Late for Dinner","The Vet","Your House","Guard Dogs","Kennel"],
 story:"Every AI agent, scheduled job and bot is one dog here. A dog that is working right now stands on its own platform on the show stage at the front of town, with the task name wrapped around the pillar. Coat colour is the part of the business a dog works for. Hover over any other dog for its name, and tap one to read what it is, what it is doing and when it acts next. Drag to move around, scroll or pinch to zoom."
};
export function build(kit){
const {THREE,RoundedBoxGeometry,mergeGeometries,D,homeRow:kennelRow,K,scene,renderer,rnd,LOD,M,mat,put,box,cyl,sph,cap,US,flat,tex,speck,tm,slab,worldUV,rr,inst,block,blocked,hooked,vsT,sign,printOn,napPos,parkObs,flags,clockHands,smoke,addExtra,colOf,P,floorKey,plate,hash,title}=kit;
const T = {
  grass: tex(256, (g, S) => { g.fillStyle = "#6fa95a"; g.fillRect(0, 0, S, S); speck(g, S, 240, ["#67a153", "#7ab564", "#649d50", "#82bb6c"], 3, 11, .45); g.lineCap = "round"; g.lineWidth = 2; g.globalAlpha = .55; for (let i = 0; i < 700; i++) { const x = rnd() * S, y = rnd() * S; g.strokeStyle = ["#5a964a", "#8ac474", "#629f50"][i % 3]; g.beginPath(); g.moveTo(x, y); g.lineTo(x + (rnd() - .5) * 5, y - 4 - rnd() * 6); g.stroke(); } g.globalAlpha = 1; }),
  lawn: tex(256, (g, S) => { for (let i = 0; i < 2; i++) { g.fillStyle = i ? "#5f9f4d" : "#6cae59"; g.fillRect(i * S / 2, 0, S / 2, S); } speck(g, S, 220, ["#5a9848", "#76b562"], 2, 7, .4); }),
  path: tex(256, (g, S) => { g.fillStyle = "#dccb9f"; g.fillRect(0, 0, S, S); speck(g, S, 520, ["#cfbc8c", "#e6d8b0", "#c5b07f", "#eadfbe"], 1.5, 5, .7); speck(g, S, 70, ["#b9a47a"], 1, 2.2, .8); }),
  tile: tex(256, (g, S) => { g.fillStyle = "#e4d8be"; g.fillRect(0, 0, S, S); speck(g, S, 300, ["#dccfb3", "#ebe1ca"], 3, 12, .5); g.strokeStyle = "#c4b594"; g.lineWidth = 3; for (let i = 0; i <= 2; i++) { g.beginPath(); g.moveTo(i * S / 2, 0); g.lineTo(i * S / 2, S); g.moveTo(0, i * S / 2); g.lineTo(S, i * S / 2); g.stroke(); } }),
  plank: tex(256, (g, S) => { for (let i = 0; i < 6; i++) { g.fillStyle = ["#f3f0e8", "#fcfaf5", "#eeeae0"][i % 3]; g.fillRect(i * S / 6, 0, S / 6 + 1, S); } g.strokeStyle = "#cbc3b2"; g.lineWidth = 2.5; for (let i = 0; i <= 6; i++) { g.beginPath(); g.moveTo(i * S / 6, 0); g.lineTo(i * S / 6, S); g.stroke(); } }, 1.5, 1),
  shingle: tex(256, (g, S) => { g.fillStyle = "#ffffff"; g.fillRect(0, 0, S, S); const rows = 6, n = 6, rh = S / rows, rw = S / n; g.lineWidth = 2; g.strokeStyle = "#9c9c9c"; for (let r = rows - 1; r >= -1; r--) for (let i = -1; i <= n; i++) { const x = i * rw + (r % 2 ? rw / 2 : 0), y = r * rh; g.fillStyle = ["#f4f4f4", "#e0e0e0", "#ffffff", "#d6d6d6"][(i * 7 + r * 3 + 40) % 4]; g.beginPath(); g.moveTo(x, y); g.lineTo(x + rw, y); g.lineTo(x + rw, y + rh * .55); g.arc(x + rw / 2, y + rh * .55, rw / 2, 0, Math.PI); g.closePath(); g.fill(); g.stroke(); } }, 3, 3),
  clock: tex(128, (g, S) => { g.fillStyle = "#fffdf4"; g.beginPath(); g.arc(S / 2, S / 2, S / 2, 0, 7); g.fill(); g.strokeStyle = "#3b2a1c"; g.lineWidth = 6; g.beginPath(); g.arc(S / 2, S / 2, S / 2 - 4, 0, 7); g.stroke(); g.lineWidth = 5; for (let i = 0; i < 12; i++) { const a = i / 12 * 6.283; g.beginPath(); g.moveTo(S / 2 + Math.cos(a) * 44, S / 2 + Math.sin(a) * 44); g.lineTo(S / 2 + Math.cos(a) * 54, S / 2 + Math.sin(a) * 54); g.stroke(); } }),
};
T.shingle.center.set(.5, .5); T.shingle.rotation = Math.PI / 2;
// ground: textured grass with soft light and dark patches, and low hills on the horizon
{ const geo = new THREE.PlaneGeometry(300, 300, 72, 72), p = geo.attributes.position, col = new Float32Array(p.count * 3);
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), n = Math.sin(x * .11 + 1.3) * Math.cos(y * .13) * .5 + Math.sin(x * .031 - y * .047) * .5, k = .95 + n * .09 - Math.max(0, Math.hypot(x, y) - 45) * .0018; col[i * 3] = k * .97; col[i * 3 + 1] = k; col[i * 3 + 2] = k * .93; }
  geo.setAttribute("color", new THREE.BufferAttribute(col, 3)); worldUV(geo, 0, 0, 7.5); flat(geo, hooked(kit.surface({ map: T.grass, vertexColors: true, roughness: 1 }), "ground", sh => { sh.fragmentShader = sh.fragmentShader.replace("#include <color_fragment>", "#include <color_fragment>\n\tfloat gA = fbm( dtW.xz * .085 ), gB = vn( dtW.xz * .37 + 3.1 ); diffuseColor.rgb *= mix( vec3( .84, .92, .86 ), vec3( 1.1, 1.07, .9 ), smoothstep( .25, .75, gA ) ) * ( .93 + gB * .14 );"); }), 0, 0, 0); }
{ const hillG = new THREE.SphereGeometry(1, 16, 8, 0, 6.3, 0, 1.58); for (let i = 0; i < 28; i++) { const a = i / 28 * 6.283 + rnd() * .2, r = 96 + rnd() * 44, s = 16 + rnd() * 18, h = put(hillG, [0x639f51, 0x5a964b, 0x6ba758][i % 3], Math.cos(a) * r, -1, Math.sin(a) * r); h.scale.set(s, s * (.2 + rnd() * .16), s); h.castShadow = false; } }
const pathM = tm(T.path), kerbM = mat(0xcab88d); let pathY = .024;
const path = (x, z, w, d) => { slab(w + .56, d + .56, 1, kerbM, x, .012, z); slab(w, d, .75, pathM, x, pathY += .002, z, 5); block(x, z, w, d, .5); };
path(0, -1.5, 4, 59); path(0, -4, 94, 4); path(0, 14, 74, 3); path(-13.6, 20, 3, 18); path(0, 29.6, 44, 2.6); path(0, 36.6, 4, 12.2);
const padG = new THREE.CircleGeometry(.24, 14), toeG = new THREE.CircleGeometry(.1, 10);
function paw(x, z, ang, s = 1, c = 0xbfa678) { const g = new THREE.Group(), m = mat(c); g.scale.setScalar(s); const p = new THREE.Mesh(padG, m); p.scale.set(1.15, .9, 1); g.add(p); [[-.27, .2], [-.1, .37], [.1, .37], [.27, .2]].forEach(([tx, ty]) => { const t = new THREE.Mesh(toeG, m); t.position.set(tx, ty, 0); g.add(t); }); g.rotation.set(-Math.PI / 2, 0, ang); g.position.set(x, s > 1 ? .058 : .05, z); g.traverse(o => o.receiveShadow = true); scene.add(g); }
for (let i = 0, z = 27; z > -1; z -= 1.9, i++) paw(i % 2 ? .6 : -.6, z, 0);
for (let i = 0, x = -30; x < 31; x += 1.9, i++) if (Math.abs(x) > 3.6) paw(x, -4 + (i % 2 ? .6 : -.6), -Math.PI / 2);
for (let i = 0, x = -26; x < 27; x += 1.9, i++) if (Math.abs(x) > 2.6) paw(x, 14 + (i % 2 ? .45 : -.45), Math.PI / 2);
// lamps and fire hydrants
const lamps = [];
function lamp(x, z) { put(cyl(.09, .13, 3, 10), 0x2c3340, x, 1.5, z); put(cyl(.22, .22, .08, 12), 0x2c3340, x, 3.03, z); const b = put(new THREE.SphereGeometry(.3, 16, 12), kit.surface({ color: 0xfff6d8, emissive: 0xffc860, emissiveIntensity: .25, roughness: .3 }), x, 3.34, z); b.castShadow = false; put(new THREE.ConeGeometry(.3, .24, 12), 0x2c3340, x, 3.72, z); const l = new THREE.PointLight(0xffc870, 0, 14, 1.6); l.position.set(x, 3.2, z); scene.add(l); lamps.push([b, l]); block(x, z, .3, .3, .3); }
[[2.7, 18.4], [-2.6, 25], [-9.9, 13.5], [13.9, 13.5]].forEach(([x, z]) => lamp(x, z));
[-32, -16, 16, 32].forEach(x => lamp(x, -6.4));
function hydrant(x, z, s = 1) { const r = 0xe4472b, dk = 0xb5361f, g = new THREE.Group(); g.position.set(x, 0, z); g.scale.setScalar(s); scene.add(g); put(cyl(.3, .32, .1), dk, 0, .05, 0, g); put(cyl(.2, .24, .8), r, 0, .5, 0, g); put(sph(.2), r, 0, .9, 0, g); put(cyl(.07, .07, .14), dk, 0, 1.13, 0, g); put(cyl(.08, .08, .64), r, 0, .62, 0, g).rotation.z = Math.PI / 2; put(cyl(.1, .1, .12), dk, 0, .62, .22, g).rotation.x = Math.PI / 2; block(x, z, .6 * s, .6 * s, .3); return g; }
[[-5.2, -1.3], [2.9, 16.6], [-10.2, 15.9], [14.6, -1.6], [-13.6, -6.6], [9.4, -6.6], [-2.8, 27]].forEach(([x, z]) => hydrant(x, z));
// shared dog-town props
function bone(len, r, c, parent = scene) { const g = new THREE.Group(), m = mat(c); const sh = new THREE.Mesh(cyl(r, r, len, 12), m); sh.rotation.z = Math.PI / 2; g.add(sh); for (const sx of [-1, 1]) for (const sy of [-1, 1]) { const k = new THREE.Mesh(sph(r * 1.55), m); k.position.set(sx * len / 2, sy * r * .95, 0); g.add(k); } g.traverse(o => o.castShadow = true); parent.add(g); return g; }
const waterM = hooked(kit.surface({ color: 0x2f9fdc, roughness: .06, metalness: 0 }), "water", sh => { sh.fragmentShader = sh.fragmentShader
  .replace("#include <color_fragment>", "#include <color_fragment>\n\tvec2 wq = dtW.xz * 1.5; float w1 = fbm( wq + uT * vec2( .22, .1 ) ), w2 = fbm( wq * 1.6 - uT * vec2( .16, .2 ) + 4. ); float wc = 1. - smoothstep( 0., .06, abs( w1 - w2 ) ); diffuseColor.rgb = mix( diffuseColor.rgb * ( .8 + w1 * .4 ), vec3( .8, .97, 1. ), wc * .5 );")
  .replace("#include <normal_fragment_maps>", "#include <normal_fragment_maps>\n\tnormal = normalize( normal + vec3( w1 - .5, w2 - .5, 0. ) * .55 );"); }), ripples = [];
function ripple(x, y, z, R) { for (let i = 0; i < 3; i++) { const m = flat(new THREE.RingGeometry(.9, 1, 36), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: .5, depthWrite: false }), x, y, z); m.receiveShadow = false; m.userData = { noAO: true, i, R }; ripples.push(m); } }
function bowl(x, z, R, c, fill, water) { put(cyl(R * .8, R, R * .42, 32), c, x, R * .21, z); put(new THREE.TorusGeometry(R * .8, R * .05, 8, 32), c, x, R * .42, z).rotation.x = Math.PI / 2; flat(new THREE.CircleGeometry(R * .7, 32), water ? waterM : M(fill, .9), x, R * .425, z); if (water && R > 1) ripple(x, R * .44, z, R * .62); block(x, z, R * 2, R * 2, .3); }
const pickets = [], _q = new THREE.Quaternion(), _one = new THREE.Vector3(1, 1, 1), UP = new THREE.Vector3(0, 1, 0), railG = new THREE.BoxGeometry(1, .09, .13);
function fence(x0, z0, x1, z1, c) {
  const dx = x1 - x0, dz = z1 - z0, len = Math.hypot(dx, dz), n = Math.max(1, Math.round(len / .62)), th = Math.atan2(-dz, dx);
  _q.setFromAxisAngle(UP, th);
  for (let i = 0; i <= n; i++) pickets.push(new THREE.Matrix4().compose(new THREE.Vector3(x0 + dx * i / n, 0, z0 + dz * i / n), _q, _one));
  for (const y of [.32, .78]) { const r = put(railG, c, (x0 + x1) / 2, y, (z0 + z1) / 2); r.scale.x = len; r.rotation.y = th; }
}
// houses: board walls on a stone base, a shingle roof with a ridge, and a doorway that glows at night
const roofMats = {}, wallMats = {}, roofMat = c => roofMats[c] ??= kit.surface({ color: c, map: T.shingle, roughness: .85 }), wallMat = c => wallMats[c] ??= kit.surface({ color: c, map: T.plank, roughness: .9 });
const doorMat = kit.surface({ color: 0x2e2016, emissive: 0xffb45a, emissiveIntensity: 0, roughness: .9 }), glassMat = kit.surface({ color: 0x9fd3ff, emissive: 0xffd27a, emissiveIntensity: 0, roughness: .08 });
function gableRoof(x, y, z, w, d, rh, c, ov = .55) {
  const g = new THREE.Group(); g.position.set(x, y, z); scene.add(g);
  const ang = Math.atan2(rh, w / 2), a = w / 2 + ov, sl = a / Math.cos(ang), D2 = d + ov * 1.7, geo = new THREE.BoxGeometry(sl, .2, D2);
  for (const sx of [1, -1]) { const h = new THREE.Group(); h.scale.x = sx; g.add(h); const s = new THREE.Mesh(geo, roofMat(c)); s.position.set(a / 2, rh - Math.tan(ang) * a / 2 + .07, 0); s.rotation.z = -ang; s.castShadow = s.receiveShadow = true; h.add(s); }
  const rc = new THREE.Mesh(cyl(.14, .14, D2 + .12, 10), mat(new THREE.Color(c).multiplyScalar(.72).getHex())); rc.rotation.x = Math.PI / 2; rc.position.y = rh + .15; rc.castShadow = true; g.add(rc);
  return g;
}
function attic(x, y, z, w, d, rh, c) { const s = new THREE.Shape(); s.moveTo(-w / 2, 0); s.lineTo(w / 2, 0); s.lineTo(0, rh); s.closePath(); const m = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false }), mat(c)); m.position.set(x, y, z - d / 2); m.castShadow = m.receiveShadow = true; scene.add(m); }
function doghouse(x, z, w, h, d, roofC, wallC = 0xfff4dc) {
  box(w + .5, .3, d + .5, 0xb8b0a2, x, .15, z, .08);
  put(new RoundedBoxGeometry(w, h, d, 2, .1), wallMat(wallC), x, h / 2 + .2, z);
  const rh = w * .42, H = h + .2, fz = z + d / 2; attic(x, H - .03, z, w - .06, d - .06, rh, wallC); gableRoof(x, H - .05, z, w, d, rh, roofC);
  const dw = w * .36, dh = h * .42;
  put(new THREE.PlaneGeometry(dw, dh), doorMat, x, .2 + dh / 2, fz + .02); put(new THREE.CircleGeometry(dw / 2, 28, 0, Math.PI), doorMat, x, .2 + dh, fz + .02);
  put(new THREE.TorusGeometry(dw / 2 + .08, .09, 8, 24, Math.PI), 0xfffaf0, x, .2 + dh, fz + .03); for (const sx of [-1, 1]) box(.18, dh, .18, 0xfffaf0, x + sx * (dw / 2 + .08), .2 + dh / 2, fz + .03, .05);
  slab(dw + .9, 1, .3, mat(new THREE.Color(roofC).lerp(new THREE.Color(0xffffff), .35).getHex()), x, .045, fz + .75);
  return H + rh;
}
function win(x, y, z, w, h, sh) {
  box(w + .24, h + .24, .1, 0xfffaf0, x, y, z + .02, .04); put(new THREE.PlaneGeometry(w, h), glassMat, x, y, z + .08).castShadow = false; box(.07, h, .04, 0xfffaf0, x, y, z + .09, .01); box(w, .07, .04, 0xfffaf0, x, y, z + .09, .01);
  if (sh) for (const sx of [-1, 1]) box(w * .42, h + .18, .08, sh, x + sx * (w / 2 + w * .21 + .15), y, z + .03, .03);
  box(w + .34, .22, .32, 0x8a5a32, x, y - h / 2 - .22, z + .17, .05); [-1, 0, 1].forEach(i => put(sph(.13), [0xff7a9c, 0xffd34f, 0xffffff][i + 1], x + i * w * .3, y - h / 2 - .05, z + .19));
}
const checker = () => tex(64, (g, S) => { g.fillStyle = "#f6f9fb"; g.fillRect(0, 0, S, S); g.fillStyle = "#cfe6ee"; g.fillRect(0, 0, S / 2, S / 2); g.fillRect(S / 2, S / 2, S / 2, S / 2); });
// buildings: fenced yards with a big doghouse at the back, plus the vet, your house, the park, the dinner clock and the nap mats
const stageLampM = kit.surface({ color: 0xfff6d8, emissive: 0xffc860, emissiveIntensity: .5, roughness: .4 });
const bushSpots = [], yardM = tm(T.tile), yardKerb = mat(0xd6c8a8);
function pot(x, z, s = 1) { put(cyl(.34 * s, .26 * s, .5 * s, 14), 0xc7754a, x, .25 * s, z); const b = put(US, 0x4fa244, x, .78 * s, z); b.scale.set(.42 * s, .46 * s, .42 * s); }
function bench(x, z, ry = 0) { const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = ry; scene.add(g); put(new RoundedBoxGeometry(1.9, .1, .55, 2, .04), 0xa9764a, 0, .5, 0, g); put(new RoundedBoxGeometry(1.9, .5, .1, 2, .04), 0xa9764a, 0, .85, -.25, g); for (const sx of [-1, 1]) put(new RoundedBoxGeometry(.1, .5, .5, 1, .03), 0x3a3f4a, sx * .8, .25, 0, g); }
function plank(parent,txt,x,y,z,w,h,col){
 put(new RoundedBoxGeometry(w,h,.24,2,.08),col,x,y,z,parent);
 printOn(parent,txt,w*.91,h*.88,x,y,z+.132,"#fff7dc");
 for(const side of [-1,1])put(sph(.05),0xffd995,x+side*(w*.5-.17),y,z+.13,parent);
}
function gate(parent,txt,x,z,w,h,col){
 for(const side of [-1,1]){
   put(new RoundedBoxGeometry(.23,h+.56,.28,2,.04),0x71462c,x+side*(w/2-.36),(h+.56)/2,z,parent);
   put(sph(.18),0xf3cd86,x+side*(w/2-.36),h+.56,z,parent);
 }
 plank(parent,txt,x,h,z+.17,w,1.05,col);
}
function kennelMark(k,z,w,h,front){
 const name=z.label||z.name;
 const full=z.label?z.label+" Kennel":z.name;
 const x=z.x,H=h+.2,crest=H+w*.154;
 const color=z.ink??0x28684e;

 {
  const r=w*.139;
  const disk=put(cyl(r+.09,r+.09,.14,48),color,x,crest,front+.13);disk.rotation.x=Math.PI/2;
  printOn(scene,k==="ops"?"K9":z.mark||(k==="ops"?"K9":name[0]),2*r,2*r,x,crest,front+.21,"#293645",1,0,k,"#fffaf0");
 }
 gate(scene,full,x,z.z+z.d/2-.15,7.2,1.12,color);
}
function building(k) {
  const z = D[k], x0 = z.x - z.w / 2, x1 = z.x + z.w / 2, z0 = z.z - z.d / 2, z1 = z.z + z.d / 2; block(z.x, z.z, z.w, z.d, 1);
  if (k === "jobs") {
    // the show stage, a block of its own in front of the town: a paved square with a strip of open grass between it and the town gate.
    // It stays empty until a dog starts working: then that dog gets a platform here.
    { const PW = z.w + 9, PD = z.d + 9, pz0 = z.z - PD / 2, pz1 = z.z + PD / 2, px0 = z.x - PW / 2, px1 = z.x + PW / 2;
      slab(PW + .9, PD + .9, 2.2, kerbM, z.x, .004, z.z); slab(PW, PD, 1.8, pathM, z.x, .008, z.z, 5); block(z.x, z.z, PW, PD, 1.2);
      // flag poles at the four corners, pennants in the business colours
      const FC = [...kit.colors];
      [[px0 + .9, pz0 + .9], [px1 - .9, pz0 + .9], [px0 + .9, pz1 - .9], [px1 - .9, pz1 - .9]].forEach(([fx, fz], i) => { put(cyl(.09, .12, 6.4, 10), 0xfffaf0, fx, 3.2, fz); put(sph(.17), 0xffd34f, fx, 6.45, fz);
        const fl = box(1.5, .9, .05, FC[i * 2 % FC.length], fx + .8, 5.7, fz, .03); fl.castShadow = false; flags.push(fl); put(cyl(.42, .52, .3, 14), 0xb8b0a2, fx, .15, fz); });
      // low hedges along the town side, with a gap for the path from the gate
      for (const [a, b] of [[px0 + 2.2, z.x - 3.6], [z.x + 3.6, px1 - 2.2]]) { const hl = b - a, h = box(hl, .9, .9, 0x3f8f3a, (a + b) / 2, .45, pz0 + .2, .4); h.castShadow = true; }
      for (const sx of [-1, 1]) for (let i = 0; i < 4; i++) bench(z.x + sx * (8 + i * 6.2), pz1 - 1.2, Math.PI); }
    // a show green: mown lawn inside a white line, like the ring at a dog show
    slab(z.w + 1.3, z.d + 1.3, 3, mat(0xfffaf0), z.x, .014, z.z); slab(z.w, z.d, 2.4, tm(T.lawn), z.x, .034, z.z, 3);
    paw(z.x, z.z + .6, 0, 4.2, 0x86cf6c);
    fence(x0, z0, z.x - 3, z0, z.c); fence(z.x + 3, z0, x1, z0, z.c); fence(x0, z0, x0, z.z - 1, z.c); fence(x1, z0, x1, z.z - 1, z.c);
    for (const sx of [-1, 1]) { const tx = z.x + sx * (z.w / 2 + .15), tz = z0 - .15; put(cyl(.11, .16, 5.4, 10), 0x2c3340, tx, 2.7, tz); box(2.1, .16, .16, 0x2c3340, tx, 5.3, tz, .05);
      for (const i of [-1, 0, 1]) { put(cyl(.2, .26, .3, 12), 0x2c3340, tx + i * .7, 5.08, tz); const b = put(sph(.2), stageLampM, tx + i * .7, 4.9, tz); b.castShadow = false; }
      pot(z.x + sx * (z.w / 2 - .4), z1 + 1.3, 1.15); block(tx, tz, 1, 1, .3); }
    sign(z.name, z.sub, z.c, x0 - 2.4, 3, z.z, true);
  }
  if (kennelRow.includes(k)) {
    slab(z.w + .7, z.d + .7, 1.1, yardKerb, z.x, .014, z.z); slab(z.w, z.d, .8, yardM, z.x, .034, z.z, 2.6);
    const hw = 6, hh = 3.2;
    fence(x0, z0, x0, z1, z.c); fence(x1, z0, x1, z1, z.c); fence(x0, z0, z.x - hw / 2 - .6, z0, z.c); fence(z.x + hw / 2 + .6, z0, x1, z0, z.c);
    const top = doghouse(z.x, z0 - 1.3, hw, hh, 3, z.c); block(z.x, z0 - 1.3, hw + 1.4, 4.4, .4);
    kennelMark(k,z,hw,hh,z0+.2);
    // yard dressing: a paw crest on the floor, dinner and water bowls, a bone pile and a ball
    paw(z.x, z.z + .8, 0, Math.min(z.w, z.d) * .3, new THREE.Color(z.c).lerp(new THREE.Color(0xf0e7d3), .6).getHex());
    bowl(x1 - 2.65, z1 - 1, .46, z.c, 0x7a4a26, false); bowl(x1 - 3.85, z1 - 1, .46, 0xdfe5ea, 0, true);
    [[0, 0, .3], [.5, .25, 1.4], [.15, .5, 2.4]].forEach(([dx, dz, r]) => { const bn = bone(.6, .08, 0xfff6e2); bn.position.set(x0 + 2.5 + dx, .14, z1 - 1.3 + dz); bn.rotation.y = r; });
    put(sph(.2), 0xd6f03c, x0 + 3.8, .22, z1 - .8);
    bushSpots.push([z.x - hw / 2 - 1.2, z0 - 1, 1.05], [z.x + hw / 2 + 1.2, z0 - 1, .9], [x0 - .9, z1 + .3, .8]);
    sign(z.name, z.sub, z.c, z.x, top + .9, z0 - 1.3);
  }
  if (k === "clinic") {
    slab(z.w + .5, z.d + .5, .5, mat(0xcfd8dc), z.x, .014, z.z); slab(z.w, z.d, .3, kit.surface({ map: checker(), roughness: .45 }), z.x, .034, z.z, 2);
    const wh = 3.4, lo = 1.1, wc = 0xffffff;
    box(z.w, wh, .4, wc, z.x, wh / 2, z0, .1); box(.4, lo, z.d, wc, x0, lo / 2, z.z, .1); box(.4, lo, z.d, wc, x1, lo / 2, z.z, .1);
    box(z.w + .6, .35, .7, z.c, z.x, wh, z0, .1); box(.6, .22, z.d + .4, z.c, x0, lo, z.z, .08); box(.6, .22, z.d + .4, z.c, x1, lo, z.z, .08);
    put(cyl(1.25, 1.25, .2, 32), 0xffffff, z.x, 4.7, z0 + .1).rotation.x = Math.PI / 2;
    box(1.6, .46, .3, 0xff5a5a, z.x, 4.7, z0 + .2, .05); box(.46, 1.6, .3, 0xff5a5a, z.x, 4.7, z0 + .2, .05);
    box(2.8, 1.6, .12, 0x1f3a52, z.x - 2.6, 2.1, z0 + .28, .05); bone(1.4, .13, 0xdff3ff).position.set(z.x - 2.6, 2.1, z0 + .42);
    box(1.6, 1.9, .7, 0xdff0ea, x1 - 1.5, .95, z0 + .6, .06); box(1.7, .12, .8, z.c, x1 - 1.5, 1.95, z0 + .6, .04);
    put(cyl(.26, .26, .5, 16), kit.surface({ color: 0xbfe6ff, transparent: true, opacity: .6, roughness: .1 }), x1 - 1.5, 2.26, z0 + .6); put(cyl(.28, .28, .08, 16), 0xe4472b, x1 - 1.5, 2.55, z0 + .6);
    box(1.6, .12, 1.2, 0x9aa4ad, x1 - 1.6, .09, z1 - 1.3, .04);
    pot(x0 + .1, z1 + .9); pot(x1 - .1, z1 + .9);
    sign(z.name, z.sub, z.c, z.x, 6.4, z0);
  }
  if (k === "hq") {
    const h = 3.6, H = h + .2, rh = 2.2, wc = 0xfff1d6, fz = z1;
    box(z.w + .6, .3, z.d + .6, 0xb8b0a2, z.x, .15, z.z, .08); put(new RoundedBoxGeometry(z.w, h, z.d, 2, .1), wallMat(wc), z.x, h / 2 + .2, z.z);
    attic(z.x, H - .03, z.z, z.w - .06, z.d - .06, rh, wc); gableRoof(z.x, H - .05, z.z, z.w, z.d, rh, 0xd9a52b, .7);
    box(1.5, 2.3, .1, 0xfffaf0, z.x, 1.35, fz + .02, .04); box(1.2, 2.05, .1, 0x9a6238, z.x, 1.3, fz + .06, .04); put(sph(.07), 0xffd34f, z.x + .42, 1.3, fz + .13);
    put(new THREE.PlaneGeometry(.52, .56), doorMat, z.x, .62, fz + .125); box(.62, .08, .06, 0x6a4326, z.x, .93, fz + .13, .02);
    win(z.x - 2, 2.3, fz, 1.05, 1.15, 0x4f8fc9); win(z.x + 2, 2.3, fz, 1.05, 1.15, 0x4f8fc9);
    put(new THREE.TorusGeometry(.42, .08, 8, 24), 0xfffaf0, z.x, H + .85, fz + .01); put(new THREE.CircleGeometry(.42, 24), glassMat, z.x, H + .85, fz).castShadow = false;
    slab(2.2, 1.1, .3, mat(0xe4472b), z.x, .05, fz + .75); box(2.4, .16, .7, 0xb8b0a2, z.x, .08, fz + .32, .05);
    box(.8, 1.9, .8, 0xb5553c, z.x + 1.8, H + 1.25, z.z - .6, .06); box(1, .2, 1, 0x8a3f2c, z.x + 1.8, H + 2.25, z.z - .6, .05);
    for (let i = 0; i < 6; i++) { const m = put(US, kit.surface({ color: 0xffffff, transparent: true, opacity: .5, roughness: 1, depthWrite: false }), z.x + 1.8, H + 2.5, z.z - .6); m.castShadow = m.receiveShadow = false; m.userData = { noAO: true, i, x: z.x + 1.8, y: H + 2.4, z: z.z - .6 }; smoke.push(m); }
    box(.1, 1.1, .1, 0x7a5532, x1 + .8, .55, z1 + .4, .03); box(.5, .32, .34, 0xe4472b, x1 + .8, 1.2, z1 + .4, .08);
    pot(z.x - 1.25, fz + .5, .8); pot(z.x + 1.25, fz + .5, .8); block(z.x, z.z, z.w + 1.5, z.d + 3.5, .3);
    sign(z.name, z.sub, z.c, z.x, 7.5, z.z);
  }
  if (k === "park") {
    // a big park with the two town paths running through it: play area in the north half, digging pit and picnic lawn in the south
    const cz = z0 + 6.5, pz = 14, ob = (x, zz, r) => parkObs.push([x, zz, r]);
    slab(z.w + .5, z.d + .5, 1.6, mat(0x569943), z.x, .014, z.z); slab(z.w, z.d, 1.3, tm(T.lawn), z.x, .034, z.z, 3);
    slab(4.5, z.d - .3, .2, kerbM, 0, .038, z.z); slab(z.w - .3, 3.5, .2, kerbM, z.x, .039, pz); slab(4, z.d, .1, pathM, 0, .042, z.z, 5); slab(z.w, 3, .1, pathM, z.x, .044, pz, 5);
    for (const zz of [z0, z1]) { fence(x0, zz, -2.6, zz, z.c); fence(2.6, zz, x1, zz, z.c); }
    for (const xx of [x0, x1]) { fence(xx, z0, xx, pz - 2.1, z.c); fence(xx, pz + 2.1, xx, z1, z.c); }
    bowl(10.2, 9.9, 1.7, 0xe4472b, 0, true); ob(10.2, 9.9, 2.3);
    // agility course: two hoops, a tunnel and a see-saw
    [[-6.6, 8.4, 0x3fa7ff], [-4.3, 9.7, 0xffd34f]].forEach(([x, zz, c]) => { const t = put(new THREE.TorusGeometry(.75, .09, 10, 32), c, x, 1.25, zz); t.rotation.y = .5; put(cyl(.06, .06, .5), 0xffffff, x, .25, zz); ob(x, zz, .95); });
    const tg = new THREE.Group(); tg.position.set(6.2, 0, 3.4); tg.rotation.y = .5; scene.add(tg); put(new THREE.CylinderGeometry(.75, .75, 2.8, 24, 1, true, 0, Math.PI), kit.surface({ color: 0xff6fa8, side: 2, roughness: .7 }), 0, 0, 0, tg).rotation.z = Math.PI / 2; ob(6.2, 3.4, 1.7);
    const saw = box(2.8, .1, .6, 0xf2b84b, 5.6, .45, 10.3, .04); saw.rotation.z = .18; put(cyl(.2, .26, .4, 3), 0x7a5532, 5.6, .2, 10.3).rotation.y = Math.PI / 2; ob(5.6, 10.3, 1.5);
    [[-6, 11.2], [-.2, 8.6], [7.6, 11.6], [11.6, 5.8], [3.2, 11.9], [-3.2, 4.2], [-7.4, 17.4], [4.4, 25.6], [10.6, 20.2], [-3.4, 21.6]].forEach(([x, zz]) => put(sph(.16), 0xd6f03c, x, .2, zz));
    // digging pit, shaped like a bone, with a couple of finds
    const sand = mat(0xead8a6); slab(4.8, 2.2, .9, sand, 7.4, .046, 21.2); for (const sx of [-1, 1]) for (const sz of [-1, 1]) flat(new THREE.CircleGeometry(1.2, 28), sand, 7.4 + sx * 2.3, .047, 21.2 + sz * .85);
    const b1 = bone(.9, .1, 0xfff6e2); b1.position.set(6.5, .1, 21.6); b1.rotation.set(0, .6, .3); const b2 = bone(.7, .08, 0xfff6e2); b2.position.set(8.7, .08, 20.7); b2.rotation.y = -.9;
    const md = put(US, sand, 8.2, .04, 21.9); md.scale.set(.62, .26, .5);
    hydrant(-5.6, 18.4, 1.25); ob(-5.6, 18.4, .8);
    // picnic rug
    slab(3.4, 2.6, .25, mat(0xe4472b), -5.4, .046, 23.4); slab(2.8, 2, .2, mat(0xfff6e2), -5.4, .048, 23.4); slab(2.8, .5, .1, mat(0xe4472b), -5.4, .05, 23.4); slab(.5, 2, .1, mat(0xe4472b), -5.4, .051, 23.4);
    bench(11.9, 23.6, -Math.PI / 2); ob(11.9, 23.6, 1.2); bench(x0 - 1.1, cz - 2, Math.PI / 2);
    [[2.7, 18.4], [-2.6, 25]].forEach(([x, zz]) => ob(x, zz, .6)); [[-8.3, 11.6], [12.3, 11.8], [-7.7, 25.7], [11.4, 17.3]].forEach(([x, zz]) => ob(x, zz, 1.15));
    bushSpots.push([x0 - .8, z0 - .7, .9], [x1 + 1.6, z0 + 1.2, 1]);
    sign(z.name, z.sub, z.c, x0 - .4, 2.6, pz);
  }
  if (k === "off") {
    slab(z.w+.5,z.d+.5,1,mat(0xbfa97d),z.x,.014,z.z);
    slab(z.w,z.d,.8,mat(0xcdb98f),z.x,.034,z.z);
    for(let i=0;i<15;i++){
      const m=napPos(i), mc=[0x7fa7d9,0xe58f7b,0x8fc48a][i%3];
      slab(2.9,2.6,.5,mat(mc),m.x,.05,m.z);
      slab(2.4,2,.35,mat(new THREE.Color(mc).lerp(new THREE.Color(0xffffff),.3).getHex()),m.x,.058,m.z);
    }
    gate(scene,"Nap Mats",z.x-3.5,z1,8,1.5,0x784425);
    sign(z.name,z.sub,z.c,z.x,2.6,z0-.4);
  }
  if (k === "clock") {
    slab(z.w + .5, z.d + .5, 1, mat(0xbfa97d), z.x, .014, z.z); slab(z.w, z.d, .8, mat(0xcdb98f), z.x, .034, z.z);
    const tx = x0 + 5.2, tz = z0 - .8, th = 6.6;
    plank(scene,"Overdue",tx,th-3.4,tz+1.28,6.2,1.48,0x784425);
    box(2.6, .4, 2.6, 0x9d8a66, tx, .2, tz, .08); box(2.2, th, 2.2, 0xbda67c, tx, th / 2, tz, .1); box(2.5, .25, 2.5, 0x9d8a66, tx, th, tz, .08);
    const cone = put(new THREE.ConeGeometry(1.95, 1.5, 4), roofMat(0xe07b39), tx, th + .85, tz); cone.rotation.y = Math.PI / 4;
    const face = new THREE.Mesh(new THREE.CircleGeometry(.9, 32), kit.surface({ map: T.clock, emissive: 0xffe3a0, emissiveMap: T.clock, emissiveIntensity: .25, roughness: .5 })); face.position.set(tx, th - 1.4, tz + 1.12); scene.add(face);
    const hand = box(.09, .68, .05, 0x3b2a1c, tx, th - 1.4, tz + 1.16, .02); hand.geometry.translate(0, .3, 0); clockHands.push(hand); const h2 = box(.11, .46, .05, 0x3b2a1c, tx, th - 1.4, tz + 1.15, .02); h2.geometry.translate(0, .2, 0); h2.rotation.z = -1.1;
    bone(1.5, .16, 0xffffff).position.set(tx, th + 1.85, tz);
    bowl(z.x + 1.5, z1 - 1.8, 1.5, 0xf2b84b, 0x5a3d22, false); block(tx, tz, 3, 3, .3);
    sign(z.name, z.sub, z.c, tx, th + 3.1, tz);
  }
}
Object.keys(D).forEach(building);

if(!addExtra()){
 block(-31,5,21,12);
 const pond=flat(new THREE.CircleGeometry(1,64),waterM,-31,.038,5);pond.scale.set(10,5.3,1);
 const edge=flat(new THREE.CircleGeometry(1,64),0xdec49a,-31,.024,5);edge.scale.set(10.65,6,1);
 for(let i=0;i<6;i++){const a=i*2.4, x=-31+Math.sin(a)*7,z=5+Math.cos(a)*3; ripple(x,.06,z,1.6);const b=bone(1,.14,0xfffaf0);b.position.set(x,.16,z);b.rotation.y=a;}
 for(const x of [-38,-33,-28,-23])bench(x,11,Math.PI);
}
// town fountain: a giant hydrant standing in a dog bowl
bowl(-11, -4, 1.9, 0xa9b6c4, 0, true); hydrant(-11, -4, 2.1);
for (const sx of [-1, 1]) { const w = put(new THREE.TorusGeometry(.62, .07, 8, 18, Math.PI), kit.surface({ color: 0xa9dcf7, transparent: true, opacity: .85, roughness: .1 }), -11 + sx * 1.3, 1.25, -4); w.castShadow = false; w.userData.noAO = true; }
// town gate at the south end of the main path, with bunting
box(.6, 5, .6, 0x8a5a32, -3, 2.5, 29.4, .12); box(.6, 5, .6, 0x8a5a32, 3, 2.5, 29.4, .12); box(7.05, 1.08, .7, 0x8a5a32, 0, 5.26, 29.4, .12); plank(scene,"Dog Park",0,5.26,29.86,6.78,1.0,0x724024); bone(3.4, .34, 0xfff6e2).position.set(0, 6.42, 29.4); block(0, 29.4, 7, 1.4, .4);
for (const sx of [-1, 1]) { box(1, .35, 1, 0x6f4827, sx * 3, .18, 29.4, .08); pot(sx * 4.3, 29.6, 1.1); }
{ const tri = new THREE.Shape(); tri.moveTo(-.24, 0); tri.lineTo(.24, 0); tri.lineTo(0, -.52); const tg = new THREE.ShapeGeometry(tri), fm = [0xe4472b, 0xffd34f, 0x3fa7ff, 0x7ccf6a, 0xff6fa8].map(c => kit.surface({ color: c, side: 2, roughness: .8 }));
  for (let i = 0; i < 9; i++) { const u = (i + .5) / 9, f = put(tg, fm[i % 5], -2.6 + u * 5.2, 4.62 - Math.sin(u * Math.PI) * .4, 29.4); f.receiveShadow = false; flags.push(f); } }
sign(title, "", 0xfff6e2, 0, 7.9, 29.4, true);
{ const s = new THREE.Shape(); s.moveTo(-.1, 0); s.lineTo(.1, 0); s.lineTo(.1, .92); s.lineTo(0, 1.1); s.lineTo(-.1, .92); s.closePath(); const pg = new THREE.ExtrudeGeometry(s, { depth: .07, bevelEnabled: false }); pg.translate(0, 0, -.035);
  const im = new THREE.InstancedMesh(pg, mat(0xfffaf0), pickets.length); pickets.forEach((m, i) => im.setMatrixAt(i, m)); im.castShadow = im.receiveShadow = true; scene.add(im); }
// planting: trees with layered crowns, pines, bushes, flowers, grass tufts and stones, each kind drawn in one batch
{ const spots = []; for (let i = 0; i < 84; i++) { const a = i * 2.39996, r = 53 + (i % 9) * 3.6 + rnd() * 2; const tz = Math.sin(a) * r, t0 = Math.cos(a) * r; spots.push([tz > 30 && Math.abs(t0) < 42 ? Math.sign(t0 || 1) * (43 + Math.abs(t0) * .4) : t0, tz, .85 + (i % 4) * .22, i % 4 === 3]); }
  [[-8.3, 11.6], [12.3, 11.8], [-15, 2.6], [-31.5, 20], [29.5, 12.5], [-16, -25], [16, -25], [32, -25], [-32, -25], [37, 21], [-31, 31], [-7.7, 25.7], [11.4, 17.3]].forEach(([x, z]) => spots.push([x, z, 1.05, false]));
  const trunks = [], crowns = [], cones = [], G1 = [0x3f8f3a, 0x4fa244, 0x2f7a35, 0x5aad4a], G2 = [0x2f6f3a, 0x357a42, 0x2a6636];
  spots.forEach(([x, z, s, pine], i) => { block(x, z, .8, .8, .5);
    if (pine) { trunks.push({ x, y: .5 * s, z, sx: .8, sy: .75 * s, sz: .8 }); [[1.25, 1.25], [2.05, 1], [2.8, .7]].forEach(([y, q], j) => cones.push({ x, y: y * s, z, s: q * s, ry: j, c: G2[(i + j) % 3] })); }
    else { trunks.push({ x, y: .7 * s, z, sx: 1, sy: s, sz: 1 }); const ry = rnd() * 6; [[0, 2.15, 0, 1.15], [.75, 1.6, .25, .78], [-.6, 1.7, -.45, .82], [.1, 1.75, .8, .66]].forEach(([dx, y, dz, q], j) => crowns.push({ x: x + (dx * Math.cos(ry) - dz * Math.sin(ry)) * s, y: y * s, z: z + (dx * Math.sin(ry) + dz * Math.cos(ry)) * s, s: q * s, ry: ry + j, c: G1[(i + j) % 4] })); } });
  inst(cyl(.2, .28, 1.4, 8), mat(0x7a5532), trunks);
  // crowns are lumpy and smooth, lighter on top than underneath, and they sway: closer to a painted tree than a faceted ball
  const shadeY = (g, lo, hi, y0, y1) => { const p = g.attributes.position, c = new Float32Array(p.count * 3); for (let i = 0; i < p.count; i++) { const k = lo + (hi - lo) * Math.min(1, Math.max(0, (p.getY(i) - y0) / (y1 - y0))); c[i * 3] = k * .96; c[i * 3 + 1] = k; c[i * 3 + 2] = k * .9; } g.setAttribute("color", new THREE.BufferAttribute(c, 3)); return g; };
  const lumpy = (g, amp, f) => { const p = g.attributes.position, n = g.attributes.normal, d = new THREE.Vector3(), t1 = new THREE.Vector3(), t2 = new THREE.Vector3(), a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3();
    const P = (q, out) => { out.copy(q).normalize(); const x = out.x * f, y = out.y * f, z = out.z * f; return out.multiplyScalar(1 + amp * (Math.sin(x + 1.3) * Math.sin(y * 1.1 + .7) * Math.sin(z * .9 + 2.1) + .45 * Math.sin(x * 2.3 + y * 1.7 - z * 2.1))); };
    for (let i = 0; i < p.count; i++) { d.fromBufferAttribute(p, i).normalize(); t1.set(d.z, 0, -d.x); if (t1.lengthSq() < .01) t1.set(1, 0, 0); t1.normalize(); t2.crossVectors(d, t1); P(d, a); P(b.copy(d).addScaledVector(t1, .04), b); P(c.copy(d).addScaledVector(t2, .04), c); b.sub(a); c.sub(a); t1.crossVectors(b, c).normalize(); if (t1.dot(d) < 0) t1.negate(); p.setXYZ(i, a.x, a.y, a.z); n.setXYZ(i, t1.x, t1.y, t1.z); } return g; };
  const leaf = hooked(kit.surface({ color: 0xffffff, roughness: .86, vertexColors: true }), "leaf", sh => { vsT(sh); sh.vertexShader = sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n\t#ifdef USE_INSTANCING\n\tvec2 lp = instanceMatrix[ 3 ].xz; float lh = position.y + 1.; transformed.xz += vec2( sin( uT * 1.1 + lp.x * .21 + lp.y * .17 ), cos( uT * .9 + lp.y * .23 ) ) * .04 * lh; transformed += normal * sin( uT * 2.6 + position.x * 3. + position.y * 4. + lp.x ) * .012;\n\t#endif"); });
  const crownG = shadeY(lumpy(new THREE.IcosahedronGeometry(1, LOD ? 2 : 1), .11, 3.1), .6, 1.1, -.9, .95), coneG = shadeY(new THREE.ConeGeometry(1, 1.25, 14), .66, 1.1, -.62, .62);
  inst(crownG, leaf, crowns); inst(coneG, leaf, cones);
  for (let i = 0; i < 26; i++) { const a = rnd() * 6.283, r = 38 + rnd() * 12, x = Math.cos(a) * r, z = Math.sin(a) * r; if (!blocked(x, z)) bushSpots.push([x, z, .7 + rnd() * .6]); }
  const bushes = []; bushSpots.forEach(([x, z, s], i) => { block(x, z, 1.2 * s, 1.2 * s, .2); [[0, 0, 1], [.55, .15, .7], [-.5, -.2, .75]].forEach(([dx, dz, q], j) => bushes.push({ x: x + dx * s, y: .42 * q * s, z: z + dz * s, sx: .72 * q * s, sy: .6 * q * s, sz: .72 * q * s, ry: i + j, c: G1[(i + j) % 4] })); });
  inst(crownG, leaf, bushes);
  const blooms = [], stems = [], FC = [0xffffff, 0xffd34f, 0xff8fb8, 0xb48cff, 0xff7a59, 0xffffff];
  const flower = (x, z, c) => { const h = .2 + rnd() * .14; stems.push({ x, y: h / 2, z, sy: h / .3 }); blooms.push({ x, y: h + .04, z, sx: .11, sy: .075, sz: .11, c }); };
  for (let i = 0; i < 120; i++) { const a = rnd() * 6.283, r = 6 + rnd() * 38, cx = Math.cos(a) * r, cz = Math.sin(a) * r, c = FC[i % 6]; for (let j = 0; j < 5; j++) { const x = cx + (rnd() - .5) * 2.2, z = cz + (rnd() - .5) * 2.2; if (!blocked(x, z)) flower(x, z, c); } }
  for (let i = 0; i < 150; i++) { const p = D.park, x = p.x + (rnd() - .5) * (p.w - 1.5), z = p.z + (rnd() - .5) * (p.d - 1.5); if (Math.abs(x) > 2.5 && Math.abs(z - 14) > 2 && !(Math.abs(x - 7.4) < 3.9 && Math.abs(z - 21.2) < 2.3) && !parkObs.some(o => Math.hypot(x - o[0], z - o[1]) < o[2])) flower(x, z, i % 3 ? 0xffffff : 0xffd34f); }
  inst(cyl(.018, .018, .3, 5), mat(0x4c9a3f), stems).castShadow = false; inst(US, M(0xffffff, .7), blooms);
  // grass: thousands of little clumps of blades drawn in one batch, bending in the wind
  { const pos = [], col = [], nor = [], N = 6; for (let k = 0; k < N; k++) { const a = k / N * 6.283 + rnd(), r = .05 + rnd() * .1, bx = Math.cos(a) * r, bz = Math.sin(a) * r, h = .3 + rnd() * .26, w = .05, px = -Math.sin(a) * w, pz = Math.cos(a) * w, tx = bx * 2.6, tz = bz * 2.6;
      for (const [A, B] of [[1, -1], [-1, 1]]) { pos.push(bx + px * A, 0, bz + pz * A, bx + px * B, 0, bz + pz * B, tx, h, tz); col.push(.5, .62, .42, .5, .62, .42, 1.06, 1.12, .82); nor.push(0, 1, 0, 0, 1, 0, 0, 1, 0); } }
    const bladeG = new THREE.BufferGeometry(); bladeG.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); bladeG.setAttribute("color", new THREE.Float32BufferAttribute(col, 3)); bladeG.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
    const tufts = [], GC = [0x58a648, 0x6fba5a, 0x4f9a44, 0x86c466, 0x63ad50, 0xa9c66a]; for (let i = 0; tufts.length < (LOD ? 5200 : 1500) && i < 20000; i++) { const a = rnd() * 6.283, r = 3 + Math.sqrt(rnd()) * 47, x = Math.cos(a) * r, z = Math.sin(a) * r; if (blocked(x, z)) continue; const s = .85 + rnd() * .9; tufts.push({ x, y: .02, z, sx: s, sy: s * (.8 + rnd() * .5), sz: s, ry: rnd() * 6.283, c: GC[(i * 7 + (rnd() * 2 | 0)) % 6] }); }
    const grassM = hooked(kit.surface({ color: 0xffffff, roughness: 1, vertexColors: true }), "grass", sh => { vsT(sh); sh.vertexShader = sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n\tvec2 gp = instanceMatrix[ 3 ].xz; float gw = position.y * position.y * 6.; transformed.x += ( sin( uT * 1.9 + gp.x * .45 + gp.y * .3 ) + sin( uT * 3.3 + gp.x * 1.3 ) * .4 ) * .07 * gw; transformed.z += cos( uT * 1.5 + gp.y * .5 + gp.x * .2 ) * .045 * gw;"); });
    const gm = inst(bladeG, grassM, tufts); gm.castShadow = false; gm.userData.noAO = true; }
  const stones = []; for (let i = 0; i < 34; i++) { const a = rnd() * 6.283, r = 8 + rnd() * 36, x = Math.cos(a) * r, z = Math.sin(a) * r; if (!blocked(x, z)) stones.push({ x, y: .1, z, sx: .22 + rnd() * .3, sy: .16 + rnd() * .14, sz: .2 + rnd() * .26, ry: rnd() * 6, c: [0xb9bcc2, 0xa7a9ad, 0xc9c6bd][i % 3] }); }
  inst(new THREE.DodecahedronGeometry(1, 0), kit.surface({ color: 0xffffff, roughness: .95, flatShading: true }), stones); }
// life: clouds, stars, a moon and butterflies
const cloudM = kit.surface({ color: 0xffffff, roughness: 1, emissive: 0xffffff, emissiveIntensity: .35, fog: false }), clouds = new THREE.Group(); clouds.userData.noAO = true; scene.add(clouds);
for (let i = 0; i < 12; i++) { const a = i / 12 * 6.283 + rnd(), r = 120 + rnd() * 90, c = new THREE.Group(), s = 7 + rnd() * 6; c.position.set(Math.cos(a) * r, 42 + rnd() * 30, Math.sin(a) * r); c.rotation.y = rnd() * 3;
  [[0, 0, 0, 1], [1.2, -.15, .2, .75], [-1.25, -.2, -.1, .7], [.4, .45, -.2, .7], [-.5, .35, .3, .6], [2.1, -.3, 0, .5]].forEach(([x, y, z, q]) => { const m = new THREE.Mesh(US, cloudM); m.position.set(x * s, y * s, z * s); m.scale.set(q * s, q * s * .72, q * s * .9); c.add(m); }); clouds.add(c); }
const stars = (() => { const n = 520, p = new Float32Array(n * 3); for (let i = 0; i < n; i++) { const a = rnd() * 6.283, e = .06 + rnd() * 1.4; p[i * 3] = Math.cos(a) * Math.cos(e) * 300; p[i * 3 + 1] = Math.sin(e) * 300; p[i * 3 + 2] = Math.sin(a) * Math.cos(e) * 300; } const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(p, 3)); const s = new THREE.Points(g, new THREE.PointsMaterial({ color: 0xffffff, size: 2, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false })); scene.add(s); return s; })();
const moon = new THREE.Mesh(US, new THREE.MeshBasicMaterial({ color: 0xfff3cf, fog: false })); moon.position.set(-150, 150, -190); moon.scale.setScalar(13); moon.visible = false; moon.userData.noAO = true; scene.add(moon);
const flies = []; { const wingG = new THREE.PlaneGeometry(.15, .2); wingG.rotateX(-Math.PI / 2); wingG.translate(.075, 0, 0);
  for (let i = 0; i < (LOD ? 18 : 10); i++) { const g = new THREE.Group(), m = new THREE.MeshBasicMaterial({ color: [0xffb347, 0xffd34f, 0xff8fb8, 0x8fd0ff][i % 4], side: 2 }); for (const sx of [-1, 1]) { const w = new THREE.Mesh(wingG, m); w.scale.x = sx; w.userData.sx = sx; g.add(w); } const a = rnd() * 6.283, r = i < 4 ? rnd() * 5 : 10 + rnd() * 22; g.userData = { noAO: true, cx: i < 4 ? D.park.x + Math.cos(a) * r : Math.cos(a) * r, cz: i < 4 ? D.park.z + Math.sin(a) * r * .5 : Math.sin(a) * r, r: 1.5 + rnd() * 3, sp: .25 + rnd() * .3, ph: rnd() * 6 }; scene.add(g); flies.push(g); } }
const treatG = (() => { const r = .055, len = .3, parts = [new THREE.CylinderGeometry(r, r, len, 8).rotateZ(Math.PI / 2)]; for (const sx of [-1, 1]) for (const sy of [-1, 1]) parts.push(new THREE.SphereGeometry(r * 1.55, 8, 6).translate(sx * len / 2, sy * r * .95, 0)); return mergeGeometries(parts); })();
// ---------- dogs: every agent is a dog, and the pack mixes twenty breeds ----------
const BREEDS = [
  { n: "Golden retriever", coat: 0xd9a441, belly: 0xecc57c, ear: "flop", tail: "plume", s: 1.05, L: 1.15, leg: .55, snout: .34 },
  { n: "Black labrador", coat: 0x2f2a27, ear: "flop", tail: "long", s: 1.05, L: 1.15, leg: .55, snout: .34 },
  { n: "Dalmatian", coat: 0xf7f5f0, spots: 0x1d1d1d, ear: "flop", earC: 0x1d1d1d, tail: "long", s: 1, L: 1.1, leg: .6, snout: .34 },
  { n: "Siberian husky", coat: 0x76808f, belly: 0xf3f3f0, face: 0xf3f3f0, socks: 0xf3f3f0, cheek: 0xf3f3f0, brow: 0xf3f3f0, ear: "point", tail: "curl", s: 1, L: 1.1, leg: .55, snout: .32, eye: 0x58bdff },
  { n: "Corgi", coat: 0xdb8b3a, belly: 0xfaf4ea, face: 0xfaf4ea, socks: 0xfaf4ea, ear: "point", earS: 1.35, tail: "stub", s: .88, L: 1.2, leg: .26, snout: .3 },
  { n: "Dachshund", coat: 0x7c4524, ear: "long", tail: "long", s: .82, L: 1.5, leg: .22, snout: .4 },
  { n: "Poodle", coat: 0xf6efe6, ear: "pom", tail: "pom", poms: true, s: .95, L: .95, leg: .62, snout: .34 },
  { n: "Pug", coat: 0xdcbf91, mask: 0x2a2420, jowl: 0x2a2420, ear: "button", earC: 0x2a2420, tail: "curl", s: .76, L: .85, leg: .3, snout: .12, wide: 1.18, eyeS: 1.2 },
  { n: "Beagle", coat: 0xf5efe4, saddle: 0x3a2a20, headC: 0xb9773a, face: 0xf5efe4, ear: "long", earC: 0xb9773a, tail: "up", tip: 0xffffff, s: .86, L: 1, leg: .4, snout: .3 },
  { n: "Shiba inu", coat: 0xdc9146, belly: 0xfbf1e0, face: 0xfbf1e0, cheek: 0xfbf1e0, brow: 0xfbf1e0, ear: "point", tail: "curl", s: .86, L: .95, leg: .45, snout: .26 },
  { n: "German shepherd", coat: 0xb9853e, saddle: 0x2a2420, mask: 0x2a2420, ear: "point", earS: 1.25, earC: 0x2a2420, tail: "long", s: 1.12, L: 1.25, leg: .62, snout: .38 },
  { n: "Border collie", coat: 0x262321, belly: 0xf7f5f0, face: 0xf7f5f0, socks: 0xf7f5f0, ear: "flop", tail: "plume", tip: 0xf7f5f0, s: .96, L: 1.1, leg: .5, snout: .33 },
  { n: "Bulldog", coat: 0xf2ede4, saddle: 0xb98a5a, jowl: 0xf2ede4, ear: "button", earC: 0xb98a5a, tail: "stub", s: .84, L: .9, leg: .28, snout: .14, wide: 1.32 },
  { n: "Samoyed", coat: 0xffffff, cheek: 0xffffff, ear: "point", tail: "curl", fluff: 1.2, s: 1, L: 1.05, leg: .5, snout: .28 },
  { n: "Chihuahua", coat: 0xdcbb8e, belly: 0xf6ead8, ear: "point", earS: 1.6, tail: "up", s: .58, L: .8, leg: .34, snout: .2, head: 1.15, eyeS: 1.15 },
  { n: "Bernese mountain dog", coat: 0x221f1e, belly: 0xf7f5f0, face: 0xf7f5f0, legC: 0xb5692e, cheek: 0xb5692e, brow: 0xb5692e, ear: "flop", tail: "plume", s: 1.2, L: 1.2, leg: .55, snout: .34, wide: 1.1 },
  { n: "Scottish terrier", coat: 0x222224, ear: "point", tail: "up", beard: true, s: .74, L: .95, leg: .24, snout: .36 },
  { n: "Great Dane", coat: 0x8a8d96, belly: 0xa9acb4, ear: "flop", tail: "long", s: 1.24, L: 1.25, leg: .72, snout: .4, head: 1.1, wide: 1.14, legR: .115 },
  { n: "Jack Russell terrier", coat: 0xfaf7f0, headC: 0xb9773a, face: 0xfaf7f0, spots: 0xb9773a, ear: "button", earC: 0xb9773a, tail: "up", s: .7, L: .9, leg: .36, snout: .28 },
  { n: "Chocolate labrador", coat: 0x5a3a26, ear: "flop", tail: "long", s: 1.02, L: 1.12, leg: .55, snout: .34 },
];
const HT = .44;
BREEDS.forEach(b => { const low = HT / 2 + .05, reach = b.L - .42, legLen = b.leg + HT * .25; let best = .6, err = 9; for (let a = .1; a <= 1.15; a += .01) { const e = Math.abs(low + reach * Math.sin(a) - HT * .25 * Math.cos(a) - legLen); if (e < err) { err = e; best = a; } } b.sitA = best; });
// The working pose: the dog is up on its hind legs at a standing desk, both front paws on the desk top. For every breed, find the
// body tilt, the reach of the front legs and the height of the step under its back feet (none for a big dog, a tall one for a
// Chihuahua) that give an upright stance with the paws on the desk.
BREEDS.forEach(b => { const hy = b.leg + HT / 2, hz = .2 - b.L / 2, reach = b.L - .42, l = b.leg + HT * .25, c = HT * .25; let best = null;
  for (let f = 0; f <= .8; f += .05) { const yT = (.83 - f) / b.s + .01;
    for (let th = .3; th <= 1.1; th += .01) { const py = hy - c * Math.cos(th) + reach * Math.sin(th), pz = hz + c * Math.sin(th) + reach * Math.cos(th), cf = (py - yT) / l; if (cf > .985 || cf < .4) continue;
      const ph = Math.acos(cf), z = (pz + l * Math.sin(ph)) * b.s, dz = Math.min(.2, Math.max(-.3, .5 - z)), e = Math.abs(th - .85) * 1.2 + Math.abs(ph - .65) * .5 + Math.abs(z + dz - .5) * 2 + f * .15;
      if (!best || e < best.e) best = { e, th, ph, dz, f, top: py + .185 * Math.cos(th) + .2 * Math.sin(th) + .42 * (b.head || 1) }; } }
  best ??= { th: b.sitA, ph: 1.2, dz: 0, f: .5, top: 1.25 }; b.workA = best.th; b.workF = best.ph; b.workDz = best.dz - .10; b.workStep = best.f; b.workTop = best.top; });
// Guard dogs sit and keep watch with their front paws resting on the desk. Solved once per breed: how upright the dog sits, the front-leg angle, the seat height and a small step toward or away from the desk, so paws land on the desk top and never hang in the air or poke through the monitor.
BREEDS.forEach(b => { const low = HT / 2 + .05, reach = b.L - .42, c = HT * .25, ls = (b.leg + HT * .25) * b.s, base = .5 + Math.max(0, 1 - b.s) * .6; let best = null;
  for (let seat = Math.max(.5, base - .25); seat <= base + .101; seat += .05)
    for (let a = Math.max(.3, Math.min(b.sitA, .95)); a <= 1.1; a += .01) { const cf = ((low + reach * Math.sin(a) - c * Math.cos(a)) * b.s + seat - .87) / ls; if (cf < .3 || cf > .97) continue;
      const ph = Math.acos(cf), z = (.2 - b.L / 2 + reach * Math.cos(a) + c * Math.sin(a)) * b.s + ls * Math.sin(ph), dz = Math.min(.25, Math.max(-.3, .52 - z)), e = Math.abs(a - .95) + Math.abs(ph - .8) * .4 + Math.abs(z + dz - .52) * 2 + Math.abs(seat - base) + Math.abs(dz) * .3;
      if (!best || e < best.e) best = { e, a, ph, dz, seat }; }
  best ??= { a: Math.max(b.sitA, .95), ph: 1.2, dz: 0, seat: base }; b.deskA = best.a; b.deskF = best.ph; b.deskDz = best.dz; b.deskSeat = best.seat; });
// Shapes and coats are shared between dogs: one geometry per size, one material per colour.
const _geo = {}, geoM = (k, f) => _geo[k] ??= f(), furs = {}, fur = c => furs[c] ??= LOD ? kit.fabric({ color: c, roughness: .9, sheen: .5, sheenRoughness: .55, sheenColor: new THREE.Color(c).lerp(new THREE.Color(0xfff4e0), .55) }) : kit.surface({ color: c, roughness: .92 });
const rbG = (w, h, d, r, seg = 3) => geoM(`rb${w.toFixed(3)}|${h.toFixed(3)}|${d.toFixed(3)}|${r}|${seg}`, () => new RoundedBoxGeometry(w, h, d, LOD ? seg : Math.min(seg, 2), Math.min(r, w / 2 - .002, h / 2 - .002, d / 2 - .002)));
const cpG = (r, len) => geoM(`cp${r.toFixed(3)}|${len.toFixed(3)}`, () => cap(r, len));
const eyeM = kit.surface({ color: 0x15110f, roughness: .1 }), noseM = kit.surface({ color: 0x1b1614, roughness: .22 }), glintM = new THREE.MeshBasicMaterial({ color: 0xffffff }), tongueM = kit.surface({ color: 0xff7d9c, roughness: .5 });
const earConeG = new THREE.ConeGeometry(.105, .27, 14), collars = {};
function makeDog(b, collarC, o = {}) {
  const g = new THREE.Group(), R = { eyes: [], ears: [] }, W = .46 * (b.wide || 1), f = b.fluff || 1, L = b.L, leg = b.leg;
  const add = (geo, m, x, y, z, parent) => { const q = new THREE.Mesh(geo, typeof m === "number" ? fur(m) : m); q.position.set(x, y, z); q.castShadow = true; parent.add(q); return q; };
  const ball = (m, x, y, z, parent, sx, sy = sx, sz = sx) => { const q = add(US, m, x, y, z, parent); q.scale.set(sx, sy, sz); return q; };
  const hips = R.hips = new THREE.Group(); hips.position.set(0, leg + HT / 2, .2 - L / 2); g.add(hips);
  // body: a soft barrel with a deeper chest, so the dog has a waist
  add(rbG(W * f, HT * f, L, .21, 4), b.coat, 0, 0, L / 2 - .2, hips);
  ball(b.coat, 0, -.005, L - .47, hips, W * f * .55, HT * f * .57, .3);
  if (b.belly) { add(rbG(W * f * .8, HT * .5, L * .88, .1, 2), b.belly, 0, -HT * .3, L / 2 - .2, hips); ball(b.belly, 0, -.07, L - .38, hips, W * f * .44, HT * .47, .28); }
  if (b.saddle) add(rbG(W * f * 1.05, HT * .58, L * .6, .12, 3), b.saddle, 0, HT * .26, L / 2 - .32, hips);
  if (b.spots) [[1, .3, .15], [-1, .1, .3], [1, -.2, .55], [-1, .5, .7], [0, 1, .25], [0, 1, .6], [1, .4, .85], [-1, -.3, .9], [1, -.4, .3], [-1, .4, .5]].forEach(([sx, sy, u], i) => { const r = .07 + (i % 3) * .02, q = ball(b.spots, sx * W / 2, sx ? sy * HT * .35 : HT / 2, -.2 + u * L, hips, sx ? r * .3 : r, sx ? r : r * .3, r); q.castShadow = false; });
  if (b.poms) ball(b.coat, 0, .04, L - .5, hips, .3);
  if (o.vest) { add(rbG(W * f * 1.12, HT * f * 1.1, L * .4, .14, 3), (o.vest === true ? 0xf6c443 : o.vest), 0, .01, L / 2 - .2, hips); add(rbG(W * f * 1.14, HT * f * 1.12, .07, .03, 2), 0xf4f1e6, 0, .01, L / 2 - .2, hips); }
  // tail: the outer group wags, the inner group holds the breed's tail shape
  const tail = R.tail = new THREE.Group(); tail.position.set(0, HT * .3, -.14); hips.add(tail); const tg = new THREE.Group(); tail.add(tg);
  if (b.tail === "long") { add(cpG(.05, .56), b.coat, 0, .28, 0, tg); tg.rotation.x = -1.25; }
  else if (b.tail === "plume") { add(cpG(.1, .58), b.coat, 0, .29, 0, tg); ball(b.tip ?? b.coat, 0, .5, -.03, tg, .12, .16, .12); tg.rotation.x = -1.15; }
  else if (b.tail === "up") { add(cpG(.045, .4), b.coat, 0, .2, 0, tg); if (b.tip) ball(b.tip, 0, .4, 0, tg, .055); tg.rotation.x = -.35; }
  else if (b.tail === "stub") ball(b.coat, 0, .02, -.04, tg, .09);
  else if (b.tail === "curl") { const t = add(geoM("curl" + f, () => new THREE.TorusGeometry(.15, .06 * f, 10, 20, Math.PI * 1.5)), b.coat, 0, .16, -.02, tg); t.rotation.y = Math.PI / 2; }
  else if (b.tail === "pom") { add(cpG(.04, .32), b.coat, 0, .16, 0, tg); ball(b.coat, 0, .38, 0, tg, .13); tg.rotation.x = -.7; }
  // legs with paws: front pair hangs from the chest, back pair from the ground group so a sitting dog keeps its feet down
  const chest = R.chest = new THREE.Group(); chest.position.set(0, 0, L - .42); hips.add(chest);
  const legLen = leg + HT * .25, lx = W / 2 - .1, lc = b.legC ?? b.coat, lr = b.legR || .085;
  const mkLeg = (parent, x, y, z) => { const p = new THREE.Group(); p.position.set(x, y, z); parent.add(p); add(cpG(lr, legLen), lc, 0, -legLen / 2, 0, p); ball(b.socks ?? lc, 0, -legLen + .062, .035, p, lr * 1.2, lr * .78, lr * 1.6); if (b.socks) ball(b.socks, 0, -legLen + .12, .005, p, lr * 1.06); if (b.poms) ball(b.coat, 0, -legLen + .2, 0, p, .13); return p; };
  R.fl = mkLeg(chest, -lx, -HT * .25, 0); R.fr = mkLeg(chest, lx, -HT * .25, 0);
  R.bl = mkLeg(g, -lx, legLen, .22 - L / 2); R.br = mkLeg(g, lx, legLen, .22 - L / 2);
  if (o.athlete) {
    // Shoulder caps, deep chest and haunches follow the existing exercise rig.
    ball(b.coat,0,.02,-.055,chest,W*.62,.33,.34);
    ball(b.belly ?? b.coat,0,-.09,.095,chest,W*.49,.235,.205);
    for (const [side,front,back] of [[-1,R.fl,R.bl],[1,R.fr,R.br]]) {
      ball(b.coat,side*W*.43,.005,-.045,chest,.185,.26,.23).rotation.z=side*.24;
      ball(lc,side*.042,-legLen*.21,0,front,.158,legLen*.35,.155);
      ball(b.coat,side*.015,-legLen*.14,0,back,.174,legLen*.39,.198);
      if(leg>.35) add(geoM("cuff",()=>cyl(.135,.135,.085,16)),collarC,0,-legLen*.68,0,front);
    }
  }
  // head: round skull, soft muzzle with two pads, glossy nose and eyes with a glint
  const head = R.head = new THREE.Group(); head.position.set(0, HT * .42, .2); head.scale.setScalar(b.head || 1); chest.add(head);
  const hc = b.headC ?? b.coat, sn = b.snout, hw = .4 * (b.wide ? 1.12 : 1) * f, mz = b.mask ?? b.face ?? hc;
  add(cpG(.14 * f, .36), b.coat, 0, -.05, -.1, head).rotation.x = .6;
  ball(hc, 0, .17, .05, head, hw / 2, .2 * f, .21 * f);
  if (b.face) ball(b.face, 0, .13, .1, head, hw * .26, .185 * f, .185 * f);
  add(rbG(.21, .165, sn + .12, .078, 3), mz, 0, .085, .19 + sn / 2, head);
  for (const sx of [-1, 1]) ball(mz, sx * .05, .062, .22 + sn, head, .07, .062, .07);
  ball(noseM, 0, .135, .262 + sn, head, .056, .043, .048);
  for (const sx of [-1, 1]) {
    const e = new THREE.Group(), es = b.eyeS || 1; e.position.set(sx * .105, .235, .198 * f); e.scale.setScalar(es); head.add(e); R.eyes.push(e);
    ball(b.eye ? fur(b.eye) : eyeM, 0, 0, 0, e, .044).castShadow = false; if (b.eye) ball(eyeM, 0, 0, .027, e, .022).castShadow = false; ball(glintM, .013, .017, .036, e, .013).castShadow = false;
    if (b.brow) ball(b.brow, sx * .1, .315, .17 * f, head, .03, .024, .024);
    if (b.cheek) ball(b.cheek, sx * .15, .1, .12 * f, head, .09, .085, .08);
    if (b.jowl) ball(b.jowl, sx * .078, .03, .19 + sn * .85, head, .078, .07, .075);
  }
  R.tongue = add(rbG(.09, .03, .17, .012, 1), tongueM, 0, -.005, .2 + sn * .78, head); R.tongue.rotation.x = .7;
  if (b.beard) { add(rbG(.2, .17, .2, .06, 2), b.coat, 0, -.03, .22 + sn / 2, head); for (const sx of [-1, 1]) ball(b.coat, sx * .1, .3, .19, head, .05, .03, .04); }
  const ec = b.earC ?? hc, es = b.earS || 1;
  for (const sx of [-1, 1]) {
    let e = null;
    if (b.ear === "flop" || b.ear === "long") { const h = b.ear === "long" ? .46 : .3; e = add(rbG(.085, h, .2, .04, 2), ec, sx * (hw / 2 + .012), .31 - h / 2, 0, head); e.rotation.z = sx * .14; }
    else if (b.ear === "point") { e = add(earConeG, ec, sx * .125, .34 * f + .12 * es, -.02, head); e.scale.set(es, es, es * .62); e.rotation.z = -sx * .14; const i = add(earConeG, 0xf0b4a2, 0, -.02, .05, e); i.scale.set(.6, .7, .6); i.castShadow = false; }
    else if (b.ear === "button") { e = add(rbG(.14, .1, .12, .03, 2), ec, sx * (hw / 2 - .04), .36, .06, head); e.rotation.z = -sx * .5; }
    else if (b.ear === "pom") e = ball(ec, sx * (hw / 2 + .08), .12, 0, head, .15);
    if (e) R.ears.push(e);
  }
  if (b.poms) ball(b.coat, 0, .42, .02, head, .17);
  add(geoM("collar" + f, () => new THREE.TorusGeometry(.165 * f, .045, 10, 24)), collars[collarC] ??= kit.surface({ color: collarC, roughness: .45 }), 0, -.06, -.1, head).rotation.x = -.93;
  add(geoM("tag", () => cyl(.055, .055, .02, 14)), geoM("tagM", () => kit.surface({ color: 0xffd34f, roughness: .25, metalness: .6 })), 0, -.19, .05, head).rotation.x = Math.PI / 2;
  if (o.hat) { add(geoM("hat", () => new THREE.ConeGeometry(.2, .5, 16)), 0x6c4bb8, 0, .6 * f, 0, head); add(geoM("brim", () => cyl(.3, .3, .03, 20)), 0x5a3ea0, 0, .37 * f, 0, head); ball(glintM, 0, .87 * f, 0, head, .035); }
  R.cone = add(geoM("cone", () => new THREE.CylinderGeometry(.5, .2, .34, 24, 1, true)), geoM("coneM", () => kit.surface({ color: 0xffffff, transparent: true, opacity: .82, side: 2, roughness: .4 })), 0, .13, .16, head); R.cone.rotation.x = Math.PI / 2; R.cone.visible = false; R.cone.castShadow = false;
  g.scale.setScalar(b.s);
  g.traverse(q => { if (q.isMesh && q.castShadow) { const ge = q.geometry; if (!ge.boundingSphere) ge.computeBoundingSphere(); if (ge.boundingSphere.radius * Math.max(q.scale.x, q.scale.y, q.scale.z) < .1) { q.castShadow = false; q.userData.noAO = true; } } });
  return { g, rig: R };
}
// One function owns every pose, so the town, the walk and the portraits all move the same dog the same way.
function setPose(R, b, mode, t = 0, ph = 0) {
  const y0 = b.leg + HT / 2, hipY = b.leg + HT * .25, low = HT / 2 + .05;
  R.hips.position.y = y0; R.hips.rotation.set(0, 0, 0); R.head.rotation.set(0, 0, 0);
  R.fl.rotation.x = R.fr.rotation.x = R.bl.rotation.x = R.br.rotation.x = 0; R.bl.position.y = R.br.position.y = hipY;
  R.tongue.visible = false; let wag = 5, amp = .3;
  if (mode === "walk") { const sw = Math.sin(t * 11) * .55; R.fl.rotation.x = R.br.rotation.x = sw; R.fr.rotation.x = R.bl.rotation.x = -sw; R.hips.position.y = y0 + Math.abs(Math.cos(t * 11)) * .025; R.tongue.visible = true; wag = 9; amp = .5; }
  else if (mode === "work") { // working right now: up on its hind legs, front paws drumming on the desk, rump wiggling, tail going flat out
    const a = b.workA, beat = t * 15 + ph;
    R.hips.rotation.x = -a; R.hips.rotation.z = Math.sin(t * 7.5 + ph) * .05;
    R.fl.rotation.x = a - b.workF - Math.max(0, Math.sin(beat)) * .32; R.fr.rotation.x = a - b.workF - Math.max(0, Math.sin(beat + Math.PI)) * .32;
    R.head.rotation.x = a * .85 + .14 + Math.sin(t * 7.5 + ph) * .07; R.head.rotation.y = Math.sin(t * 1.1 + ph) * .16; R.tongue.visible = true; wag = 15; amp = .75;
  }
  else if (mode === "sit" || mode === "desk") {
    const a = mode === "desk" ? b.deskA : b.sitA;
    R.hips.position.y = low; R.hips.rotation.x = -a; R.head.rotation.x = a * .8;
    R.bl.position.y = R.br.position.y = .12; R.bl.rotation.x = R.br.rotation.x = -1.45;
    if (mode === "desk") { R.fl.rotation.x = R.fr.rotation.x = a - b.deskF; R.head.rotation.x = a * .8 - .06; R.head.rotation.y = Math.sin(t * .55 + ph) * .7; wag = 1.6; amp = .14; } // keeping watch: paws rest on the desk, the head sweeps slowly from side to side
    else R.fl.rotation.x = R.fr.rotation.x = a;
  }
  else if (mode === "lie" || mode === "sleep") { R.hips.position.y = low - .02; R.fl.rotation.x = R.fr.rotation.x = -1.5; R.bl.position.y = R.br.position.y = .1; R.bl.rotation.x = R.br.rotation.x = -1.5; if (mode === "sleep") { R.head.rotation.x = .7; amp = 0; } else { R.tongue.visible = true; wag = 3; } }
  else if (mode === "sniff") { R.head.rotation.x = .7 + Math.sin(t * 3 + ph) * .1; wag = 7; }
  else if (mode === "look") { R.head.rotation.y = Math.sin(t * 1.3 + ph) * .6; wag = 1.5; amp = .12; }
  else if (mode === "beg") { R.hips.rotation.x = -1.2; R.head.rotation.x = .95; R.fl.rotation.x = -.5 + Math.sin(t * 9 + ph) * .5; R.fr.rotation.x = -.5 + Math.sin(t * 9 + ph + 2) * .5; R.tongue.visible = true; wag = 12; amp = .6; }
  R.tail.rotation.y = Math.sin(t * wag + ph) * amp; R.tail.rotation.z = R.tail.rotation.y * .5;
  // small signs of life: breathing, a blink now and then, ears that follow the tail
  R.hips.scale.y = 1 + Math.sin(t * (mode === "sleep" ? 1.2 : 2.3) + ph) * (mode === "sleep" ? .035 : .016);
  const lid = mode === "sleep" ? .1 : ((t * .29 + ph * .37) % 1) > .965 ? .1 : 1; for (const e of R.eyes) e.scale.y = lid * (b.eyeS || 1);
  for (let i = 0; i < R.ears.length; i++) R.ears[i].rotation.x = amp ? Math.sin(t * wag * .5 + ph + i) * .08 : 0;
}

const bandG = new THREE.CylinderGeometry(.83, .83, .12, 32), colG = new THREE.CylinderGeometry(.76, .8, 1, 32), neckG = new THREE.CylinderGeometry(1.1, .77, .36, 40), winG = new THREE.BoxGeometry(.2, .4, .06), baseG = new THREE.CylinderGeometry(1.05, 1.15, .4, 32), winM = kit.surface({ color: 0x2c3340, emissive: 0xffd88a, emissiveIntensity: .55, roughness: .4 });
// Taper the face towards the viewer overhead. Keep the lettering centered as the camera orbits.
const drumG = new THREE.CylinderGeometry(1.09, 1.24, 1, 64, 1, true);
const capG = new THREE.CylinderGeometry(1.12, 1.12, .08, 64);
const trimG = new THREE.CylinderGeometry(1.24, 1.23, .07, 64);
const G = { desk: new RoundedBoxGeometry(1.5, .1, .85, 2, .04), dleg: new THREE.BoxGeometry(.08, .72, .08), mon: new RoundedBoxGeometry(.8, .5, .06, 2, .02), scr: new THREE.PlaneGeometry(.72, .42), chair: new RoundedBoxGeometry(.7, .1, .7, 2, .04), table: new RoundedBoxGeometry(1.2, .1, 2, 2, .04), tleg: new THREE.BoxGeometry(.08, .56, .08), pad: new RoundedBoxGeometry(1.05, .05, 1.8, 2, .02), bedRing: new THREE.TorusGeometry(.62, .17, 10, 24), bedPad: cyl(.6, .6, .1, 24), rug: new THREE.CircleGeometry(.85, 24), ball: sph(.14), ring: new THREE.RingGeometry(.6, .78, 28) };

function props({a,pose,pos,grp,PP,q,py,s,u}){
  a.seatY = .5 + Math.max(0, 1 - a.b.s) * .6;
  if (py) {
    const h = py / (K*q), c = colOf(s);
    a.taskName = P(s).name;
    const face=plate(grp,drumG,a.taskName);
    face.scale.y = 1.18;
    face.receiveShadow = false;
    PP(capG,c,0,-.04,.3);
    a.floorKey=floorKey(s);
    kit.floorMark(grp,a.floorKey);
    PP(trimG,c,0,-1.29,.3);
    if (h > 1.33) {
      const col = PP(colG,0xfff6e2,0,-(h+1.31)/2,.3);
      col.scale.y = h - 1.31;
      if (h>1.74) PP(baseG,0xe7dcc4,0,-h+.2,.3);
      for (let y=.65; y<h-2.07; y+=1.15) {
        PP(bandG,c,0,-h+y,.3).castShadow=false;
        PP(winG,winM,0,-h+y+.55,1.08).castShadow=false;
      }
    }
  }
  if (pose === "desk") {
    // Set the working desk back with the dog to reveal the centre of the floor.
    const back = a.work ? .10 : 0;
    PP(G.desk, 0x9a7350, 0, .78, .62-back);
    (a.work ? [[-.71,.15],[.71,.15],[-.68,.72],[.68,.72]] : [[-.65,.37],[.65,.37],[-.51,.82],[.51,.82]]).forEach(([x, z]) => PP(G.dleg, 0x3a3a3a, x, .39, z));
    PP(G.mon, 0x1c1f26, 0, 1.15, .92-back);
    const scr = PP(G.scr, kit.surface({ color: 0x0a0f18, emissive: colOf(s), emissiveIntensity: 1.1 }), 0, 1.15, .88-back); scr.rotation.y = Math.PI; a.screen = scr;
    if (a.work) { a.seatY = a.b.workStep; if (a.seatY > .04) PP(new RoundedBoxGeometry(.7, a.seatY, .62, 2, Math.min(.05, a.seatY * .4)), 0xe4472b, 0, a.seatY / 2, a.b.workDz + (.22 - a.b.L / 2) * a.b.s); }
    else { a.seatY = a.b.deskSeat; const cz = a.b.deskDz - .2; PP(G.chair, 0x30343f, 0, .45, cz); PP(cyl(.06, .06, .4), 0x30343f, 0, .2, cz);
      if (a.seatY > .53) PP(new RoundedBoxGeometry(.56, a.seatY - .5, .56, 2, .05), 0xe4472b, 0, (a.seatY + .5) / 2, cz); }
  } else if (pose === "bed") { PP(G.table, 0xdfe5ea, 0, .58, 0); [[-.5, -.85], [.5, -.85], [-.5, .85], [.5, .85]].forEach(([x, z]) => PP(G.tleg, 0x9aa4ad, x, .28, z)); PP(G.pad, 0xff9d9d, 0, .655, 0); }
  else if (pose === "off") { PP(G.bedRing, [0x5b7fb8, 0xc9654f, 0x6a9a5b][u.variant % 3], 0, .16, 0).rotation.x = Math.PI / 2; PP(G.bedPad, 0xf2e6cf, 0, .08, 0); }
  else if (pose === "lounge") { const r = PP(G.rug, D[a.zone].c, 0, .045, 0); r.rotation.x = -Math.PI / 2; r.castShadow = false; }
  else if (pose === "rest") {
    const dx = Math.sin(u.yaw) * .95 * a.b.s, dz = Math.cos(u.yaw) * .95 * a.b.s;
    if (u.variant === 0) { const bn = bone(.34, .05, 0xfff6e2, grp); bn.position.set(dx, .09, dz); bn.rotation.y = u.yaw + .6; }
    else if (u.variant === 2) PP(G.ball, 0xd6f03c, dx, .14, dz);
  }
}

function pose(a,t,ph,q,parkStep){
  const {g,b,rig:R}=a,u=g.userData;
    if (a.pose === "desk") { g.position.y = (a.zone === "jobs" ? a.platY ?? a.py ?? 0 : a.py || 0) + a.seatY * K * q;
      if (a.work) { g.position.y += Math.abs(Math.sin(t * 7.5 + ph)) * .03 * K * q * b.s; g.position.z += b.workDz * K * q; setPose(R, b, "work", t, ph); } else { g.position.z += b.deskDz * K; setPose(R, b, "desk", t, ph); }
      if (a.screen) a.screen.material.emissiveIntensity = a.work ? 1.2 + Math.sin(t * 9 + ph) * .45 : .42 + Math.sin(t * 1.1 + ph) * .08; }
    else if (a.pose === "bed") { g.position.y = .68 * K; g.position.x += Math.sin(t * 22 + ph) * .008; setPose(R, b, "lie", t, ph); R.tongue.visible = false; R.head.rotation.x = .35; R.tail.rotation.y = 0; }
    else if (a.pose === "rest") { if (u.variant === 3) { const w = t * .7 + ph; const cr = Math.min(1.05, Math.max(.3, (parkStep - 1.3) * .55)); g.position.x += Math.cos(w) * cr; g.position.z += Math.sin(w) * cr; g.rotation.y = -w; setPose(R, b, "walk", t * .5, ph); } else { g.rotation.y = u.yaw; setPose(R, b, ["lie", "sit", "sniff"][u.variant], t, ph); } }
    else if (a.pose === "lounge") { setPose(R, b, "sit", t, ph); R.head.rotation.z = Math.sin(t * .9 + ph) * .32; }
    else if (a.pose === "queue") { g.rotation.y = Math.PI * .75 + Math.sin(t * .5 + ph) * .3; setPose(R, b, "look", t, ph); g.position.y = Math.abs(Math.sin(t * 2 + ph)) * .04; }
    else if (a.pose === "off") { g.rotation.y = u.yaw; g.position.y = .1 * K; setPose(R, b, "sleep", t, ph); }
    else if (a.pose === "flag") { setPose(R, b, "beg", t, ph); g.position.y = Math.abs(Math.sin(t * 4 + ph)) * .3; }

}
function tick(t){
  for (const m of ripples) { const u = m.userData, q = (t * .22 + u.i / 3) % 1; m.scale.set(u.R * (.15 + q * .85), u.R * (.15 + q * .85), 1); m.material.opacity = .55 * (1 - q); }
  for (const g of flies) { const u = g.userData, w = t * u.sp + u.ph; g.position.set(u.cx + Math.cos(w) * u.r, 1.1 + Math.sin(t * 1.7 + u.ph) * .45, u.cz + Math.sin(w * 1.3) * u.r); g.rotation.y = -w; const fl = .25 + Math.sin(t * 17 + u.ph) * .85; g.children[0].rotation.z = -fl; g.children[1].rotation.z = fl; }
  clouds.rotation.y = t * .004;

}
function lights(night){
  stageLampM.emissiveIntensity = night ? 3 : .5;
  lamps.forEach(([b, l]) => { l.intensity = night ? 16 : 0; b.material.emissiveIntensity = night ? 3 : .25; });
  glassMat.emissiveIntensity = night ? 1.8 : 0; doorMat.emissiveIntensity = night ? .7 : 0; stars.material.opacity = night ? 1 : 0; moon.visible = night; cloudM.emissiveIntensity = night ? .03 : .35; cloudM.color.set(night ? 0x56628c : 0xffffff);

}
return {BREEDS,makeCharacter:makeDog,setPose,props,pose,tick,lights,treatG,moon,failed:(rig,on)=>rig.cone.visible=on};
}
