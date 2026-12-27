export const theme={
 name:"Tram Square",one:"person",many:"people",group:"team",tint:"Jacket",accent:"#ffcc75",
 icon:'<svg viewBox="0 0 32 32" fill="currentColor"><circle cx="16" cy="8" r="7"/><path d="M3 30v-4q0-9 13-9t13 9v4H3Z"/></svg>',
 places:["Drawing Office","Closed Station","Lunch Square","Last Stop","First Aid","Your Door","Dispatch","Flats"],
 story:"The city planners sketch tomorrow’s streets on the roofs of Tram Square. Jackets show who they work for. Tap a person to read their latest plans.",
 day:[0x568bae,0xffcf92,0xffe7bf,0xffd7bb,0xcbaf96],night:[0x171b39,0x663d61,0xc26647,0x523649,0x422c39]
};
export function build(k){
 const {T,S,D,scene,group,ball,bar,drum,rod,loop,glow,fuse,label,plaque,floor,eyes,nameBand,finish,motions,rnd}=k.tools();
 const ink=0x253345,stone=0xe3c499,paper=0xfff4db,lamp=glow(0xffcb71,1.6),brick=0xb34c36,grass=0x899440,steel=0x447586,sides=[-1,1];
 const buildings=[0xd4805c,0xe5ad53,0x67a6a4,0xac5650,0xeccf9c,0x6a8492];
 floor("#9c9086",(g,s)=>{
   g.strokeStyle="#807772";g.lineWidth=3;
   for(let i=0;i<8;i++)for(let j=0;j<8;j++)g.strokeRect(i*64,j*64,64,64);
 },14);
 for(const z of [-4,14,29.6,39]){
   bar(S,ink,0,0,z,160,.04,5.6);
   for(let x=-80;x<80;x+=4)bar(S,paper,x,.04,z,1.75,.01,.095);
 }
 bar(S,ink,0,.035,8,5.1,.04,76);
 for(const z of [-4,14,29.6,39])for(const x of [-4,4])for(let i=-3;i<=3;i++)bar(S,paper,x,.09,z+i*.72,1.64,.03,.32);
 function tree(x,z,h){
   drum(S,0x5d4132,x,h*.29,z,.22,h*.58,7);
   bar(S,stone,x,.14,z,1.8,.29,1.8);
   const c=[0xe48929,0xd74b2b,0xffbd22,0x989838][Math.floor(rnd()*4)];
   for(const side of sides)ball(S,c,x+side*.6,h*.67,z,h*.25,h*.28,h*.25);
   ball(S,c,x,h*.91,z,h*.23,h*.29,h*.22);
 }
 function block(x,z,c,h,w=10,depth=5,far=false){
   bar(S,c,x,h/2,z,w,h,depth);bar(S,ink,x,h,z,w+.3,.4,depth+.3);
   bar(S,stone,x+.8,h+.76,z,w*.45,1.3,depth*.67);
   const front=z+depth/2;
   for(let y=far?2:5.6;y<h-.4;y+=2.35){
     for(let i=-2;i<=2;i++)bar(S,rnd()>.36?lamp:steel,x+i*w*.18,y,front+.05,w*.107,1.28,.16);
     bar(S,stone,x,y-.8,front+.08,w+.28,.18,.29);
   }
   if(far)return;
   bar(S,ink,x,1.56,front+.12,w*.8,3,.2);
   for(const i of sides){
     bar(S,steel,x+i*2.5,1.6,front+.25,2,2.1,.22);
     bar(S,paper,x+i*.96,1.6,front+.25,.19,3.1,.3);
     bar(S,stone,x+i*(w/2-.25),h/2,front,.34,h,.45);
   }
   bar(S,c,x,3.34,front+.54,w,.21,1.47);
 }
 for(let i=-8;i<=8;i++){
   block(i*11,-58,buildings[(i+12)%6],10+rnd()*21,10,11,true);
   block(i*10,-39,buildings[(i+14)%6],7+rnd()*10,9.7,7,true);
 }
 for(const side of sides)for(let i=-3;i<7;i++){
   block(side*64,10*i,buildings[(i+4)%6],6+rnd()*10,12,9,true);
   tree(side*51,10*i,5+rnd()*3);
 }
 k.homeRow.forEach((key,i)=>{
   const z=D[key],h=7+(i%3)*2.4;
   block(z.x,-24,buildings[i%6],h);
   plaque(z.x,4,-21.15,z.name,ink);label(z,h+2,-6);
   bar(S,z.c,z.x,.03,-15,10,.06,1);
   if(Math.abs(z.x-5)>6)tree(z.x-5,-10,4+rnd()*2);
 });
 const rails=[37.85,40.15];
 for(const z of [72,92,-77,-95]){
   bar(S,ink,0,.008,z,195,.06,5.6);
   for(let x=-84;x<=84;x+=12){
     const h=rnd()*6+4;
     block(x,z+10,buildings[Math.floor(rnd()*6)],h,10.6,9,true);
     if(k.LOD)tree(x,z+4,5);
     bar(S,paper,x,.045,z,5,.01,.11);
   }
 }
 for(const z of rails)bar(S,0xb7ad99,0,.1,z,164,.14,.18);
 function tram(p,x,z){
   const car=group(p,x,0,z);
   bar(car,0xf14e30,0,1.05,0,12,1.34,3.1);bar(car,paper,0,2.5,0,12.05,1.72,3.16);
   for(const side of sides){
     for(let j=-3;j<=3;j++)bar(car,steel,j*1.57,2.5,side*1.6,1.34,1.21,.08);
     for(const dx of [-4,4])drum(car,ink,dx,.54,side*1.25,.57,.29).rotation.x=1.57;
     bar(car,ink,6*side,2.54,0,.15,1.25,2.72);
     ball(car,lamp,6*side,1,0,.17,.37,.37);
   }
   bar(car,ink,0,3.48,0,12.14,.28,3.34);
   for(const s of sides)rod(car,ink,[0,3.5,0],[s*1.4,4.55,0],.07);
   bar(car,ink,0,4.56,0,3,.1,.1);
   return car;
 }
 const car=tram(scene,0,39);motions.push(t=>car.position.x=47*Math.sin(.21*t+.06));
 if(!k.addExtra()){
   block(-30,4,brick,10,19,6);
   plaque(-30,4,7.25,"Central Station",ink,13);
   for(const x of [-36,-23])tree(x,10,5);
 }
 block(0,-9,brick,8,7);plaque(0,4,-6.2,D.hq.name,ink,6.4);
 bar(S,grass,3,.02,13,27,.16,26);
 for(const [x,z] of [[-11,3],[-10,22],[16,5],[17,24],[23,7],[42,17],[-41,30],[-27,18],[37,-10]])tree(x,z,6);
 for(const z of [D.park,D.clock,D.off,D.clinic]){
   if(z!==D.park)bar(S,stone,z.x,.01,z.z,z.w,.13,z.d);
   plaque(z.x,1.06,z.z+z.d/2,z.name,ink);label(z,3,z.d/2);
 }
 label(D.hq,10,-3);label(D.jobs,4,8);
 block(-30,20,paper,6,13,3);bar(S,brick,-30,4,21.75,3,.96,.22);bar(S,brick,-30,4,21.75,.96,3,.22);
 for(let i=0;i<15;i++){const p=k.napPos(i);bar(S,steel,p.x,.21,p.z,2.26,.4,1.35)}
 block(31,6,brick,14,7);
 drum(S,lamp,31,11,8.8,2.17,.25,32).rotation.x=Math.PI/2;
 bar(S,ink,31,11.73,9,.23,1.6,.14);bar(S,ink,31.53,11,9,1.16,.23,.14);
 for(const x of [-43,-21,-6,6,23,42])for(const z of [-1,32,46]){
   bar(S,ink,x,2.2,z,.17,4.6,.17);ball(S,lamp,x,4.64,z,.49);
 }
 bar(S,ink,0,-.28,55,63,.65,18);bar(S,steel,0,.038,55,61,.04,16.8);
 for(let i=-30;i<=30;i+=2)bar(S,paper,i,.065,55,.035,.018,16.8);
 for(let i=-8;i<=8;i+=2)bar(S,paper,0,.066,55+i,61,.018,.035);
 for(const s of sides){
   for(let i=0;i<6;i++)tree(s*(22+i*4),44,4+rnd()*2);
   for(let i=0;i<5;i++){
     const x=s*(7+5*i);
     bar(S,0xef7c2c,x,.61,64,4,.36,.28);
     for(const j of sides)bar(S,ink,x+1.5*j,.34,64,.19,.75,.25);
   }
 }
 const skin=[0x703e32,0xffbc8f,0x9a5238,0xe69b60,0xc98863,0xf7ccac],hair=[0x251f20,0x7f3624,0x58362e,0xd89645,0x34333b,0xccc4b8];
 const variants=Array.from({length:18},(_,i)=>({n:["Side part","High bun","Curls","Crew cut","Swept fringe","Bob"][i%6]+(i%4===0?" and glasses":""),s:.91+(i%3)*.046,leg:1,workTop:2.12}));
 function make(b,c){
   const i=b.i,face=skin[(i+Math.floor(i/6))%6],hc=hair[(i*5+Math.floor(i/5))%6],style=i%6;
   const g=new T.Group(),root=group(g),body=group(root,0,.7,0),head=group(body,0,.94,0),hands=[],legs=[];
   drum(body,c,0,.31,0,.316,.62,10,.86).scale.z=.226;
   bar(body,paper,0,.49,.226,.14,.25,.044);
   drum(body,face,0,.67,0,.124,.26);
   ball(head,face,0,0,0,.357,.398,.35);
   ball(head,face,0,-.038,.351,.057,.06,.065);
   ball(head,hc,0,.236,-.057,.389,.23,.394);
   if(style===1)ball(head,hc,0,.474,-.19,.226);
   if(style===2)for(let a=0;a<12;a++)ball(head,hc,Math.cos(a*2.4)*.292,.257+.08*Math.sin(a*2),.291*Math.sin(a*2.4),.171);
   if(style===5||style===1)ball(head,hc,0,.024,-.165,.402,.427,.318);
   if(style===0||style===4)ball(head,hc,.13,.256,.217,.291,.129,.132).rotation.z=-.42;
   if(i%5===3)ball(head,hc,0,-.205,.083,.302,.238,.26);
   ball(head,0x853c35,0,-.146,.328,.091,.018,.019);
   for(const j of sides){
     ball(head,face,.35*j,-.014,0,.067,.105,.06);
     if(style!==3)ball(head,hc,.318*j,.167,.024,.072,style===5?.36:.17,.16);
     bar(head,hc,.143*j,.133,.324,.119,.025,.026).rotation.z=j*.12;
     if(i%4===0)loop(head,ink,.143*j,.035,.358,.102,.016,false);
     const arm=group(body,.317*j,.546,0);hands.push(arm);
     ball(arm,c,0,-.215,0,.112,.291,.122);ball(arm,face,0,-.507,0,.108,.123,.11);
     const leg=group(root,.143*j,.72,0);legs.push(leg);
     drum(leg,i%3?ink:0x48576d,0,-.304,0,.122,.607,9,1.08);
     ball(leg,0x382927,0,-.601,.066,.14,.113,.219);
     bar(leg,paper,0,-.677,.07,.237,.04,.31);
   }
   if(i%4===0)bar(head,ink,0,.05,.369,.086,.024,.022);
   const gaze=eyes(head,.143,.036,.334,.049);
   const pen=rod(hands[0],0xff9934,[.02,-.64,-.16],[.035,-.41,.19],.034);
   pen.visible=false;
   fuse(head,"h"+i);fuse(body,"b"+c);
   return {g,rig:{pen,root,body,head,hands,legs,gaze}};
 }
 function move({pen,root,body,head,hands,legs,gaze},b,m,t=0,ph=0){
   const u=t+ph,walk=m==="walk",late=m==="late",work=m==="work",off=m==="off",rest=m==="rest"||m==="sit",ask=m==="ask",fail=m==="failed",sit=off||fail||rest;
   pen.visible=work;
   const stride=Math.sin(u*(late?13:9));
   root.position.y=off?-.27:sit?-.54:late||walk?.074*Math.abs(stride):0;
   body.rotation.x=fail?.72:off?.45:rest?-.22:work?.1:late?.28:0;
   head.rotation.x=off?.67:work?.03+.14*Math.sin(u*2):fail?.4:ask?-.34:.09*Math.sin(u*1.6);
   head.rotation.y=Math.sin(u*(late?6:1.5))*(m==="wait"?.73:.19);
   gaze.scale.y=off||u%4<.12?.06:1;
   legs.forEach((leg,i)=>{
     const s=i?1:-1;
     leg.rotation.x=sit?-1.42:late||walk?stride*.72*s:0;
     hands[i].rotation.x=work||m==="desk"?-.1-Math.acos((1.244-1.12/b.s)/.507):ask&&!i?-2.89:fail?-2.4:late||walk?-stride*s*.87:rest?-.82:off?-1.16:-.13;
     hands[i].rotation.y=work&&!i?.24*Math.sin(9*u)+.13:0;
     hands[i].rotation.z=work||m==="desk"?0:ask&&!i?Math.sin(8*u)*.53:s*.12;
   });
 }
 function props({pose,grp:p,py,q,a,c}){
   if(py){
     const h=py/(k.K*q);
     nameBand(p,a,1.12,.9,-.61,"#183349","#fff5d5");
     for(const y of [-.081,-1.11])drum(p,c,0,y,.3,1.26,.155,8);
     bar(p,ink,0,-(h+1.13)/2,.3,1.47,h-1.12,1.47);
     for(let y=1.5;y<h-.12;y+=.68){
       for(const s of sides)bar(p,lamp,s*.31,-y,1.044,.435,.39,.039);
       bar(p,steel,0,-y-.26,.3,1.59,.083,1.59);
     }
   }
   if(pose==="desk"){
     bar(p,woodColor,0,.941,.63,1.51,.09,.7);
     for(const s of sides)bar(p,ink,s*.64,.48,.62,.085,.96,.47);
     bar(p,paper,0,1,.65,.95,.044,.52);
     for(let i=0;i<3;i++)bar(p,steel,.115,1.026,.58+i*.11,.53,.012,.03);

   }
   if(pose==="bed")bar(p,brick,0,.082,0,1.45,.14,1.6);
   if(pose==="lounge")bar(p,c,0,.031,0,1.1,.055,1.1);
 }
 const woodColor=0xc68347;
 return finish({variants,make,move,props,moonColor:0xffd0b9,particle:new T.BoxGeometry(.18,.22,.02)});
}
