export const theme={
 name:"Phase Basin",spacing:.91,one:"Orral",many:"Orrals",group:"orbit",tint:"Clothing",accent:"#79ffea",
 icon:'<svg viewBox="0 0 32 32" fill="currentColor"><path d="M11 11Q10 6 6 5m15 6q1-5 5-6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="5" cy="4.6" r="2.6"/><circle cx="27" cy="4.6" r="2.6"/><path d="M16 9C24 9 29 13 29 19S23 30 16 30 3 25 3 19 8 9 16 9Z"/><g fill="#111722"><ellipse cx="10.5" cy="19" rx="3" ry="3.9"/><ellipse cx="21.5" cy="19" rx="3" ry="3.9"/><path d="M13 25.2q3 2.4 6 0" fill="none" stroke="#111722" stroke-width="1.8" stroke-linecap="round"/></g></svg>',
 places:["Signal Array","Dark Sector","Drift Field","Lost Orbit","Hull Repair","Your Beacon","Long Watch","Pod"],
 story:"Orrals are little green aliens with two antennae. They use the lit tips to tune the crystals of Phase Basin. The colour of their clothes shows their work. Tap an alien to read the signal.",
 day:[0x391675,0xe36fab,0xffbc8a,0xb98ccf,0x9776bb],night:[0x07082a,0x261958,0x255987,0x161332,0x261743]
};
export function build(k){
 const {T,S,D,scene,group,ball,bar,drum,rod,loop,glow,fuse,label,plaque,floor,paths,eyes,nameBand,finish,motions,rnd}=k.tools();
 const dark=0x242048,stone=0x504479,shell=0xe5dbff,ice=glow(0x41f8e7,1.36),plasma=glow(0xff6397,1.5),spark=glow(0xffdc65),sides=[-1,1];
 const shard=(p,c,x,y,z,w,h)=>k.put(k.geoM("shard",()=>new T.OctahedronGeometry()),c,x,y,z,p).scale.set(w,h,w);
 floor("#785989",(g,s)=>{
   for(let i=0;i<200;i++){
     g.beginPath();g.arc(rnd()*s,rnd()*s,rnd()*23,0,7);g.fillStyle=i%3?"#674c801a":"#daadcb19";g.fill();
   }
   g.strokeStyle="#c5839e55";g.lineWidth=4;
   for(let i=0;i<6;i++){g.beginPath();g.arc(s*.5,s*.5,45+i*37,0,7);g.stroke()}
 },22);
 paths(dark,2.5);
 for(const [x,z,w,d] of [[0,19,.2,54],[0,14,74,.2],[0,29.6,66,.2],[0,-4,89,.2]])bar(S,ice,x,.035,z,w,.032,d);
 function spires(x,z,h){
   for(let i=0;i<5;i++){
     const a=i*2.4,t=h*(.3+.7*rnd());
     const spike=drum(S,i%2?0x975582:stone,x+Math.sin(a)*1.8,t/2,z+Math.cos(a)*1.8,t*.29,t,5,.21);
     spike.rotation.z=Math.sin(a)*.2;
   }
 }
 function coral(x,z,h){
   for(let i=0;i<5;i++){
     const a=i*2.4,dx=Math.sin(a)*h*.39,dz=Math.cos(a)*h*.39,y=h*(.6+rnd()*.41);
     rod(S,0x28154f,[x,0,z],[x+dx,y,z+dz],.174,.44);
     ball(S,i%2?plasma:ice,x+dx,y,z+dz,.4,.64,.4);
   }
 }
 for(let i=0;i<90;i++){
   const a=i*2.4,x=Math.cos(a)*(67+20*rnd()),z=13+Math.sin(a)*(71+24*rnd());
   spires(x,z,6+rnd()*17);
   coral(x*.78,z*.78,4+rnd()*4);
 }
 for(const [x,z] of [[-23,-10],[27,-9],[22,27],[-19,32],[43,15],[-42,17],[14,24],[-8,21],[-11,7],[18,4],[-27,41],[30,36]])coral(x,z,4);
 function planet(x,y,z,r,c,tilt){
   const p=group(scene,x,y,z);p.rotation.z=tilt;
   ball(p,c,0,0,0,r);
   for(const i of [1.3,1.42,1.6])loop(p,i===1.42?shell:plasma,0,0,0,r*i,r*.038);
   ball(p,ice,0,0,r*1.6,r*.115);
   motions.push(t=>p.rotation.y=t*.15);
 }
 planet(-63,31,-119,19,0xff8057,-.4);planet(88,54,-139,28,0x4363ca,.53);
 planet(29,8,3,4.7,0xff7b43,-.4);
 if(!k.addExtra())planet(-30,7,4,5.5,0x68a6e6,.53);
 function pod(x,z,c,n){
   drum(S,dark,x,.48,z,4.52,.85,8,.89);
   drum(S,ice,x,1,z,3.99,.22,8);
   ball(S,c,x,3.74,z,4.28,3.62,3.3);
   loop(S,shell,x,3.72,z,4.23,.42).rotation.z=.23;
   drum(S,dark,x,3.08,z+3.05,1.8,.52,20).rotation.x=Math.PI/2;
   loop(S,ice,x,3.08,z+3.34,1.72,.125,false);
   for(const i of sides){
     rod(S,shell,[x+i*2,5,z],[x+i*3.1,8,z],.29,.1);
     shard(S,plasma,x+i*3.1,8,z,.6,1.24);
   }
   plaque(x,5.65,z+3.38,n,dark,6.45,1.15);
 }
 for(const key of k.homeRow){
   const z=D[key];pod(z.x,-25,z.c,z.name);label(z,9,-6);
   drum(S,stone,z.x,.018,z.z,5.66,.15,6);
   loop(S,ice,z.x,.109,z.z,5.2,.05);
 }
 pod(0,-8,0x61418b,D.hq.name);label(D.hq,10,-4);
 for(const z of [D.park,D.clock,D.clinic,D.off]){
   const mat=z===D.park?0x483966:dark;
   k.slab(z.w,z.d,5,mat,z.x,.075,z.z);
   for(const s of sides)bar(S,z===D.clinic?plasma:ice,z.x,.094,z.z+s*z.d*.45,z.w*.6,.049,.078);
   plaque(z.x,1,z.z+z.d/2,z.name,dark);label(z,3,z.d/2);
 }
 for(let i=0;i<15;i++){const p=k.napPos(i);drum(S,stone,p.x,.115,p.z,1.43,.17,6)}
 for(const s of sides){
   for(let i=0;i<6;i++)shard(S,i%2?plasma:ice,s*(4+i*4.55),1.8,46,.7,1.54);
   for(let i=0;i<3;i++){
     const arc=loop(S,i===1?ice:shell,s*29,2,55,4.7+i*.41,.133,false);
     arc.rotation.y=1.32;arc.rotation.z=s*.42;
   }
 }
 k.slab(62,20,9,stone,0,.021,55);k.slab(61.6,19.6,9,ice,0,.032,55);k.slab(61,19,9,dark,0,.046,55);
 for(let i=0;i<18;i++)loop(S,i%2?stone:0x805593,-25.5+i*3,.06,55,6.77,.036);
 label(D.jobs,4,7);
 // Little green aliens. Every row is one of them: skin, head, antennae, lit tip, eyes, eye colour, clothes, extras.
 const kinds=[
   ["Lime",0x8be63a,"round","perky","ball","round",0xffb52e,"poncho",""],
   ["Fern",0x3fb54a,"pear","curl","ball","tall",0x37d8d0,"overalls","freckles"],
   ["Pickle",0x2f9a45,"egg","droop","drop","round",0xffd23e,"scarf","tooth"],
   ["Clover",0x5cd04e,"bean","bow","star","wide",0xb68cff,"poncho","freckles"],
   ["Moss",0x52a83a,"block","zigzag","gem","sleepy",0xff9a4d,"overalls",""],
   ["Sprout",0xa2f068,"heart","tall","ring","round",0x4aa8ff,"scarf","freckles"],
   ["Basil",0x36a35a,"round","droop","star","tall",0xffc93c,"overalls","tooth"],
   ["Pear",0x96e65c,"pear","perky","gem","sleepy",0x43d6b5,"scarf","spots"],
   ["Mint",0x7cea90,"egg","bow","ring","wide",0xff7fae,"poncho",""],
   ["Pea",0x6fd636,"bean","tall","ball","quad",0xffb347,"overalls",""],
   ["Cactus",0x35a856,"block","curl","star","round",0xffe04d,"scarf","spots"],
   ["Kiwi",0x7ed94a,"heart","zigzag","drop","tall",0xa58bff,"poncho","freckles"],
   ["Avocado",0x45983a,"round","bow","gem","wide",0x5fe0ff,"scarf","freckles"],
   ["Jade",0x3cc76a,"pear","tall","star","quad",0xffa63d,"poncho","tooth"],
   ["Apple",0x86ee50,"egg","zigzag","ball","sleepy",0xff8a66,"overalls","spots"],
   ["Reed",0x64bb3c,"bean","curl","drop","round",0x49d3ff,"scarf",""],
   ["Pine",0x3a985c,"block","perky","ring","wide",0xffcf47,"poncho","spots"],
   ["Leaf",0x4fcf3c,"heart","droop","gem","tall",0xff9ac2,"overalls",""]
 ];
 // Width, height, depth, squareness, how much wider the top is than the chin.
 const heads={round:[.57,.45,.47,2,0],pear:[.53,.48,.46,2.1,-.2],egg:[.49,.52,.45,2,.03],bean:[.65,.385,.45,2.15,0],block:[.545,.43,.44,3,.02],heart:[.555,.46,.45,2.1,.2]};
 const variants=kinds.map(([n,skin,head,feeler,tip,eye,iris,wear,extra],i)=>
   ({n:n+" Orral",skin,head,feeler,tip,eye,iris,wear,extra,s:.96+(i%3)*.035,leg:1,workTop:2.06,workDz:-.1,deskDz:-.1}));
 const V=T.Vector3,ink=0x10231c,cream=0xfff4dc,trim=0x2c2752;
 const satin=k.M(0xffffff,.5);satin.vertexColors=true;
 // Bare skin keeps a faint green of its own after dark, so nobody turns grey under a spotlight.
 const hide=k.M(0xffffff,.5);hide.vertexColors=true;hide.emissive.set(0x35b53f);hide.emissiveIntensity=0;
 const gloss=k.M(0xffffff,.09);gloss.vertexColors=true;
 const tips=[0xfff07a,0x8dfff0,0xffa9d0].map(c=>{const m=k.M(c,.35);m.emissive.set(c);m.emissiveIntensity=.6;return m});
 const bead=k.geoM("bead",()=>new T.SphereGeometry(1,k.LOD?10:7,k.LOD?7:5));
 function dot(p,c,x,y,z,w,h=w,d=w){const o=k.put(bead,c,x,y,z,p);o.scale.set(w,h,d);return o}
 const hoop=(p,c,x,y,z,r,width)=>{
   const w=+(width/r).toFixed(2),o=k.put(k.geoM("hoop"+w,()=>new T.TorusGeometry(1,w,k.LOD?6:4,k.LOD?18:12).rotateX(Math.PI/2)),c,x,y,z,p);
   o.scale.setScalar(r);return o;
 };
 // Iris, pupil and shine are thin round caps that follow the curve of the eye.
 function disc(p,c,size,down,side,out,r,aspect){
   const o=k.put(k.geoM(["disc",size,down,side].join("|"),()=>new T.SphereGeometry(1,k.LOD?16:10,k.LOD?3:2,0,Math.PI*2,0,size).rotateX(Math.PI/2+down).rotateY(side)),c,0,0,0,p);
   o.scale.set(r*out,r*aspect*out,r*.5*out);return o;
 }
 // Join the fixed pieces of one part, then give the joined piece a soft or a wet shine.
 function join(p,key,shine=satin){fuse(p,key);p.children[p.children.length-1].material=shine}
 function skull([w,h,d,n,flare],x,y,z){
   const q=(Math.abs(x)**n+Math.abs(y)**n+Math.abs(z)**n)**(-1/n),v=y*q;
   return new V(x*q*w*(1+flare*v),v*h,z*q*d*(1+flare*v*.5));
 }
 const onHead=(H,az,el)=>skull(H,Math.sin(az)*Math.cos(el),Math.sin(el),Math.cos(az)*Math.cos(el));
 function facing(H,az,el){
   const a=onHead(H,az+.02,el).sub(onHead(H,az-.02,el)),b=onHead(H,az,el+.02).sub(onHead(H,az,el-.02));
   return new T.Quaternion().setFromUnitVectors(new V(0,0,1),a.cross(b).normalize());
 }
 // A small group that sits on the skin and looks straight out of it.
 function patch(p,H,az,el){
   const o=group(p);o.position.copy(onHead(H,az,el));o.quaternion.copy(facing(H,az,el));return o;
 }
 function flatten(p,o){ // move the pieces of a patch up into their parent so they can be joined
   o.updateMatrix();
   for(const m of [...o.children]){m.updateMatrix();m.matrix.premultiply(o.matrix);m.matrix.decompose(m.position,m.quaternion,m.scale);p.add(m)}
   o.removeFromParent();
 }
 function skullGeo(name){
   return k.geoM("skull"+name,()=>{
     const geo=new T.SphereGeometry(1,k.LOD?26:16,k.LOD?18:11).rotateY(-Math.PI/2),p=geo.attributes.position;
     for(let i=0;i<p.count;i++){const v=skull(heads[name],p.getX(i),p.getY(i),p.getZ(i));p.setXYZ(i,v.x,v.y,v.z)}
     geo.computeVertexNormals();
     const m=geo.attributes.normal;
     for(let i=0;i<p.count;i++)if(Math.abs(p.getX(i))<1e-5&&p.getZ(i)<0)m.setX(i,0);
     return geo;
   });
 }
 const tube=(key,pts,r,steps=8,sides=6)=>k.geoM(key,()=>new T.TubeGeometry(new T.CatmullRomCurve3(pts.map(p=>p.isVector3?p:new V(...p))),k.LOD?steps:Math.ceil(steps*.6),r,k.LOD?sides:5,false));
 // Lower half, then upper half measured from the joint. The last point carries the light.
 const feelers={
   perky:[[[0,-.05,0],[.03,.08,0],[.08,.16,0]],[[0,0,0],[.07,.072,.01],[.17,.136,.03]]],
   curl:[[[0,-.05,0],[.02,.08,0],[.07,.16,0]],[[0,0,0],[.08,.096,0],[.2,.12,0],[.27,.048,0],[.21,-.016,0],[.15,.024,0]]],
   droop:[[[0,-.05,0],[.03,.096,0],[.1,.184,.01]],[[0,0,0],[.1,.056,.03],[.22,.04,.06],[.29,-.056,.09]]],
   bow:[[[0,-.05,0],[.11,.048,0],[.16,.144,0]],[[0,0,0],[0,.088,0],[-.07,.144,.01],[-.13,.136,.02]]],
   zigzag:[[[0,-.05,0],[.03,.04,0],[.12,.088,0],[.05,.144,0]],[[0,0,0],[.02,.016,0],[.12,.072,0],[.08,.152,0]]],
   tall:[[[0,-.05,0],[.01,.08,0],[.025,.184,0]],[[0,0,0],[.02,.088,.02],[.07,.16,.08]]]
 };
 const starGeo=k.geoM("tipstar",()=>{
   const s=new T.Shape();
   for(let i=0;i<10;i++){const r=i%2?.068:.135,a=i*Math.PI/5;s[i?"lineTo":"moveTo"](Math.sin(a)*r,Math.cos(a)*r)}
   return new T.ExtrudeGeometry(s,{depth:.05,bevelEnabled:true,bevelSize:.014,bevelThickness:.014,bevelSegments:1}).translate(0,0,-.025);
 });
 function lamp(p,kind,m){
   if(kind==="star")return k.put(starGeo,m,0,.05,0,p);
   if(kind==="ring")return k.put(k.geoM("tipring",()=>new T.TorusGeometry(.083,.036,k.LOD?8:5,k.LOD?18:12)),m,0,.07,0,p);
   if(kind==="gem"){const o=k.put(k.geoM("shard",()=>new T.OctahedronGeometry()),m,0,.07,0,p);o.scale.set(.095,.135,.095);return o}
   if(kind==="drop")return dot(p,m,0,.05,0,.082,.128,.082);
   return dot(p,m,0,.04,0,.102);
 }
 function make(b,c){
   const g=new T.Group(),frame=group(g),root=group(frame),head=group(root,0,.7,0),H=heads[b.head],lift=H[1]-.04;
   const hue=new T.Color(c).getHSL({}),near=hue.s>.25&&hue.h>.2&&hue.h<.47;
   // Green work clothes would melt into green skin, so that alien turns a paler lime.
   const tone=new T.Color(b.skin);if(near)tone.lerp(new T.Color(0xb6f56a),.62);
   const id=b.i+(near?"pale":""),skin=tone.getHex(),shade=tone.clone().multiplyScalar(.62).getHex(),lid=tone.clone().multiplyScalar(.84).getHex(),pale=tone.clone().lerp(new T.Color(0xfbffc4),.42).getHex();
   frame.scale.setScalar(.935);
   const face=group(head,0,lift,0),feelerRigs=[],hands=[],feet=[];
   k.put(skullGeo(b.head),skin,0,0,0,face);
   // eyes, all in one piece that can blink and look about
   const gaze=group(head,0,lift,0),shape={round:[.4,.152,1.06],tall:[.35,.128,1.42],wide:[.53,.148,1.02],sleepy:[.42,.158,.98],quad:[.36,.142,1.08]}[b.eye];
   const eyeLine=onHead(H,shape[0],-.02).y;gaze.position.y+=eyeLine;
   function eye(az,el,r,aspect,s){
     const o=patch(gaze,H,az*s,el);o.position.y-=eyeLine;
     dot(o,ink,0,0,0,r,r*aspect,r*.5);
     disc(o,b.iris,.92,.1,0,1.05,r,aspect);disc(o,ink,.55,0,0,1.08,r,aspect);
     disc(o,0xffffff,.27,b.eye==="sleepy"?.08:-.5,-.42,1.11,r,aspect);disc(o,0xffffff,.13,.48,.4,1.11,r,aspect);
     if(b.eye==="sleepy")disc(o,lid,1.05,-1.22,s*.62,1.17,r,aspect);
     flatten(gaze,o);
   }
   for(const s of sides){
     eye(shape[0],-.02,shape[1],shape[2],s);
     if(b.eye==="quad")eye(.74,.42,.074,1,s);
     const blush=patch(face,H,s*(shape[0]+.33),-.42);dot(blush,pale,0,0,0,.085,.055,.02);flatten(face,blush);
     if(b.extra==="freckles")for(const [u,v,r] of [[.2,.72,.03],[.38,.6,.022],[.06,.56,.02],[.95,.3,.026],[1.1,.1,.02]]){
       const f=patch(face,H,s*u,v);dot(f,shade,0,0,0,r,r,r*.4);flatten(face,f);
     }
     if(b.extra==="spots")for(const [u,v,r] of [[2.5,.45,.1],[1.75,.55,.075],[2.1,.02,.085],[1.45,.2,.05]]){
       const f=patch(face,H,s*u,v);dot(f,shade,0,0,0,r,r*.86,r*.22);flatten(face,f);
     }
     // two antennae, each with a springy joint halfway up
     const [lo,hi]=feelers[b.feeler],base=group(head);
     base.position.copy(onHead(H,s*Math.PI/2,1.02));base.position.y+=lift-.012;base.scale.x=s;
     k.put(tube("lo"+b.feeler,lo,.038),skin,0,0,0,base);dot(base,c,0,.005,0,.092,.05,.092);
     join(base,"base"+id+c,hide);
     const upper=group(base,...lo[lo.length-1]);
     k.put(tube("hi"+b.feeler,hi,.031,b.feeler==="curl"?14:8),skin,0,0,0,upper);dot(upper,skin,0,0,0,.04);
     join(upper,"upper"+id,hide);
     const light=group(upper,...hi[hi.length-1]);light.rotation.z=b.feeler==="droop"?Math.PI*.9:b.feeler==="curl"?.5:0;
     lamp(light,b.tip,tips[b.i%3]);
     feelerRigs.push({base,upper,light});
     // arms and legs
     const hand=group(root,s*.265,.575,.02);hands.push(hand);
     const sleeve=b.wear==="scarf"?skin:c;
     rod(hand,sleeve,[0,.02,0],[s*.012,-.17,0],.074,.86);
     if(sleeve===c)hoop(hand,cream,s*.012,-.17,0,.074,.02);
     rod(hand,skin,[s*.012,-.15,0],[0,-.315,0],.056,1);
     dot(hand,skin,0,-.35,0,.08,.08,.066);
     for(const f of [-1,0,1])dot(hand,skin,f*.047,-.422+Math.abs(f)*.012,.004,.027,.05,.03);
     dot(hand,skin,-s*.08,-.35,.02,.045,.027,.028);
     join(hand,"hand"+id+c+s);
     const foot=group(root,s*.145,.3,0);feet.push(foot);
     rod(foot,b.wear==="overalls"?c:skin,[0,.05,0],[0,-.2,0],.088,.92);
     if(b.wear==="overalls")hoop(foot,cream,0,-.15,0,.088,.02);
     dot(foot,skin,0,-.235,.055,.115,.066,.165);
     for(const f of [-1,0,1])dot(foot,skin,f*.066,-.25,.195-Math.abs(f)*.02,.042,.04,.046);
     join(foot,"foot"+id+c+s);
   }
   join(face,"face"+id,hide);join(gaze,"gaze"+id,gloss);
   // three mouths, one shown at a time
   const line=(key,bend)=>k.put(tube(key+b.head,Array.from({length:7},(_,j)=>{const x=(j-3)/3;return onHead(H,x*.24,-.47+bend*(1-x*x)).multiplyScalar(1.004)}),.0165,10),ink,0,lift,0,head);
   const smile=group(head),frown=group(head),gasp=patch(head,H,0,-.47);
   smile.add(line("smile",-.13));frown.add(line("frown",.11));gasp.position.y+=lift;
   if(b.extra==="tooth"){const o=patch(smile,H,.09,-.585);o.position.y+=lift;dot(o,0xffffff,0,-.012,0,.026,.036,.016)}
   dot(gasp,ink,0,0,0,.082,.09,.026);dot(gasp,0xff7d8f,0,-.04,.014,.05,.036,.018);join(gasp,"gasp"+b.head);
   // body and clothes: the job colour is always the clothes, never the skin, and a cream edge keeps it clear of the green
   const body=group(root);
   ball(body,skin,0,.45,0,.27,.27,.235);
   if(b.wear==="poncho"){
     drum(body,c,0,.485,0,.47,.34,k.LOD?20:12,.46);
     hoop(body,cream,0,.325,0,.464,.04);
     hoop(body,cream,0,.655,0,.17,.05);
     for(let j=0;j<6;j++){const a=j*Math.PI/3+.52;dot(body,cream,Math.sin(a)*.404,.42,Math.cos(a)*.404,.034,.034,.022).rotation.y=a}
   }else if(b.wear==="overalls"){
     ball(body,c,0,.43,0,.33,.27,.285);
     bar(body,c,0,.6,.215,.27,.17,.06).rotation.x=-.2;
     hoop(body,trim,0,.455,0,.327,.028).scale.z*=.89;
     bar(body,cream,0,.575,.255,.13,.075,.02).rotation.x=-.2;
     for(const s of sides){rod(body,c,[s*.12,.66,.2],[s*.13,.62,-.2],.036,1);dot(body,cream,s*.115,.655,.226,.033)}
     k.put(k.rbG(.3,.27,.13,.05),c,0,.52,-.28,body);bar(body,cream,0,.55,-.35,.2,.04,.02);
   }else{
     ball(body,c,0,.375,0,.292,.18,.256);
     hoop(body,cream,0,.44,0,.274,.04).scale.z*=.89;dot(body,trim,0,.44,.275,.05,.042,.022);
     hoop(body,c,0,.63,0,.265,.115);hoop(body,cream,0,.565,0,.285,.035);
     for(const [x,l,a] of [[.1,.3,.12],[.19,.24,.36]]){
       const o=bar(body,c,x,.6-l/2,.33,.13,l,.05);o.rotation.z=a;
       const e=bar(body,cream,x+Math.sin(a)*l*.46,.6-l*.96,.33,.134,.06,.056);e.rotation.z=a;
     }
     dot(body,c,.12,.61,.33,.08,.07,.055);
   }
   join(body,"body"+id+c);
   return {g,rig:{root,head,gaze,hands,feet,body,smile,frown,gasp,feelers:feelerRigs}};
 }
 function move(R,b,m,t=0,ph=0){
   const u=t+ph,{root,head,gaze,hands,feet,body,smile,frown,gasp,feelers:pair}=R;
   const work=m==="work",watch=m==="desk",wait=m==="wait"||m==="look",sit=m==="sit",rest=m==="rest"||sit,off=m==="off",ask=m==="ask",fail=m==="failed",late=m==="late",walk=m==="walk";
   const step=walk?u*9:u*13,beat=Math.sin(step),slow=Math.sin(u*1.8),down=rest||fail,hop=ask?Math.abs(Math.sin(u*5)):0;
   root.position.set(0,off?.4:down?-.215:ask?.3*hop:walk||late?.06*Math.abs(beat):0,off?.8:0);
   root.rotation.set(off?-Math.PI/2:work?.1:fail?.02:late?.14:walk?.07:0,0,wait?.055*slow:walk||late?.07*beat:ask?.06*beat:0);
   const breath=1+.018*Math.sin(u*(off||rest?1.6:2.6));
   body.scale.set(breath,off||down?1:1+.012*slow,breath);
   head.rotation.set(
     off?.12:work?-.04+.05*Math.sin(u*6):fail?.12:ask?-.2:rest&&!sit?-.03+.04*slow:late?-.08:0,
     work?.12*Math.sin(u*1.3):watch?.48*Math.sin(u*1.7):wait?.5*Math.sin(u*.9):late?.55*Math.sin(u*4):off||fail||walk||ask?0:.22*Math.sin(u*.7),
     off?.1:fail?.24+.03*slow:wait?.13*Math.sin(u*1.3):ask?.12*beat:work?.05*Math.sin(u*3):rest?.05*slow:.04*beat*(walk||late));
   const blink=(u%3.7)<.12||(u%9.1)<.1;
   gaze.scale.y=off?.07:fail?.42:blink?.08:rest&&!sit?.55:ask||late?1.08:1;
   gaze.rotation.y=off||fail?0:.07*Math.sin(u*.63);
   smile.visible=!(fail||ask||late);frown.visible=fail;gasp.visible=ask||late;
   // the antennae trail behind whatever the head does
   const speed=work?6:walk?18:late?26:ask?10:2.2,swing=work?.17:walk?.2:late?.26:ask?.34:off?.02:fail?.03:.1;
   pair.forEach(({base,upper,light},i)=>{
     const s=i?1:-1,a=u*speed+i*(work||wait?1.5:.35);
     base.rotation.set(off?-.25:fail?.75:swing*Math.sin(a),0,-s*(off?.75:fail?.85:late?-.06:.1+swing*.5*Math.cos(a)));
     upper.rotation.set(off?-.2:fail?.5:swing*1.5*Math.sin(a-1),0,-(off?.4:fail?.75:swing*Math.cos(a-1)));
     light.scale.setScalar(off?.8:fail?.72:work?1.06+.16*Math.sin(u*6+i*Math.PI):1);
   });
   hands.forEach((hand,i)=>{
     const s=i?1:-1,v=s*beat,tap=Math.max(0,Math.sin(u*11+i*Math.PI));
     let x=-.1,z=.2,y=0,long=1;
     if(work){x=-1.34-.5*tap;z=-.02;long=1.16}
     else if(watch){x=-1.34;z=-.02;long=1.16}
     else if(ask){x=i?-.15:-.35;z=i?2.12+.34*Math.sin(u*12):1.2+.2*beat;long=i?1.4:1.1}
     else if(late){x=-.95+.6*v;z=.75+.2*v}
     else if(walk){x=.85*v;z=.2}
     else if(off){x=.1;z=.95+.03*slow}
     else if(fail){x=-.35;z=.14}
     else if(sit||rest){x=-.72+.03*slow;z=.1}
     else if(wait){x=i?-.25-.1*slow:.12;z=i?.42+.1*slow:.3}
     const cape=b.wear==="poncho"&&!work&&!watch&&!ask; // keep hands and toes clear of the hem
     if(cape){z=Math.max(z,.8);if(down)x=-.45}
     hand.rotation.set(x,y,s*z);hand.scale.set(1,long,1);
     const foot=feet[i];
     foot.rotation.set(down?-1.42:off?-.15:walk?-.85*v:late?-.7*v:ask?.35*hop:0,0,s*(down?.3:off?.22:ask?.2*hop:.04));
     foot.position.z=cape&&down?.2:0;
     foot.position.y=.3+(late?.07*Math.max(0,-v):wait&&i?.035*Math.max(0,Math.sin(u*5)):0);
   });
 }
 function props({pose,a,grp:p,c,q,py}){
   if(py){
     const h=py/(k.K*q);
     nameBand(p,a,1.13,.74,-.57,"#242043","#98fff6");
     drum(p,c,0,-.119,.3,1.29,.22,6,.87);
     loop(p,ice,0,-.962,.3,1.135,.047);drum(p,stone,0,-1,.3,1.19,.13,6,.78);
     drum(p,c,0,-h+.06,.3,1.1,.12,6);
     for(let i=1.18;i<h-.12;i+=.49){
       loop(p,i%1>.5?ice:c,0,-i,.3,.74+.128*Math.sin(i*5),.048);
       shard(p,plasma,0,-i,.3,.24,.245);
     }
   }
   if(pose==="desk"){
     drum(p,stone,0,.43,.717,.556,.15,6,.78);
     loop(p,c,0,.53,.717,.48,.056);
     shard(p,ice,0,.7,.76,.135,.2);
   }else if(pose==="bed")loop(p,plasma,0,.17,0,.86,.057);
   else if(pose==="lounge")loop(p,c,0,.151,0,.77,.044);
 }
 return finish({variants,make,move,props,lights:night=>{hide.emissiveIntensity=night?.3:0;for(const m of tips)m.emissiveIntensity=night?1.7:.6},moonColor:0xcbe5ff,particle:new T.OctahedronGeometry(.125)});
}
