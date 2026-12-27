export const theme={
 name:"Purr Quay",one:"cat",many:"cats",group:"colony",tint:"Scarf",accent:"#ffb58d",
 icon:'<svg viewBox="0 0 32 32" fill="currentColor"><path d="M3 4 12 10Q16 9 20 10L29 4V21Q27 30 16 30T3 21Z"/><path stroke="#111722" stroke-width="2.6" d="m10 16 1 4m10-4-1 4m-6 2 2 2 2-2"/></svg>',
 places:["Catch of the Day","Hammock Pier","Sun Deck","Missed Ferry","Net Repair","Your Boathouse","Night Watch","Loft"],
 story:"These quay cats sort the catch on tall rope reels. Each scarf shows a part of the business. Tap a cat to read its task, or turn on Place names to find its loft.",
 day:[0x1d9ecc,0x79dfef,0xffe5ca,0xcaedee,0x90b9ae],night:[0x101435,0x243966,0x865476,0x23385a,0x183451]
};
export function build(k){
 const {T,S,D,scene,group,ball,bar,drum,rod,loop,glow,fuse,label,plaque,floor,eyes,nameBand,finish,motions,rnd}=k.tools();
 const cream=0xffefcd,wood=0xaa572e,navy=0x133951,red=0xf15138,rope=0xe5a455,sea=0x25b2bb,lamps=glow(0xffbc4a,2.7);
 const sides=[-1,1];
 function fish(p,c,x,y,z,r){
   const g=group(p,x,y,z);
   ball(g,c,0,0,0,.5,.25,.17);
   drum(g,c,-.53,0,0,.3,.39,3,0).rotation.z=-Math.PI/2;
   ball(g,navy,.28,.045,.151,.053);g.scale.setScalar(r);return g;
 }
 function posts(x,z,w,d,spacing=4){
   for(const side of sides)for(let a=-w/2;a<=w/2+.1;a+=w/Math.ceil(w/spacing)){
     const u=x+a,v=z+side*d/2;
     drum(S,wood,u,.18,v,.23,1.45,8);drum(S,cream,u,.88,v,.26,.16,8);
   }
 }
 function palm(x,z,h){
   rod(S,wood,[x,0,z],[x+.26*h,h,z],h*.071,.46);
   for(let i=0;i<9;i++){
     const g=group(S,x+h*.26,h,z);g.rotation.y=i*2.4;
     const leaf=ball(g,[0x277d64,0x04a478,0x81b542][i%3],h*.25,0,0,h*.38,h*.06,h*.13);
     leaf.rotation.z=i%2?.4:-.27;
   }
   for(const i of sides)ball(S,rope,x+.26*h+.35*i,h-.42,z+.25,.39);
 }
 const deck=k.tm(k.tex(256,(g,s)=>{
   for(let i=0;i<8;i++){g.fillStyle=["#eaa875","#efb890","#f6c093"][i%3];g.fillRect(0,i*32,s,30);g.fillStyle="#bc8054";g.fillRect(3,i*32+6,3,3)}
 }));
 function dock(x,z,w,d,y=0){
   bar(S,wood,x,y-.5,z,w,.88,d);k.slab(w,d,.18,deck,x,y+.018,z,7);
 }
 floor("#2baaba",(g,s)=>{
   for(let i=0;i<90;i++){g.fillStyle=i%2?"#73e2d3":"#259db4";g.fillRect(rnd()*s,rnd()*s,10+40*rnd(),4)}
 },17);
 // Open water lies just below each jetty.
 for(const node of scene.children)if(node.position.y===-.04)node.position.y=-.56;
 dock(0,-15,95,25);dock(0,16,26,39);dock(0,41,7,17);dock(0,55,63,19);
 dock(0,14,86,4);dock(0,29.6,80,4);
 for(const [x,z,w,d] of [[3,13,30,29],[-30,26,15,12],[32,26,20,24],[0,-3,13,9]])dock(x,z,w,d,.012);
 for(const s of sides){
   for(let i=0;i<8;i++){
     const x=s*(55+17*rnd()),z=i*14-40;
     ball(S,0xf7d49d,x,-.8,z,9,2,7);palm(x,z,5+rnd()*6);
   }
   for(let i=0;i<6;i++){
     const z=i*7-24;
     const b=group(scene,s*49,0,z);
     ball(b,red,0,0,0,.64,.75,.64);drum(b,cream,0,.04,0,.65,.25);
     motions.push(t=>b.position.y=Math.sin(t*1.4+i)*.16-.25);
   }
 }
 for(let i=0;i<24;i++){
   const x=i*7-80,z=-43-rnd()*13;
   ball(S,0x529887,x,-1,z,9,3+7*rnd(),9);palm(x,z+5,10);
 }
 function sailboat(x,z,c,r){
   const boat=group(scene,x,0,z);boat.scale.setScalar(r);
   ball(boat,c,0,.08,0,4.8,1,1.62);ball(boat,cream,0,.44,0,4.9,.73,1.67);
   bar(boat,wood,0,4,0,.19,8,.19);
   for(const side of sides){
     const sail=new T.Shape();sail.moveTo(.18,1.5);sail.lineTo(4,1.5);sail.quadraticCurveTo(2.45,3,.18,side===1?6.4:8);
     const mesh=k.put(new T.ShapeGeometry(sail),new T.MeshStandardMaterial({color:side===1?c:cream,side:2}),0,0,0,boat);mesh.scale.x=side;
   }
   motions.push(t=>{boat.rotation.y=.2;boat.rotation.z=.06*Math.sin(t*1.2+x);boat.position.y=.16*Math.sin(t+x)});
 }
 if(!k.addExtra()){sailboat(-32,5,red,1.5);sailboat(-21,8,0x1c758e,.74)}
 sailboat(25,6,0xfebc36,1.1);sailboat(-21,38,sea,1);
 for(const x of [-41,41]){
   const z=6;
   ball(S,0x766556,x,-.4,z,4.2,1.8,4);
   for(let i=0;i<5;i++)drum(S,i%2?red:cream,x,i*2+2,z,2-i*.17,2,16,.91);
   drum(S,navy,x,11,z,2,.6);drum(S,lamps,x,12,z,1.18,1.8);drum(S,red,x,13.62,z,1.83,1.6,12,.04);
   loop(S,navy,x,11.9,z,1.9,.1);
 }
 function house(x,z,c,name,h){
   bar(S,c,x,h/2,z,8,h,4.5);
   for(const s of sides){
     rod(S,cream,[x,h+2,z+2.3],[x+4.7*s,h-.1,z+2.3],.19);
     bar(S,navy,x+s*2.1,h+.95,z,5.4,.36,5.5).rotation.z=-s*.41;
     bar(S,cream,x+s*3.75,h/2,z+2.32,.23,h,.18);
     drum(S,lamps,x+s*2.6,2.55,z+2.32,.68,.18).rotation.x=1.57;
     loop(S,cream,x+s*2.6,2.55,z+2.47,.7,.11,false);
   }
   bar(S,c,x,h+.48,z,5,1.22,4.45);bar(S,navy,x,1.54,z+2.26,2,3.1,.16);
   for(let j=-4;j<=4;j++)bar(S,j%2?cream:red,x+j*.8,3.73,z+3,.81,.21,1.58).rotation.x=.32;
   fish(S,cream,x,h+.73,z+2.48,1.8);plaque(x,4.48,z+2.55,name,navy,7,.93);
 }
 k.homeRow.forEach((key,i)=>{
   const z=D[key];house(z.x,-25,z.c,z.name,5+i%2);label(z,8,-6);posts(z.x,-17,10,9);
 });
 house(0,-8,sea,D.hq.name,5);label(D.hq,8,-3);
 const mat=k.mat(0x66ccc1);
 k.slab(26,26,5,mat,3,.048,13.25);
 for(const z of [D.clock,D.clinic,D.off,D.park]){
   plaque(z.x,.86,z.z+z.d/2,z.name,navy);label(z,3,z.d/2);
 }
 for(const x of [-37,-23,22,41,16,-9])palm(x,x<0?19:17,5);
 for(const x of [-36,-24,26,40]){
   bar(S,cream,x,2,20,.3,4,.3);loop(S,red,x,3,20,.98,.26,false);
   for(const a of [0,1.57,3.14,4.71])ball(S,cream,x+Math.cos(a),3+Math.sin(a),20,.29);
 }
 for(let i=0;i<12;i++)bar(S,i%2?cream:red,-36+i*1.06,3.7,21,1.07,.2,2).rotation.x=.36;
 for(let i=0;i<15;i++){const p=k.napPos(i);ball(S,i%2?navy:sea,p.x,.12,p.z,1.4,.26,1.1)}
 posts(0,55,61,18,5);
 for(const s of sides){
   for(let i=0;i<4;i++)palm(s*(15+i*5),45,5+i*.46);
   for(let i=0;i<16;i++){const x=s*(3+i*1.78);bar(S,i%2?red:cream,x,.09,47,1.78,.1,.82);drum(S,navy,x,.32,63,.28,.7)}
   loop(S,rope,s*28,3.1,50,2.5,.2,false);fish(S,red,s*28,3,50,3);
   bar(S,navy,s*28,1.4,50,.28,3,.28);
 }
 label(D.jobs,4,7);
 const variants=["Russet tabby","Smoke","Soot tuxedo","Pearl","Calico","Dune point","Mackerel","Chestnut","Cloud","Fawn","Cinnamon","Sable"].map((n,i)=>({
   n,coat:[0xdb723c,0x6c7892,0x2c3044,0xfff9eb,0xf7d6ab,0xeab784,0xa79e95,0x895143,0xd5dce2,0xcc936a,0xc35031,0x51333b][i],
   stripe:[0x80371f,0x39435e,0x141725,0xb4a49b][i%4],s:.91+(i%4)*.04,workDz:-.12
 }));
 function make(b,c){
   const g=new T.Group(),root=group(g),head=group(root,0,1.31,0),tail=group(root,0,.42,-.28),paws=[],feet=[];
   const coat=b.coat,bib=b.i%3?cream:0xffdfb7;
   ball(root,coat,0,.68,0,.38,.59,.35);ball(root,bib,0,.65,.18,.3,.45,.23);
   drum(root,c,0,.94,0,.41,.22,16);ball(root,c,.34,.9,.2,.13,.26,.09).rotation.z=.4;
   ball(head,coat,0,.04,0,.56,b.i%2?.48:.44,.47);
   for(const i of sides){
     const ear=group(head,.33*i,.37,0);
     ear.rotation.z=-i*(.23+b.i%3*.12);
     drum(ear,b.i===4&&i===1?red:coat,0,0,0,.265,.61,4,0);
     drum(ear,0xf49289,0,.03,.103,.158,.41,4,0);
     if(b.i%3===0)for(let j=0;j<2;j++)ball(head,b.stripe,i*.424,.04-j*.101,.205,.107,.027,.089);
     ball(head,bib,.117*i,-.09,.406,.165,.117,.094);
     for(let l=-1;l<=1;l++)rod(head,b.i%2?cream:navy,[.22*i,-.1,.47],[i*.76,-.09+l*.13,.4],.012,.3,5);
     const paw=group(root,i*.275,.91,.02);paws.push(paw);
     ball(paw,coat,0,-.234,0,.119,.29,.125);ball(paw,bib,0,-.51,0,.136,.145,.145);
     const foot=group(root,i*.22,.45,-.05);feet.push(foot);
     ball(foot,coat,0,-.13,0,.176,.25,.185);ball(foot,bib,0,-.34,.09,.18,.11,.24);
   }
   if(b.i%3===0)for(let i=-1;i<=1;i++)ball(head,b.stripe,i*.114,.354,.22,.038,.068,.145).rotation.x=.72;
   if(b.i%3===2)ball(head,cream,0,.045,.38,.136,.24,.099);
   if(b.i%3===1)ball(head,b.i===4?0xad451c:b.stripe,-.235,.114,.304,.227,.223,.131);
   if([1,5,8,10].includes(b.i))for(const i of sides)ball(head,coat,.399*i,-.083,.05,.205,.234,.29);
   ball(head,0xb8535c,0,-.04,.516,.071,.044,.038);
   const gaze=eyes(head,.226,.098,.424,.089,0x1b2633,1.35);
   for(const i of sides)ball(gaze,b.i%2?0x9dd678:0xffc449,i*.226,0,-.052,.131,.149,.061);
   for(let j=0;j<9;j++)ball(tail,j===8?bib:j%3?coat:b.stripe,.085*j,.088*j+.13*Math.sin(j*.85),-.07*j,.13+b.i%3*.026);
   fuse(head,"h"+b.i);fuse(root,"b"+b.i+c);fuse(tail,"t"+b.i);
   return {g,rig:{root,head,gaze,paws,feet,tail}};
 }
 function move({root,head,gaze,paws,feet,tail},b,m,t=0,ph=0){
   const work=m==="work",walk=m==="walk",ask=m==="ask",sleep=m==="off",rest=m==="rest"||m==="sit",late=m==="late",sick=m==="failed",u=t+ph;
   root.position.y=sleep?.31:rest||sick?-.13:ask?Math.abs(Math.sin(u*5))*.34:late?.09*Math.abs(Math.sin(10*u)):0;
   root.rotation.z=sleep?1.46:sick?.23:Math.sin(u*3)*.04;
   root.position.x=sleep?.72:0;
   head.rotation.set(work?.245:sick?.52:ask?-.35:0,Math.sin(u*(late?7:1.4))*(late?.9:.2),m==="wait"?.3:sick?-.52:0);
   gaze.scale.y=sleep||sick||u%3.3<.1?.08:1;
   tail.rotation.y=Math.sin(u*(work?5:2))*.63;
   tail.rotation.x=sleep?1.3:.2;
   paws.forEach((p,i)=>{const beat=Math.sin(u*(work?12:9)+i*Math.PI);
     p.rotation.x=work?-1.48+beat*.36:ask?-2.6+beat*.46:m==="desk"?-1.3:walk?beat*.84:late?-1+beat*.7:sick?-1.87:-.31;
     feet[i].rotation.x=walk?-beat*.73:rest||sick?-1.2:0;
   });
 }
 function props({a,pose,grp:p,py,q,c}){
   if(py){
     const h=py/(k.K*q);nameBand(p,a,1.11,.84,-.6,"#fff0cb","#163748");
     drum(p,c,0,-.08,.3,1.24,.16);drum(p,c,0,-1.09,.3,1.26,.16);
     if(h>1.17){
       drum(p,wood,0,-(h+1.17)/2,.3,.74,h-1.17);
       for(let i=1.31;i<h;i+=.23)loop(p,rope,0,-i,.3,.78,.12);
       drum(p,navy,0,-h+.06,.3,1,.14);
     }
   }
   if(pose==="desk"){
     bar(p,navy,0,.62,.65,1.36,.15,.65);
     for(const i of sides)bar(p,wood,i*.54,.3,.65,.12,.6,.14);
     fish(p,sea,0,.787,.64,.69);
   }else if(pose==="off")loop(p,rope,0,.14,0,.77,.1);
   else if(pose==="bed")loop(p,red,0,.16,0,.68,.14);
   else if(pose==="lounge")drum(p,c,0,.065,0,.86,.07);
 }
 return finish({variants,make,move,props,moonColor:0xffe8b7,particle:new T.OctahedronGeometry(.12)});
}
