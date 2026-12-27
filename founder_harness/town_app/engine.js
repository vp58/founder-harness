import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const hash = s => { let h = 2166136261; for (const c of String(s)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
const hex = c => "#" + c.toString(16).padStart(6, "0");

const themes={dogs:"Dog Town",cats:"Purr Quay",humans:"Tram Square",aliens:"Phase Basin",crimps:"Crimp Yard",velts:"Loom Hollow"};
function safeLink(s){try{return s && /^https?:$/.test(new URL(s,location.href).protocol)}catch{return false}}
const AP=(() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const STATE = {
    needs_you: { color: "#ffd34f", section: "Needs you", short: "Need you" },
    working: { color: "#3ecf8e", section: "Working right now", short: "Working" },
    failed: { color: "#ff6b6b", section: "Failed or stopped", short: "Failed" },
    late: { color: "#f5a524", section: "Overdue", short: "Overdue" },
    on: { color: "#4c9aff", section: "Always-on services", short: "Always on" },
    standby: { color: "#b9a8ff", section: "Open and waiting for a message", short: "Waiting" },
    resting: { color: "#8fa3bf", section: "Resting until their next run", short: "Resting" },
    off: { color: "#66728a", section: "Switched off", short: "Switched off" },
  };
  const ORDER = ["needs_you", "working", "failed", "late", "on", "standby", "resting", "off"];

  // A row from an older publisher has no plain card: show what there is, honestly labelled.
  function plain(s) {
    if (s.plain && s.plain.state) return s.plain;
    return {
      name: s.title || s.engine || "Agent", kind: s.engine || "Agent", area: "Other",
      state: s.status === "running" ? "working" : s.status === "dead" ? "failed" : s.status === "stale" ? "late" : "standby",
      state_label: s.status === "unknown" ? "Not reporting" : "No description yet",
      is: "This agent has no plain description yet.", doing: "", line: "",
    };
  }
  const color = (s) => (STATE[plain(s).state] || STATE.standby).color;
  // Small housekeeping scripts that fire every few minutes: real, but not what anyone is asking about.
  const isBackground = (s) => { const p = plain(s); return p.state === "working" && !!p.background; };
  const BG_NOTE = (n) => `Also mid-run: ${n} small background ${n === 1 ? "check" : "checks"}. They fire every few minutes and finish in seconds.`;

  function sorted(rows) {
    const rank = (s) => ORDER.indexOf(plain(s).state);
    return [...rows].sort((a, b) => {
      const pa = plain(a), pb = plain(b);
      if (rank(a) !== rank(b)) return rank(a) - rank(b);
      if (pa.state === "working") return (pa.background ? 1 : 0) - (pb.background ? 1 : 0) || (a.started_ms || 0) - (b.started_ms || 0);
      if (pa.state === "resting") return ((a.schedule || {}).next_ms || 9e15) - ((b.schedule || {}).next_ms || 9e15) || pa.name.localeCompare(pb.name);
      return pa.name.localeCompare(pb.name);
    });
  }
  function counts(rows) {
    const c = {}; ORDER.forEach((k) => (c[k] = 0));
    rows.forEach((s) => { const p = plain(s); if (!(p.state === "working" && p.background)) c[p.state] = (c[p.state] || 0) + 1; });
    c.background = rows.filter((s) => { const p = plain(s); return p.state === "working" && p.background; }).length;
    return c;
  }
  function matches(s, q) {
    if (!q) return true;
    const p = plain(s);
    return [p.name, p.kind, p.area, p.is, p.doing, p.ask, p.note, p.line, p.schedule, p.state_label, s.engine].join(" ").toLowerCase().includes(q);
  }

  // One sentence a person can read cold: the headline of the whole page.
  function headline(rows) {
    const c = counts(rows), n = (k, one, many) => `${c[k]} ${c[k] === 1 ? one : many}`;
    const parts = [`${n("working", "agent is", "agents are")} working right now`];
    if (c.needs_you) parts.unshift(`${n("needs_you", "agent needs", "agents need")} you`);
    parts.push(c.failed ? `${n("failed", "job", "jobs")} failed on the last run` : "nothing failed on its last run");
    parts.push(c.late ? `${n("late", "job is", "jobs are")} overdue` : "nothing is overdue");
    return parts.join(", ").replace(/^./, (x) => x.toUpperCase()) + ".";
  }

  function tech(s) {
    const sc = s.schedule || {};
    const rows = [
      ["Engine", s.engine], ["Machine", s.host], ["Account", s.account], ["Process number", s.pid],
      ["Internal name", s.job || s.raw_title], ["Internal note", s.raw_detail], ["Record id", s.id], ["Log file", s.log],
      ["Last exit code", sc.last_exit != null ? sc.last_exit : ""], ["Run record", sc.evidence],
    ].filter(([, v]) => v !== undefined && v !== null && v !== "");
    return rows.map(([k, v]) => `<div><span>${esc(k)}</span> ${esc(v)}</div>`).join("");
  }

  // The full card: the same four answers, in the same order, for every agent.
  function card(s, opts = {}) {
    const p = plain(s), col = color(s);
    const row = (k, v, extra = "") => (v || extra ? `<dt>${k}</dt><dd>${esc(v || "")}${extra}</dd>` : "");
    const quote = (t) => (t ? `<div class="ap-q">${esc(t)}</div>` : "");
    return `<div class="ap-card" style="--c:${col}">
      <div class="ap-pills"><span class="ap-state">${esc(p.state_label || "")}</span>${p.kind ? `<span>${esc(p.kind)}</span>` : ""}${p.area ? `<span>${esc(p.area)}</span>` : ""}</div>
      ${opts.compact ? "" : `<h3>${esc(p.name)}</h3><p class="ap-is">${esc(p.is || "")}</p>`}
      <dl>
        ${row("Doing now", p.doing, quote(p.ask) + quote(p.note))}
        ${row("How long", p.since)}
        ${row("Last run", p.last)}
        ${row("Next", p.next)}
        ${row("Schedule", p.schedule)}
      </dl>
      ${safeLink(s.thread_url) ? `<a class="ap-link" href="${esc(s.thread_url)}" target="_blank" rel="noopener">Open thread</a>` : ""}
      <details class="ap-tech"><summary>Technical details</summary>${tech(s)}</details>
    </div>`;
  }

  // One compact line per agent: name, then what it is doing and when it acts next.
  function line(s) {
    const p = plain(s);
    return `<i class="ap-dot" style="background:${color(s)}"></i><div class="ap-line"><b>${esc(p.name)}</b><span>${esc(p.line || p.state_label || "")}</span></div>`;
  }

  const CSS = `
  .ap-card { border-left: 3px solid var(--c); padding: 2px 0 2px 12px; line-height: 1.5; }
  .ap-card h3 { font-size: 1.12rem; margin: 6px 0 4px; line-height: 1.25; }
  .ap-pills { display: flex; flex-wrap: wrap; gap: 5px; font-size: .72rem; }
  .ap-pills span { padding: 2px 9px; border-radius: 999px; background: rgba(140,160,200,.16); }
  .ap-pills .ap-state { background: color-mix(in srgb, var(--c) 22%, transparent); color: var(--c); font-weight: 700; }
  .ap-is { margin: 0 0 8px; opacity: .92; }
  .ap-card dl { display: grid; grid-template-columns: 84px 1fr; gap: 7px 10px; margin: 8px 0; }
  .ap-card dt { opacity: .62; font-size: .82rem; padding-top: 1px; }
  .ap-card dd { margin: 0; overflow-wrap: anywhere; }
  .ap-q { margin-top: 5px; padding: 6px 9px; border-radius: 6px; background: rgba(140,160,200,.12); font-size: .9em; }
  .ap-link { display: inline-block; margin: 2px 0 8px; }
  .ap-tech { font-size: .76rem; opacity: .7; }
  .ap-tech summary { cursor: pointer; }
  .ap-tech div { margin-top: 3px; overflow-wrap: anywhere; } .ap-tech span { opacity: .7; }
  .ap-dot { width: 9px; height: 9px; border-radius: 50%; margin-top: 6px; flex: none; display: inline-block; }
  .ap-line { min-width: 0; } .ap-line b { font-weight: 600; display: block; }
  .ap-line span { display: block; opacity: .68; font-size: .8rem; }`;
  if (!document.getElementById("ap-css")) { const st = document.createElement("style"); st.id = "ap-css"; st.textContent = CSS; document.head.appendChild(st); }

  return { STATE, ORDER, esc, plain, color, sorted, counts, matches, headline, card, line, isBackground, BG_NOTE };
})();

const P=AP.plain;
function normalize(json){
  const raw=Array.isArray(json)?{sessions:json}:json;
  const seen=new Set();
  const sessions=(raw.sessions||raw.agents).map(s=>{
    const id=String(s.id);
    if(!id||s.id==null||seen.has(id))throw Error("Every agent needs a unique id");
    seen.add(id);
    const p=s.plain || (s.state?s:AP.plain(s));
    const state=Object.hasOwn(AP.STATE,p.state)?p.state:"standby";
    const name=String(p.name||s.title||id),state_label=p.state_label||AP.STATE[state].short;
    return {...s,id,plain:{...p,name,state,state_label,function:p.function||s.function}};
  });
  return {...raw,sessions,now_ms:raw.now_ms||Date.now(),hosts:raw.hosts||[]};
}
export async function mount(config={}){
const ext=config.extension||{};
const url=new URL(config.feed||"./demo-agents.json",location.href);
const timeZone=config.timeZone||ext.timeZone, suffix=config.timeSuffix??ext.timeSuffix??"";
const color=c=>new THREE.Color(c).getHex();
const FN = Object.assign(Object.create(null),{ "Marketing": 0xec5fa4, "Sales": 0x1fb57e, "Product": 0x3d8bff, "Finance and legal": 0xf0bd2c, "HR": 0x9d74ff, "Personal assistant": 0xff8a33, "IT and systems": 0x22bfd0, "General": 0x9aa7bd });

for(const [k,c] of Object.entries(config.functions||{})) FN[k]=color(c);
function addColors(rows){
 for(const row of rows){
   const key=P(row).function;
   if(typeof key==="string"&&key&&!Object.hasOwn(FN,key))
     FN[key]=new THREE.Color().setHSL((hash(key)%360)/360,.65,.57,THREE.SRGBColorSpace).getHex();
 }
}
const areas=config.areas||ext.areas||{};
const fnOf=s=>{const p=P(s);return Object.hasOwn(FN,p.function)?p.function:Object.hasOwn(FN,areas[p.area])?areas[p.area]:"General"};
const colOf=s=>FN[fnOf(s)];
let fnFilter=null;
let D={},homeRow=[],homes=[],theme,title,world,addon,active,buildId=0, BREEDS=[],breedUse=[],makeCharacter,setPose;
let fireflies,motes,treats;
const badges=ext.badges||Object.create(null);
const homeOf=s=>ext.homeOf?.(s)??homes.find(h=>h.engines.includes(s.engine))?.key??"park";
const floorKey=s=>ext.floorKey?.(s)??s.tower_runtime??s.engine??"";
const discovered=[];
function discover(rows){
  if(config.engines||ext.engines)return false;
  const before=discovered.length;
  for(const {engine,kind} of rows){
    if(!engine||kind==="scheduled"||kind==="cron"||discovered.includes(engine))continue;
    discovered.push(engine);
  }
  if(discovered.length===before)return false;
  if(before<6)return true;
  homes.at(-1).engines=discovered.slice(4);
  return false;
}
function districts(){
  addColors(raw.sessions);
  const [jobs,off,park,clock,clinic,hq,ops,house]=theme.places;
  const colors=[0xd97757,0x39aa78,0x3fa7ff,0x17b9a7,0x9061cd];
  const engines=config.engines||ext.engines||discovered;
  homes=engines.map((e,i)=>{
    const o=typeof e==="string"?{name:e}:e;
    return {...o,key:o.key||"home"+i,engines:o.engines||[o.name]};
  });
  if(homes.length>5){
    const tail=homes.splice(4);
    homes.push({name:"Other",key:"overflow",engines:tail.flatMap(h=>h.engines)});
  }
  if(!homes.length)homes.push({key:"home0",name:"Main",engines:[]});
  homeRow=[...homes.map(h=>h.key),"ops"];
  const spacing=Math.min(16,80/(homeRow.length-1));
  D=Object.fromEntries(homes.map((h,i)=>[h.key,{...yard(h.key,h.name+" "+house,color(h.color??colors[i%5])),label:h.name,ink:h.ink??[0xa93e26,0x245a4e,0x214f97,0x157369,0x513a85][i%5],sub:"waiting"}]));
  function yard(key,name,c){
    return {name,c,x:(homeRow.indexOf(key)-(homeRow.length-1)/2)*spacing,z:-18,w:11.4,d:12};
  }
  Object.assign(D,{
  ops: {...yard("ops",ops,0x4fd1a5),sub:"always on"},
  jobs: { name: jobs, sub: "on the job right now", c: 0xf2b84b, x: 0, z: 55, w: 54, d: 13.4 },
  off: { name: off, sub: "switched off", c: 0x9aa7bd, x: 33, z: 31.5, w: 16, d: 11, open: true },
  park: { name: park, sub: "resting until next run", c: 0x7ccf6a, x: 3, z: 13.25, w: 26, d: 27.5, open: true },
  clock: { name: clock, sub: "overdue", c: 0xffa23a, x: 30, z: 19.6, w: 12, d: 7, open: true },
  clinic: { name: clinic, sub: "last run failed", c: 0xff5a5a, x: -30, z: 26, w: 12, d: 8 },
  hq: { name: hq, sub: "needs you", c: 0xffd34f, x: 0, z: -5.2, w: 6, d: 4 },

  });
  ext.districts?.(D,theme);
}
function place(s) {
  const p = P(s);
  const special=ext.place?.(s,p);
  if(special)return special;
  if (p.state === "needs_you") return { zone: "hq", pose: "flag" };
  if (p.state === "failed") return { zone: "clinic", pose: "bed" };
  if (p.state === "late") return { zone: "clock", pose: "queue" };
  if (p.state === "off") return { zone: "off", pose: "off" };
  if(p.state==="on")return {zone:"ops",pose:"desk"};
  if(p.state==="standby"){
    const dest=homeOf(s);
    return {zone:dest==="park"?homes[0].key:dest,pose:"lounge"};
  }
  if (p.state === "working" && !p.background) return { zone: "jobs", pose: "desk" };
  return { zone: "park", pose: "rest" };
}

// ---------- scene ----------
const cv = $("cv"), stage = $("stage"), ov = $("ov"), QS = new URLSearchParams(location.search);
// Picture quality: full effects on computers, a lighter picture on phones. It also steps down by itself if the frame rate drops.
const gfxLocked = QS.has("gfx"); let level = (QS.get("gfx") || (matchMedia("(max-width: 900px), (pointer: coarse)").matches ? "low" : "high")) === "high" ? 2 : 0;
const renderer = new THREE.WebGLRenderer({ canvas: cv, antialias: true, preserveDrawingBuffer: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap; renderer.shadowMap.autoUpdate = false;
renderer.toneMapping = THREE.NeutralToneMapping; renderer.toneMappingExposure = .9; renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene(); scene.fog = new THREE.Fog(0xcfe6f5, 120, 330); scene.background = scene.fog.color;
// one clock shared by every animated shader, and soft cloud shadows that drift across the whole town
const TU = { value: 0 }, CSU = { value: .3 }, PRU = { value: 1 };
const NOISE = "float h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); } float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h21(i), h21(i + vec2(1., 0.)), f.x), mix(h21(i + vec2(0., 1.)), h21(i + vec2(1., 1.)), f.x), f.y); } float fbm(vec2 p){ return vn(p) * .55 + vn(p * 2.1 + 7.3) * .3 + vn(p * 4.3 + 1.7) * .15; }\n";
const DIRL = THREE.ShaderChunk.lights_fragment_begin.replace("getDirectionalLightInfo( directionalLight, directLight );", "getDirectionalLightInfo( directionalLight, directLight ); directLight.color *= dtCloud;");
const baseHook = sh => { sh.uniforms.uT = TU; sh.uniforms.uCS = CSU;
  sh.fragmentShader = sh.fragmentShader.replace("#include <common>", "#include <common>\nuniform float uT, uCS;\n" + NOISE)
    .replace("void main() {", "void main() {\n\tvec3 dtW = ( - vViewPosition - viewMatrix[ 3 ].xyz ) * mat3( viewMatrix ); vec2 dtC = dtW.xz * .024 + uT * vec2( .034, .015 ); float dtCloud = 1. - uCS * smoothstep( .46, .74, vn( dtC ) * .62 + vn( dtC * 2.3 + 5.1 ) * .38 );")
    .replace("#include <lights_fragment_begin>", DIRL); };
// Keep cloud shadows local to this scene, including when embedded in another three.js page.
const surface=options=>Object.assign(new THREE.MeshStandardMaterial(options),{onBeforeCompile:baseHook});
const fabric=options=>Object.assign(new THREE.MeshPhysicalMaterial(options),{onBeforeCompile:baseHook});
const hooked = (m, key, f) => { m.onBeforeCompile = sh => { baseHook(sh); f(sh); }; m.customProgramCacheKey = () => key; return m; };
const vsT = sh => { sh.vertexShader = "uniform float uT;\n" + sh.vertexShader; };
const cam = new THREE.PerspectiveCamera(40, 1, 1, 700);
const HOME = { p: new THREE.Vector3(17, 40, 60), t: new THREE.Vector3(-1.5, 0, 4.5) };
const K = 1.45; // Scale figures and furniture together.
cam.position.copy(HOME.p);
const ctl = new OrbitControls(cam, cv); ctl.target.copy(HOME.t); ctl.enableDamping = true; ctl.maxPolarAngle = 1.35; ctl.minDistance = 5; ctl.maxDistance = 160;
const hemi = new THREE.HemisphereLight(0xcfe6ff, 0x8aa868, .5); scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffe7c4, 3.1); sun.position.set(46, 54, 38); sun.castShadow = true;
sun.shadow.mapSize.setScalar(level ? 4096 : 2048); Object.assign(sun.shadow.camera, { left: -72, right: 72, top: 72, bottom: -72, near: 10, far: 190 }); sun.shadow.bias = -.0003; sun.shadow.normalBias = .04; scene.add(sun);
const fill = new THREE.DirectionalLight(0xb4d2ff, .4); fill.position.set(-30, 30, -40); scene.add(fill);
// sky: a soft gradient dome, a few clouds, and stars and a moon for the night
const SUN = new THREE.Vector3(46, 54, 38).normalize();
const skyU = { top: { value: new THREE.Color(0x3f8fe6) }, mid: { value: new THREE.Color(0x93c8f5) }, low: { value: new THREE.Color(0xe3f1fb) }, sunD: { value: SUN.clone() }, sunC: { value: new THREE.Color(1, .93, .78) }, cloudC: { value: new THREE.Color(0xffffff) }, cloudA: { value: .85 }, uT: TU };
const sky = new THREE.Mesh(new THREE.SphereGeometry(320, 48, 24), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, fog: false, uniforms: skyU,
  vertexShader: "varying vec3 p; void main(){ p = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
  fragmentShader: "uniform vec3 top, mid, low, sunD, sunC, cloudC; uniform float cloudA, uT; varying vec3 p;\n" + NOISE + "void main(){ vec3 d = normalize(p); float h = d.y; vec3 c = mix(low, mid, smoothstep(0., .16, h)); c = mix(c, top, smoothstep(.16, .7, h)); float s = max(dot(d, sunD), 0.); c += sunC * (pow(s, 5.) * .16 + pow(s, 48.) * .3 + smoothstep(.9990, .9996, s) * 2.); vec2 q = d.xz / (max(h, 0.) + .22) * 1.7 + uT * vec2(.008, .004); float cl = smoothstep(.5, .82, fbm(q) * .75 + fbm(q * 2.6 + 9.) * .25) * smoothstep(.015, .2, h) * cloudA; c = mix(c, cloudC, cl); gl_FragColor = vec4(c, 1.);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}" }));
sky.userData.noAO = true; sky.renderOrder = -1; scene.add(sky);
// the town is lit by its own sky: the same dome, over a grass-coloured floor, is baked into the light every surface picks up
const envScene = new THREE.Scene(), envFloor = new THREE.Mesh(new THREE.SphereGeometry(300, 24, 8, 0, 6.3, 1.571, 1.571), new THREE.MeshBasicMaterial({ color: 0x6fa055, side: THREE.BackSide })); envScene.add(new THREE.Mesh(sky.geometry, sky.material), envFloor);

const pmrem=new THREE.PMREMGenerator(renderer),envs={};
const envOf=k=>(envs[k]??=pmrem.fromScene(envScene,0,1,900)).texture;
const permanent=new Set(scene.children);
const zoneEls=[],flags=[],clockHands=[],smoke=[],parkObs=[];
let _s = 20261207; const rnd = () => (_s = (_s * 1664525 + 1013904223) >>> 0) / 4294967296;
const M = (c, r = .8) => surface({ color: c, roughness: r });
const mats = Object.create(null); const mat = c => mats[c] ??= M(c);
const put = (geo, m, x, y, z, parent = scene) => { const o = new THREE.Mesh(geo, typeof m === "number" ? mat(m) : m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; parent.add(o); return o; };
const box = (w, h, d, c, x, y, z, r = 0.12) => put(new RoundedBoxGeometry(w, h, d, 2, r), c, x, y, z);
const cyl = (a, b, h, n = 16) => new THREE.CylinderGeometry(a, b, h, n);
const LOD = level ? 1 : 0;
const sph = r => new THREE.SphereGeometry(r, LOD ? 18 : 12, LOD ? 12 : 8);
const cap = (r, len) => new THREE.CapsuleGeometry(r, Math.max(.02, len - 2 * r), LOD ? 5 : 3, LOD ? 12 : 8);
const US = new THREE.SphereGeometry(1, LOD ? 20 : 12, LOD ? 14 : 9); // one shared ball, scaled wherever a round shape is needed
const flat = (geo, c, x, y, z) => { const m = new THREE.Mesh(geo, typeof c === "number" ? mat(c) : c); m.rotation.x = -Math.PI / 2; m.position.set(x, y, z); m.receiveShadow = true; scene.add(m); return m; };
// painted textures, drawn once on small canvases: grass, mown lawn, gravel, paving, boards, roof shingles
const tex = (S, draw, rx = 1, ry = rx) => { const c = document.createElement("canvas"); c.width = c.height = S; draw(c.getContext("2d"), S); const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
const speck = (g, S, n, cols, r0, r1, a = 1) => { g.globalAlpha = a; for (let i = 0; i < n; i++) { const x = rnd() * S, y = rnd() * S, r = r0 + rnd() * (r1 - r0); g.fillStyle = cols[i % cols.length]; for (const dx of [-S, 0, S]) for (const dy of [-S, 0, S]) { g.beginPath(); g.arc(x + dx, y + dy, r, 0, 7); g.fill(); } } g.globalAlpha = 1; };
const tm = (map, c = 0xffffff, r = .95) => surface({ map, color: c, roughness: r });
// flat ground pieces have rounded corners, and their texture is pinned to the world so overlapping pieces line up
const rr = (w, d, r) => { const s = new THREE.Shape(), x = -w / 2, y = -d / 2; r = Math.min(r, w / 2, d / 2); s.moveTo(x + r, y); s.lineTo(x + w - r, y); s.quadraticCurveTo(x + w, y, x + w, y + r); s.lineTo(x + w, y + d - r); s.quadraticCurveTo(x + w, y + d, x + w - r, y + d); s.lineTo(x + r, y + d); s.quadraticCurveTo(x, y + d, x, y + d - r); s.lineTo(x, y + r); s.quadraticCurveTo(x, y, x + r, y); return s; };
const worldUV = (geo, ox, oz, tile) => { const p = geo.attributes.position, uv = geo.attributes.uv; for (let i = 0; i < p.count; i++) uv.setXY(i, (ox + p.getX(i)) / tile, (oz - p.getY(i)) / tile); return geo; };
const slab = (w, d, r, m, x, y, z, tile) => { const geo = new THREE.ShapeGeometry(rr(w, d, r), 6); if (tile) worldUV(geo, x, z, tile); return flat(geo, m, x, y, z); };
const rects = [], block = (x, z, w, d, pad = .6) => rects.push([x - w / 2 - pad, z - d / 2 - pad, x + w / 2 + pad, z + d / 2 + pad]), blocked = (x, z) => rects.some(r => x > r[0] && x < r[2] && z > r[1] && z < r[3]);
const inst = (geo, m, list) => { const im = new THREE.InstancedMesh(geo, m, list.length), o = new THREE.Object3D(), c = new THREE.Color(); list.forEach((q, i) => { o.position.set(q.x, q.y, q.z); o.rotation.set(q.rx || 0, q.ry || 0, q.rz || 0); o.scale.set(q.sx ?? q.s ?? 1, q.sy ?? q.s ?? 1, q.sz ?? q.s ?? 1); o.updateMatrix(); im.setMatrixAt(i, o.matrix); if (q.c !== undefined) im.setColorAt(i, c.set(q.c)); }); im.castShadow = im.receiveShadow = true; scene.add(im); return im; };
function sign(name, sub, c, x, y, z, big) { const el = document.createElement("div"); el.className = "zone" + (big ? " big" : ""); el.style.setProperty("--c", hex(c)); el.innerHTML = `<b>${esc(name)}</b>${sub ? `<small>${esc(sub)}</small>` : ""}`; ov.appendChild(el); zoneEls.push([el, new THREE.Vector3(x, y, z), { name, sub: sub || "", c: hex(c), big: !!big }]); }
function printOn(parent,txt,w,h,x,y,z,ink,alpha=1,pitch=0,badge="",bg=""){
 const c=document.createElement("canvas");c.width=badge?256:768;c.height=Math.round(c.width*h/w);
 const g=c.getContext("2d"),H=c.height;
 if(bg){g.fillStyle=bg;g.beginPath();g.arc(c.width/2,H/2,H/2,0,Math.PI*2);g.fill()}
 if(badges[badge])g.drawImage(badges[badge],c.width/2-H*.36,H*.14,H*.72,H*.72);
 else {
  g.fillStyle=ink;g.textAlign="center";g.textBaseline="middle";
  g.font="900 "+Math.floor(H*.8)+"px Arial";
  g.fillText(txt,c.width/2,H*.53,c.width*(badge ? .68 : .94));
 }
 const map=new THREE.CanvasTexture(c);map.colorSpace=THREE.SRGBColorSpace;map.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
 const o=put(new THREE.PlaneGeometry(w,h),new THREE.MeshBasicMaterial({map,transparent:true,opacity:alpha,depthWrite:false,toneMapped:false}),x,y,z,parent);
 o.rotation.x=pitch;o.castShadow=o.receiveShadow=false;return o;
}
// fireflies at night, and specks of pollen drifting in the sun
const dust = (n, c, size, r0, r1, y0, y1, sp) => { const p = new Float32Array(n * 3), ph = new Float32Array(n); for (let i = 0; i < n; i++) { const a = rnd() * 6.283, r = r0 + Math.sqrt(rnd()) * (r1 - r0); p[i * 3] = Math.cos(a) * r; p[i * 3 + 1] = y0 + rnd() * (y1 - y0); p[i * 3 + 2] = Math.sin(a) * r; ph[i] = rnd(); }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(p, 3)); g.setAttribute("ph", new THREE.BufferAttribute(ph, 1));
  const m = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false, uniforms: { uT: TU, uPR: PRU, col: { value: new THREE.Color(c) }, size: { value: size }, sp: { value: sp }, op: { value: 1 } },
    vertexShader: "uniform float uT, uPR, size, sp; attribute float ph; varying float vA; void main(){ vec3 q = position; float w = uT * sp + ph * 40.; q += vec3(sin(w * .7 + ph * 9.) * 1.1, sin(w * 1.1) * .35, cos(w * .6 + ph * 5.) * 1.1); vA = .35 + .65 * pow(.5 + .5 * sin(w * 2.3 + ph * 60.), 2.); vec4 mv = modelViewMatrix * vec4(q, 1.); gl_Position = projectionMatrix * mv; gl_PointSize = clamp(size * uPR * 110. / -mv.z, 1.5 * uPR, 9. * uPR); }",
    fragmentShader: "uniform vec3 col; uniform float op; varying float vA; void main(){ float d = length(gl_PointCoord - .5); gl_FragColor = vec4(col, smoothstep(.5, .05, d) * vA * op);\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}" }));
  m.frustumCulled = false; scene.add(m); return m; };
const glowT = (() => { const c = document.createElement("canvas"); c.width = c.height = 128; const x = c.getContext("2d"), g = x.createRadialGradient(64, 64, 0, 64, 64, 64); g.addColorStop(0, "rgba(255,255,255,1)"); g.addColorStop(.4, "rgba(255,255,255,.5)"); g.addColorStop(1, "rgba(255,255,255,0)"); x.fillStyle = g; x.fillRect(0, 0, 128, 128); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; })();
const poolG = new THREE.CircleGeometry(1, 40), ringG = new THREE.RingGeometry(1.5, 1.66, 56), pingG = new THREE.RingGeometry(1.5, 1.58, 56), beamG = new THREE.CylinderGeometry(.2, 1.5, 9, 28, 1, true); beamG.translate(0, 4.5, 0); let workN = 1;
function spot(a, t) {
  const on = a.work && a.pose === "desk" && a.walkT >= 1;
  if (!on) { if (a.spot) a.spot.visible = false; return; }
  if (!a.spot) { const g = new THREE.Group(), c = new THREE.Color(colOf(a.s)).lerp(new THREE.Color(0xfff1cf), .45);
    const pool = new THREE.Mesh(poolG, new THREE.MeshBasicMaterial({ map: glowT, color: 0xffe6ad, transparent: true, opacity: .3, blending: THREE.AdditiveBlending, depthWrite: false, fog: false })); pool.rotation.x = -Math.PI / 2; pool.position.y = .14; pool.scale.setScalar(2.7);
    const beam = new THREE.Mesh(beamG, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: 2, blending: THREE.AdditiveBlending, fog: false, uniforms: { col: { value: c }, a: { value: .3 } },
      vertexShader: "varying vec3 vN; varying float vY; void main(){ vN = normalMatrix * normal; vY = uv.y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
      fragmentShader: "uniform vec3 col; uniform float a; varying vec3 vN; varying float vY; void main(){ float e = pow(abs(normalize(vN).z), 1.6); gl_FragColor = vec4(col, a * e * pow(max(1. - vY, 0.), 1.5));\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}" }));
    const lit = new THREE.Color(colOf(a.s)).lerp(new THREE.Color(0xffffff), .2), flatRing = (geo, o) => { const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: lit, transparent: true, opacity: o, depthWrite: false, fog: false })); m.rotation.x = -Math.PI / 2; m.position.y = .16; return m; };
    for (const m of [pool, beam, flatRing(ringG, .9), flatRing(pingG, .6)]) { m.userData.noAO = true; m.raycast = () => {}; g.add(m); } scene.add(g); a.spot = g; }
  const s = a.spot, k = .86 + Math.sin(t * 2.1 + a.g.userData.phase) * .14; s.visible = true; const sq = a.q || 1, sy = a.py || 0, gs = sy ? 1.02 * sq : 1.3 * (a.fit ?? 1); s.position.set(a.home.x, 0, a.home.z + (sy ? .3 * K * sq : 0)); s.scale.set(gs, 1, gs); s.children[0].position.y = sy + .14; s.children[0].scale.setScalar(sy ? 1.9 : 2.7); s.children[1].position.y = sy;
  const few = Math.min(1, 1.9 / Math.sqrt(workN)); s.children[0].material.opacity = .5 * k * few; s.children[1].material.uniforms.a.value = (night ? .5 : .4) * k * few;
  const q = (t * .55 + a.g.userData.phase) % 1; s.children[2].scale.setScalar(1.14 + (k - .86) * .2); s.children[3].scale.setScalar(1.14 * (1 + q * (.14 + .24 * few))); s.children[3].material.opacity = .6 * (1 - q) * (1 - q);
}

const TREATS=96, dm=new THREE.Object3D();
function popTreats(t) {
  let n = 0; const per = workN > 8 ? 1 : workN > 3 ? 2 : 3;
  for (const a of agents.values()) { if (!a.spot || !a.spot.visible) continue; const ph = a.g.userData.phase;
    for (let k = 0; k < per && n < TREATS; k++) { const q = (t * .42 + ph + k / per) % 1, up = 1 - (1 - q) * (1 - q), side = Math.sin(ph * 7 + k * 2.4 + Math.floor(t * .42 + ph + k / per) * 1.9);
      const Q = K * (a.q || 1); dm.position.set(a.home.x + side * .7 * q * Q, (a.py || 0) + (1.45 + up * 1.55) * Q, a.home.z + (.92 - q * .3) * Q); dm.rotation.set(t * 2.2 + k, t * 1.4 + k * 2, side + q * 4);
      dm.scale.setScalar(Q * .72 * Math.sin(Math.min(1, q * 6) * Math.PI / 2) * (1 - q * q * q)); dm.updateMatrix(); treats.setMatrixAt(n++, dm.matrix); } }
  treats.count = n; treats.instanceMatrix.needsUpdate = true;
}
// finishing: soft contact shadows, a night glow, a gentle toy-town blur at the top and bottom, and a light colour grade
let composer = null, fx = {};
const VS = "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }";
const BLUR = "uniform sampler2D tDiffuse; uniform vec2 dir; uniform float focus, band, amount; varying vec2 vUv; void main(){ float r = max(0., abs(vUv.y - focus) - band) * amount; vec4 s = vec4(0.); float ws = 0.; for (int i = -4; i <= 4; i++) { float w = 1. - abs(float(i)) / 5.; s += texture2D(tDiffuse, vUv + dir * r * float(i) / 4.) * w; ws += w; } gl_FragColor = s / ws; }";
const GRADE = "uniform sampler2D tDiffuse; uniform float sat, vig, sharp, con; uniform vec2 px; uniform vec3 warm, cool; varying vec2 vUv; void main(){ vec4 c = texture2D(tDiffuse, vUv); vec3 b = (texture2D(tDiffuse, vUv + vec2(px.x, 0.)).rgb + texture2D(tDiffuse, vUv - vec2(px.x, 0.)).rgb + texture2D(tDiffuse, vUv + vec2(0., px.y)).rgb + texture2D(tDiffuse, vUv - vec2(0., px.y)).rgb) * .25; c.rgb = max(c.rgb + clamp(c.rgb - b, -.12, .12) * sharp, 0.); float l = dot(c.rgb, vec3(.2126, .7152, .0722)); c.rgb = mix(vec3(l), c.rgb, sat); c.rgb *= mix(cool, warm, smoothstep(.04, .6, l)); c.rgb = pow(c.rgb / .2, vec3(con)) * .2; c.rgb *= 1. - vig * smoothstep(.45, 1.05, length(vUv - .5) * 1.35); gl_FragColor = c; }";
async function initPost() {
  if (composer || !level) return;
  try {
    const [{ EffectComposer }, { RenderPass }, { GTAOPass }, { UnrealBloomPass }, { ShaderPass }, { OutputPass }] = await Promise.all(["EffectComposer", "RenderPass", "GTAOPass", "UnrealBloomPass", "ShaderPass", "OutputPass"].map(n => import(`three/addons/postprocessing/${n}.js`)));
    const sz = renderer.getDrawingBufferSize(new THREE.Vector2()), c = new EffectComposer(renderer, new THREE.WebGLRenderTarget(sz.x, sz.y, { type: THREE.HalfFloatType, samples: 4 }));
    c.addPass(new RenderPass(scene, cam));
    const ao = new GTAOPass(scene, cam, sz.x, sz.y); ao.blendIntensity = .9; ao.updateGtaoMaterial({ radius: 1.1, distanceExponent: 1.3, thickness: 1.4, scale: 1.2, samples: 12 }); ao.updatePdMaterial({ radius: 5, rings: 2, samples: 12 });
    // the soft shading is worked out at screen-point size, not device-pixel size: a quarter of the work on sharp screens, and it is a soft effect anyway
    const aoSize = ao.setSize.bind(ao); ao.setSize = (w, h) => { const q = Math.min(1, 1.15 / renderer.getPixelRatio()); aoSize(Math.round(w * q), Math.round(h * q)); }; ao.setSize(sz.x, sz.y);
    ao.overrideVisibility = function () { const cache = this._visibilityCache; this.scene.traverse(o => { cache.set(o, o.visible); if (o.isPoints || o.isLine || o.userData.noAO) o.visible = false; }); };
    c.addPass(ao);
    const bloom = new UnrealBloomPass(new THREE.Vector2(sz.x, sz.y), .55, .6, .8); c.addPass(bloom);
    const blur = (x, y) => new ShaderPass({ uniforms: { tDiffuse: { value: null }, dir: { value: new THREE.Vector2(x, y) }, focus: { value: .5 }, band: { value: .27 }, amount: { value: .015 } }, vertexShader: VS, fragmentShader: BLUR });
    const bh = blur(1, 0), bv = blur(0, 1); c.addPass(bh); c.addPass(bv);
    const grade = new ShaderPass({ uniforms: { tDiffuse: { value: null }, sat: { value: 1.1 }, vig: { value: .13 }, sharp: { value: .45 }, con: { value: 1.07 }, px: { value: new THREE.Vector2(.001, .001) }, warm: { value: new THREE.Vector3(1.03, 1, .95) }, cool: { value: new THREE.Vector3(.95, .99, 1.07) } }, vertexShader: VS, fragmentShader: GRADE }); c.addPass(grade);
    c.addPass(new OutputPass());
    fx = { ao, bloom, bh, bv, grade }; composer = c; setNight(night); resize();
  } catch (e) { console.warn("Town effects are unavailable, showing the plain picture.", e); level = 0; }
}

const plates = new Set();
function nameplate(title,bg,ink) {
  const canvas = document.createElement("canvas");
  canvas.width = 1536; canvas.height = 256;
  const ctx = canvas.getContext("2d");
  const glaze = ctx.createLinearGradient(384,0,1152,0);
  glaze.addColorStop(0,"#c6ac89");
  glaze.addColorStop(.25,"#fff3d8");
  glaze.addColorStop(.52,"#fff9e8");
  glaze.addColorStop(.8,"#faedce");
  glaze.addColorStop(1,"#c6ac89");
  ctx.fillStyle = bg||glaze; ctx.fillRect(0,0,1536,256);
  ctx.fillStyle = ink||"#241c17"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.font = "900 100px Arial";
  const words = title.trim().split(/\s+/), measure = t => ctx.measureText(t).width;
  let lines = [title], score = Infinity;
  if (measure(title) > 510) {
    for (let i=1; i<words.length; i++) {
      const pair = [words.slice(0,i).join(" "),words.slice(i).join(" ")];
      const cost = Math.max(...pair.map(measure));
      if (cost < score) { score = cost; lines = pair; }
    }
  }
  const size = Math.min(lines.length === 1 ? 122 : 105, 49000 / Math.max(1,...lines.map(measure)));
  ctx.font = "900 " + Math.max(78,size) + "px Arial";
  lines.forEach((line,i) => ctx.fillText(line,768,134 + (i-(lines.length-1)/2)*101,490));
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace;
  map.anisotropy = Math.min(8,renderer.capabilities.getMaxAnisotropy());
  return new THREE.MeshBasicMaterial({map,toneMapped:false});
}
function discardStageGroup(group) {
  const plate = group.userData.plate;
  if (plate) {
    plates.delete(plate);
    plate.material.map.dispose();
    plate.material.dispose();
  }
  remove(group);
}
function faceNames() {
  for (const plate of plates) {
    const g = plate.parent;
    plate.rotation.y = Math.PI + Math.atan2(cam.position.x-g.position.x,cam.position.z-g.position.z-.3*g.scale.z);
  }
}


function plate(grp,geometry,name,bg,ink){
 const face=put(geometry,nameplate(name||"Working",bg,ink),0,-.67,.3,grp);
 face.userData.prop=1;
 face.scale.y=1.18;
 face.receiveShadow=false;
 grp.userData.plate=face;
 plates.add(face);
 return face;
}
const G={ring:new THREE.RingGeometry(.6,.78,28)};
const agents = new Map(); let data = { sessions: [] }, selected = null, labelMode = "none", night = false;
const slotCount={};
function pickBreed(id) { let i = hash(id) % BREEDS.length; const min = Math.min(...breedUse); for (let k = 0; k < BREEDS.length && breedUse[i] > min; k++) i = (i + 1) % BREEDS.length; breedUse[i]++; return i; }
const yardCounts = {};
function napPos(i, count=15){
  const z=D.off, cols=Math.max(5,Math.ceil(Math.sqrt(count*5/3))), rows=Math.max(3,Math.ceil(count/cols));
  const m=new THREE.Vector3(z.x+((i%cols+.5)/cols-.5)*z.w,0,z.z+((Math.floor(i/cols)+.5)/rows-.5)*z.d);
  m.q=Math.min(5/cols,3/rows);
  return m;
}
function slotPos(zone, i) {
  if(zone==="off") return napPos(i,yardCounts.off);
  if (homeRow.includes(zone)) {
    const z=D[zone], cols=Math.max(3,Math.ceil(Math.sqrt(yardCounts[zone] || 1)));
    const step=9.6/cols;
    const point=new THREE.Vector3(z.x+(i%cols-(cols-1)/2)*step,0,z.z-4.8+step*(Math.floor(i/cols)+.5));
    point.q=3/cols;
    return point;
  }
  const z = D[zone], cols = Math.max(2, Math.floor((z.w - 2) / 2.9)), sp = zone === "park" ? 2.9 : 3.2;
  const col = i % cols, row = Math.floor(i / cols);
  const x = z.x - z.w / 2 + 1.5 + col * ((z.w - 3) / Math.max(1, cols - 1)), zz = z.z - z.d / 2 + 2 + row * sp;
  return new THREE.Vector3(x, 0, Math.min(zz, z.z + z.d / 2 + (zone === "clock" ? 1.5 : 3)));
}
// Keep resting places stable until the crowd outgrows the grid.
const parkOf = new Map(); let parkSpots = [], parkCap = 0, parkStep = 3.2, parkQ = 1;
function parkGrid(n) {
  const cap = Math.ceil((n + 4) / 12) * 12; if (cap === parkCap) return; parkCap = cap; parkOf.clear();
  const z = D.park, x0 = z.x - z.w / 2 + 1.2, x1 = z.x + z.w / 2 - 1.2, z0 = z.z - z.d / 2 + 1.3, z1 = z.z + z.d / 2 - 1.3, hx = z.x + 1, hz = z0 + 6;
  for (parkStep = 3.2; parkStep > 1.55; parkStep -= .1) {
    parkSpots = []; const s = parkStep, j = Math.min(.45, Math.max(0, s - 1.9) * .3), ox = ((x1 - x0) % s) / 2; let r = 0;
    for (let zz = z0; zz <= z1 + .01; zz += s * .866, r++) for (let xx = x0 + ox + (r % 2 ? s / 2 : 0); xx <= x1 + .01; xx += s) {
      const h = hash("park" + r + "/" + Math.round(xx * 10)), px = xx + ((h % 100) / 50 - 1) * j, pz = zz + (((h >>> 8) % 100) / 50 - 1) * j;
      if (!parkObs.some(o => Math.hypot(px - o[0], pz - o[1]) < o[2] + .5)) parkSpots.push({ x: px, z: pz, d: Math.hypot(px - hx, (pz - hz) * .85), id: null });
    }
    if (parkSpots.length >= cap) break;
  }
  parkSpots.sort((a, b) => a.d - b.d); parkQ = Math.min(1, Math.max(.7, parkStep / 2.7)) * (theme.spacing||1);
}
function parkPos(id) {
  let i = parkOf.get(id);
  if (i == null) { i = parkSpots.findIndex(p => !p.id); if (i < 0) i = hash(id) % parkSpots.length; parkSpots[i].id = id; parkOf.set(id, i); }
  return new THREE.Vector3(parkSpots[i].x, 0, parkSpots[i].z);
}
// Preserve platform assignments until a change in headcount requires a different layout.
const CW = 3.7, RD = 4.3, CAPS = [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 14, 16, 18, 20, 24, 30, 36, 48, 60, 80], stageOf = new Map(); let stageL = { n: 0, rows: 1, cols: 1, q: 2 }, stageSlots = [], stageOrder = [];
function stageFit(n) { const z = D.jobs, W = z.w - 1.6, Dp = z.d - .6; let best = null;
  for (let rows = 1; rows <= 6; rows++) { const cols = Math.ceil(n / rows), q = Math.min(2, W / ((cols + (rows > 1 ? .5 : 0)) * CW), Dp / ((rows - 1) * RD + 3.3)); if (!best || q > best.q * 1.12) best = { n, rows, cols, q }; }
  stageL = best; stageOf.clear(); stageSlots = new Array(n).fill(null);
  stageOrder = stageSlots.map((_, i) => i).sort((a, b) => Math.floor(a / best.cols) - Math.floor(b / best.cols) || Math.abs(a % best.cols - (best.cols - 1) / 2) - Math.abs(b % best.cols - (best.cols - 1) / 2)); }
function stageGrid(n) { if (!n) return; let ci = CAPS.findIndex(c => c >= n); const cap = ci < 0 ? n : CAPS[ci], cur = CAPS.indexOf(stageL.n); if (ci < 0) ci = CAPS.length;
  if (stageL.n && n <= stageL.n && (cur < 0 || ci >= cur - 1)) return; stageFit(cap); }
function stageSlot(id) { let i = stageOf.get(id); if (i == null) { i = stageOrder.find(k => stageSlots[k] == null) ?? 0; stageSlots[i] = id; stageOf.set(id, i); } return i; }
function stagePos(i) { const { rows, cols, q } = stageL, z = D.jobs, row = Math.floor(i / cols), col = i % cols;
  const p = new THREE.Vector3(z.x + (col - (cols - 1) / 2 + (rows > 1 ? (row % 2 ? .25 : -.25) : 0)) * CW * q, 0, z.z + ((rows - 1) / 2 - row) * RD * q - .3 * K * q); p.q = q; p.py = (1.95 + row * .7) * q; return p; }
// ---- roads: every walk goes from a building out to the main north-south road (x = 0), along it, then out to the new place ----
const FRONT = new Set(["clinic", "clock", "off"]);
const WP = (x, z) => new THREE.Vector3(x, 0, z);
function access(p, zone) { // the points from a place out to the main road
  if (zone === "jobs") return [WP(p.x, 48.6), WP(Math.sign(p.x) * 1.2, 46.4), WP(0, 42)];
  if (homeRow.includes(zone)) {
    const z=D[zone], edge=z.z+z.d/2, side=z.x+(p.x>z.x?4.65:-4.65);
    return [WP(side,edge-2.3), WP(side,-4), WP(Math.sign(side)*4,-4), WP(Math.sign(side)*4,-1.5), WP(0,-1.5)];
  }
  if (zone==="hq") return [WP(p.x, -4), WP(0, -4)];
  if (FRONT.has(zone)) return [WP(Math.sign(p.x || 1) * 22, 29.6), WP(0, 29.6)];
  return [WP(0, Math.max(-28, Math.min(40, p.z)))]; }
function route(from, fromZone, to, toZone, midWalk) {
  if (fromZone === toZone && !midWalk) return [from.clone().setY(0), to.clone().setY(0)];
  const pts = [from.clone().setY(0), ...(midWalk ? [WP(0, Math.max(-28, Math.min(42, from.z)))] : access(from, fromZone)), ...access(to, toZone).reverse(), to.clone().setY(0)];
  return pts.filter((q, i) => !i || q.distanceTo(pts[i - 1]) > .05); }
const WALK = 8, sinking = [], leavers = [];
function lowerPlatform(a) {
  const top = a.platY || 0, q = a.q || 1; if (!a.props.length || top < .05) return null;
  const g = { objs: a.props, y: top, rate: Math.max(.5, top / (2.6 + 3.4 * Math.min(1, top / 14))), end: -2.8 * K * q, seat: (a.seatY || .5) * K * q, work: a.work, dz: (a.work ? a.b.workDz : a.b.deskDz) * K * q };
  sinking.push(g); a.props = []; a.screen = null; a.ride = g; return g; }
function setOff(a, home, zone) {
  const mid = !!a.route; a.route = route(a.g.position, a.zone, home, zone, mid); a.routeI = 1; a.hop = a.g.position.y; }
function travel(a, t, dts) { const g = a.g, R = a.rig, b = a.b, ph = g.userData.phase;
  if (a.ride) { const r = a.ride; if (r.y > 0) { g.position.y = Math.max(0, r.y) + r.seat; g.rotation.set(0, 0, 0); setPose(R, b, "desk", t, ph); return true; } a.ride = null; a.hop = g.position.y; }
  if (!a.route) return false;
  let left = WALK * dts; const P2 = a.route;
  while (left > 0 && a.routeI < P2.length) { const nx = P2[a.routeI], d = Math.hypot(nx.x - g.position.x, nx.z - g.position.z);
    if (d <= left) { g.position.x = nx.x; g.position.z = nx.z; left -= d; a.routeI++; } else { g.position.x += (nx.x - g.position.x) / d * left; g.position.z += (nx.z - g.position.z) / d * left; left = 0; } }
  const end = P2[P2.length - 1], rest = Math.hypot(end.x - g.position.x, end.z - g.position.z);
  if (a.routeI >= P2.length) { a.route = null; return false; }
  const nx = P2[a.routeI]; g.lookAt(nx.x, g.position.y, nx.z);
  // hop down off the lowered desk over the first steps, and up onto a stage seat over the last
  const gone = WALK * .2; a.hop = Math.max(0, (a.hop || 0) - gone * dts * 6); g.position.y = a.hop;
  if (a.zone === "jobs" && !a.leaving && rest < 1.6) g.position.y = Math.max(g.position.y, (1 - rest / 1.6) * (a.seatY || .5) * K * (a.q || 1));
  setPose(R, b, "walk", t * 1.25, ph); return true; }
function stepSinking(dts) { for (let i = sinking.length - 1; i >= 0; i--) { const s = sinking[i]; s.y -= s.rate * (s.y > 0 ? 1 : 2.2) * dts;
  for (const o of s.objs) o.position.y = s.y; if (s.y <= s.end) { s.objs.forEach(discardStageGroup); sinking.splice(i, 1); } } }
// Keep departed agents moving until they reach home.
function leave(a) { const z = homeOf(a.s), d = D[z], h = hash(a.s.id), home = WP(d.x + ((h % 7) - 3) * .6, d.z + (((h >>> 3) % 5) - 2) * .5 + (z === "park" ? 4 : 0));
  a.lbl.remove(); a.leaving = true; a.need = false; world.failed?.(a.rig,false); if (a.zone !== "jobs" || !lowerPlatform(a)) clearProps(a);
  if (a.zone !== z || a.g.position.distanceTo(home) > 6) setOff(a, home, z); a.zone = z; a.fade = 0; leavers.push(a); }
function stepLeavers(t, dts) { for (let i = leavers.length - 1; i >= 0; i--) { const a = leavers[i], g = a.g;
  const want = (a.q || 1) * (a.zone === "park" ? parkQ : 1); if (a.sq == null) a.sq = want; else if (!a.ride) a.sq += (want - a.sq) * Math.min(1, dts * 1.2); const sc = a.b.s * K * a.sq; if (a.spot) a.spot.visible = false;
  if (travel(a, t, dts)) { g.scale.setScalar(sc); continue; }
  a.fade = Math.min(1, a.fade + dts / .9); g.scale.setScalar(sc * (1 - a.fade) + 1e-3); g.position.y = 0; setPose(a.rig, a.b, "sit", t, g.userData.phase);
  if (a.fade >= 1) { remove(g); if (a.spot) remove(a.spot); breedUse[a.bi]--; leavers.splice(i, 1); } } }
function towerUp(s) { const p = P(s), t0 = p.since_ms || s.started_ms; if (!t0) return 0; const min = Math.max(0, ((data && data.now_ms) || Date.now()) - t0) / 60000;
  return Math.min(7, Math.round(1.4 * Math.log2(1 + min / 20) * 4) / 4); }
const zonePos = (zone, i) => ext.position?.(zone,D) ?? (zone === "hq" ? new THREE.Vector3(D.hq.x - 3 + (i % 4) * 2, 0, D.hq.z + 4 + Math.floor(i / 4) * 2) : slotPos(zone, i));
function makeAgent(s) {

  const variant=ext.variant?.(s);
  const c=colOf(s),bi=variant==null?pickBreed(s.id):variant%BREEDS.length,b=BREEDS[bi],h=hash(s.id);
  if(variant!=null)breedUse[bi]++;
  const {g,rig}=makeCharacter(b,c,{vest:c,...ext.options?.(s)});
  g.scale.setScalar(b.s*K);
  const ring = new THREE.Mesh(G.ring, new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0, side: 2 })); ring.rotation.x = -Math.PI / 2; ring.position.y = .05; g.add(ring); rig.ring = ring;
  g.userData = { id: s.id, phase: (h % 1000) / 160, yaw: ((h >>> 4) % 628) / 100, variant: (h >>> 9) % 4 };
  g.traverse(o => o.userData.agentId = s.id);
  scene.add(g);
  const lbl = document.createElement("div"); lbl.className = "lbl"; lbl.style.setProperty("--c", hex(c)); lbl.onclick = () => select(s.id); ov.appendChild(lbl);
  lbl.style.display = "none"; return { g, rig, b, bi, lbl, props: [], s, fn: fnOf(s) };
}
function drawRuntime(g,key){
  const paths={
    script:["#174991","M39 60 H217 V196 H39 Z M78 99 L113 128 78 157 M139 157 H180"],
    wait:["#ab580b","M62 44 H194 M62 212 H194 M78 44 V74 Q78 96 128 128 Q178 160 178 182 V212 M178 44 V74 Q178 96 128 128 Q78 160 78 182 V212"],
    calendar:["#7547ac","M52 65 H204 V205 H52 Z M52 107 H204 M88 42 V78 M168 42 V78 M91 145 H110 M146 145 H165 M91 176 H110"],
    chip:["#007567","M62 62 H194 V194 H62 Z M102 102 H154 V154 H102 Z M98 32 V62 M158 32 V62 M98 194 V224 M158 194 V224 M32 98 H62 M32 158 H62 M194 98 H224 M194 158 H224"],
    stack:["#8f3890","M128 38 L222 88 128 138 34 88 Z M38 130 L128 177 218 130 M38 171 L128 218 218 171"]
  };
  const [color,path]=paths[key] || ["#38536e","M128 33 L223 128 128 223 33 128 Z M128 87 V92 M128 125 V168"];
  g.strokeStyle=color;g.lineWidth=18;g.lineJoin=g.lineCap="round";g.stroke(new Path2D(path));
}
const floorMarks = new Map();
function floorMark(group,key) {
  if (!floorMarks.has(key)) {
    const canvas=document.createElement("canvas"); canvas.width=canvas.height=256;
    const g=canvas.getContext("2d");
    g.fillStyle="#fff9eb";g.fillRect(0,0,256,256);
    g.strokeStyle="#dacfb5";g.lineWidth=5;
    g.beginPath();g.arc(128,128,125,0,Math.PI*2);g.stroke();
    g.filter="saturate(140%) contrast(125%) brightness(84%)";
    if (badges[key]) g.drawImage(badges[key],27,27,202,202);
    else if (ext.floorKey) drawRuntime(g,key);
    else {g.fillStyle="#354459";g.font="900 120px system-ui";g.textAlign="center";g.fillText((key||"•").slice(0,2),128,172,150)}
    const tex=new THREE.CanvasTexture(canvas);tex.colorSpace=THREE.SRGBColorSpace;
    tex.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
    // Coplanar with capG, using depth bias instead of a raised badge.
    const disc=new THREE.Mesh(new THREE.CircleGeometry(1.055,64), new THREE.MeshBasicMaterial({
      map:tex,toneMapped:false,polygonOffset:true,polygonOffsetFactor:-1,polygonOffsetUnits:-2
    }));
    disc.position.set(0,0,.3); disc.rotation.x=-Math.PI/2;
    disc.name="floor-"+key;disc.userData.prop=1;
    floorMarks.set(key,disc);
  }
  group.add(floorMarks.get(key).clone());
}
function clearProps(a) { a.props.forEach(discardStageGroup); a.props = []; a.screen = null; }
function addProps(a, pose, pos) {
  clearProps(a); const s = a.s, u = a.g.userData;
  const q = a.q || 1, py = a.py || 0;
  const grp = new THREE.Group(); grp.position.set(pos.x, py, pos.z); grp.scale.setScalar(K * q * (pose === "rest" ? parkQ : 1)); scene.add(grp); a.props.push(grp);
  const PP = (geo, m, x, y, z) => { const o = new THREE.Mesh(geo, typeof m === "number" ? mat(m) : m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = true; o.userData.prop = 1; grp.add(o); return o; };

  a.seatY=0;
  if(py){a.taskName=P(s).name;a.floorKey=floorKey(s)}
  world.props({a,pose,pos,grp,PP,q,py,s,u,c:colOf(s)});
}
function sync() {
  const seen = new Set(); Object.keys(slotCount).forEach(k => slotCount[k] = 0);
  const sorted = [...data.sessions].sort((a, b) => ((a.engine || "") + a.id).localeCompare((b.engine || "") + b.id));
  for (const key of [...homeRow,"off"]) yardCounts[key]=sorted.filter(s=>place(s).zone===key).length;
  const resting = new Set(sorted.filter(s => place(s).zone === "park").map(s => s.id)); parkGrid(resting.size);
  for (const p of parkSpots) if (p.id && !resting.has(p.id)) { parkOf.delete(p.id); p.id = null; }
  const onStage = new Set(sorted.filter(s => place(s).zone === "jobs").map(s => s.id)); stageGrid(onStage.size);
  for (const [id, i] of stageOf) if (!onStage.has(id)) { stageOf.delete(id); stageSlots[i] = null; }
  for (const s of sorted) {
    seen.add(s.id); let a = agents.get(s.id);
    { const li = leavers.findIndex(l => l.s.id === s.id); if (li >= 0) { const l = leavers[li]; remove(l.g); if (l.spot) remove(l.spot); breedUse[l.bi]--; leavers.splice(li, 1); } } // it came back before it got home
    if (a && a.fn !== fnOf(s)) { remove(a.g); if (a.spot) remove(a.spot); clearProps(a); a.lbl.remove(); breedUse[a.bi]--; agents.delete(s.id); a = null; } // it changed function: it comes back in its new colour
    if (!a) { a = makeAgent(s); agents.set(s.id, a); }
    a.s = s; const p = place(s), pl = P(s), work = pl.state === "working" && !pl.background; const i = slotCount[p.zone] = (slotCount[p.zone] ?? 0); slotCount[p.zone]++;
    const pos = p.zone === "park" ? parkPos(s.id) : p.zone === "jobs" ? stagePos(stageSlot(s.id)) : zonePos(p.zone, i), q = pos.q || 1, py = (pos.py || 0) + (p.zone === "jobs" ? towerUp(s) * q : 0);
    const moved = a.zone !== p.zone || a.pose !== p.pose || !a.home || a.home.distanceTo(pos) > .01 || a.q !== q;
    if (moved || a.work !== work || a.py !== py || (py && (a.taskName !== pl.name || a.floorKey !== floorKey(s)))) { a.work = work; a.q = q; a.py = py; if (moved) { const vis = a.g.position.lengthSq() > 0; if (vis) lowerPlatform(a);
      if (vis) setOff(a, pos, p.zone); else a.route = null; a.zone = p.zone; a.pose = p.pose; a.home = pos; a.walkT = 1; a.platY = vis ? 0 : a.py; } addProps(a, p.pose, pos); }
    a.need = p.pose === "flag"; world.failed?.(a.rig,p.pose==="bed");
    const html = "<b>" + esc(pl.name) + "</b><small>" + esc(pl.line || pl.state_label || "") + "</small>"; if (a._html !== html) { a.lbl.innerHTML = a._html = html; a._h = 0; } a.lbl.classList.toggle("need", a.need); a.lbl.classList.toggle("big", !!a.work);
  }
  for (const [id, a] of agents) if (!seen.has(id)) { agents.delete(id); if (a.g.position.lengthSq() > 0 && !napping) leave(a); else { remove(a.g); if (a.spot) remove(a.spot); clearProps(a); a.lbl.remove(); breedUse[a.bi]--; } }
  fitLights(); stats(); list(); strip();
}
// rings shrink until they just touch the ring next to them, so a busy yard reads as a tidy row of rings
function fitLights() { const ws = [...agents.values()].filter(a => a.work); workN = ws.length || 1;
  for (const a of ws) { let d = 9; for (const o of ws) if (o !== a) d = Math.min(d, Math.hypot(o.home.x - a.home.x, o.home.z - a.home.z)); a.fit = Math.min(1, Math.max(.36, d * .47 / 2.46)); } }
// ---------- animation ----------
const clock = new THREE.Clock(), v = new THREE.Vector3(); let fixedT = null, lastF = performance.now(), fAvg = 16, slow = 0, stepped = false, lite = false, frames = 0;
function animate() {
  if (napDrawn) return; if(detached.size&&!(frames%180))sweep(); if (napping) napDrawn = true; else requestAnimationFrame(animate); const t = fixedT ?? clock.getElapsedTime(), now = performance.now(), dt = now - lastF; lastF = now; TU.value = t; PRU.value = renderer.getPixelRatio();

  if(addon?.tick(t))return;
  if (!gfxLocked && !lite && dt < 500) { fAvg += (dt - fAvg) * .05; slow = fAvg > 42 ? slow + dt : 0; if (slow > 3000) { if (level) { level--; stepped = true; } else lite = true; slow = 0; fAvg = 16; resize(); } }
  const dts = Math.min(dt, 100) / 1000;
  for (const a of agents.values()) {
    const { g, rig: R, b } = a, u = g.userData, ph = u.phase; const q = a.q || 1, sq = (a.zone === "park" ? parkQ : 1) * q; if (a.sq == null || !g.position.lengthSq()) a.sq = sq; else if (!a.ride) a.sq += (sq - a.sq) * Math.min(1, dts * 1.2); g.scale.setScalar(b.s * K * a.sq); spot(a, t);
    if (a.zone === "jobs" && a.props.length) { const want = a.route || a.ride ? 0 : a.py || 0, cur = a.platY ?? want, rate = Math.max(.8, (a.py || 0) / 3) * dts;
      a.platY = cur + Math.max(-rate, Math.min(rate, want - cur)); a.props[0].position.y = a.platY; }
    if (travel(a, t, dts)) continue;
    g.position.copy(a.home); g.rotation.set(0, 0, 0);

    world.pose(a,t,ph,q,parkStep);
    const pick = selected === a.s.id || hover === a.s.id, inFn = fnFilter === a.fn; R.ring.material.opacity = pick ? .9 : a.need ? .5 + Math.sin(t * 5) * .3 : inFn ? .85 : 0; R.ring.material.color.set(a.need ? 0xffd34f : inFn && !pick ? FN[a.fn] : 0xffffff);
  }
  stepSinking(dts); stepLeavers(t, dts); popTreats(t); camStep(Math.min(dt, 80));
  if (fly) { const k = fly.ms ? Math.min(1, (now - fly.s) / fly.ms) : 1, e = k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2; cam.position.lerpVectors(fly.p0, fly.p1, e); ctl.target.lerpVectors(fly.t0, fly.t1, e); if (k >= 1) fly = null; }
  flags.forEach((f, i) => f.rotation.x = Math.sin(t * 2.4 + i * .7) * .28); clockHands.forEach(h => h.rotation.z = -t * .5);
  for (const m of smoke) { const u = m.userData, q = (t * .15 + u.i / 6) % 1; m.position.set(u.x + q * q * 1.7 + Math.sin(t + u.i) * .08, u.y + q * 3.6, u.z); m.scale.setScalar(.16 + q * .55); m.material.opacity = .5 * (1 - q); }

  world.tick?.(t);
  if (fx.grade && composer) fx.grade.uniforms.px.value.set(1 / composer.readBuffer.width, 1 / composer.readBuffer.height);
  if (tour) { const a = t * .08, R = HOME.p.distanceTo(HOME.t); cam.position.set(Math.cos(a) * R, R * .6, Math.sin(a) * R); ctl.target.copy(HOME.t); }
  renderer.shadowMap.needsUpdate = lite ? frames % 6 === 0 : !(frames & 1); // shadows every other frame: half the shadow work, and nothing in town moves fast enough to show it
  ctl.update(); faceNames(); if (composer && level) composer.render(); else renderer.render(scene, cam); frames++; overlay();
}
const tagY = a => (a.route || a.ride ? (a.ride ? Math.max(0, a.ride.y) : 0) - (a.pose === "desk" ? 0 : 0) : a.zone === "jobs" ? a.platY ?? a.py ?? 0 : a.py || 0) + (a.q || 1) * (a.pose === "bed" ? 1.9 : a.pose === "desk" ? a.seatY + Math.max(1.25 * a.b.s + .6, a.work ? a.b.workTop * a.b.s + .42 : 0) : (a.b.leg + 1.05) * a.b.s + .5) * K * (a.zone === "park" ? parkQ : 1);
function placeSigns(W, H, tags) {
  if (!stage.classList.contains("signs")) return;
  for (const [el] of zoneEls) if (!el._w || !(frames % 90)) { const w = el.offsetWidth; if (w) { el._w = w + 20; el._h = el.offsetHeight + 10; } }
  const boxes = tags.map(([x, y, w, h]) => [x, y + 7, w ?? (W < 600 ? 150 : 200), (h ?? (W < 600 ? 34 : 42)) + 7]);
  const reach = Math.min(96, H * .12), hit = (X, Y, el) => boxes.find(r => Math.abs(r[0] - X) < (r[2] + el._w) / 2 && Y - el._h / 2 < r[1] && r[1] - r[3] < Y + el._h / 2);
  for (const [el, p, m] of zoneEls) { v.copy(p).project(cam); if (v.z >= 1) { el.style.display = "none"; continue; } let X = (v.x * .5 + .5) * W, Y = (-v.y * .5 + .5) * H;
    if (!el._w) { el.style.display = ""; el.style.left = X + "px"; el.style.top = Y + "px"; continue; }
    let ok = !hit(X, Y, el); const X0 = X, Y0 = Y; // the nearest free spot, straight up or down first, then sideways
    for (let d = 8; !ok && d <= (m.big ? 24 : reach); d += 8) for (const [ax, ay] of SIGN_DIRS) { const x = X0 + ax * d, y = Y0 + ay * d; if (x < el._w / 2 - 12 || x > W - el._w / 2 + 12 || y < el._h / 2 || y > H - el._h / 2 || hit(x, y, el)) continue; X = x; Y = y; ok = true; break; }
    el.style.display = ok ? "" : "none"; if (!ok) continue; // no free spot close to its place: better no sign than a pile of them
    boxes.push([X, Y + el._h / 2, el._w, el._h]); el.style.left = X + "px"; el.style.top = Y + "px"; }
}
const SIGN_DIRS = [[0, -1], [0, 1], [-1, 0], [1, 0], [-.7, -.7], [.7, -.7], [-.7, .7], [.7, .7]];
const mouse = { x: 0, y: 0, in: false }; let lblRects = [], bigW = 0, curC = "";
const lblAt = (px, py) => { for (const r of lblRects) if (px >= r[1] && px <= r[3] && py >= r[2] && py <= r[4]) return r[0]; return null; };
function nearAt(px, py, slack = 1) { const W = stage.clientWidth, H = stage.clientHeight, f = H / (2 * Math.tan(cam.fov * Math.PI / 360)); let best = null, bd = 1;
  for (const a of agents.values()) { const g = a.g.position, sc = a.b.s * K * (a.q || 1) * (a.zone === "park" ? parkQ : 1), tall = a.pose === "desk"; v.set(g.x, g.y + (tall ? 1 : .55) * sc, g.z); const dist = v.distanceTo(cam.position); v.project(cam); if (v.z > 1) continue;
    const r = Math.max(12, Math.min(84, f / dist * sc * .85)) * slack, d = Math.hypot(((v.x * .5 + .5) * W - px) / r, ((-v.y * .5 + .5) * H - py) / (r * (tall ? 1.5 : 1.1))); if (d < bd) { bd = d; best = a.s.id; } }
  return best; }
function overlay() {
  const W = stage.clientWidth, H = stage.clientHeight, ph = W < 600, placed = [], rects = [];
  if (mouse.in && !(grab && grab.moved)) hover = lblAt(mouse.x, mouse.y) ?? nearAt(mouse.x, mouse.y);

  const extraHit=addon?.hover(mouse.x,mouse.y,mouse.in&&!grab);
  const cur = grab && grab.moved ? "grabbing" : mouse.in && (hover || extraHit) ? "pointer" : ""; if (cur !== curC) cv.style.cursor = curC = cur;
  let bw = 0; if (stageL.n) { const z = D.jobs; v.set(z.x, 0, z.z).project(cam); const ax = v.x, ay = v.y; v.set(z.x + CW * stageL.q, 0, z.z).project(cam); bw = Math.hypot((v.x - ax) * W / 2, (v.y - ay) * H / 2); }
  bw = Math.round(Math.max(ph ? 76 : 62, Math.min(ph ? 150 : 216, bw - 8)) / 4) * 4;
  if (bw !== bigW) { bigW = bw; ov.style.setProperty("--bw", bw + "px"); ov.style.setProperty("--bf", Math.max(ph ? 9.5 : 10.5, Math.min(ph ? 13 : 16.5, bw / 8.4)).toFixed(1) + "px"); ov.classList.toggle("tight", bw < 124); for (const a of agents.values()) a._h = 0; }
  const show = []; for (const a of agents.values()) { const id = a.s.id, pr = selected === id ? 0 : hover === id ? 1 : a.need ? 2 : labelMode === "all" || (labelMode === "working" && a.work && a.walkT >= 1) ? 3 : -1;
    if (pr < 0) { if (a._on) { a.lbl.style.display = "none"; a._on = false; } continue; } a._pr = pr; a._d = pr === 3 ? a.g.position.distanceToSquared(cam.position) : 0; show.push(a); }
  show.sort((a, b) => a._pr - b._pr || a._d - b._d);
  for (const a of show) { const id = a.s.id, big = a.work, w = big ? bigW : ph ? 150 : 190, h = big ? a._h || bigW * .34 + 22 : ph ? 34 : 40, keep = a._pr < 3;
    v.set(a.g.position.x, tagY(a), a.g.position.z).project(cam); const X = (v.x * .5 + .5) * W, Y = (-v.y * .5 + .5) * H;
    if (v.z > 1 || (active!=="dogs" && a._pr===2 && placed.some(r=>Math.abs(r[0]-X)<w && Math.abs(r[1]-Y)<h)) || (a._pr && hudBox && Y - h < hudBox[1] && X + w / 2 > hudBox[0]) || (!keep && placed.some(r => { const ar = ph && (big || r[4]) ? 6 : -3; return Math.abs(r[0] - X) < (r[2] + w) / 2 - 3 && Y - h < r[1] + ar && r[1] - r[3] < Y + ar; }))) { if (a._on) { a.lbl.style.display = "none"; a._on = false; } continue; }
    placed.push([X, Y, w, h, big]); rects.push([id, X - w / 2, Y - h, X + w / 2, Y]);
    if (!a._on) { a.lbl.style.display = ""; a._on = true; } a.lbl.style.left = X + "px"; a.lbl.style.top = Y + "px"; a.lbl.style.zIndex = 9 - a._pr * 2; a.lbl.classList.toggle("on", a._pr < 2);
    if (big && !a._h) a._h = a.lbl.offsetHeight; }
  lblRects = rects; placeSigns(W, H, placed);
}
// Frame the whole town on any screen shape: try a grid of aim points and keep the one that lets the camera sit closest
// while every yard and sign is still in view. Signs get extra room for their own width and height.
let atHome = true, fly = null; ctl.addEventListener("start", () => userMoved());
function flyTo(p, tg, ms = 850) { fly = { p0: cam.position.clone(), t0: ctl.target.clone(), p1: p, t1: tg, s: performance.now(), ms: fixedT == null && !matchMedia("(prefers-reduced-motion: reduce)").matches ? ms : 0 }; }
function fitHome(W, H) {
  const dir = (homeDir ? new THREE.Vector3(...homeDir) : W < H * .95 ? new THREE.Vector3(.14, 1, .78) : new THREE.Vector3(6, 34, 55)).normalize(), c = cam.clone(), q = new THREE.Vector3(), t = new THREE.Vector3();
  const pts = [[new THREE.Vector3(-13, 0, 31), 0], [new THREE.Vector3(16, 0, 31), 0]]; for (const k in D) { const z = D[k]; for (const sx of [-1, 1]) for (const sz of [-1, 1]) pts.push([new THREE.Vector3(z.x + sx * z.w / 2, 0, z.z + sz * z.d / 2), 0]); }
  const sw = (W < 600 ? active==="dogs"?56:32 : 82) / (W / 2), top = 1 - (W < 600 ? 96 : 124) / H, bot = -1 + (W < 600 ? 104 : 132) / H; zoneEls.forEach(([, p, m]) => pts.push([p, m.big ? sw * 1.25 : sw]));
  let best = null;
  for (let tx = -9; tx <= 6; tx += 1.5) for (let tz = -6; tz <= 34; tz += 1.5) {
    t.set(tx, 0, tz); let lo = 30, hi = 320, cy = 0;
    for (let i = 0; i < 13; i++) { const d = (lo + hi) / 2; c.position.copy(t).addScaledVector(dir, d); c.lookAt(t); c.updateMatrixWorld(); let ok = true, y0 = 1, y1 = -1;
      for (const [p, m] of pts) { q.copy(p).project(c); if (Math.abs(q.x) > .975 - m || q.y > (m ? top : .95) || q.y < bot) { ok = false; break; } y0 = Math.min(y0, q.y); y1 = Math.max(y1, q.y + (m ? 1 - top : 0)); }
      if (ok) { hi = d; cy = Math.abs(y0 + y1) / 2; } else lo = d; }
    const score = hi * (1 + cy * .25); if (!best || score < best.score) best = { score, d: hi, tx, tz };
  }
  HOME.t.set(best.tx, 0, best.tz); HOME.p.copy(HOME.t).addScaledVector(dir, best.d); ctl.maxDistance = Math.max(160, best.d * 1.6); scene.fog.near = Math.max(120, best.d * 1.3); scene.fog.far = scene.fog.near + 210;
}
let hudBox = null, homeDir = null; // where the buttons at the top of the town sit, measured on resize so a name tag never covers them
function resize() { const W = stage.clientWidth, H = stage.clientHeight; if (!W || !H) return; { const hb = document.querySelector(".at .hud")?.getBoundingClientRect(), sb = stage.getBoundingClientRect(); hudBox = hb && hb.width ? [hb.left - sb.left, hb.bottom - sb.top] : null; } renderer.setPixelRatio(Math.min(devicePixelRatio, lite ? 1.25 : level === 1 ? 1.25 : stepped && !level ? 1.5 : 2)); renderer.setSize(W, H, false); cam.aspect = W / H; cam.fov = W / H < .7 ? Math.min(70, 2 * Math.atan(Math.tan(20 * Math.PI / 180) * .7 * H / W) * 180 / Math.PI) : 40; cam.updateProjectionMatrix();
  if (composer) { const s = renderer.getDrawingBufferSize(new THREE.Vector2()); composer.setSize(s.x, s.y); fx.bh.uniforms.dir.value.set(H / W, 0); }
  fitHome(W, H); if (atHome) { cam.position.copy(HOME.p); ctl.target.copy(HOME.t); } }
addEventListener("resize", resize);
// picking
const ray = new THREE.Raycaster(), mp = new THREE.Vector2(); let down = null;
cv.addEventListener("pointerdown", e => down = [e.clientX, e.clientY]);
cv.addEventListener("pointerup", e => { if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) { down = null; return; } down = null; const r = cv.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top; mp.set(px / r.width * 2 - 1, -py / r.height * 2 + 1); ray.setFromCamera(mp, cam);

  if(!lblAt(px,py)&&addon?.click(px,py))return;
  const id = lblAt(px, py) ?? ray.intersectObjects([...agents.values()].map(a => a.g), true)[0]?.object.userData.agentId ?? nearAt(px, py, e.pointerType === "touch" ? 1.5 : 1.1); if (id) select(id, true); });
// ---------- free camera, like a strategy game ----------
// Drag the ground and it moves with the pointer. Scroll zooms in on whatever is under the pointer. Right-drag, Alt-drag or Q and E turn the view.
// W, A, S, D or the arrow keys move it while the pointer is over the town. On a touch screen: one finger moves, two fingers pinch and turn.
ctl.screenSpacePanning = false; ctl.enablePan = false; ctl.mouseButtons = { LEFT: -1, MIDDLE: THREE.MOUSE.ROTATE, RIGHT: THREE.MOUSE.ROTATE }; ctl.touches = { ONE: -1, TWO: -1 }; ctl.rotateSpeed = .6; ctl.minDistance = 3.5;
const gray = new THREE.Raycaster(), g0 = new THREE.Vector3(), g1 = new THREE.Vector3(), glide = new THREE.Vector3(), zAt = new THREE.Vector3(), kv = new THREE.Vector3(), kf = new THREE.Vector3();
const touchAt = new Map(), keys = new Set(), KEYS = { w: [0, 1], arrowup: [0, 1], s: [0, -1], arrowdown: [0, -1], a: [-1, 0], arrowleft: [-1, 0], d: [1, 0], arrowright: [1, 0] };
let grab = null, zoomV = 0, zoomOnPoint = false, over = false, fast = false;
const hint = document.createElement("div"); hint.id = "camhint"; hint.textContent = matchMedia("(pointer: coarse)").matches ? "Drag to move \u00b7 Pinch to zoom \u00b7 Two fingers to turn" : "Drag to move \u00b7 Scroll to zoom \u00b7 Right-drag to turn \u00b7 W A S D works too";
let hintOn = false; try { hintOn = !localStorage.getItem("dt-cam") && !QS.has("freeze"); } catch (e) {}
if (hintOn) { stage.appendChild(hint); setTimeout(() => hideHint(), 15000); }
function hideHint() { if (!hintOn) return; hintOn = false; hint.classList.add("off"); setTimeout(() => hint.remove(), 600); }
function userMoved() { atHome = false; fly = null; tour = false; if (hintOn) { hideHint(); try { localStorage.setItem("dt-cam", "1"); } catch (e) {} } }
// the point on the ground under a screen position, or false when that spot is sky or far out by the hills
function groundAt(cx, cy, out) { const r = cv.getBoundingClientRect(); mp.set((cx - r.left) / r.width * 2 - 1, -(cy - r.top) / r.height * 2 + 1); gray.setFromCamera(mp, cam); const d = gray.ray.direction; if (d.y > -.03) return false; const k = -gray.ray.origin.y / d.y; if (k > 500) return false; out.copy(gray.ray.origin).addScaledVector(d, k); return true; }
function clampView() { const t = ctl.target, x = Math.max(-72, Math.min(72, t.x)), z = Math.max(-68, Math.min(84, t.z)); if (x !== t.x || z !== t.z) { cam.position.x += x - t.x; cam.position.z += z - t.z; t.x = x; t.z = z; glide.set(0, 0, 0); } }
const startGrab = (id, x, y) => { glide.set(0, 0, 0); grab = groundAt(x, y, g0) ? { id, x, y, t: performance.now(), moved: false } : null; };
const townTouch = e => e.target === cv || (e.target.closest && e.target.closest("#ov") && !e.target.closest("button, a"));
let pinch = null; const pa = new THREE.Vector3(), pb = new THREE.Vector3();
function pinchState() { const [a, b] = [...touchAt.values()]; return { d: Math.max(20, Math.hypot(b[0] - a[0], b[1] - a[1])), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, ang: Math.atan2(b[1] - a[1], b[0] - a[0]) }; }
function pinchMove() { const n = pinchState(), o = pinch; pinch = n; userMoved(); glide.set(0, 0, 0);
  // 1. move: the ground under the old midpoint goes to where the fingers are now
  if (groundAt(o.x, o.y, pa) && groundAt(n.x, n.y, pb)) { pa.sub(pb); pa.y = 0; const lim = cam.position.distanceTo(ctl.target) * .5; if (pa.length() > lim) pa.setLength(lim); cam.position.add(pa); ctl.target.add(pa); }
  // 2. zoom on the point between the fingers, by how much they spread
  const d = cam.position.distanceTo(ctl.target), f = Math.min(ctl.maxDistance, Math.max(ctl.minDistance, d * o.d / n.d)) / d;
  if (Math.abs(f - 1) > 1e-4) { if (groundAt(n.x, n.y, zAt) && zAt.distanceTo(cam.position) < 4 * d + 40) { cam.position.sub(zAt).multiplyScalar(f).add(zAt); ctl.target.sub(zAt).multiplyScalar(f).add(zAt); } else cam.position.sub(ctl.target).multiplyScalar(f).add(ctl.target); }
  // 3. turn, only for a real twist, around the point between the fingers
  let da = n.ang - o.ang; da = Math.atan2(Math.sin(da), Math.cos(da)); pinch.twist = (o.twist || 0) + da;
  if (Math.abs(pinch.twist) > .12 && groundAt(n.x, n.y, zAt)) { const c = Math.cos(-da), sn = Math.sin(-da);
    for (const v of [cam.position, ctl.target]) { const ox = v.x - zAt.x, oz = v.z - zAt.z; v.x = zAt.x + ox * c + oz * sn; v.z = zAt.z - ox * sn + oz * c; } }
  clampView(); }
stage.addEventListener("pointerdown", e => { if (e.pointerType === "touch" ? !townTouch(e) : e.target !== cv) return;
  if (e.pointerType === "touch") { touchAt.set(e.pointerId, [e.clientX, e.clientY]); if (touchAt.size === 1) { pinch = null; startGrab(e.pointerId, e.clientX, e.clientY); } else { grab = null; pinch = touchAt.size === 2 ? pinchState() : null; } }
  else if (e.button === 0) { if (e.altKey) ctl.mouseButtons.LEFT = THREE.MOUSE.ROTATE; else { ctl.mouseButtons.LEFT = -1; startGrab(e.pointerId, e.clientX, e.clientY); } } }, true);
stage.addEventListener("pointermove", e => {
  if (e.pointerType === "mouse") { const r = stage.getBoundingClientRect(); mouse.x = e.clientX - r.left; mouse.y = e.clientY - r.top; mouse.in = e.target === cv; } else if (touchAt.has(e.pointerId)) { touchAt.set(e.pointerId, [e.clientX, e.clientY]); if (pinch && touchAt.size === 2) { e.preventDefault(); pinchMove(); return; } }
  if (!grab || grab.id !== e.pointerId) return; if (!grab.moved && Math.hypot(e.clientX - grab.x, e.clientY - grab.y) < 4) return;
  if (!grab.moved) { grab.moved = true; userMoved(); } if (!groundAt(e.clientX, e.clientY, g1)) return;
  g1.subVectors(g0, g1); g1.y = 0; const lim = cam.position.distanceTo(ctl.target) * .5; if (g1.length() > lim) g1.setLength(lim);
  cam.position.add(g1); ctl.target.add(g1); clampView(); const now = performance.now(), dt = Math.max(8, now - grab.t); grab.t = now; glide.lerp(g1.multiplyScalar(1 / dt), .5); }, true);
const endGrab = e => { touchAt.delete(e.pointerId); if (touchAt.size < 2) pinch = null; ctl.mouseButtons.LEFT = -1;
  if (grab && grab.id === e.pointerId) { if (!grab.moved || performance.now() - grab.t > 80) glide.set(0, 0, 0); grab = null; }
  if (e.pointerType === "touch" && touchAt.size === 1) { const [id, p] = [...touchAt][0]; startGrab(id, p[0], p[1]); if (grab) grab.moved = true; } };
for (const ev of ["gesturestart", "gesturechange"]) stage.addEventListener(ev, e => e.preventDefault(), { passive: false });
stage.addEventListener("touchmove", e => { if (e.touches.length > 1 || townTouch(e)) e.preventDefault(); }, { passive: false });
stage.addEventListener("pointerup", endGrab, true); stage.addEventListener("pointercancel", endGrab, true);
stage.addEventListener("pointerenter", () => over = true); stage.addEventListener("pointerleave", () => { over = false; mouse.in = false; hover = null; keys.clear(); });
stage.addEventListener("wheel", e => { if (e.target.closest && e.target.closest("#wk, .hud")) return; e.preventDefault(); e.stopPropagation();
  const dy = (e.deltaMode === 1 ? e.deltaY * 32 : e.deltaMode === 2 ? e.deltaY * 300 : e.deltaY) * (e.ctrlKey ? 5 : 1);
  zoomV = Math.max(-1.5, Math.min(1.5, zoomV + Math.max(-260, Math.min(260, dy)) * .0012)); zoomOnPoint = groundAt(e.clientX, e.clientY, zAt) && zAt.distanceTo(cam.position) < 4 * cam.position.distanceTo(ctl.target) + 40; userMoved(); }, { passive: false, capture: true });
const typing = () => { const el = document.activeElement; return !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable); };
addEventListener("keydown", e => { fast = e.shiftKey; if (!over || typing() || e.metaKey || e.ctrlKey || e.altKey) return; const k = e.key.toLowerCase(); if (KEYS[k] || k === "q" || k === "e" || k === "+" || k === "=" || k === "-") { keys.add(k); e.preventDefault(); userMoved(); } });
addEventListener("keyup", e => { fast = e.shiftKey; keys.delete(e.key.toLowerCase()); if (e.key === "+" || e.key === "=") { keys.delete("+"); keys.delete("="); } }); addEventListener("blur", () => keys.clear());
// one step of the camera per frame: the throw at the end of a drag, the eased zoom, and the keys
function camStep(dt) {
  if (!grab && glide.lengthSq() > 0) { cam.position.addScaledVector(glide, dt); ctl.target.addScaledVector(glide, dt); glide.multiplyScalar(Math.exp(-dt / 170)); if (glide.length() * 1000 < cam.position.distanceTo(ctl.target) * .01) glide.set(0, 0, 0); clampView(); }
  if (Math.abs(zoomV) > .0005) { const step = zoomV * (1 - Math.exp(-dt / 85)); zoomV -= step; const d = cam.position.distanceTo(ctl.target), f = Math.min(ctl.maxDistance, Math.max(ctl.minDistance, d * Math.exp(step))) / d;
    if (Math.abs(f - 1) < 1e-6) zoomV = 0; else if (zoomOnPoint) { cam.position.sub(zAt).multiplyScalar(f).add(zAt); ctl.target.sub(zAt).multiplyScalar(f).add(zAt); clampView(); } else cam.position.sub(ctl.target).multiplyScalar(f).add(ctl.target); }
  let mx = 0, mz = 0, turn = 0; for (const k of keys) { const m = KEYS[k]; if (m) { mx += m[0]; mz += m[1]; } else if (k === "q") turn += 1; else if (k === "e") turn -= 1; else { zoomV += (k === "-" ? 1 : -1) * dt * .0022; zoomOnPoint = false; } }
  const d = cam.position.distanceTo(ctl.target); kf.set(ctl.target.x - cam.position.x, 0, ctl.target.z - cam.position.z); if (kf.lengthSq() < 1e-6) kf.set(0, 0, -1); kf.normalize();
  g1.set(kf.x * mz - kf.z * mx, 0, kf.z * mz + kf.x * mx); if (g1.lengthSq() > 0) g1.setLength(d * (fast ? 1.9 : .85) / 1000); kv.lerp(g1, 1 - Math.exp(-dt / 75));
  if (kv.lengthSq() > 1e-12) { cam.position.addScaledVector(kv, dt); ctl.target.addScaledVector(kv, dt); clampView(); if (!keys.size && kv.length() * 1000 < d * .004) kv.set(0, 0, 0); }
  if (turn) { const a = turn * dt * .0015, c = Math.cos(a), sn = Math.sin(a), ox = cam.position.x - ctl.target.x, oz = cam.position.z - ctl.target.z; cam.position.x = ctl.target.x + ox * c + oz * sn; cam.position.z = ctl.target.z - ox * sn + oz * c; }
}
// ---------- detail + roster ----------
const sight = new THREE.Raycaster(), probe = new THREE.PerspectiveCamera(), SEATS = [[7, 7, 9], [-7, 7, 9], [3, 9.5, 11], [-3, 9.5, 11], [10, 8, 3], [-10, 8, 3], [6, 14, 9]];
// Pick a camera position with an unobstructed view of the selection.
function seatFor(p, a) {
  const q = a?.q || 1, py = a?.py || 0, tg = new THREE.Vector3(p.x, py + q, p.z + (py ? .3 * K * q : 0)), solid = []; scene.traverse(o => { if (o.isMesh && o.visible && !o.userData.agentId && !o.userData.noAO && !o.userData.prop) solid.push(o); });
  probe.fov = cam.fov; probe.aspect = cam.aspect; probe.near = cam.near; probe.far = cam.far; probe.updateProjectionMatrix(); let best = null;
  for (const [dx, dy, dz] of py ? [[0, 6.2 * q, 11 * q], [4.4 * q, 7 * q, 10 * q], [-4.4 * q, 7 * q, 10 * q]] : SEATS) { probe.position.set(tg.x + dx, py + dy, tg.z + dz); probe.lookAt(tg); probe.updateMatrixWorld(); let bad = 0;
    for (const nx of [-.5, 0, .5]) for (const ny of [-.45, 0, .45]) { sight.setFromCamera(mp.set(nx, ny), probe); const r = sight.ray; sight.far = Math.min(60, r.direction.y < -.01 ? -r.origin.y / r.direction.y : 60) * .8;
      if (sight.intersectObjects(solid, false).some(h => h.point.y > 1.7)) bad += nx || ny ? 1 : 3; }
    if (!best || bad < best.bad) best = { bad, pos: probe.position.clone() }; if (!bad) break; }
  return [best.pos, tg];
}
function select(id, go, stay) {
  selected = id; const a = agents.get(id); if (!a) { overview(); return; } strip();
  $("det").innerHTML = `<button class="back" id="b-back">&larr; Back to what is happening now</button><p class="breed">${esc(a.b.n)}<span class="fn" style="--c:${hex(colOf(a.s))}">${esc(fnOf(a.s))}</span></p>` + (a.zone==="jobs" ? `<p class="lead">${active==="dogs"?"Floor tile":"Engine"}: ${esc(ext.runtimeNames?.[floorKey(a.s)]||floorKey(a.s))}</p>` : "") + AP.card(a.s);
  $("b-back").onclick = () => { selected = null; overview(); };
  if (go !== false) { tour = false; atHome = false; flyTo(...seatFor(a.home, a)); }
  if (go !== false) openTool("details");
}
function overview() {
  strip(); const S = data.sessions; if (!S.length) { $("det").innerHTML = ""; return; }
  const top = AP.sorted(S.filter(s => ["needs_you", "working"].includes(P(s).state) && !P(s).background));
  const bg = AP.counts(S).background;
  $("det").innerHTML = `<h2>Right now</h2><p class="lead">${esc(AP.headline(S))}</p>` + top.map(s => { const p = P(s), a = agents.get(s.id);
    return `<div class="now" data-id="${esc(s.id)}" style="--c:${AP.color(s)}"><b>${esc(p.name)}</b><span class="st">${esc(p.line || p.state_label)}</span><p>${esc(a ? a.b.n + ". " : "")}${esc(p.ask || p.is || "")}</p><p>${p.note ? esc(p.note) + " " : ""}${esc(p.next || "")}</p></div>`; }).join("") +
    (bg ? `<p style="color:#8797b3;font-size:.8rem;margin:6px 0 0">${esc(AP.BG_NOTE(bg))}</p>` : "");
  $("det").querySelectorAll(".now").forEach(n => n.onclick = () => select(n.dataset.id));
}
const wk = document.createElement("div"); wk.id = "wk"; wk.setAttribute("role", "group"); wk.setAttribute("aria-label", "Working right now"); stage.appendChild(wk);
wk.addEventListener("wheel", e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && wk.scrollWidth > wk.clientWidth) { wk.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
let wkSig = null, hover = null; const faces = {}, faceQ = []; let faceBusy = false;
// The shared "Wall mode" button floats in the corner of the window. When it sits over the strip, the strip ends before it.
let dodgeQ = false; function dodge() { dodgeQ = false; const btn = document.querySelector(".aw-btn"), s = stage.getBoundingClientRect(), r = btn && btn.getBoundingClientRect();
  wk.style.right = r && r.width && r.top < s.bottom && r.bottom > s.bottom - wk.offsetHeight && r.left < s.right && r.right > s.left ? Math.round(s.right - r.left + 6) + "px" : "0"; }
const dodgeSoon = () => { if (!dodgeQ) { dodgeQ = true; requestAnimationFrame(dodge); } }; addEventListener("scroll", dodgeSoon, { passive: true }); addEventListener("resize", dodgeSoon);
const faceKey = a => a.bi + "|" + (colOf(a.s));
// Render one portrait between frames.
function drawFaces() {
  const k = faceQ.shift(); if (k == null) { faceBusy = false; return; } faceBusy = true;
  if (!faces[k]) { const [bi, c] = k.split("|").map(Number); try { faces[k] = shot(BREEDS[bi], c, 96, "sit", true); } catch (e) { faces[k] = ""; faceQ.length = 0; } }
  if (faces[k]) for (const el of wk.querySelectorAll(`.av[data-k="${k}"]`)) el.style.backgroundImage = `url(${faces[k]})`;
  setTimeout(drawFaces, 40);
}
function strip() {
  const W = AP.sorted(data.sessions.filter(s => { const p = P(s); return p.state === "working" && !p.background; })).map(s => agents.get(s.id)).filter(Boolean);
  const sig = W.map(a => a.s.id + "|" + faceKey(a)+"|"+P(a.s).name+"|" + (P(a.s).line || "")).join("\n");
  if (sig !== wkSig) { wkSig = sig; const x = wk.scrollLeft; wk.classList.toggle("none", !W.length);
    wk.innerHTML = `<b class="wt"><i></i>${W.length ? "Working now<em>" + W.length + "</em>" : "Nobody is working right now"}</b>` + W.map(a => { const p = P(a.s), k = faceKey(a);
      return `<button type="button" data-id="${esc(a.s.id)}" style="--c:${hex(colOf(a.s))}" title="${esc(a.b.n)}. Tap to find this ${theme.one} in town." aria-label="${esc(p.name + ", " + a.b.n + ", " + (p.line || p.state_label || "working"))}"><span class="av" data-k="${k}"${faces[k] ? ` style="background-image:url(${faces[k]})"` : ""}></span><span class="nm">${esc(p.name)}<small>${esc(p.line || p.state_label || "")}</small></span></button>`; }).join("");
    wk.scrollLeft = x; dodgeSoon();
    for (const b of wk.querySelectorAll("button")) { b.onclick = () => select(b.dataset.id, true, true); b.onpointerenter = () => hover = b.dataset.id; b.onpointerleave = () => hover = null; }
    for (const a of W) { const k = faceKey(a); if (!(k in faces) && !faceQ.includes(k)) faceQ.push(k); } if (faceQ.length && !faceBusy) { faceBusy = true; setTimeout(drawFaces, 300); }
  }
  for (const b of wk.querySelectorAll("button")) b.classList.toggle("on", b.dataset.id === selected);
}
let filter = "all";
const frow = document.createElement("div"); frow.className = "frow"; $("stats").before(frow); frow.append($("gardens"), $("stats")); const fkey = document.createElement("div"); fkey.id = "fkey"; fkey.setAttribute("role", "group"); fkey.setAttribute("aria-label", "What each agent works on"); frow.after(fkey);
function stats() {
  const S = data.sessions, c = AP.counts(S);
  const b = [["all", `Everyone ${S.length}`], ...AP.ORDER.filter(k => c[k] || k === "working").map(k => [k, `${AP.STATE[k].short} ${c[k]}`])];
  $("stats").innerHTML = b.map(([k, t]) => `<button data-f="${k}" class="${filter === k ? "on" : ""}">${k !== "all" ? `<i class="ap-dot" style="background:${AP.STATE[k].color};margin:0 6px 0 0"></i>` : ""}${t}</button>`).join("") + `<span style="color:#8797b3;padding:4px">Updated ${new Date().toLocaleTimeString("en-US", { timeZone, hour: "numeric", minute: "2-digit", second: "2-digit" })}${esc(suffix)}</span>`;
  $("stats").querySelectorAll("button").forEach(x => x.onclick = () => { filter = x.dataset.f; stats(); list(); });
  $("q").placeholder = `Search ${S.length} ${theme.many} by name or by what they do`;
  const fc = Object.create(null); for (const s of S) { const f = fnOf(s); fc[f] = (fc[f] || 0) + 1; } if (fnFilter && !fc[fnFilter]) fnFilter = null;
  fkey.innerHTML = `<span>${theme.tint} colour shows the work</span>` + Object.keys(FN).filter(f => fc[f]).map(f => `<button type="button" data-fn="${esc(f)}" class="${fnFilter === f ? "on" : ""}" aria-pressed="${fnFilter === f}" style="--c:${hex(FN[f])}" title="Show only the ${esc(f)} ${theme.many} in the list and ring them in town"><i></i>${esc(f)}<em>${fc[f]}</em></button>`).join("");
  fkey.querySelectorAll("button").forEach(x => x.onclick = () => { fnFilter = fnFilter === x.dataset.fn ? null : x.dataset.fn; stats(); list(); });
}
function list() {
  const q = $("q").value.toLowerCase().trim();
  const rows = AP.sorted(data.sessions.filter(s => (filter === "all" || P(s).state === filter) && (!fnFilter || fnOf(s) === fnFilter) && (AP.matches(s, q) || fnOf(s).toLowerCase().includes(q))));
  const groups = {}; rows.forEach(s => (groups[P(s).state] ||= []).push(s));
  const open = k => q || fnFilter || filter !== "all" || !["resting", "off", "on", "standby"].includes(k);
  $("list").innerHTML = AP.ORDER.filter(k => groups[k]).map(k =>
    `<details class="grp" ${open(k) ? "open" : ""}><summary><div class="sec"><span>${esc(AP.STATE[k].section)} · ${groups[k].filter(s => !AP.isBackground(s)).length}</span></div></summary>` +
    groups[k].filter(s => !AP.isBackground(s)).map(s => `<div class="r" style="--fn:${hex(colOf(s))}" data-id="${esc(s.id)}">${AP.line(s)}</div>`).join("") +
    (groups[k].some(AP.isBackground) ? `<p style="color:#8797b3;font-size:.76rem;margin:8px 0 2px">${esc(AP.BG_NOTE(groups[k].filter(AP.isBackground).length))}</p>` + groups[k].filter(AP.isBackground).map(s => `<div class="r" style="--fn:${hex(colOf(s))}" data-id="${esc(s.id)}">${AP.line(s)}</div>`).join("") : "") + `</details>`).join("") || `<p style="color:#8797b3">No ${theme.one} matches.</p>`;
  $("list").querySelectorAll(".r").forEach(r => r.onclick = () => { select(r.dataset.id); $("panel").scrollTop = 0; });
}
$("q").oninput = list;
let tour = false;
$("b-tour").onclick = () => { tour = !tour; atHome = false; };
$("b-reset").onclick = () => { tour = false; atHome = true; flyTo(HOME.p.clone(), HOME.t.clone()); };
function setNight(on) { night = on; $("b-night").textContent = night ? "Day" : "Night";

  const [top,mid,low,fog,floor]=night?theme.night||[0x040a20,0x0e1b44,0x22326a,0x18254f,0x0c1626]:theme.day||[0x3f8fe6,0x93c8f5,0xe3f1fb,0xcfe6f5,0x6fa055];
  skyU.top.value.set(top);skyU.mid.value.set(mid);skyU.low.value.set(low);scene.fog.color.set(fog);
  skyU.sunD.value.copy(night ? world.moon.position : SUN).normalize(); skyU.sunC.value.setRGB(...(night ? [.5, .58, .82] : [1, .93, .78])); skyU.cloudC.value.set(night ? 0x2b3766 : 0xffffff); skyU.cloudA.value = night ? .6 : .85;
  envFloor.material.color.set(floor); scene.environment = envOf(night ? "night" : "day"); scene.environmentIntensity = night ? 1 : 1; CSU.value = night ? .14 : .3;
  hemi.intensity = night ? .28 : .5; hemi.color.set(night ? 0x7088cc : 0xcfe6ff); sun.intensity = night ? .55 : 3.1; sun.color.set(night ? 0x9fb8ff : 0xffe7c4); fill.intensity = night ? 0 : .4;

  if(night && active!=="dogs"){hemi.intensity=.61;sun.intensity=1.05;fill.intensity=.27}
  world.lights(night);
  fireflies.visible = night; motes.visible = !night;
  if (fx.bloom) { fx.bloom.enabled = night || level > 1; fx.bloom.strength = night ? active==="dogs"?.6:.26 : .16; fx.bloom.radius = night ? .6 : .45; fx.bloom.threshold = night ? .8 : 1.02; } }
$("b-night").onclick = () => setNight(!night);

const machines=config.machines||ext.machines||[];
const gardenOf=config.machine||ext.machine||(s=>s.host||machines[0]?.id);
let garden=machines.find(m=>m.id===QS.get("garden"))?.id||machines[0]?.id;
let raw;
function applyGarden(){
  if(!raw||!world)return;
  const group=machines.find(m=>m.id===garden);
  if(!group?.extra){
    const sessions=raw.sessions.filter(s=>!group||gardenOf(s)===garden).map(s=>ext.prepare?.(s,raw,feedState)??s);
    data={...raw,sessions};
  }
  addon?.update(raw,garden,feedState,data);
  if(!group?.extra)sync();
  $("gardens").innerHTML=machines.map(({id,name,extra})=>{
    const rows=raw.sessions.filter(s=>gardenOf(s)===id),host=raw.hosts.find(h=>gardenOf(h)===id);
    const down=!extra && raw.hosts.length && (!host||(!host.fresh&&!QUIET[feedState]));
    const note=down?"Stopped reporting":rows.length+" "+theme.many+", "+AP.counts(rows).working+" working";
    return `<button type="button" data-g="${esc(id)}" class="${id===garden?"on":""} ${down?"down":""}" aria-pressed="${id===garden}" title="${esc(name+(extra?"":". "+note))}">${esc(name)}<em>${rows.length}</em></button>`;
  }).join("");
  document.querySelectorAll("#gardens button").forEach(b => b.onclick = () => { openTool(""); filter = "all"; fnFilter = null; $("q").value = ""; garden = b.dataset.g; selected = null; const u = new URL(location.href); u.searchParams.set("garden", garden); history.replaceState(null, "", u); applyGarden(); overview(); requestAnimationFrame(resize); });
}
// ---------- the town naps when nobody is watching ----------
// The feed behind the town only runs while someone has a page open. Opening or refreshing the page wakes it (the first
// request says so). An hour later the page stops asking and stops drawing, and says how to wake it again.
const LOADED = Date.now(), FROZEN = QS.has("freeze"), QUIET = { waking: "Waking up", asleep: "Asleep", napping: "Napping" };
let feedState = "", napping = false, napDrawn = false, pollT = 0, idleMs = 3600000, firstAsk = true;
const etTime = ms => new Date(ms).toLocaleTimeString("en-US", { timeZone, hour: "numeric", minute: "2-digit" }) + suffix;
function feedNote() {
  const H = raw.hosts || [], f = raw.feed || {}, seen = Math.max(0, ...H.map(h => h.generated_ms || 0)), last = seen ? " Showing the "+theme.group+" as it was at " + etTime(seen) + "." : "";
  const bar = (text, calm) => `<div class="stale${calm ? " calm" : ""}">${text}</div>`;
  if (napping) return bar(esc(title)+" is napping. Refresh the page to wake it." + last, true);
  if (f.wake_error) return bar("Could not wake the town: " + esc(f.wake_error) + "." + last);
  if (feedState === "waking") return bar("Waking the "+theme.group+" up. Live data arrives in about a minute." + last, true);
  if (feedState === "asleep") return bar("The town is asleep. Refresh the page to wake it." + last, true);
  if (feedState === "stuck") return bar("The town was woken at " + etTime(f.wake_ms) + " but its feed has not answered yet." + last);
  return H.filter(h => !h.fresh).map(h => bar(esc(h.host) + " stopped reporting at " + etTime(h.generated_ms) + ". What you see for it is its last known state.")).join("") + "";
}

async function readFeed(){
 const target=new URL(url);
 if(firstAsk)target.searchParams.set("wake","1");
 const response=await fetch(target,{cache:"no-store",redirect:"error"});
 if(!response.ok)throw Error("HTTP "+response.status);
 const snapshot=normalize(await response.json());
 firstAsk=false;
 return snapshot;
}
function refresh(snapshot){
 raw=snapshot;
 if(discover(raw.sessions))return install(currentModule,active);
 addColors(raw.sessions);
  feedState = napping ? "napping" : (raw.feed || {}).state || ""; idleMs = (raw.feed || {}).idle_ms || idleMs;
  applyGarden(); if (selected && agents.has(selected)) select(selected, false); else { selected = null; overview(); }
  $("stale").innerHTML = feedNote();
  window.__ready = true;

}
let asking=false;
async function poll(){
 clearTimeout(pollT);pollT=0;
 if(napping||asking||document.hidden||FROZEN&&raw)return;
 if(Date.now()-LOADED>=idleMs)return nap();
 asking=true;
 try{refresh(await readFeed())}
 catch(e){feedState="offline";$("stale").textContent="Could not load live data. "+e.message}
 finally{asking=false;if(!FROZEN&&!napping)pollT=setTimeout(poll,feedState==="waking"?5000:20000)}
}
document.addEventListener("visibilitychange", () => { if (world&&!document.hidden) poll(); });
// Lights out: night falls, one last frame is drawn, then the page stops drawing and asking until it is refreshed.
function nap() { if (napping) return; napping = true; clearTimeout(pollT); pollT = 0; feedState = "napping";
  if (raw) { applyGarden(); $("stale").innerHTML = feedNote(); }
  setNight(true);
  const el = document.createElement("div"); el.className = "nap"; el.innerHTML = `<div role="status"><b>${esc(title)} is napping</b><p>The ${theme.group} dozes off after an hour, so the town uses nothing while nobody is watching.</p><button type="button">Wake the ${theme.group}</button></div>`;
  el.querySelector("button").onclick = () => location.reload();
  openTool("");
  if (stage.clientWidth) stage.append(el);
  else {
    el.style.position="fixed";
    el.style.zIndex=60;
    townRoot.append(el);
  }
}
// Full screen: the town fills the whole screen and everything else on the page steps aside. Esc or the button brings the page back.
// Browsers that cannot put one element in full screen (iPhone Safari) still get the town filling the window.
{ const root = document.documentElement, fb = document.createElement("button"); fb.id = "b-full"; fb.textContent = "Full screen"; fb.title = "Just the town, filling the whole screen. Esc leaves."; document.querySelector(".at .hud").appendChild(fb);
  const fsOn = () => !!(document.fullscreenElement || document.webkitFullscreenElement);
  const setFull = on => { root.classList.toggle("dt-full", on); fb.textContent = on ? "Exit full screen" : "Full screen"; fullToggle.title = on ? "Exit full screen" : "Enter full screen"; fullToggle.setAttribute("aria-label",fullToggle.title); requestAnimationFrame(resize); setTimeout(resize, 250); };
  fb.onclick = () => { if (!root.classList.contains("dt-full")) { setFull(true); const rq = stage.requestFullscreen || stage.webkitRequestFullscreen; if (rq) try { const r = rq.call(stage); if (r && r.catch) r.catch(() => {}); } catch (e) {} }
    else { if (fsOn()) (document.exitFullscreen || document.webkitExitFullscreen).call(document); setFull(false); } };
  for (const ev of ["fullscreenchange", "webkitfullscreenchange"]) document.addEventListener(ev, () => { if (!fsOn() && root.classList.contains("dt-full")) setFull(false); else resize(); });
  addEventListener("keydown", e => { if (e.key === "Escape" && root.classList.contains("dt-full") && !fsOn()) setFull(false); });
  if (QS.get("full") === "1") requestAnimationFrame(()=>setFull(true)); }
// ---------- hooks for stills: the design canvas and the page preview image are rendered from this same scene ----------
let pr = null, prEnv = null;
function shot(b, collar, px = 360, mode = "sit", faceOnly = false) {
  pr ??= new THREE.WebGLRenderer({ alpha: true, antialias: true, preserveDrawingBuffer: true }); pr.setPixelRatio(1); pr.setSize(px, px, false); pr.toneMapping = THREE.NeutralToneMapping; pr.toneMappingExposure = .9; pr.outputColorSpace = THREE.SRGBColorSpace; prEnv ??= new THREE.PMREMGenerator(pr).fromScene(new RoomEnvironment(), .04).texture;
  const sc = new THREE.Scene(); sc.environment = prEnv; sc.environmentIntensity = .4; sc.add(new THREE.HemisphereLight(0xffffff, 0xb9a98c, .75)); const l = new THREE.DirectionalLight(0xfff1d6, 2.3); l.position.set(3, 6, 5); sc.add(l);
  const d = makeCharacter(b, collar); sc.add(d.g); setPose(d.rig, b, mode, .4, 0); if(d.rig.tongue)d.rig.tongue.visible = true; d.g.rotation.y = faceOnly ? .45 : .62; if (faceOnly) d.rig.cone?.removeFromParent(); d.g.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(faceOnly ? d.rig.head : d.g), c = bb.getCenter(new THREE.Vector3()), sz = bb.getSize(new THREE.Vector3()), r = Math.max(sz.x, sz.y, sz.z) * (faceOnly ? .57 : .62);
  const pc = new THREE.PerspectiveCamera(28, 1, .1, 60); pc.position.set(c.x, c.y + r * (faceOnly ? .25 : .5), c.z + r / Math.tan(14 * Math.PI / 180)); pc.lookAt(c); const cs = CSU.value; CSU.value = 0; pr.render(sc, pc); CSU.value = cs;
  release(sc);return pr.domElement.toDataURL("image/png");
}
window.__town = {

  switchTheme, get theme(){return active},
  get BREEDS(){return BREEDS},get D(){return D},
  memory:()=>({...renderer.info.memory,programs:renderer.info.programs.length,portraits:pr&&{...pr.info.memory}}),
  nap, feed: () => ({ state: feedState, napping, drawing: !napDrawn, firstAsk, idleMs, polling: !!pollT }),
  agents, setNight, level: () => level,
  freeze(t) { fixedT = t; },
  settle(n = 3) { const f0 = frames; return new Promise(r => { const k = () => frames - f0 >= n ? r(frames) : setTimeout(k, 40); k(); }); },
  info: () => ({ calls: renderer.info.render.calls, tris: renderer.info.render.triangles, park: [parkSpots.length, +parkStep.toFixed(1)], home: HOME.p.toArray().map(n => +n.toFixed(1)) }),
  view(p, t) { tour = false; atHome = false; cam.position.set(...p); ctl.target.set(...t); ctl.update(); },
  labels(mode) { labelMode = mode; },
  feedRaw(r) { refresh(normalize(r)); },
  moving: () => ({ walking: [...agents.values()].filter(a => a.route || a.ride).map(a => a.s.id), sinking: sinking.length, leavers: leavers.map(a => [a.s.id, a.zone, !!a.route, +a.fade.toFixed(2)]) }),
  // where every sign and name tag sits, as a share of the stage, so a still can carry live text on top
  overlay() {
    const W = stage.clientWidth, H = stage.clientHeight, pct = (el) => ({ x: +(parseFloat(el.style.left) / W * 100).toFixed(2), y: +(parseFloat(el.style.top) / H * 100).toFixed(2) });
    return { zones: zoneEls.filter(([el]) => el.style.display !== "none").map(([el, , m]) => ({ ...m, ...pct(el) })), tags: [...agents.values()].filter(a => a.lbl.style.display !== "none").map(a => ({ id: a.s.id, c: a.lbl.style.getPropertyValue("--c"), ...pct(a.lbl) })) };
  },
  refit(d) { homeDir = d; atHome = true; resize(); },
  camera: () => ({ p: cam.position.toArray().map(n => +n.toFixed(2)), t: ctl.target.toArray().map(n => +n.toFixed(2)), stage: { ...stageL }, hover }),
  stage(moves) { const cnt = {}, nj = moves.filter(m => m[1] === "jobs").length; if (nj) stageFit(nj); for (const [id, zone, pose, work] of moves) { const a = agents.get(id); if (!a) continue; const i = cnt[zone] = (cnt[zone] ?? -1) + 1, pos = zone === "jobs" ? stagePos(i) : zonePos(zone, i); a.q = pos.q || 1; a.py = pos.py || 0; a.zone = zone; a.pose = pose; a.home = pos; a.walkT = 1; a.route = null; a.ride = null; a.platY = a.py; a.need = pose === "flag"; a.work = !!work; a.lbl.classList.toggle("big", a.work); a._h = 0; world.failed?.(a.rig,pose==="bed"); addProps(a, pose, pos); } fitLights(); },
  home() { tour = false; atHome = true; cam.position.copy(HOME.p); ctl.target.copy(HOME.t); ctl.update(); },
  points() { const pc = n => +((n * .5 + .5) * 100).toFixed(2); return [...agents.values()].map(a => { const g = a.g.position; v.set(g.x, tagY(a), g.z).project(cam); const x = pc(v.x), y = pc(-v.y); v.set(g.x, g.y + .55 * a.b.s * K, g.z).project(cam); return { id: a.s.id, x, y, cx: pc(v.x), cy: pc(-v.y) }; }); },
  roster() { return [...agents.values()].map(a => ({ id: a.s.id, breed: a.bi, zone: a.zone, pose: a.pose })); },
  portrait(i, px = 360, mode = "sit", faceOnly = false) { return shot(BREEDS[i], 0xe4472b, px, mode, faceOnly); },
};

const townRoot = document.querySelector(".at"), drawer = $("panel");
const toolbar = document.createElement("nav");
toolbar.id = "townbar";
const toolIcons = {
 Find:"M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0M15 15l6 6",
 Filter:"M3 7h5m4 0h9M3 17h10m4 0h4M10 5a2 2 0 1 0 .01 4 2 2 0 1 0-.01-4M15 15a2 2 0 1 0 .01 4 2 2 0 1 0-.01-4",
 Roster:"M4 6h1m4 0h11M4 12h1m4 0h11M4 18h1m4 0h11",
 ...ext.icon,
 View:"M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M9 12h6m-3-3v6"
};

toolbar.innerHTML = '<h1 title="Change world"></h1><div id="quick"></div>' +
 Object.entries(toolIcons).map(([k,d])=>`<button data-tool="${k}" aria-label="${k}" title="${k}" aria-controls="panel"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg><span>${k}</span></button>`).join("");
townRoot.querySelector("h1").replaceWith(toolbar);
$("quick").before($("gardens"));
const tools = document.createElement("div");
tools.id = "viewTools";
tools.innerHTML = `<section id="townLabels" aria-labelledby="labelHeading">
  <h3 id="labelHeading">Labels</h3>
  <button type="button" id="places"></button>
</section><button id="wallView">Wall mode</button>`;
tools.querySelector("#places").before($("b-labels"));
tools.querySelector("#townLabels").after(...townRoot.querySelectorAll(".hud button"));
function labelSwitch(id, title, hint, initial, apply) {
  const button = tools.querySelector("#" + id), key = "dogtown.labels." + (id === "b-labels" ? "floating" : id);
  button.removeAttribute("title");
  button.setAttribute("role", "switch");
  button.setAttribute("aria-label", title);
  button.setAttribute("aria-describedby", id + "-hint");
  button.innerHTML = `<span>${title}<small id="${id}-hint">${hint}</small></span><i aria-hidden="true"></i>`;
  function update(on) {
    button.setAttribute("aria-checked", String(on));
    apply(on);
  }
  let enabled = initial;
  try { const saved = localStorage.getItem(key); if (saved !== null) enabled = saved === "true"; } catch {}
  update(enabled);
  button.onclick = () => {
    const on = button.getAttribute("aria-checked") !== "true";
    update(on);
    try { localStorage.setItem(key, String(on)); } catch {}
  };
}

function wording(){
  const h=toolbar.querySelector("h1");
  const picker=document.createElement("select");
  picker.setAttribute("aria-label","Change world");
  picker.id="theme";
  for(const [id,name] of Object.entries(themes))picker.add(new Option(config.titles?.[id]||name,id));
  picker.value=active;
  picker.onchange=()=>switchTheme(picker.value);
  h.innerHTML=theme.icon+"<span>"+esc(title)+"</span>";
  h.append(picker);
  toolbar.setAttribute("aria-label",title);
  document.title=title;
  townRoot.dataset.theme=active;
  townRoot.style.setProperty("--accent-town",theme.accent||"#ffdc83");
  townRoot.querySelector(".sub").textContent=config.descriptions?.[active]||theme.story;
  wk.setAttribute("aria-label",theme.many+" working right now");
  fkey.setAttribute("aria-label","What each "+theme.one+" works on");
  labelSwitch("b-labels","Floating "+theme.one+" names","Also show names above working "+theme.many,false,on=>labelMode=on?"working":"none");
  labelSwitch("places","Place names",theme.places[7].replace(/s?$/,"s")+", "+theme.places[2]+" and more",false,on=>stage.classList.toggle("signs",on));
  labelSwitch("faces","Working now","Show faces and tasks along the bottom",active!=="dogs",on=>stage.classList.toggle("faces",on));
}
tools.querySelector("#places").after(Object.assign(document.createElement("button"),{id:"faces"}));
tools.append(townRoot.querySelector(".sub"),townRoot.querySelector(".credit"));

drawer.prepend(frow,fkey,tools);
drawer.insertAdjacentHTML("afterbegin",'<div id="toolTitle"><strong></strong><button aria-label="Close" id="closeTool">×</button></div>');
fkey.after(Object.assign(document.createElement("button"),{id:"clearTown",textContent:"Clear filters"}));
$("clearTown").onclick=()=>{ filter="all"; fnFilter=null; $("q").value=""; stats(); list(); };

$("wallView").onclick=()=>{openTool("");if(document.querySelector(".aw-btn"))document.querySelector(".aw-btn").click();else $("b-full").click()};
if(!document.querySelector(".aw-btn"))$("wallView").remove();
function openTool(mode) {
 drawer.dataset.mode=mode;
 $("toolTitle").firstChild.textContent=mode==="details"?theme.one[0].toUpperCase()+theme.one.slice(1)+" details":mode;
 toolbar.querySelectorAll("[data-tool]").forEach(b=>b.setAttribute("aria-expanded",String(b.dataset.tool===mode)));
 drawer.scrollTop=0;
 if(mode==="Find") $("q").focus({preventScroll:true});
 addon?.open(mode);
}
$("closeTool").onclick=()=>openTool("");
toolbar.querySelectorAll("[data-tool]").forEach(b=>b.onclick=()=>openTool(drawer.dataset.mode===b.dataset.tool?"":b.dataset.tool));
stage.addEventListener("pointerdown",()=>openTool(""));
addEventListener("keydown",e=>{if(e.key==="Escape")openTool("");});
tools.addEventListener("click",e=>{if(["b-full","b-reset","b-tour"].includes(e.target.id)) openTool("");});
function quickCounts(){
 const counts=AP.counts(data.sessions);
 $("quick").innerHTML=["working","failed","late"].map(k=>`<button data-state="${k}"><i style="background:${AP.STATE[k].color}"></i>${counts[k]||0} ${k==="late"?"overdue":k}</button>`).join("");
 $("quick").querySelectorAll("button").forEach(b=>b.onclick=()=>{ $("clearTown").click(); filter=b.dataset.state; stats(); list(); openTool("Filter"); });
 toolbar.querySelector('[data-tool="Filter"]').classList.toggle("active",filter!=="all"||!!fnFilter);
}
new MutationObserver(quickCounts).observe($("stats"),{childList:true});
const fullToggle = document.createElement("button");
fullToggle.id="townFull";
fullToggle.type="button";
fullToggle.title="Enter full screen";
fullToggle.setAttribute("aria-label",fullToggle.title);
fullToggle.innerHTML='<svg aria-hidden="true" width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 4H4v5m11-5h5v5M4 15v5h5m11-5v5h-5"/><path d="M4 9h5V4m6 0v5h5M9 20v-5H4m16 0h-5v5"/></svg>';
fullToggle.onclick=()=>$("b-full").click();
stage.append(fullToggle);

for(const link of config.links||[]){
 if(!safeLink(link.href))continue;
 townRoot.querySelector(".credit").append(" ",Object.assign(document.createElement("a"),{href:link.href,textContent:link.name}));
}
let extra;
function extraRenderer(){return extra??=new THREE.WebGLRenderer({alpha:true,antialias:true})}

// Both renderers cache buffers. Track detached meshes too, including portrait-only parts.
const detached=new Set();
function collect(node,set){
 node.traverse(o=>{
   if(o.isInstancedMesh)set.add(o);
   if(o.geometry)set.add(o.geometry);
   if(o.material)for(const m of [].concat(o.material)){
     set.add(m);
     for(const v of Object.values(m))if(v?.isTexture)set.add(v);
   }
 });
}
function release(node){collect(node,detached)}
function remove(node){release(node);scene.remove(node)}
function sweep(){
 const live=new Set();
 for(const child of scene.children)if(!permanent.has(child))collect(child,live);
 for(const res of detached)if(!live.has(res))res.dispose();
 detached.clear();
}
function clearWorld(){
 addon?.dispose();
 addon=null;
 for(const node of [...scene.children])if(!permanent.has(node))remove(node);
 sweep();
 for(const k in envs){envs[k].dispose();delete envs[k]}
 for(const rendererInstance of [renderer,pr,extra])rendererInstance?.renderLists.dispose();
 for(const map of [agents,plates,floorMarks,parkOf,stageOf])map.clear();
 for(const list of [zoneEls,flags,clockHands,smoke,parkObs,rects,leavers,sinking,faceQ])list.length=0;
 for(const key of Object.keys(faces))delete faces[key];
 for(const key of Object.keys(mats))delete mats[key];
 wkSig=null;hover=null;lblRects=[];parkSpots=[];parkCap=0;
 stageL.n=0;ov.replaceChildren();
}
let currentModule;
function install(mod,id){
 currentModule=mod;
 discover(raw.sessions);
 if(world)clearWorld();
 active=id;theme=mod.theme;title=config.titles?.[id]||theme.name;
 districts();
 _s=20261207;
 let decoration;
 const cache=new Map(),geoM=(key,make)=>{if(!cache.has(key))cache.set(key,make());return cache.get(key)};
 const rbG=(w,h,d,r)=>geoM([w,h,d,r].join("|"),()=>new RoundedBoxGeometry(w,h,d,LOD?3:2,Math.min(r,w/2-.002,h/2-.002,d/2-.002)));
 const kit={THREE,surface,fabric,RoundedBoxGeometry,mergeGeometries,D,homeRow,K,scene,renderer,rnd,LOD,M,mat,put,box,cyl,sph,cap,US,flat,tex,speck,tm,slab,worldUV,rr,inst,block,blocked,hooked,vsT,sign,printOn,napPos,parkObs,flags,clockHands,smoke,colOf,P,floorKey,plate,hash,title,floorMark,geoM,rbG,mp,cv,ray,cam,esc,hex,$,formatTime:etTime,colors:Object.values(FN).slice(0,7),theme};
 kit.addExtra=()=>decoration??=ext.decorate?.(kit);
 kit.tools=()=>toolsForWorld(kit);
 world=mod.build(kit);
 ({BREEDS,makeCharacter,setPose}=world);
 breedUse=new Array(BREEDS.length).fill(0);
 const treatG=world.treatG;
fireflies = dust(LOD ? 110 : 50, 0xd8ff6a, 1.5, 4, 46, .35, 2.4, .5); fireflies.visible = false; fireflies.material.uniforms.col.value.multiplyScalar(2.2);
motes = dust(LOD ? 150 : 0, 0xfff6d8, .8, 2, 44, .6, 7, .22); motes.material.uniforms.op.value = .45;
treats = new THREE.InstancedMesh(treatG, surface({ color: 0xfff6e2, roughness: .55, emissive: 0xffdf9c, emissiveIntensity: .3 }), TREATS); treats.count = 0; treats.frustumCulled = false; treats.userData.noAO = true; treats.raycast = () => {}; scene.add(treats);
 addon=ext.attach?.({kit,world,decoration:kit.addExtra(),stage,cv,cam,ray,mp,zoneEls,resize,select,flyTo,drawer,release,extraRenderer});
 Object.assign(window.__town,addon?.hooks);
 wording();setNight(night);
 openTool(addon?.initial||"");
 if(window.__ready)refresh(raw);resize();
 renderer.shadowMap.needsUpdate=true;
}
async function switchTheme(id){
 if(!Object.hasOwn(themes,id)||napping)return;
 const request=++buildId;
 const mod=await import("./themes/"+id+".js");
 if(request!==buildId||napping)return;
 if(active!==id)install(mod,id);
 const dest=new URL(location.href);
 dest.searchParams.set("theme",id);
 history.replaceState(null,"",dest);
 try{localStorage.setItem("town.theme",id)}catch{}
}
let saved;
try{saved=localStorage.getItem("town.theme")}catch{}
const requested=QS.get("theme")||saved||config.theme;
const id=Object.hasOwn(themes,requested)?requested:"dogs";
const mod=import("./themes/"+id+".js");
while(!raw){
 try{raw=await readFeed()}
 catch(e){$("stale").textContent="Could not load data. "+e.message;await new Promise(done=>setTimeout(done,5000))}
}
install(await mod,id);
initPost();animate();refresh(raw);
if(!FROZEN)pollT=setTimeout(poll,feedState==="waking"?5000:20000);
return window.__town;
}

// Local axes point up Y and forward Z. Shared unit meshes keep even a large roster cheap.
function toolsForWorld(k){
 const {THREE:T,scene,LOD,put,geoM,M,mat,tex,slab,tm,theme,D,sign,rnd,plate,printOn}=k;
 const still=new T.Group(),lamps=new Map(),motions=[];
 scene.add(still);
 const cube=new T.BoxGeometry(),orb=new T.SphereGeometry(1,LOD?16:10,LOD?10:6);
 const group=(p,x=0,y=0,z=0)=>{
   const g=new T.Group();p.add(g);g.position.set(x,y,z);return g;
 };
 function shape(p,geo,c,x,y,z,w,h,d){
   const o=put(geo,c,x,y,z,p);o.scale.set(w,h,d);
   if(w+h+d<.43){o.castShadow=false;o.userData.noAO=true}
   return o;
 }
 const ball=(p,c,x,y,z,w,h=w,d=w)=>shape(p,orb,c,x,y,z,w,h,d);
 const bar=(p,c,x,y,z,w,h,d)=>shape(p,cube,c,x,y,z,w,h,d);
 const drum=(p,c,x,y,z,r,h,n=LOD?24:12,taper=1)=>shape(p,geoM("c"+n+"/"+taper,()=>k.cyl(taper,1,1,n)),c,x,y,z,r,h,r);
 const loop=(p,c,x,y,z,r,width,flat=true)=>{
   const ratio=+(width/r).toFixed(2);
   const o=shape(p,geoM("t"+ratio,()=>new T.TorusGeometry(1,ratio,LOD?8:5,LOD?32:16)),c,x,y,z,r,r,r);
   if(flat)o.rotation.x=Math.PI/2;return o;
 };
 function rod(p,c,a,b,r,taper=1,n=8){
   const v=new T.Vector3(...a),d=new T.Vector3(...b).sub(v);
   const o=drum(p,c,...v.addScaledVector(d,.5).toArray(),r,d.length(),n,taper);
   o.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),d.normalize());
   return o;
 }
 function glow(c,power=2){
   const m=M(c);m.emissive.set(c);m.emissiveIntensity=.25;lamps.set(m,power);return m;
 }
 // Only stationary scenery is instanced. Moving joints and lamps retain local transforms.
 function batch(){
   const batches=new Map();
   still.updateMatrixWorld(true);
   still.traverse(o=>{
     if(!o.isMesh)return;
     const key=o.geometry.uuid+(lamps.has(o.material)||o.material.map?o.material.uuid:"");
     if(!batches.has(key))batches.set(key,[]);
     batches.get(key).push(o);
   });
   for(const items of batches.values()){
     const a=items[0],m=a.material;
     const tint=!m.map&&!lamps.has(m);
     const mesh=new T.InstancedMesh(a.geometry,tint?mat(0xffffff):m,items.length);
     mesh.castShadow=mesh.receiveShadow=true;
     items.forEach((o,i)=>{mesh.setMatrixAt(i,o.matrixWorld);if(tint)mesh.setColorAt(i,o.material.color)});
     scene.add(mesh);
   }
   still.removeFromParent();still.clear();
 }
 // Bake fixed pieces of each head or torso once, leaving eyes and articulated limbs free.
 const baked=M(0xffffff);baked.vertexColors=true;
 function fuse(p,key){
   const parts=p.children.filter(o=>o.isMesh&&!o.material.map&&!lamps.has(o.material));
   if(!parts.length)return;
   const geo=geoM("part"+key,()=>k.mergeGeometries(parts.map(o=>{
     o.updateMatrix();
     const g=o.geometry.index?o.geometry.toNonIndexed():o.geometry.clone();
     g.applyMatrix4(o.matrix);
     const arr=new Float32Array(g.attributes.position.count*3);
     for(let i=0;i<arr.length;i+=3)o.material.color.toArray(arr,i);
     g.setAttribute("color",new T.BufferAttribute(arr,3));return g;
   })));
   p.remove(...parts);put(geo,baked,0,0,0,p);
 }
 function label(z,y=5.5,dz=0){sign(z.name,z.sub,z.c,z.x,y,z.z+dz)}
 function floor(c,draw,tile=8){
   const map=tex(512,(g,S)=>{g.fillStyle=c;g.fillRect(0,0,S,S);draw?.(g,S)});
   slab(500,500,1,tm(map),0,-.04,0,tile);
 }
 function paths(m,width=3){
   for(const [x,z,w,d] of [[0,19,width,54],[0,-4,94,width],[0,14,76,width],[0,29.6,66,width],...k.homeRow.map(i=>[D[i].x,-9,8,11])])
     slab(w,d,1,m,x,.001+rnd()*.009,z,4);
 }
 function plaque(x,y,z,name,c,w=8,h=1){
   bar(still,c,x,y,z,w,h,.26);printOn(scene,name,w*.9,h*.84,x,y,z+.14,"#fffbee");
 }
 function nightSky(c,size=12){
   const moon=ball(scene,new T.MeshBasicMaterial({color:c,fog:false}),-110,98,-176,size);
   moon.castShadow=false;moon.visible=false;
   const stars=new T.BufferGeometry(),pts=[];
   for(let i=0;i<650;i++){const a=rnd()*6.28,h=rnd()*1.5;pts.push(Math.cos(h)*Math.cos(a)*270,Math.sin(h)*270,Math.cos(h)*Math.sin(a)*270)}
   stars.setAttribute("position",new T.Float32BufferAttribute(pts,3));
   const sky=new T.Points(stars,new T.PointsMaterial({color:c,size:1.7,fog:false,sizeAttenuation:false}));
   scene.add(sky);
   return {moon,lights(night){moon.visible=sky.visible=night;for(const [m,v] of lamps)m.emissiveIntensity=night?v:.25}};
 }
 function eyes(p,x,y,z,r,iris=0x201827,aspect=1.2){
   const pair=group(p,0,y,z);
   for(const i of [-1,1]){
     ball(pair,iris,x*i,0,0,r,r*aspect,r*.64);
     ball(pair,0xfff9ed,x*i-r*.25,r*.39,r*.57,r*.26);
   }
   return pair;
 }
 function nameBand(grp,a,r,h,y,col,ink){
   const geo=geoM("name"+r,()=>new T.CylinderGeometry(r,r,1,40,1,true));
   const face=plate(grp,geo,a.taskName,col,ink);
   face.scale.y=h;face.position.y=y;
 }
 const modes={bed:"failed",rest:"rest",off:"off",lounge:"wait",flag:"ask",queue:"late"};
 function finish({variants,make,move,props,moonColor,particle,tick,lights}){
   batch();
   const sky=nightSky(moonColor);
   const BREEDS=variants.map((b,i)=>({s:1,leg:.86,workTop:2.1,workDz:0,deskDz:0,i,...b}));
   return {BREEDS,makeCharacter:make,setPose:move,props,moon:sky.moon,treatG:particle,
     pose(a,t,ph,q){
       const {g,b,rig}=a;
       const mode=a.pose==="desk"?a.work?"work":"desk":modes[a.pose];
       if(mode==="work"||mode==="desk"){
         g.position.y=(a.platY||0)+a.seatY*k.K*q;
         g.position.z+=(mode==="work"?b.workDz:b.deskDz)*k.K*q;
       }else if(mode==="rest"||mode==="off")g.rotation.y=g.userData.yaw;
       move(rig,b,mode,t,ph);
     },
     tick(t){for(const f of motions)f(t);tick?.(t)},
     lights(night){sky.lights(night);lights?.(night)}
   };
 }
 return {T,scene,S:still,D,LOD,rnd,group,ball,bar,drum,rod,loop,glow,fuse,label,plaque,floor,paths,eyes,nameBand,finish,motions};
}
