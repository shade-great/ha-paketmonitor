/* Paketmonitor-Karte für Home Assistant. Wird von der Integration automatisch geladen. */
(() => {
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';'); // Mailinhalte sind fremde Daten
const S={
bestellt:['Bestellt','Der Händler hat deine Bestellung bestätigt, das Paket ist aber noch nicht unterwegs. Der Liefertermin ist eine Prognose des Händlers.','Du musst nichts tun. Mit der Versandmail wechselt der Status.'],
unterwegs:['Unterwegs','Der Händler hat das Paket übergeben, der Paketdienst transportiert es. Wo genau es gerade ist, steht nicht in den Mails.','Du musst nichts tun.'],
heute:['Kommt heute','Das Paket ist für heute angekündigt. Termin und Zeitfenster stammen aus den Mails und können sich verschieben.','Wenn niemand da ist: Ablageort beim Paketdienst festlegen.'],
abholbereit:['Abholbereit','Das Paket wartet in einer Filiale, einem Paketshop oder einer Packstation. Es wird nicht noch einmal zugestellt.','Vor Ablauf der Frist abholen, sonst geht es zurück.'],
problem:['Zustellproblem','Die Zustellung hat nicht geklappt oder verzögert sich, zum Beispiel weil niemand da war oder die Adresse unklar ist.','Sendungsverfolgung öffnen und prüfen, ob du etwas angeben musst.'],
zugestellt:['Zugestellt','Der Paketdienst meldet, dass das Paket übergeben oder am genannten Ort abgelegt wurde.','Nichts gefunden? Erst Ablageort und Nachbarn prüfen, dann den Händler fragen.'],
storniert:['Storniert','Der Händler hat die Bestellung oder den Versand abgebrochen. Es kommt kein Paket.','Prüfen, ob das Geld zurückgekommen ist.'],
klaeren:['Zu klären','Hier zählen Pakete, bei denen du etwas tun solltest: abholbereite Pakete und Zustellprobleme.','Antippen zeigt nur diese Pakete.']};
const TILES=[['Bestellt','bestellt',['bestellt']],['Unterwegs','unterwegs',['unterwegs']],['Heute','heute',['heute']],['Zu klären','problem',['abholbereit','problem']]];
// ---- Datum und Texte ----
const day0=d=>new Date(d.getFullYear(),d.getMonth(),d.getDate()),diff=(a,b)=>Math.round((day0(a)-day0(b))/864e5);
const dt=iso=>/^\d{4}-\d\d-\d\d$/.test(iso)?new Date(iso+'T12:00:00'):new Date(iso);
const tag=iso=>{const d=dt(iso),n=diff(d,new Date());return n===0?'heute':n===-1?'gestern':n===1?'morgen':d.toLocaleDateString('de-DE',{weekday:'short',day:'2-digit',month:'2-digit'})};
const uhr=iso=>new Date(iso).toLocaleTimeString('de-DE',{hour:'2-digit',minute:'2-digit'});
const termin=p=>{if(!p.eta)return 'Noch nicht bekannt';const e=p.eta_end||p.eta;return diff(dt(e),new Date())<0?'war erwartet '+tag(e):p.eta_end?tag(p.eta)+' bis '+tag(p.eta_end):tag(p.eta)+(p.window?', '+p.window+' Uhr':', Uhrzeit offen')};
const zeit=p=>p.status==='heute'?(p.window?p.window+' Uhr':'heute, Uhrzeit offen'):p.status==='unterwegs'||p.status==='bestellt'?termin(p):p.status==='abholbereit'?`seit ${tag(p.updated)}, ${uhr(p.updated)} Uhr`:p.status==='problem'?'Neuer Termin offen':p.status==='zugestellt'?(p.delivered_time?p.delivered_time+' Uhr':'ca. '+uhr(p.updated)+' Uhr'):'Keine Lieferung';
const ort=p=>p.status==='storniert'?'Entfällt':p.place||(p.status==='zugestellt'?'Nicht genannt':'Noch nicht bekannt');
const dauer=(p,done)=>{const g=p.history||[],v=g.filter(e=>e.status!=='bestellt'),h=v.length?v:g,n=Math.max(0,diff(done?dt(p.updated):new Date(),dt(h.length?h[0].time:p.updated)));return n===0?(done?'Unter 1 Tag':'Seit heute'):n===1?'1 Tag':n+' Tage'};
const kurve=id=>[...id].reduce((a,c)=>(a*31+c.charCodeAt(0))%9973,7)%3;
// ---- Kleine 3D-Engine im Stil des Holo-Hauses: Glasflächen, feine Kanten, Lichtleitungen ----
const still=matchMedia('(prefers-reduced-motion:reduce)').matches,TAU=Math.PI*2,WIRE='160,196,230';
const RGB={bestellt:'190,150,255',unterwegs:'25,220,245',heute:'53,240,140',abholbereit:'255,213,46',problem:'255,122,89',zugestellt:'169,196,222',storniert:'143,163,182'};
const scenes=new Set();let last=0;
const seen=new IntersectionObserver(es=>es.forEach(e=>{e.target._on=e.isIntersecting}),{rootMargin:'80px'});
function scene(cv,draw){const x=cv.getContext('2d'),o={cv,draw:t=>{const w=cv.clientWidth,h=cv.clientHeight,q=Math.min(2,devicePixelRatio||1);if(!w)return;if(cv.width!==Math.round(w*q)||cv.height!==Math.round(h*q)){cv.width=Math.round(w*q);cv.height=Math.round(h*q)}x.setTransform(q,0,0,q,0,0);x.clearRect(0,0,w,h);x.lineJoin=x.lineCap='round';draw(x,w,h,t)}};
 scenes.add(o);cv._on=true;seen.observe(cv);if(cv.isConnected)o.draw(performance.now());start();return o}
function tick(t){if(t-last>30){last=t;scenes.forEach(o=>{if(!o.cv.isConnected){seen.unobserve(o.cv);scenes.delete(o)}else if(o.cv._on)o.draw(t)})}if(scenes.size)requestAnimationFrame(tick);else lauf=false}
// Die Schleife läuft nur, solange es etwas zu zeichnen gibt
let lauf=false;function start(){if(!still&&!lauf&&scenes.size){lauf=true;requestAnimationFrame(tick)}}
if(still)addEventListener('resize',()=>scenes.forEach(o=>o.draw(0)));
// Kamera: x nach rechts, y zum Betrachter, z nach oben
function cam(x,{yaw,pitch,S,cx,cy,D=90}){const c=Math.cos(yaw),s=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch);
 const P=([a,b,z])=>{const X=a*c-b*s,Y=a*s+b*c,k=S*D/(D-Y*cp-z*sp);return[cx+X*k,cy+(Y*sp-z*cp)*k,k]};
 const path=(p,close)=>{x.beginPath();p.forEach((q,i)=>{const v=P(q);i?x.lineTo(v[0],v[1]):x.moveTo(v[0],v[1])});close&&x.closePath()};
 const G={P,line(p,rgb,a=.6,w=1,cl){path(p,cl);x.strokeStyle=`rgba(${rgb},${a})`;x.lineWidth=w;x.stroke()},
 glow(p,rgb,w=2.4,a=1){path(p);for(const[m,o]of[[5.5,.09],[3,.2],[1,.95]]){x.strokeStyle=`rgba(${rgb},${o*a})`;x.lineWidth=w*m;x.stroke()}},
 face(p,rgb,f=.08,e=.6,w=1){path(p,1);x.fillStyle=`rgba(${rgb},${f})`;x.fill();if(e){x.strokeStyle=`rgba(${rgb},${e})`;x.lineWidth=w;x.stroke()}},
 ring(c,r,rgb,a=.3,w=1){const p=[];for(let i=0;i<=56;i++)p.push([c[0]+Math.cos(i/56*TAU)*r,c[1]+Math.sin(i/56*TAU)*r,c[2]||0]);G.line(p,rgb,a,w)},
 // Objekt mit eigener Lage, Drehung und Größe
 obj(o){const cc=Math.cos(o.r||0),ss=Math.sin(o.r||0),k=o.s||1,M=q=>[(q[0]*cc-q[1]*ss)*k+o.x,(q[0]*ss+q[1]*cc)*k+o.y,q[2]*k+(o.z||0)];
  const L={M,line:(p,...a)=>G.line(p.map(M),...a),glow:(p,...a)=>G.glow(p.map(M),...a),face:(p,...a)=>G.face(p.map(M),...a),
  box(a,b,z,w,d,h,...st){const v=[[a,b],[a+w,b],[a+w,b+d],[a,b+d]];L.face(v.map(q=>[...q,z]),...st);for(let i=0;i<4;i++){const m=v[i],n=v[(i+1)%4];L.face([[...m,z],[...n,z],[...n,z+h],[...m,z+h]],...st)}L.face(v.map(q=>[...q,z+h]),...st)},
  ext(pr,y0,y1,...st){for(const y of[y0,y1])L.face(pr.map(q=>[q[0],y,q[1]]),...st);pr.forEach((m,i)=>{const n=pr[(i+1)%pr.length];L.face([[m[0],y0,m[1]],[n[0],y0,n[1]],[n[0],y1,n[1]],[m[0],y1,m[1]]],...st)})},
  wheel(a,y,r,weg,rgb){const rot=-weg;const p=[];for(let i=0;i<=18;i++)p.push([a+Math.cos(i/18*TAU)*r,y,r+Math.sin(i/18*TAU)*r]);L.face(p,rgb,.18,.95,1.2);for(let i=0;i<2;i++){const c=Math.cos(rot+i*Math.PI/2)*r,d=Math.sin(rot+i*Math.PI/2)*r;L.line([[a-c,y,r-d],[a+c,y,r+d]],rgb,.6,1)}}};return L}};return G}
// Holo-Haus: Grundriss 10,14 x 10,59 m, Dach 35 Grad, Garage unten, PV auf der Straßenseite
function haus(G,o,lit=0,fine=1){const h=G.obj(o),w=5.07,d=5.3,e=7.6,f=e+3.7,W=fine?1.1:.9;
 for(const[z,H]of fine?[[0,2.7],[2.7,2.8],[5.5,2.1]]:[[0,e]])h.box(-w,-d,z,2*w,2*d,H,WIRE,.045,.42,W);
 for(const s of[-1,1])h.face([[s*w,-d,e],[s*w,d,e],[s*w,0,f]],WIRE,.09,.7,W);
 const q=(k,s)=>[k,s*(d+.8),e-.56];for(const s of[-1,1])h.face([q(-w-.3,s),q(w+.3,s),[w+.3,0,f],[-w-.3,0,f]],WIRE,.12,.8,W);
 const Y='255,206,80',win=(a,b,z,H)=>h.face([[a,d,z],[b,d,z],[b,d,z+H],[a,d,z+H]],lit>.05?Y:WIRE,.12+lit*.5,.75,W);
 win(-3.9,-1.7,5.9,1.3);win(1.7,3.9,5.9,1.3);win(-4,-.6,3.1,2);win(1.4,3.8,3.3,1.5);
 h.face([[-4.4,d,0],[.6,d,0],[.6,d,2.2],[-4.4,d,2.2]],WIRE,.12,.8,W);if(fine)for(let i=1;i<5;i++)h.line([[-4.4,d,i*.44],[.6,d,i*.44]],WIRE,.35,.8);
 h.face([[2.3,d,0],[3.5,d,0],[3.5,d,2.2],[2.3,d,2.2]],'53,240,140',.12+lit*.35,.95,W);
 if(fine)for(let r=0;r<3;r++)for(let c=0;c<8;c++){const p=(u,v)=>{const y=d*(1-v);return[-4.6+u*1.15,y,f-(f-e)*(y/d)+.06]};const v=.1+r*.27;h.face([p(c+.06,v),p(c+.94,v),p(c+.94,v+.23),p(c+.06,v+.23)],'255,190,70',.1,.5,.8)}}
function wagen(G,o,rgb,rot,licht){const v=G.obj(o),st=[rgb,.13,.95,1.3];
 if(licht)v.face([[5.6,.7,.02],[5.6,-.7,.02],[13,-2.8,.02],[13,2.8,.02]],'255,240,190',.07,0);
 v.ext([[0,.5],[0,2.7],[3.6,2.7],[3.6,.5]],-1.05,1.05,...st);v.ext([[3.7,.5],[3.7,2.25],[4.5,2.25],[5.3,1.4],[5.6,1.25],[5.6,.5]],-1.05,1.05,...st);
 for(const y of[-1.05,1.05]){v.face([[4,y,1.4],[4,y,2.05],[4.45,y,2.05],[5.05,y,1.4]],'220,240,255',.25,.8,1);v.line([[1.1,y,1.2],[1.8,y,.95],[2.5,y,1.2],[2.5,y,2],[1.8,y,2.25],[1.1,y,2]],rgb,.7,1,1);v.line([[1.1,y,2],[1.8,y,1.75],[2.5,y,2]],rgb,.7,1);v.line([[1.8,y,1.75],[1.8,y,.95]],rgb,.7,1);for(const a of[1.1,4.6])v.wheel(a,y,.5,rot,'225,240,252')}}
function paket(G,o){const p=G.obj(o),Y='255,206,80';p.box(-.6,-.6,0,1.2,1.2,1.1,Y,.24,1,1.3);p.line([[-.15,.6,0],[-.15,.6,1.1],[-.15,-.6,1.1]],Y,.9,1);p.line([[.15,.6,0],[.15,.6,1.1],[.15,-.6,1.1]],Y,.9,1)}
function pill(x,q,txt,rgb,w){x.font='600 13px Roboto,system-ui,sans-serif';const b=x.measureText(txt).width+34,a=Math.max(8,Math.min(w-b-8,q[0]-b/2)),y=q[1]-30;x.beginPath();x.roundRect(a,y,b,28,9);for(const[k,o]of[[7,.1],[3.5,.2]]){x.strokeStyle=`rgba(${rgb},${o})`;x.lineWidth=k;x.stroke()}x.fillStyle='rgba(8,14,22,.92)';x.fill();x.strokeStyle=`rgb(${rgb})`;x.lineWidth=1.3;x.stroke();x.fillStyle=`rgb(${rgb})`;x.beginPath();x.arc(a+14,y+14,4,0,TAU);x.fill();x.fillStyle='#eef6fd';x.textBaseline='middle';x.fillText(txt,a+24,y+14.5)}
// Große Szene oben, mit dem Finger drehbar
function held(cv,heute){let los=0,drag=0,px=null;cv.onpointerdown=e=>{px=e.clientX;cv.setPointerCapture(e.pointerId)};cv.onpointermove=e=>{if(px!==null){drag-=(e.clientX-px)*.008;px=e.clientX;if(still)scenes.forEach(o=>o.cv===cv&&o.draw(0))}};cv.onpointerup=cv.onpointercancel=()=>px=null;
 scene(cv,(x,w,h,t)=>{const hs=heute(),n=hs[Math.floor(t/6000)%(hs.length||1)],da=hs.filter(p=>p.status==='zugestellt').length,faehrt=hs.length>da,wide=w>760,S=Math.min(w/33,h/22.5);
 const G=cam(x,{yaw:.5+(still?0:Math.sin(t/9000)*.16)+drag,pitch:.42,S,cx:wide?w*.66:w*.5,cy:h*.7});
 for(const[r,a]of[[11.5,.22],[17,.3],[17.4,.12]])G.ring([0,2],r,WIRE,a);for(let i=0;i<48;i++){const a=i/48*TAU,l=i%4?.5:1.3;G.line([[Math.cos(a)*17,2+Math.sin(a)*17,0],[Math.cos(a)*(17+l),2+Math.sin(a)*(17+l),0]],WIRE,.35)}
 for(const y of[8.6,13.4])G.line([[-42,y,0],[42,y,0]],WIRE,.35);
 // Nur zeigen, was gemeldet ist: Wagen, solange etwas erwartet wird, Paket an der Tür erst nach der Zustellmeldung
 if(!faehrt)los=0;else if(!los)los=t;
 const an=still?1:Math.min(1,(t-los)/5000),X=-46+(wide?35:39.5)*(1-(1-an)**3),fahrt=still?0:(t-los)/900; // am Ziel rollt die Straße, nicht der Wagen zurück
 if(faehrt){G.line([[-42,11,0],[42,11,0]],RGB.unterwegs,.22,2);for(let a=X+7+1.5-fahrt%1.5;a<2.4;a+=1.5)G.line([[a,11,0],[a+.8,11,0]],'225,252,255',.6,1.8);G.line([[2.9,11,0],[2.9,6.6,0]],'225,252,255',.35,1.6);G.glow([[-42,11,0],[Math.max(-42,X),11,0]],RGB.unterwegs,2.4);
  for(let i=0;i<9;i++){const a=((i/9+(still?0:t/5200))%1)*84-42;if(a<X-1)G.glow([[a,11,0],[a+1.3,11,0]],'225,252,255',1.8)}}
 haus(G,{x:0,y:0},da?1:.25);
 if(da){for(let i=0;i<Math.min(da,3);i++)paket(G,{x:2.9+[0,1.7,.8][i],y:6.4+[0,.2,1.7][i],r:.2+i*.35});const k=still?.4:(t/2200)%1;G.ring([2.9,6.4],.8+k*3.4,RGB.heute,(1-k)*.9,2)}
 if(faehrt)wagen(G,{x:X,y:11},'255,206,80',(X+fahrt)*1.6,1);
 if(n){const T=n.title.length>24?n.title.slice(0,23)+'…':n.title;if(n.status==='zugestellt')pill(x,G.P([2.9,6.2,3]),'Zugestellt: '+T,RGB.heute,w);else pill(x,G.P([Math.max(-13,X)+2,11,3.6]),T+', '+n.carrier_name,'255,206,80',w)}})}
// Kleine Strecke je Paket
const AT={bestellt:.075,unterwegs:.47,heute:.78,abholbereit:.66,problem:.56,zugestellt:.915};
function strecke(cv,go){const s=cv.dataset.s,v=+cv.dataset.v,c=RGB[s],to=AT[s],from=s==='bestellt'?to:go===2?Math.max(.1,to-.31):.1,t0=performance.now(),dr=/unter|heute/.test(s);
 const pos=k=>[-19+38*k,[Math.sin(k*5.6)*3.4,-Math.sin(k*5.2)*3.2,Math.sin(k*7.6+.6)*2.6][v]*(1-k*.45),0];
 scene(cv,(x,w,h,t)=>{const e=still||!go?1:Math.min(1,(t-t0)/2200),k=from+(to-from)*(1-(1-e)**3),fahrt=dr&&!still?(t-t0)/900:0;
 const G=cam(x,{yaw:-.12+(still?0:Math.sin(t/7000+v)*.09),pitch:.5,S:Math.min(w/49,h/14),cx:w/2,cy:h*.58,D:80}),seg=(a,b,n=26)=>Array.from({length:n+1},(_,i)=>pos(a+(b-a)*i/n));
 for(const y of[-7,-3.5,0,3.5,7])G.line([[-26,y,0],[26,y,0]],WIRE,.09);for(let a=-24;a<=24;a+=4)G.line([[a,-7,0],[a,7,0]],WIRE,.09);
 for(let i=0;i<22;i++){const a=k+(1-k)*(i+1-fahrt%1)/22;if(a<=1)G.line([pos(a),pos(a+(1-k)/46)],WIRE,.6,1.6)}
 G.glow(seg(0,k),c,2.1);if(!still)for(let i=0;i<4;i++){const a=((i/4+t/4200)%1)*k;if(a<k-.03)G.glow([pos(a),pos(a+.014)],'235,252,255',1.6)}
 const H=G.obj({x:-20,y:pos(0)[1]-1.2});for(let i=0;i<3;i++)H.ext([[i*2-3,0],[i*2-3,3.6],[i*2-1,2.5],[i*2-1,0]],-1.8,1.8,WIRE,.09,.65,1);H.face([[-1,1.8,0],[1,1.8,0],[1,1.8,1.7],[-1,1.8,1.7]],c,.25,.9,1);
 const q=pos(k),n=pos(k+.01),r=Math.atan2(n[1]-q[1],n[0]-q[0]),puls=still?.5:(t/2200)%1,F=pos(1),on=s==='heute'||s==='zugestellt';
 haus(G,{x:F[0]+1.6,y:F[1]-2.2,s:.46},on?.75+(still?0:Math.sin(t/900)*.2):0,0);
 if(dr){if(s==='heute')G.ring(q,1.5+puls*3,c,(1-puls)*.7,1.6);wagen(G,{x:q[0]-3.2*Math.cos(r),y:q[1]-3.2*Math.sin(r),r,s:1.05},s==='heute'?'255,206,80':c,(k*38+fahrt)*1.6,1)}
 else if(s==='abholbereit'){const L=G.obj({x:q[0],y:q[1]-.4});G.ring(q,2.4+puls*3,c,(1-puls)*.7,1.6);L.box(-2.6,-1.7,0,5.2,3.4,3,WIRE,.09,.65,1);for(let i=0;i<5;i++)L.face([[-2.8+i*1.12,1.7,3.2],[-1.68+i*1.12,1.7,3.2],[-1.68+i*1.12,2.9,2.4],[-2.8+i*1.12,2.9,2.4]],c,i%2?.12:.5,.9,1);paket(G,{x:q[0],y:q[1]+.4,z:.5+(still?0:Math.sin(t/700)*.18),r:still?.5:t/2600})}
 else if(s==='bestellt'){G.ring(q,1.2+puls*2.6,c,(1-puls)*.7,1.6);paket(G,{x:q[0],y:q[1]+.3,z:.4+(still?0:Math.sin(t/700)*.18),s:1.2,r:still?.5:t/2600})}
 else if(s==='problem'){wagen(G,{x:q[0]-6*Math.cos(r),y:q[1]-6*Math.sin(r),r,s:1.05},c,0,0);const B=G.obj({x:q[0]+1.6,y:q[1],r}),a=still?0:Math.max(0,Math.sin(t/1100))*.16;B.box(-.25,2,0,.5,.5,2.6,WIRE,.2,.9,1);for(let i=0;i<5;i++){const z=j=>2+Math.sin(a)*j;B.face([[0,2-i,z(i)],[0,1-i,z(i+1)],[0,1-i,z(i+1)+.6],[0,2-i,z(i)+.6]],i%2?'235,245,252':c,.75,.9,1)}
  const m=G.P([q[0]-3,q[1],5.3]);x.beginPath();x.moveTo(m[0],m[1]-9);x.lineTo(m[0]+10,m[1]+8);x.lineTo(m[0]-10,m[1]+8);x.closePath();x.fillStyle='rgba(10,16,25,.9)';x.fill();x.strokeStyle=`rgb(${c})`;x.lineWidth=1.8;x.stroke();x.fillStyle=`rgb(${c})`;x.fillRect(m[0]-1,m[1]-3,2,6);x.fillRect(m[0]-1,m[1]+4.500,2,2)}
 else{G.ring(q,1.2+puls*2.6,RGB.heute,(1-puls)*.8,1.6);paket(G,{x:q[0],y:q[1]+.6,s:1.2});const m=G.P([q[0],q[1],4]);x.beginPath();x.arc(m[0],m[1]-4,10,0,TAU);x.fillStyle='rgba(8,20,16,.92)';x.fill();x.strokeStyle=`rgb(${RGB.heute})`;x.lineWidth=1.8;x.stroke();x.beginPath();x.moveTo(m[0]-4.500,m[1]-4);x.lineTo(m[0]-1,m[1]-.5);x.lineTo(m[0]+5,m[1]-8);x.stroke()}
 })}
const CSS=`:host{display:block;color-scheme:dark;--bg:#04070d;--ink:#e8f2fb;--mut:#9fb6cb;--line:rgba(120,180,225,.2);--glass:linear-gradient(160deg,#101a28,#0a1019);
--bestellt:#be96ff;--unterwegs:#19dcf5;--heute:#35f08c;--abholbereit:#ffd52e;--problem:#ff7a59;--zugestellt:#a9c4de;--storniert:#8fa3b6}
*{box-sizing:border-box;min-width:0}
.w{container-type:inline-size;background:var(--bg);color:var(--ink);font:16px/1.5 Roboto,system-ui,sans-serif;overflow:clip;border-radius:var(--ha-card-border-radius,12px);min-height:100%}
button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer;text-align:left}
:focus-visible{outline:2px solid var(--ink);outline-offset:2px;border-radius:8px}
main{max-width:1080px;margin:auto;padding:0 16px 56px}
small{font-size:13px;color:var(--mut)}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}

.hero{position:relative;overflow:hidden;background:radial-gradient(90% 80% at 62% 62%,#232a36,#10151e 62%,#04070d);height:clamp(400px,50cqw,500px);border-bottom:1px solid var(--line)}
.hero canvas{position:absolute;inset:0;width:100%;height:100%;touch-action:pan-y;cursor:grab}
.hero header{position:relative;max-width:1080px;margin:auto;padding:22px 16px;pointer-events:none}
.hero h1{margin:0;font-size:clamp(32px,6cqw,46px);line-height:1.05;font-weight:700;text-wrap:balance}
.hero p{margin:8px 0 0;font-size:17px;max-width:44ch;text-wrap:balance;color:#c9dbea}
@keyframes sp{to{transform:rotate(360deg)}}

.bar{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;justify-content:space-between;padding:14px 0}
.btn{min-height:44px;padding:0 18px;border-radius:12px;background:#19dcf5;color:#021018;font-weight:700}
.btn.sec{background:var(--glass);color:#19dcf5;border:1px solid rgba(25,220,245,.55);display:inline-flex;align-items:center;gap:8px}
.tiles{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
.tile{position:relative;background:var(--glass);border:1px solid var(--line);border-radius:18px}
.tile>button:first-child{width:100%;padding:12px 14px}
.tile b{display:block;font-size:34px;line-height:1.1;font-weight:800;color:var(--c)}
.tile[data-on="1"]{border-color:var(--c);box-shadow:0 0 16px -4px var(--c)}
.tile .i{position:absolute;top:2px;right:2px}
.i{width:40px;height:40px;display:inline-grid;place-items:center;flex:none;vertical-align:middle}
.i span{width:20px;height:20px;border-radius:50%;border:1.5px solid currentColor;display:grid;place-items:center;font:700 13px/1 Georgia,serif;font-style:italic;opacity:.85}
.i:hover span{opacity:1;box-shadow:0 0 10px currentColor}
#tip{position:fixed;z-index:9;width:min(310px,calc(100vw - 24px));background:#0b1420;color:var(--ink);border:1px solid var(--c,#19dcf5);border-radius:14px;padding:14px 16px;box-shadow:0 0 18px -4px var(--c,#19dcf5),0 14px 40px #000;opacity:0;visibility:hidden;transform:translateY(6px);transition:.16s;font-size:15px;line-height:1.4;pointer-events:none}
#tip.on{opacity:1;visibility:visible;transform:none}#tip b{display:block;font-size:17px;color:var(--c,#19dcf5)}#tip p{margin:4px 0 0}#tip p+p{border-top:1px solid var(--line);margin-top:8px;padding-top:8px}
h2{font-size:22px;margin:26px 0 10px;line-height:1.2}

#list{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));align-items:start}
.p{--c:var(--unterwegs);background:var(--glass);border:1px solid color-mix(in srgb,var(--c) 38%,transparent);border-radius:22px;overflow:hidden;transition:opacity .5s,transform .5s}
.p.out{opacity:0;transform:translateY(40px) scale(.96)}
.p.new .st{animation:pop .5s}@keyframes pop{40%{transform:scale(1.12)}}
.top{display:flex;gap:10px;justify-content:space-between;padding:14px 8px 0 16px}
.top h3{margin:0;font-size:18px;line-height:1.25;font-weight:700;overflow-wrap:anywhere}
.st{display:flex;flex:none;align-items:center;color:var(--c);font-weight:700;white-space:nowrap;height:40px;margin-top:-8px}
.rt{display:block;width:100%;height:112px}
dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:0;padding:4px 16px 12px}
dt{font-size:13px;color:var(--mut)}dd{margin:0;font-weight:600;line-height:1.3;overflow-wrap:anywhere}
.more{width:100%;min-height:44px;padding:0 16px;display:flex;align-items:center;justify-content:space-between;border-top:1px solid var(--line);color:var(--mut);font-weight:500}
.chev{transition:transform .3s;flex:none}[aria-expanded=true] .chev{transform:rotate(180deg)}
.fold{display:grid;grid-template-rows:0fr;transition:grid-template-rows .35s ease;visibility:hidden}.fold>*{overflow:hidden}
.fold.on{grid-template-rows:1fr;visibility:visible}
ol{list-style:none;margin:0;padding:6px 8px 14px 16px}
li.e{position:relative;padding:0 0 12px 26px}li.e::before{content:"";position:absolute;left:4px;top:14px;width:12px;height:12px;border-radius:50%;background:var(--c);box-shadow:0 0 8px var(--c)}
li.e:not(:last-child)::after{content:"";position:absolute;left:9px;top:28px;bottom:-12px;width:2px;background:var(--line)}
li.e div{display:flex;align-items:center;justify-content:space-between;color:var(--c);font-weight:600;height:40px}li.e p{margin:-6px 8px 0 0;line-height:1.4}
#arc{background:var(--glass);border:1px solid var(--line);border-radius:22px;margin-top:22px;overflow:hidden}
#ab{width:100%;min-height:60px;padding:0 16px;display:flex;align-items:center;gap:12px;font-size:18px;font-weight:700}#ab .n{margin-left:auto;font-weight:500;color:var(--mut);font-size:15px}
#ab.hit svg:first-child{animation:pop .5s}
.a{border-top:1px solid var(--line)}.a .row{display:flex;align-items:center;padding-left:16px}
.a .go{flex:1;display:flex;align-items:center;gap:10px;min-height:68px;padding:8px 16px 8px 0}.a .go span{flex:1}.a .go b{display:block;font-weight:600;line-height:1.25}
.a dl{padding-top:10px}
#none{color:var(--mut);padding:20px 0}
@container (max-width:620px){.tiles{grid-template-columns:repeat(2,minmax(0,1fr))}}
.spin{animation:sp .8s linear infinite}.ai{color:var(--c);display:flex}.leer{margin:0;padding:4px 16px 18px;color:var(--mut)}
.link{display:inline-flex;align-items:center;min-height:44px;margin:-6px 16px 10px;color:#19dcf5;font-weight:600;text-decoration:none}.link:hover{text-decoration:underline}
`;
// ---- Bausteine ----
const chev='<svg class="chev" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M5 9l7 7 7-7"/></svg>';
const st=s=>S[s]?s:'unterwegs';
const info=s=>`<button class="i" data-i="${s}" aria-label="Was bedeutet ${S[s][0]}?"><span>i</span></button>`;
const facts=(p,done)=>`<dl><div><dt>Lieferuhrzeit</dt><dd>${esc(zeit(p))}</dd></div><div><dt>Lieferort</dt><dd>${esc(ort(p))}</dd></div><div><dt>${done?'Dauer':p.status==='bestellt'?'Seit Bestellung':'Seit Versand'}</dt><dd>${dauer(p,done)}</dd></div></dl>`;
const hist=p=>`<ol>${[...(p.history||[])].reverse().map(e=>`<li class="e" style="--c:var(--${st(e.status)})"><div>${S[st(e.status)][0]}${info(st(e.status))}</div><p>${e.text?esc(e.text)+'<br>':''}<small>${tag(e.time)}, ${uhr(e.time)} Uhr</small></p></li>`).join('')}</ol>`
 +(/^https:\/\//.test(p.url||'')?`<a class="link" href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">Sendungsverfolgung öffnen</a>`:'');

class PaketmonitorCard extends HTMLElement{
 constructor(){super();this.attachShadow({mode:'open'});this.flt=-1;this.open=new Set();this.old=new Map();
  this.hideTip=()=>this.tip(null);this.vis=()=>{if(!document.hidden)start()}}
 setConfig(c){this.cfg={pakete:'sensor.paketmonitor_pakete',archiv:'sensor.paketmonitor_archiv',abrufen:'button.paketmonitor_abrufen',letzter_abruf:'sensor.paketmonitor_letzter_abruf',...c};this.key='';if(this._hass)this.hass=this._hass}
 getCardSize(){return 14}
 static getStubConfig(){return{}}
 $(i){return this.shadowRoot.getElementById(i)}
 connectedCallback(){addEventListener('scroll',this.hideTip,{passive:true,capture:true});document.addEventListener('visibilitychange',this.vis);this.key='';this.scenes=0;if(this.ready){this.old.clear();this.$('list').textContent=''}this.hass=this._hass}
 disconnectedCallback(){removeEventListener('scroll',this.hideTip,{capture:true});document.removeEventListener('visibilitychange',this.vis)}
 set hass(h){this._hass=h;if(!this.cfg||!h||!this.isConnected)return;const a=h.states[this.cfg.pakete],b=h.states[this.cfg.archiv],c=h.states[this.cfg.letzter_abruf];
  const key=[a&&a.last_updated,a&&a.state,b&&b.last_updated,b&&b.state,c&&c.state,new Date().toDateString()].join();if(key===this.key)return;this.key=key;
  this.miss=!a?'Der Paketmonitor ist nicht eingerichtet. Füge ihn unter „Geräte & Dienste“ hinzu.':a.state==='unavailable'?'Das Postfach ist gerade nicht erreichbar. Prüfe das App-Passwort in der Integration.':'';
  this.P=(a&&a.attributes.pakete)||[];this.A=(b&&b.attributes.pakete)||[];this.last=c&&!isNaN(Date.parse(c.state))?c.state:null;this.draw()}
 draw(){if(!this.ready)this.frame();this.tiles();this.list();this.arch();this.stand();if(!this.scenes){this.scenes=1;const o=this.$('hero'),n=o.cloneNode();o.replaceWith(n);held(n,()=>this.P.filter(p=>p.status==='heute'||p.status==='zugestellt'&&diff(dt(p.updated),new Date())===0))}}
 frame(){this.ready=1;this.shadowRoot.innerHTML=`<style>${CSS}</style><div class="w"><section class="hero"><canvas id="hero" role="img" aria-label="Holo-Haus mit Lieferwagen"></canvas><header><h1 id="ttl"></h1><p id="sub"></p></header></section><main>
<div class="bar"><small id="std"></small><button class="btn sec" id="ref"><svg id="rico" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M20 11a8 8 0 1 0-2 6.3M20 4v7h-7"/></svg><span id="rt">Jetzt abrufen</span></button></div>
<div class="tiles" id="tiles"></div><h2 id="lh"></h2><div id="list"></div><p id="none" hidden></p>
<section id="arc"><button id="ab" aria-expanded="false" aria-controls="af"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 4h18v5H3zM5 9v11h14V9M10 13h4"/></svg>Archiv<span class="n" id="an"></span>${chev}</button><div class="fold" id="af"><div id="al"></div></div></section></main><div id="tip" role="tooltip"></div></div>`;
  const r=this.shadowRoot;
  r.addEventListener('pointerover',e=>{if(e.pointerType==='mouse')this.tip(e.target.closest('.i'))});
  r.addEventListener('focusin',e=>{const b=e.target.closest('.i');if(b&&b.matches(':focus-visible'))this.tip(b)});
  r.addEventListener('keydown',e=>e.key==='Escape'&&this.tip(null));
  r.addEventListener('click',e=>{const i=e.target.closest('.i');if(i){this.tip(this.own===i&&e.pointerType!=='mouse'?null:i);return}this.tip(null);
   const f=e.target.closest('[data-f]');if(f){const on=!this.open.has(f.dataset.f);on?this.open.add(f.dataset.f):this.open.delete(f.dataset.f);f.setAttribute('aria-expanded',on);f.closest('.p,.a').querySelector('.fold').classList.toggle('on',on)}
   const t=e.target.closest('[data-t]');if(t){this.flt=this.flt===+t.dataset.t?-1:+t.dataset.t;this.tiles();this.list()}});
  this.$('ab').onclick=()=>{const on=this.$('ab').getAttribute('aria-expanded')!=='true';this.$('ab').setAttribute('aria-expanded',on);this.$('af').classList.toggle('on',on)};
  this.$('ref').onclick=()=>this.refresh()}
 async refresh(){const t=this.$('rt'),i=this.$('rico'),was=this.last,n=this.key;if(this.busy)return;this.busy=1;t.textContent='Suche neue Mails …';i.classList.add('spin');
  let ok=true;try{await this._hass.callService('button','press',{entity_id:this.cfg.abrufen});for(let k=0;k<40&&this.last===was;k++)await new Promise(r=>setTimeout(r,500));ok=this.last!==was}catch(e){ok=false}
  i.classList.remove('spin');t.textContent=ok?'Postfach geprüft':'Abruf nicht möglich';setTimeout(()=>{t.textContent='Jetzt abrufen';this.busy=0},2500)}
 stand(){this.$('std').textContent=this.last?`Zuletzt geprüft: ${tag(this.last)}, ${uhr(this.last)} Uhr`:'Noch nicht geprüft'}
 tip(b){const t=this.$('tip');if(!t)return;this.own=b;if(!b){t.classList.remove('on');return}const s=S[b.dataset.i];t.innerHTML=`<b>${s[0]}</b><p>${s[1]}</p><p>${s[2]}</p>`;t.style.setProperty('--c',`var(--${b.dataset.i==='klaeren'?'problem':b.dataset.i})`);
  t.style.left=t.style.top='0px';const z=t.getBoundingClientRect(),r=b.getBoundingClientRect(),w=t.offsetWidth,h=t.offsetHeight,oy=t.classList.contains('on')?0:6; // z gleicht verschobene Bezugspunkte aus
  t.style.left=Math.max(12,Math.min(innerWidth-w-12,r.left+r.width/2-w/2))-z.left+'px';t.style.top=(r.bottom+h+8>innerHeight?Math.max(8,r.top-h-4):r.bottom+2)-z.top+oy+'px';t.classList.add('on')}
 tiles(){const P=this.P,h=P.filter(p=>p.status==='heute');
  this.$('tiles').innerHTML=TILES.map((t,i)=>`<div class="tile" data-on="${this.flt===i?1:0}" style="--c:var(--${t[1]})"><button data-t="${i}" aria-pressed="${this.flt===i}"><b>${P.filter(p=>t[2].includes(p.status)).length}</b>${t[0]}</button>${info(t[0]==='Zu klären'?'klaeren':t[1])}</div>`).join('');
  const da=this.P.filter(p=>p.status==='zugestellt'&&diff(dt(p.updated),new Date())===0);this.$('ttl').textContent=h.length?`Heute ${h.length===1?'kommt 1 Paket':'kommen '+h.length+' Pakete'}`:da.length?`Heute ${da.length===1?'wurde 1 Paket':'wurden '+da.length+' Pakete'} zugestellt`:'Heute kommt kein Paket';
  const nx=P.filter(p=>(p.status==='unterwegs'||p.status==='bestellt')&&p.eta&&diff(dt(p.eta_end||p.eta),new Date())>=0).sort((a,b)=>a.eta<b.eta?-1:1)[0];
  this.$('sub').textContent=this.miss||(h.length===1?`${h[0].title}, ${h[0].window?'zwischen '+h[0].window.replace('–',' und ')+' Uhr':'Uhrzeit noch offen'}`:h.length?h.map(p=>p.title).slice(0,3).join(', ')+(h.length>3?' und weitere':''):nx?`Als Nächstes: ${nx.title}, ${nx.eta_end?tag(nx.eta)+' bis '+tag(nx.eta_end):tag(nx.eta)}`:P.some(p=>p.status==='unterwegs')?'Ein Liefertermin steht noch nicht fest.':'Gerade ist nichts unterwegs.')}
 card(p){const s=st(p.status),on=this.open.has(p.id);return `<article class="p" data-id="${esc(p.id)}" data-s="${s}" style="--c:var(--${s})"><div class="top"><div><h3>${esc(p.title)}</h3><small>${esc(p.carrier_name)}</small></div><div class="st">${S[s][0]}${info(s)}</div></div><canvas class="rt" data-s="${s}" data-v="${kurve(p.id)}" role="img" aria-label="Symbolische Strecke, Status ${S[s][0]}"></canvas>${facts(p)}<button class="more" data-f="${esc(p.id)}" aria-expanded="${on}">Verlauf${chev}</button><div class="fold${on?' on':''}"><div>${hist(p)}</div></div></article>`}
 // Nur geänderte Karten neu zeichnen, damit laufende Animationen nicht springen
 list(){const q=this.P.filter(p=>this.flt<0||TILES[this.flt][2].includes(p.status)),L=this.$('list'),have=new Map([...L.children].map(n=>[n.dataset.id,n])),first=!this.old.size;let prev=null;
  for(const p of q){let n=have.get(p.id);const k=JSON.stringify(p)+new Date().toDateString();have.delete(p.id);
   if(!n||n._k!==k){const d=document.createElement('div');d.innerHTML=this.card(p);const m=d.firstChild;m._k=k;const go=!n||first?1:n.dataset.s!==m.dataset.s?2:0;if(go===2)m.classList.add('new');n?n.replaceWith(m):L.append(m);n=m;strecke(m.querySelector('.rt'),go)}
   const soll=prev?prev.nextSibling:L.firstChild;if(soll!==n)L.insertBefore(n,soll);prev=n;this.old.set(p.id,p.status)}
  for(const[id,n]of have){if(this.P.some(p=>p.id===id)||still)n.remove();else{n.classList.add('out');setTimeout(()=>n.remove(),550)}}
  this.$('lh').textContent=this.flt<0?'Meine Pakete':TILES[this.flt][0];this.$('none').hidden=q.length>0;this.$('none').textContent=this.miss||(this.flt<0?'Neue Pakete erscheinen automatisch, sobald eine Bestell- oder Versandmail ankommt.':'Hier ist gerade kein Paket.')}
 arch(){const A=this.A;this.$('an').textContent=A.length===1?'1 Paket':A.length+' Pakete';if(this.an!==undefined&&A.length>this.an){this.$('ab').classList.add('hit');setTimeout(()=>this.$('ab').classList.remove('hit'),600)}this.an=A.length;
  this.$('al').innerHTML=A.length?A.map(p=>{const s=st(p.status),k='a:'+p.id,on=this.open.has(k),txt=s==='zugestellt'||s==='storniert'?S[s][0].toLowerCase()+' '+tag(p.updated):'ohne Zustellmeldung';return `<div class="a" style="--c:var(--${s})"><div class="row"><div class="ai">${info(s)}</div><button class="go" data-f="${esc(k)}" aria-expanded="${on}"><span><b>${esc(p.title)}</b><small>${esc(p.carrier_name)}, ${txt}</small></span>${chev}</button></div><div class="fold${on?' on':''}"><div>${facts(p,1)}${hist(p)}</div></div></div>`}).join(''):'<p class="leer">Erledigte Pakete landen hier mit ihrem ganzen Verlauf.</p>'}
}
// Erst anmelden, wenn die HA-Oberfläche steht: sie tauscht beim Start die Elementverwaltung des Browsers aus
const anmelden=()=>{if(!window.customElements.get('paketmonitor-card'))window.customElements.define('paketmonitor-card',PaketmonitorCard)};
Promise.race([customElements.whenDefined('home-assistant'),new Promise(r=>setTimeout(r,15000))]).then(anmelden);
window.customCards=window.customCards||[];window.customCards.push({type:'paketmonitor-card',name:'Paketmonitor',description:'Pakete als Holo-Szene mit Verlauf und Archiv'});
})();
