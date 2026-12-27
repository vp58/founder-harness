export const theme={
 name:"Phase Basin",spacing:.91,one:"Orral",many:"Orrals",group:"orbit",tint:"Crystal",accent:"#79ffea",
 icon:'<svg viewBox="0 0 32 32" fill="none" stroke="currentColor" stroke-width="3.5"><ellipse cx="16" cy="15" rx="10" ry="12"/><ellipse cx="16" cy="15" rx="15" ry="5" transform="rotate(-24 16 15)" stroke-width="1.7"/><rect x="10" y="1" width="12" height="7" rx="3" fill="#242048" stroke="none"/><path d="M14 3v3m4-3v3" stroke-width="2"/></svg>',
 places:["Signal Array","Dark Sector","Drift Field","Lost Orbit","Hull Repair","Your Beacon","Long Watch","Pod"],
 story:"Orrals grow in two arcs around a magnetic field. They set stones spinning through that field to tune the crystals of Phase Basin. The colour of each living ring shows its work. Tap a ring to read the signal.",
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
 const profiles=[
   ["Halo",.55,.6,1,0],["Arch",.49,.68,.68,.18],["Lozenge",.55,.56,1.42,0],
   ["Keystone",.61,.55,.58,-.24],["Bell",.52,.58,.79,.39],["Orbit",.62,.46,1,0]
 ];
 const variants=Array.from({length:18},(_,i)=>{
   const [shape,rx,ry,power,flare]=profiles[i%6],family=Math.floor(i/6);
   return {n:["Sun","Pearl","Ember"][family]+" "+shape+" Orral",rx,ry,power,flare,
     mineral:[0xf5b454,0xf5e6fb,0xff7d6b][family],family,s:.96+(i%3)*.035,leg:1,workTop:2.06};
 });
 const eyeLight=glow(0xdbffff,.77);
 const gem=k.geoM("cut",()=>new T.DodecahedronGeometry(1,0));
 function stoneAt(p,c,x,y,z,r){
   const o=k.put(gem,c,x,y,z,p);o.scale.setScalar(r);return o;
 }
 function make(b,c){
   const g=new T.Group(),root=group(g),head=group(root),halves=[],hands=[],feet=[];
   const {rx,ry,power,flare,mineral,family}=b;
   // Each half follows a different superellipse. The centre remains open during every gesture.
   const pow=x=>Math.sign(x)*Math.abs(x)**power;
   const point=a=>new T.Vector3(rx*pow(Math.sin(a))*(1-flare*Math.cos(a)),ry*pow(Math.cos(a)),0);
   function arc(p,lo,hi,r,m,key){
     const geo=k.geoM("arc"+b.i+key,()=>{
       const path=new T.CatmullRomCurve3(Array.from({length:25},(_,j)=>point(lo+(hi-lo)*j/24)));
       return new T.TubeGeometry(path,Math.max(4,Math.round((hi-lo)*(k.LOD?13:7))),r,k.LOD?10:6,false);
     });
     return k.put(geo,m,0,0,0,p);
   }
   const gaze=group(head,0,ry+.024,.163);
   for(const side of sides){
     const half=group(head);half.scale.x=side;halves.push(half);
     arc(half,.016,3.118,.148,c,"body");
     arc(half,.39,.75,.154,mineral,"crown");
     arc(half,2.33,3.12,.157,mineral,"heel");
     for(let i=0;i<=family;i++)arc(half,1.77+i*.18,1.86+i*.18,.155,ice,"mark"+i);
     stoneAt(half,mineral,.066,-ry,0,.124);
     const slot=bar(gaze,eyeLight,side*.123,0,.037,.066,.153,.044);
     slot.rotation.z=-side*.06;
     const hand=group(root);hands.push(hand);
     stoneAt(hand,mineral,0,0,0,.127);
     loop(hand,ice,0,0,0,.154,.023).rotation.z=side*.5;
     const foot=group(root);feet.push(foot);
     drum(foot,c,0,0,0,.19,.13,8,.81);
     drum(foot,ice,0,-.058,0,.17,.031,8);
   }
   const bridge=k.put(k.rbG(.67,.29,.345,.115),dark,0,ry,0,head);
   const orbit=group(head),r=rx+.233;
   loop(orbit,mineral,0,0,0,r,.024).scale.y=.73;
   for(let j=0;j<=family;j++){
     const a=j*2*Math.PI/(1+family);
     stoneAt(orbit,j?plasma:spark,r*Math.cos(a),0,.73*r*Math.sin(a),.08);
   }
   return {g,rig:{root,head,halves,hands,feet,gaze,orbit,bridge}};
 }
 function move(R,b,m,t=0,ph=0){
   const u=t+ph,{root,head,halves,hands,feet,gaze,orbit,bridge}=R;
   const work=m==="work",wait=m==="wait"||m==="look",rest=m==="rest",off=m==="off",ask=m==="ask",fail=m==="failed",late=m==="late",walk=m==="walk";
   const beat=Math.sin(u*(late?14:8)),sway=Math.sin(u*1.8);
   const h=b.ry+.435,watch=m==="desk";
   root.position.y=off?.36:rest?h-.15:fail?h-.16:ask?h+.37+.2*sway:h+(walk||late?.124*Math.abs(beat):.065*sway);
   head.rotation.set(off?Math.PI/2:rest?-.8:work?-.14+.055*Math.sin(u*4):ask?-.34:walk?.22:watch?-.23:0,wait?sway*.58:watch?.42*Math.sin(u*2.4):0,fail?-.42:late?beat*.35:walk?beat*.15:rest?.27:sway*.055);
   gaze.visible=!off;
   gaze.rotation.z=fail?.18:0;
   gaze.scale.y=fail?.13:rest?.27:ask?1.32:u%4<.11?.08:1;
   bridge.rotation.z=fail?.18:0;
   orbit.rotation.set(fail?-.92:off?1.57:ask?.77:work?-.48:-.27,(off||fail)?0:u*(late?6:work?2:rest?.22:.7),fail?.69:b.family*.27-.28);
   halves.forEach((half,i)=>{
     const s=i?1:-1,v=s*beat;
     half.position.set(fail?s*.18:0,fail&&i?-.26:0,0);
     half.rotation.z=fail?s*.26:0;
     const hand=hands[i];
     hand.position.set(s*(work?.287:watch?.38:ask?.55:off?.4:.7),work?.016+.19*v:watch?-.14:ask?b.ry+.52+.11*v:off?-.09:fail?-.59:late?.14+v*.45:wait?-.22+s*.33:walk?.04-.27*v:-.32,work||watch?.717:off?.27:walk?.43*v:wait?.487:.15);
     hand.rotation.x=off||fail?0:u*(work?5:1);
     feet[i].position.set(s*(fail?.42:walk?.38:.241),.193-root.position.y+(walk||late?.28*Math.max(0,v):ask?.34:0),walk||late?.37*v:0);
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
     drum(p,stone,0,.59,.717,.556,.15,6,.78);
     loop(p,c,0,.69,.717,.48,.056);
     shard(p,ice,0,1,.717,.189,.289);
   }else if(pose==="bed")loop(p,plasma,0,.17,0,.86,.057);
   else if(pose==="lounge")loop(p,c,0,.151,0,.77,.044);
 }
 return finish({variants,make,move,props,moonColor:0xcbe5ff,particle:new T.OctahedronGeometry(.125)});
}
