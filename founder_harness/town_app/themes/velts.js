export const theme={
 name:"Loom Hollow",one:"Velt",many:"Velts",group:"village",tint:"Shawl",accent:"#e1ee99",spacing:.84,
 icon:'<svg viewBox="0 0 32 32" fill="currentColor"><path d="M14 20Q-2 22 2 4Q15 5 14 20M18 20Q34 22 30 4Q17 5 18 20M14 21Q2 19 4 29Q12 30 14 21M18 21Q30 19 28 29Q20 30 18 21"/><ellipse cx="16" cy="21" rx="3" ry="9"/><circle cx="16" cy="12" r="5"/><path d="M16 8Q16 4 11 2M16 8Q16 4 21 2" stroke="currentColor" stroke-width="2" fill="none"/></svg>',
 places:["Quilt Looms","Dark Nest","Clover Rest","Missed Dawn","Mending Ring","Your Lantern","Vigil Tree","Nest"],
 story:"Velts weave one long quilt between their branch nests. Each neighbour adds a patch before folding its wings for the night. The colour of a shawl shows its work. Tap a Velt to see its patch.",
 day:[0x74afad,0xffda9c,0xffefba,0xc0cb8b,0x769456],night:[0x0e1135,0x164557,0x4d998d,0x17505a,0x142f41]
};
export function build(k){
 const {T,S,D,scene,group,ball,bar,drum,rod,loop,glow,fuse,label,floor,paths,eyes,nameBand,finish,motions,rnd}=k.tools();
 const bark=0x663839,twig=0x9d593a,honey=0xe29b54,straw=0xfcc87c,cream=0xffedcf,leaf=0x519749,shade=0x207359,petal=0xf88368;
 const light=glow(0xffcc5c,1.64),dewdrop=glow(0x94f8bb,1.31),sides=[-1,1];
 const clump=k.geoM("bough",()=>new T.IcosahedronGeometry(1,k.LOD?1:0));
 function tuft(p,c,x,y,z,r,h=r,d=r){
   const o=k.put(clump,c,x,y,z,p);o.scale.set(r,h,d);return o;
 }
 floor("#81aa56",(g,s)=>{
   for(let i=0;i<640;i++){
     g.beginPath();g.ellipse(rnd()*s,rnd()*s,rnd()*10,rnd()*26,rnd()*6.3,0,7);
     g.fillStyle=["#ccd95931","#356e3933","#e2ce6128","#587c3844"][i%4];g.fill();
   }
 },13);
 paths(0xc29156,2.3);
 function tree(x,z,h,w){
   const rim=h*.68,palette=[0x2a7754,0x347a43,0x599d38,0x86b53c];
   rod(S,bark,[x,-1,z],[x+1,h,z-1],w,.41,9);
   for(let i=0;i<5;i++){
     const a=i*2.51,r=w*1.96,bx=x+r*Math.sin(a),bz=z+r*Math.cos(a);
     rod(S,bark,[x,2.7,z],[bx,-.4,bz],w*.59,.25,6);
     const y=rim+rnd()*h*.29;
     rod(S,twig,[x,h*.37,z],[bx,y,bz],w*.41,.49,6);
     tuft(S,palette[Math.floor(rnd()*4)],bx,y,bz,w*2.76,w*1.79,w*2.5);
   }
   tuft(S,0x73a638,x,h,z,w*3.41,w*1.82,w*3);
 }
 for(let i=0;i<86;i++){
   const a=i*2.4,r=67+rnd()*31,x=Math.cos(a)*r,z=9+Math.sin(a)*(r+7);
   const south=z>45;
   const h=12+rnd()*12,w=2+rnd()*1.7;
   tree(x,south?z+50:z,h,w);
   tuft(S,shade,x*.879,1,south?z+12:z*.866,7,3,6);
 }
 function flower(x,z,h,c){
   rod(S,shade,[x,0,z],[x,h,z],.086,1,5);
   const p=group(S,x,h,z);p.rotation.set(rnd()*.81,0,rnd()*2);
   for(let i=0;i<5;i++){
     const a=i*1.257;
     tuft(p,c,Math.sin(a)*.39,0,Math.cos(a)*.39,.264,.184,.426).rotation.y=a;
   }
   tuft(p,light,0,.15,0,.271,.215,.271);
 }
 function fern(x,z,h){
   for(let i=0;i<8;i++){
     const a=2.4*i,v=h*(.4+.55*rnd()),r=h*.25+i*.114;
     const frond=tuft(S,[0x388246,0x6eac33,0x99c734][i%3],x+Math.sin(a)*r*.59,v*.49,z+Math.cos(a)*r*.59,.46,.165,Math.hypot(r,v)*.63);
     frond.rotation.set(-Math.atan2(v,r),a,0,"YXZ");
   }
   for(let i=0;i<3;i++)flower(x+i*.84-.8,z+.31*i,h*(.61+rnd()*.64),[cream,petal,0xf9be4b][i]);
 }
 function lantern(p,x,y,z,r){
   ball(p,light,x,y,z,r,r*1.32,r);
   for(const s of sides)drum(p,bark,x,y+s*r*1.14,z,r*.7,.26,7);
 }
 function line(x1,y1,x2,y2,z){
   let last=[x1,y1,z];
   for(let i=1;i<=10;i++){
     const f=i/10,pt=[x1+(x2-x1)*f,y1+(y2-y1)*f-6*f*(1-f),z];
     rod(S,bark,last,pt,.052,1,5);
     if(i%2)tuft(S,light,pt[0],pt[1]-.24,z,.194,.335,.194);
     last=pt;
   }
 }
 function sign(x,y,z,name,w=8){
   const panel=group(S,x,y,z);
   bar(panel,bark,0,0,0,w,1.24,.32);
   for(const s of sides){
     drum(panel,twig,w*.5*s,0,0,.619,.33,12).rotation.x=1.571;
     tuft(panel,light,w*.5*s,.03,.19,.116);
     rod(panel,twig,[s*w*.4,-1.48,0],[s*w*.4,.31,0],.105);
   }
   k.printOn(scene,name,w*.98,1.07,x,y,z+.18,"#ffedb1");
 }
 // The houses are woven into the fork of a branch, with a chain of lamps between neighbours.
 function nest(x,z,name,c,idx){
   const h=5+(idx%3)*.86;
   tree(x,z-6.6,10+h,1.82);
   rod(S,bark,[x,2,z-5],[x,h-1.3,z+1],1.14,.64);
   ball(S,honey,x,h,z,4.1,3.54,3.62);
   for(let j=-3;j<4;j++){
     const r=Math.sqrt(1-(j*.25)**2);
     loop(S,j%2?twig:straw,x,h+j*.88,z,4.12*r,.193).scale.y=.88;
   }
   for(let i=0;i<10;i++){
     const a=i*.628;
     const o=tuft(S,i%2?shade:leaf,x+Math.sin(a)*2.12,h+2.86,z+Math.cos(a)*2.12,1.49,.45,2.87);
     o.rotation.set(.44,a,0,"YXZ");
   }
   drum(S,twig,x,h+4.07,z,.41,1.64,6,.68).rotation.z=.32;
   tuft(S,0x82b837,x+.93,h+4.51,z,1.56,.47,.82).rotation.z=.5;
   drum(S,bark,x,h-.21,z+3.59,1.92,.55,24).rotation.x=1.571;
   drum(S,light,x,h-.21,z+3.89,1.6,.07,24).rotation.x=1.571;
   for(const r of [.785,-.785])bar(S,twig,x,h-.21,z+3.99,.148,3.26,.22).rotation.z=r;
   loop(S,c,x,h-.21,z+3.95,1.72,.163,false);
   for(const s of sides){
     rod(S,bark,[x+s*2.97,h+1.75,z+1.94],[x+s*2.97,h-.5,z+2.81],.063);
     lantern(S,x+s*2.97,h-.86,z+2.81,.478);
   }
   sign(x,h-2.64,z+3.6,name,8.7);
   return h;
 }
 let prev;
 k.homeRow.forEach((key,i)=>{
   const z=D[key],h=nest(z.x,-26.4,z.name,z.c,i);
   if(prev)line(prev.x,prev.h+1.8,z.x,h+1.8,-26);
   prev={x:z.x,h};
   label(z,h+5,-7);
   drum(S,0xb5bf58,z.x,0,z.z,5.65,.115,14);
   fern(z.x-5.71,-14,2.4);
 });
 sign(0,1.55,-5,D.hq.name);
 for(const s of sides)rod(S,twig,[s*3,0,-5],[s*1.67,7.79,-5],.236,.76);
 rod(S,bark,[-2.37,7.72,-5],[2.37,7.72,-5],.347);
 rod(S,bark,[0,7.7,-5],[0,6.3,-5],.092);
 const beacon=group(scene,0,6.63,-5);
 lantern(beacon,0,-1.48,0,1.13);
 motions.push(t=>beacon.rotation.z=.21*Math.sin(t*1.15));
 label(D.hq,8);
 for(const s of sides){
   if(s<0&&k.addExtra())continue;
   nest(s*32,1,s<0?"Seed Library":"Dye Kitchen",petal,2);
   for(let i=0;i<6;i++)fern(s*(22+i*3),8+(i%2)*2,2.43+rnd());
 }
 for(const z of [D.park,D.off,D.clock,D.clinic]){
   k.slab(z.w,z.d,Math.min(z.d/2,6),z===D.park?0x9dbc55:0xc3ab6a,z.x,.074,z.z);
   sign(z.x,1,z.z+z.d/2,z.name);label(z,3,z.d/2);
   for(const s of sides)fern(z.x+s*z.w*.51,z.z,2.21);
 }
 for(const s of sides)for(let i=0;i<14;i++)fern(s*(46+rnd()*7),i*4-13,2+rnd()*3.7);
 for(let i=0;i<15;i++){
   const p=k.napPos(i);
   tuft(S,shade,p.x,.15,p.z,1.52,.23,1.27);
 }
 // A plank footbridge links the houses and the communal looms.
 const stream=0x429f97;
 bar(S,stream,0,.03,39,121,.083,4.86);
 for(let i=0;i<97;i++){
   const x=rnd()*120-60;
   if(Math.abs(x)<3)continue;
   const z=39+(rnd()-.5)*4;
   bar(S,i%4===0?dewdrop:0x9ce0c8,x,.08,z,1.13,.01,.081);
   tuft(S,i%3?shade:leaf,x,.16,39+(i%2?2.59:-2.59),.84,.44,.74);
 }
 for(let i=-5;i<=5;i++)bar(S,i%2?honey:twig,0,.136,39+i*.594,5,.19,.575);
 for(const s of sides){
   for(let i=-1;i<=1;i++)drum(S,bark,s*2.39,1,39+i*2.99,.182,2.35,7);
   rod(S,twig,[s*2.39,1.69,35.42],[s*2.39,1.69,42.59],.143);
   lantern(S,s*2.39,2.39,39,.483);
   tree(s*42,46,12,1.89);fern(s*32,53,4.25);
 }
 const quilt=k.tex(512,g=>{
   g.fillStyle="#eeb571";g.fillRect(0,0,512,512);
   for(let i=0;i<4;i++)for(let j=0;j<4;j++){
     g.save();g.translate(64+128*i,64+128*j);g.rotate((i+j)*Math.PI/2);
     g.fillStyle=["#e18860","#f0a569","#d4864d","#f5c380"][(i+j)%4];
     g.beginPath();g.moveTo(-64,-64);g.lineTo(64,-64);g.lineTo(-64,64);g.fill();
     g.strokeStyle="#fff0b799";g.lineWidth=3;g.setLineDash([10,6]);
     g.strokeRect(-58,-58,116,116);g.restore();
   }
 });
 k.slab(61,20,9,bark,0,.025,55);k.slab(60,19,9,k.tm(quilt),0,.052,55,15);
 for(let i=0;i<24;i++)fern(Math.cos(i*2.4)*41,74+rnd()*13,1.56+rnd()*1.34);
 for(const s of sides)for(let i=1;i<=6;i++){
   fern(s*i*4.66,45,1.92);
   if(i>3)fern(s*i*4.22,64,1.99);
 }
 label(D.jobs,4,7);
 const chestnut=0x573445;
 const families=[
   ["Apricot",0xf09a64,0x964544,0xffce77],["Pear",0xb7cc79,0x3d7872,0xfcefad],
   ["Sorrel",0xd46953,0x843752,0xf4af8e],["Dusk",0xb881ac,0x714d85,0xffdaa9],
   ["Birch",0xffdaa2,0xbc724a,0xfff0c9],["Rose",0xed8891,0x854058,0xfed7b5]
 ];
 const variants=Array.from({length:18},(_,i)=>{
   const [name,down,edge,dapple]=families[i%6],form=Math.floor(i/6);
   return {n:name+" "+["Linden","Willow","Clover"][form]+" Velt",down,edge,dapple,form,
     s:.911+(i%3)*.032,leg:1,workTop:2.18};
 });
 function make(b,c){
   const g=new T.Group(),root=group(g),thorax=group(root),head=group(thorax,0,.519,.088);
   const {form,down,edge,dapple}=b;
   const wings=[],arms=[],feet=[];
   ball(thorax,down,0,-.114,-.055,.298,.596,.287);
   for(let i=0;i<3;i++)ball(thorax,i%2?dapple:edge,0,-.25-i*.144,-.073,.294-i*.035,.098,.278-i*.027);
   ball(head,down,0,0,0,.416,.334,.337);
   ball(head,dapple,0,-.064,.141,.339,.222,.245);
   const gaze=eyes(head,.179,-.018,.331,.072,chestnut,1.31);
   const shawl=group(thorax,0,.119,0);
   for(let i=0;i<12;i++){
     const a=i*Math.PI/6;
     ball(shawl,c,.291*Math.cos(a),-.101*Math.sin(a),.304*Math.sin(a),.123,.133,.114);
   }
   ball(shawl,straw,0,-.112,.423,.075);
   const yarn=group(thorax,0,-.089,.638);
   ball(yarn,c,0,0,0,.199,.149,.14);
   for(let i=0;i<3;i++)loop(yarn,cream,i*.055-.055,0,0,.14,.012,false).rotation.y=1.37;
   for(const s of sides){
     ball(head,petal,s*.254,-.128,.275,.058,.029,.032);
     // Curled feeding tube and a pair of miniature feather combs.
     rod(head,edge,[s*.087,.234,0],[s*.283,.532,.08],.028,.79);
     for(let i=0;i<5;i++){
       const y=.318+i*.054,x=s*(.139+i*.036);
       rod(head,edge,[x,y,.026],[x+s*(.148-i*.016),y+.027,.049],.027,.44,5);
     }
     const pivot=group(thorax,s*.145,.096,-.171);wings.push(pivot);
     pivot.scale.x=s;
     const blade=group(pivot);
     const w=[.85,.68,.92][form],h=[1.03,1.22,.82][form];
     const geo=k.geoM("leaf"+form,()=>{
       const shape=new T.Shape();
       shape.moveTo(0,-.09);
       shape.bezierCurveTo(-.08,.33,.14,h,w,h);
       shape.bezierCurveTo(w+.121,h*.59,w,.07,.46,-.04);
       shape.quadraticCurveTo(.25,-.14,0,-.09);
       return new T.ExtrudeGeometry(shape,{depth:.045,bevelEnabled:false,curveSegments:k.LOD?13:6});
     });
     k.put(geo,edge,0,0,0,blade);
     const inset=k.put(geo,c,.019,.027,.05,blade);inset.scale.set(.877,.857,.6);
     ball(blade,edge,.378,-.13,0,.354,.321,.076);
     ball(blade,down,.378,-.13,.047,.289,.254,.076);
     rod(blade,dapple,[.093,.028,.092],[w*.85,h*.834,.092],.018,.49,5);
     for(let i=0;i<3;i++){
       const x=w*(.348+.178*i),y=h*(.53+.081*i),r=i===1?.096:.057;
       ball(blade,dapple,x,y,.098,r,r,.021);
     }
     if(form===2)ball(blade,cream,.45,-.16,.113,.108,.108,.025);
     if(form===1)ball(blade,edge,.441,-.33,0,.128,.329,.054).rotation.z=.68;
     fuse(blade,"blade"+b.i+"/"+c);
     const arm=group(thorax,s*.246,.014,.194);arms.push(arm);
     rod(arm,chestnut,[0,0,0],[0,-.207,.401],.043,.87);
     ball(arm,dapple,0,-.207,.401,.081,.083,.078);
     fuse(arm,"arm"+b.i);
     const foot=group(root,s*.144,-.456,0);feet.push(foot);
     for(const j of sides){
       rod(foot,edge,[0,0,0],[s*.098,-.269,.203*j],.05,.81);
       ball(foot,chestnut,s*.098,-.285,.219*j,.073,.066,.107);
     }
     fuse(foot,"foot"+edge);
   }
   const curl=k.geoM("curl",()=>{
     const pts=Array.from({length:19},(_,i)=>{
       const a=i*.413,r=.11-i*.0044;
       return new T.Vector3(r*Math.sin(a),-.202+r*Math.cos(a),.389+i*.005);
     });
     return new T.TubeGeometry(new T.CatmullRomCurve3(pts),22,.019,6,false);
   });
   k.put(curl,chestnut,0,0,0,head);
   fuse(head,"face"+b.i);fuse(thorax,"body"+b.i);fuse(shawl,"wrap"+c);
   return {g,rig:{root,thorax,head,arms,feet,wings,gaze,yarn}};
 }
 function move({root,thorax,head,arms,feet,wings,gaze,yarn},b,m,t=0,ph=0){
   const u=t+ph,work=m==="work"||m==="desk",ask=m==="ask",walk=m==="walk",rest=m==="rest",off=m==="off",late=m==="late",fail=m==="failed";
   const beat=Math.sin(u*(late?17:walk?11:work?6:ask?9:2)),sway=Math.sin(u*1.69),still=rest||off;
   root.position.y=still?.716:fail?.765:ask?1.03+sway*.186:late?.985+.11*beat:.824+.053*(walk?Math.abs(beat):sway);
   thorax.rotation.x=rest?-.46:off?.47:fail?.56:ask?-.13:late?.49:walk?.21:.046*sway;
   head.rotation.set(work?.086:rest?.16:fail?.52:ask?-.3:sway*.059,m==="wait"?.72*sway:work?.21*beat:late?.64*beat:0,fail?.44:m==="look"?.3:.08*sway);
   gaze.scale.y=still||u%4<.09?.073:fail?.39:ask?1.21:1;
   yarn.visible=work;
   yarn.position.x=beat*.245;
   for(let i=0;i<2;i++){
     const s=i?1:-1;
     const tilt=off?1.48:rest?1.17:fail?i?1.47:.53:ask?.19+.33*beat:late||walk?.78+.62*beat:work?.48+.15*beat:.56+.24*sway;
     wings[i].rotation.set(0,s*tilt,s*(off?-1.1:fail&&i?-.91:ask?.29:still?-.68:b.form*.114-.12),"YZX");
     arms[i].rotation.set(work?-.24:ask?-1.58+s*.21*beat:still?-.11:walk||late?.6*beat*s+.23:fail?.69:-.15,work?-.57*s+.58*beat:still?-.56*s:ask?.27*s:0,ask?-.83*s:0,"ZXY");
     feet[i].rotation.x=walk||late?.89*beat*s:still||fail?-1.02:ask?.64:0;
   }
 }
 function props({pose,a,grp:p,c,q,py}){
   if(py){
     const h=py/(k.K*q);
     nameBand(p,a,1.091,.78,-.558,"#63393a","#fff5ba");
     for(const y of [-.09,-1.016,-h+.052])drum(p,honey,0,y,.3,1.18,.135,18);
     drum(p,c,0,-(h+1.062)/2,.3,.844,h-1.057,16);
     for(let y=1.27;y<h-.2;y+=.284){
       const ring=loop(p,y%1<.3?cream:c,0,-y,.3,.821,.067);
       ring.rotation.x+=.065*Math.sin(y*4);
     }
     loop(p,c,0,-.14,.3,1.15,.056);
   }
   if(pose==="desk"){
     for(const s of sides)rod(p,twig,[s*.6,.011,.792],[s*.6,.852,.792],.049);
     rod(p,honey,[-.72,.59,.79],[.72,.59,.79],.063);
     for(let i=-4;i<=4;i++)bar(p,i%2?c:cream,.122*i,.411,.797,.124,.524,.034);
     for(let i=0;i<3;i++)bar(p,c,0,.188+.158*i,.827,1.14,.064,.035);
     for(const s of sides)bar(p,twig,s*.594,.08,.792,.164,.165,.507);
   }
   if(pose==="bed")loop(p,petal,0,.188,0,.764,.103);
   if(pose==="lounge")tuft(p,c,0,.086,0,.851,.138,.568);
 }
 return finish({variants,make,move,props,moonColor:0xffedaf,particle:new T.IcosahedronGeometry(.091)});
}
