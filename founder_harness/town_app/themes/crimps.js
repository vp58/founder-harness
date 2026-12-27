export const theme={
 name:"Crimp Yard",one:"Crimp",many:"Crimps",group:"crew",tint:"Neckerchief",accent:"#ff9964",spacing:.82,
 icon:'<svg viewBox="0 0 32 32" fill="currentColor"><path d="M5 4h22l4 6-5 6H6l-5-6Z"/><path stroke="currentColor" fill="none" stroke-width="3.2" d="m5 19 6 2h10l6-2M6 24l5 2h10l5-2M10 26l-3 4m15-4 3 4"/><path stroke="#351d22" stroke-width="3" d="M10 8v5m12-5v5"/></svg>',
 places:["Stamping Line","Cold Store","Tea Break","Last Whistle","Jam Repair","Your Call Bell","Night Shift","Shed"],
 story:"Crimps pump air through their pleats to drive the presses. They sneak spare bolts into each other’s tea tins. Neckerchiefs show their jobs. Tap a Crimp to see what it’s making.",
 day:[0x277892,0x93d5d0,0xffdda5,0xffc998,0xda9a65],night:[0x0e192d,0x255572,0xc35947,0x613748,0x283440]
};
export function build(k){
 const {T,S,D,scene,group,ball,bar,drum,rod,loop,glow,fuse,label,plaque,floor,paths,eyes,nameBand,finish,motions,rnd}=k.tools();
 const ink=0x213143,iron=0x476175,rust=0xb44d32,copper=0xf5863c,brass=0xffbe4b,teal=0x178e8c,cream=0xffebbf,steam=0xfff2db;
 const lamp=glow(0xffbd54,1.65),hot=glow(0xff5127,1.6),sides=[-1,1];
 floor("#d39869",(g,size)=>{
   for(let i=0;i<800;i++){
     g.fillStyle=i%2?"#913f1d22":"#fee2a337";
     g.fillRect(rnd()*size,rnd()*size,2+rnd()*9,1+rnd()*5);
   }
   for(let i=0;i<40;i++)for(const s of sides){
     g.fillStyle="#613b322a";g.fillRect(61+i*2+s*31,i*13,12,4);
   }
 },16);
 paths(iron,3);
 function gear(p,x,y,z,r,c,h,spin=0){
   const g=group(spin?scene:p,x,y,z);
   g.scale.setScalar(r);
   drum(g,c,0,0,0,.88,h,24);
   for(let i=0;i<6;i++)bar(g,c,0,0,0,2.08,h,.235).rotation.y=i*Math.PI/6;
   if(spin){
     drum(g,ink,0,h/2,0,.67,.14,20);
     for(let i=0;i<3;i++)bar(g,c,0,h/2+.04,0,1.42,.16,.15).rotation.y=i*Math.PI/3;
     drum(g,brass,0,.17,0,.252,.35,6);
     fuse(g,"wheel"+c);
     g.rotation.x=1.571;
     motions.push(t=>g.rotation.y=spin*t);
   }
   return g;
 }
 function boiler(x,z,h){
   drum(S,rust,x,h/2,z,1.44,h,12,.76);
   for(let i=1;i<6;i++)drum(S,i===5?ink:i%2?cream:copper,x,h*i/5,z,1.53-.06*i,.77,12);
   drum(S,hot,x,h+.32,z,1,.25,12);
   for(let i=0;i<4;i++){
     const puff=ball(scene,steam,x,h,z,1);
     motions.push(t=>{
       const f=(t*.23+i*.25+Math.abs(x)*.046)%1;
       puff.position.set(x+f*f*6,h+.5+f*7,z+f);
       puff.scale.setScalar(.29+1.46*Math.sin(Math.PI*f));
     });
   }
 }
 function aloe(x,z,s){
   const p=group(S,x,0,z);p.scale.setScalar(s);
   for(let i=0;i<11;i++){
     const a=i*2.4,r=.6+i*.157;
     rod(p,i%2?0x198481:0x6ab896,[0,0,0],[r*Math.sin(a),4-i*.24,r*Math.cos(a)],.42,0,5);
   }
   rod(p,teal,[0,0,0],[-.5,4,0],.1);
   for(let i=0;i<4;i++)ball(p,i%2?copper:brass,-.5+.25*Math.cos(i*3),3.88+i*.35,0,.26,.39,.21);
 }
 for(let i=0;i<64;i++){
   const a=i*2.4,x=(73+rnd()*27)*Math.cos(a),z=14+Math.sin(a)*(76+rnd()*29);
   const h=6+rnd()*19,r=6+rnd()*8;
   drum(S,0xbb6449,x,h/2,z,r,h,7,.65);
   drum(S,0xeb955d,x,h,z,r*.69,1.7,7);
   drum(S,0x9b4a39,x,h*.74,z,r*.76,.87,7);
   aloe(x*.72,z*.75,.7+rnd());
 }
 for(const [x,z] of [[14,3],[18,24],[-13,8],[-19,31],[21,12],[47,20],[-43,19],[42,-4],[-24,-10],[39,37],[-38,39],[28,44],[-27,42]])aloe(x,z,.74+.53*rnd());
 function sign(x,y,z,n,w=8){
   plaque(x,y,z,n,ink,w,1.3);
   for(const s of sides){
     bar(S,brass,x+s*w*.5,y,z,.32,1.29,.3);
     bar(S,rust,x+s*w*.38,y-.8,z-.26,.18,2,.22);
   }
 }
 function mill(x,z,name,c){
   bar(S,rust,x,2.83,z,10.7,5.64,5);
   for(let i=-1;i<=1;i++){
     const dx=x+3.55*i;
     const roof=k.geoM("roof",()=>{
       const shape=new T.Shape();
       shape.moveTo(-1.76,0);shape.lineTo(1.76,0);shape.lineTo(1.76,1.81);shape.closePath();
       return new T.ExtrudeGeometry(shape,{depth:5,bevelEnabled:false});
     });
     k.put(roof,iron,dx,5.55,z-2.5,S);
     bar(S,teal,dx,6.55,z,4,.3,5.8).rotation.z=.472;
     for(let j=-1;j<=1;j++)bar(S,lamp,dx+j,5.69+.22*j,z+2.51,.86,1.05+j*.44,.13);
   }
   for(const s of sides){
     bar(S,c,x+s*4.76,2.54,z+2.61,.86,5.1,.42);
     bar(S,ink,x+s*2.22,1.61,z+2.54,3.6,3.24,.17);
     for(let j=0;j<4;j++)bar(S,iron,x+s*2.22,2.97-j*.33,z+2.65,3.45,.29,.18);
   }
   sign(x,4.34,z+2.88,name,9);
 }
 k.homeRow.forEach((key,i)=>{
   const z=D[key];
   mill(z.x,-25.7,z.name,z.c);label(z,9,-7);
   if(i%2===0)boiler(z.x-3,-29,10+i);
   bar(S,iron,z.x,0,z.z,11,.1,10);
   for(const s of sides)bar(S,brass,z.x+s*5,.081,z.z,.21,.045,9.7);
 });
 mill(0,-9.5,D.hq.name,brass);label(D.hq,10,-3);
 drum(S,brass,0,8.4,-9,1.44,1.74,16,.51);
 ball(S,ink,0,9.24,-9,.45);
 for(const s of sides){
   if(s<0&&k.addExtra())continue;
   const x=31*s;
   boiler(x+6,2,12);
   bar(S,iron,x,3,5,15,6,3.6);
   for(const h of [1,5.8])rod(S,teal,[x-10,h,4],[x+10,h,4],.58);
   gear(S,x-2,5.2,8,4.7,copper,.18,.63);
   gear(S,x+4.6,3.1,8,2.56,teal,.18,-1.16);
   rod(S,copper,[x,2,-25],[x,2,4],.47);
 }
 for(const z of [D.park,D.clinic,D.off,D.clock]){
   bar(S,z===D.park?0xb9714a:iron,z.x,.023,z.z,z.w,.101,z.d);
   for(const s of sides)bar(S,brass,z.x+z.w*.49*s,.099,z.z,.14,.044,z.d);
   sign(z.x,1.16,z.z+z.d/2,z.name);label(z,3,z.d/2);
 }
 for(let i=0;i<15;i++){const p=k.napPos(i);bar(S,ink,p.x,.11,p.z,2.48,.19,2)}
 for(const x of [-39,-24,21,39])for(const z of [14,33,46]){
   bar(S,ink,x,1.56,z,.2,3.14,.2);
   drum(S,brass,x,3,z,.56,.29);
   drum(S,lamp,x,3.55,z,.39,.87);
   drum(S,ink,x,4,z,.57,.2);
 }
 // A slatted conveyor runs between two banks of rollers.
 bar(S,ink,0,-.38,55,62,.82,18);
 for(const s of sides){
   for(let x=-28;x<=28;x+=4)bar(S,lamp,x,.105,55+s*7.81,1.37,.046,.122);
   for(const z of [3,12,21])bar(S,lamp,s*12+3,.118,z,.07,.044,3);
 }
 for(let x=-30;x<=30;x++)bar(S,iron,x,.049,55,.926,.081,16);
 for(const s of sides){
   for(let i=-30;i<31;i++)bar(S,i%2?ink:brass,i,.105,55+s*8.62,.98,.19,1.2).rotation.y=.33;
   for(let i=-3;i<=3;i++)drum(S,teal,s*30,.5,55+i*2.36,.94,3.1).rotation.z=1.57;
   gear(S,s*31,2.82,46,3.57,rust,.18,s*.91);
 }
 label(D.jobs,4,7);
 const variants=Array.from({length:18},(_,i)=>{
   const j=i%6;
   return {n:["Oxide","Garnet","Lagoon","Plum","Ember","Jade"][j]+" "+["Riveter","Folder","Smasher"][Math.floor(i/6)],
     shell:[0xe45631,0xc93052,0x009693,0x8a4380,0xfb702c,0x369980][j],
     w:[.594,.456,.55,.518,.638,.49][j],pleats:2+Math.floor(i/6),grin:i%3,s:.93+.034*(i%3),leg:1,workTop:2.03};
 });
 const dark=0x391e2e;
 function make(b,c){
   const g=new T.Group(),root=group(g),head=group(root),folds=group(root),feet=[],arms=[],brows=[];
   const {w,shell,pleats}=b;
   const cap=(p,m,x,y,z,w,h,d,r)=>k.put(k.rbG(w,h,d,r),m,x,y,z,p);
   cap(head,shell,0,0,0,w*2,.547,.78,.171);
   cap(head,dark,0,.223,0,w*2.08,.138,.797,.062);
   cap(head,shell,0,.31,0,w*2.26,.126,.864,.061);
   for(let i=0;i<pleats;i++){
     const y=i/pleats;
     for(const s of sides){
       const o=drum(folds,s>0?shell:dark,0,y+(s>0?.25:.75)/pleats,0,1,.52/pleats,8,s>0?1.34:.746);
       o.scale.set(w*(s>0?.78:1.04),.52/pleats,s>0?.311:.417);
     }
   }
   const gaze=eyes(head,w*.51,.012,.385,.087,dark,1.22);
   for(const s of sides){
     const brow=bar(head,dark,s*w*.5,.161,.4,.174,.037,.037);brows.push(brow);
     drum(head,brass,s*w*.76,.379,0,.073,.057,6);
     for(let i=0;i<=b.grin;i++)ball(head,cream,s*(w*.6+.055*i),-.126,.388,.019);
     const arm=group(head,s*w*.91,-.21,.04);arms.push(arm);
     rod(arm,dark,[0,0,0],[s*.18,.13,.34],.08,1);
     ball(arm,brass,s*.18,.13,.34,.094);
     rod(arm,copper,[s*.18,.13,.34],[s*.13,.07,.608],.094,1);
     cap(arm,shell,s*.13,.07,.615,.24,.21,.22,.065);
     const foot=group(root,.326*s,.19,0);feet.push(foot);
     for(const j of sides){
       rod(foot,ink,[0,.17,j*.17],[s*.148,-.05,j*.258],.082);
       cap(foot,shell,.16*s,-.083,j*.261,.286,.202,.304,.064);
       bar(foot,dark,.16*s,-.168,j*.261,.31,.055,.325);
     }
     fuse(foot,"shoe"+shell);
   }
   const hammer=group(arms[0],-w*.1,.073,.63);
   rod(hammer,ink,[0,-.19,0],[0,.47,0],.055,1);
   drum(hammer,b.grin?iron:copper,0,.49,0,.16+b.grin*.024,.446,pleats*2).rotation.x=1.571;
   drum(hammer,brass,0,.49,.19,.185+b.grin*.025,.102,pleats*2).rotation.x=1.571;
   for(const s of sides)bar(arms[1],brass,.13+s*.068,.2,.674,.066,.24,.091).rotation.z=-s*.25;
   for(const [i,arm] of arms.entries())fuse(arm,"arm"+b.i+i);
   fuse(hammer,"hammer"+b.i);
   const smile=group(head,0,-.127,.386);
   ball(smile,dark,0,0,0,.151,.086,.033);
   for(let i=0;i<=b.grin;i++)bar(smile,cream,(i-b.grin/2)*.077,.031,.03,.061,.069,.024);
   const scarf=group(head,0,-.254,0);
   cap(scarf,c,0,0,0,2*w,.141,.865,.066);
   drum(scarf,c,.06,-.204,.396,.042,.43,4,6.9).scale.z=.012;
   cap(scarf,c,-w*.81,0,.387,.226,.194,.196,.071);
   bar(scarf,c,-w*1.14,-.135,.384,.169,.368,.108).rotation.z=-.82;
   ball(scarf,brass,.06,-.105,.465,.043);
   fuse(scarf,"cloth"+b.i+c);
   return {g,rig:{root,folds,head,feet,arms,brows,gaze,smile,hammer}};
 }
 function move({root,folds,head,feet,arms,brows,gaze,smile,hammer},b,m,t=0,ph=0){
   const u=t+ph,work=m==="work"||m==="desk",rest=m==="rest",ask=m==="ask",late=m==="late",walk=m==="walk",off=m==="off",fail=m==="failed";
   const beat=Math.sin(u*(work?7:late?15:9)),sway=Math.sin(2*u),strike=(beat+1)*.5;
   const span=off?.074:fail?.15:rest?.31:work?.846-.392*strike:ask?.88+.12*sway:.59+.046*(b.pleats-2)+.049*sway;
   root.position.y=walk||late?.139*Math.abs(beat):ask?.14*(sway+1):0;
   folds.position.y=.265;folds.scale.y=span;
   head.position.set(0,.51+span,0);
   head.rotation.set(fail?.427:work?.08*strike:rest?-.21:ask?-.34:0,m==="wait"||m==="look"?.47*sway:late?.71*beat:0,fail?-.39:rest?.17:walk?.12*beat:ask?.13*sway:0);
   gaze.scale.y=off||rest||u%4.3<.11?.086:fail?.62:ask?1.18:1;
   smile.scale.y=off?.03:fail||rest?.24:work?.82:1;
   smile.rotation.z=fail?-.29:.088;
   hammer.visible=work||walk||late;
   hammer.rotation.x=late||walk?.29:0;
   for(let i=0;i<2;i++){
     const s=i?1:-1;
     feet[i].rotation.x=walk||late?.79*s*beat:0;
     brows[i].rotation.z=s*(ask||fail?-.38:work?.34:off?0:i?.36:.068);
     const raise=work?i?.23:-.65+1.06*strike:ask?-1.13+.29*s*beat:off?.24:rest?.53:fail?i?-.17:.56:late?.66*beat*s-.34:walk?.46*beat*s:m==="wait"&&i?-.43:.39;
     const reach=work?i?-.51:-.73+1.25*strike:ask?.79*s:rest||off?-s*.91:fail?-s*.34:late||walk?.51*s:0;
     arms[i].rotation.set(raise,reach,ask?-s*.17:0,"YXZ");
   }
 }
 function props({pose,a,grp:p,c,q,py}){
   if(py){
     const h=py/(k.K*q);
     nameBand(p,a,1.117,.76,-.55,"#263440","#ffda81");
     gear(p,0,-.11,.3,1.19,c,.19);
     drum(p,brass,0,-1.002,.3,1.135,.14,12);
     const n=Math.ceil((h-1.09)/1.31),span=(h-1.09)/n;
     for(let i=0;i<n;i++){
       const y=-1.047-span*i;
       for(const j of sides)for(const s of sides)rod(p,s>0?c:iron,[s*.64,y,j*.424+.3],[-s*.64,y-span,j*.424+.3],.122);
       drum(p,brass,0,y-span*.5,.3,.141,1.22,6).rotation.x=1.571;
     }
     drum(p,c,0,-h+.063,.3,1.17,.12,8);
   }
   if(pose==="desk"){
     bar(p,ink,0,.31,.89,.79,.55,.38);
     bar(p,iron,0,.095,.89,.99,.18,.5);
     for(const s of sides)drum(p,brass,s*.25,.319,1.085,.068,.053,6).rotation.x=1.57;
     bar(p,iron,0,.593,.89,1.27,.162,.56);
     bar(p,hot,-.17,.711,.89,.59,.117,.16);
   }
   if(pose==="bed")bar(p,rust,0,.048,0,1.63,.078,1.1);
   if(pose==="lounge")drum(p,c,0,.05,0,.81,.063,6);
 }
 return finish({variants,make,move,props,moonColor:0xffd49a,particle:new T.CylinderGeometry(.118,.118,.112,6)});
}
