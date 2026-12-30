/**
 * GeoParametric3D PCB workbench starter.
 * Provides editable board parameters, a local footprint set, pad placement,
 * manual two-pad routing, basic checks, Gerber RS-274X import (flashes/linear
 * draws) and a downloadable manufacturing bundle. It is not yet a full
 * constraint-aware autorouter or IPC-certified fabrication verifier.
 */
export class PCBWorkbench {
  constructor() {
    this.storageKey = 'gp3d.electronics.pcb.v1';
    this.state = this._load() || {
      width:100, height:80, thickness:1.6, copperOz:1, minTrace:0.2,
      clearance:0.2, components:[], traces:[], vias:[], imported:[]
    };
    this.root = null;
    this.tool = 'place';
    this.selectedPart = 'R_0805';
    this.pendingPad = null;
    this.search = '';
    this.message = 'Set board parameters, place footprints, then route pad-to-pad.';
    this._click = (e)=>this._handleClick(e);
    this._change = (e)=>this._handleChange(e);
    this._input = (e)=>{if(e.target.matches('[data-pcb-search]')){this.search=e.target.value.toLowerCase();this._renderParts();}};
    this.parts = [
      {id:'R_0603',name:'Resistor · 0603',category:'Passive',pads:[[-0.75,0],[0.75,0]],padSize:[0.9,1.0],drill:0},
      {id:'R_0805',name:'Resistor · 0805',category:'Passive',pads:[[-1.0,0],[1.0,0]],padSize:[1.2,1.4],drill:0},
      {id:'C_0603',name:'Capacitor · 0603',category:'Passive',pads:[[-0.75,0],[0.75,0]],padSize:[0.9,1.0],drill:0},
      {id:'C_0805',name:'Capacitor · 0805',category:'Passive',pads:[[-1.0,0],[1.0,0]],padSize:[1.2,1.4],drill:0},
      {id:'L_1210',name:'Inductor · 1210',category:'Passive',pads:[[-1.8,0],[1.8,0]],padSize:[1.7,2.0],drill:0},
      {id:'LED_0603',name:'LED · 0603',category:'Optoelectronics',pads:[[-0.8,0],[0.8,0]],padSize:[0.9,1.0],drill:0},
      {id:'D_SMA',name:'Rectifier diode · SMA',category:'Discrete Semiconductors',pads:[[-2.0,0],[2.0,0]],padSize:[2.0,2.2],drill:0},
      {id:'SOT23_3',name:'SOT-23 · 3 pin',category:'Discrete Semiconductors',pads:[[-1.2,-0.9],[-1.2,0.9],[1.2,0]],padSize:[1.0,0.7],drill:0},
      {id:'SOIC8',name:'SOIC-8 IC',category:'Integrated Circuits',pads:[[-2.0,-2.0],[-2.0,-0.66],[-2.0,0.66],[-2.0,2.0],[2.0,2.0],[2.0,0.66],[2.0,-0.66],[2.0,-2.0]],padSize:[1.4,0.65],drill:0},
      {id:'SOIC14',name:'SOIC-14 IC',category:'Integrated Circuits',pads:[[-2.0,-3.2],[-2.0,-2.15],[-2.0,-1.1],[-2.0,0],[-2.0,1.1],[-2.0,2.15],[-2.0,3.2],[2.0,3.2],[2.0,2.15],[2.0,1.1],[2.0,0],[2.0,-1.1],[2.0,-2.15],[2.0,-3.2]],padSize:[1.5,0.65],drill:0},
      {id:'DIP14',name:'DIP-14 through-hole',category:'Integrated Circuits',pads:[[-3.81,-3.81],[-2.54,-3.81],[-1.27,-3.81],[0,-3.81],[1.27,-3.81],[2.54,-3.81],[3.81,-3.81],[3.81,3.81],[2.54,3.81],[1.27,3.81],[0,3.81],[-1.27,3.81],[-2.54,3.81],[-3.81,3.81]],padSize:[1.7,1.7],drill:0.8},
      {id:'TERM_2P',name:'2-position terminal block',category:'Connectors',pads:[[-2.5,0],[2.5,0]],padSize:[2.0,2.0],drill:1.0},
      {id:'USB_C',name:'USB-C receptacle · generic',category:'Connectors',pads:[[-4,-2],[-2,-2],[0,-2],[2,-2],[4,-2],[-4,2],[-2,2],[0,2],[2,2],[4,2]],padSize:[1.0,1.0],drill:0}
    ];
  }

  _load(){try{const d=JSON.parse(localStorage.getItem(this.storageKey)||'null');const state=d?.state||d;if(d?.version===1&&Array.isArray(state.components)&&Array.isArray(state.traces))return state;}catch(_){}return null;}
  _save(){try{localStorage.setItem(this.storageKey,JSON.stringify({version:1,state:this.state}));}catch(e){this.message=`Local save unavailable: ${e.message}`;}}
  _esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
  _id(p){return `${p}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2,6)}`;}
  mount(root){this.root=root;root.removeEventListener('click',this._click);root.removeEventListener('change',this._change);root.addEventListener('click',this._click);root.addEventListener('change',this._change);this.render();}

  _handleClick(e){
    const action=e.target.closest('[data-pcb-action]');if(action){this._action(action.dataset.pcbAction);return;}
    const part=e.target.closest('[data-pcb-select-part]');if(part){this.selectedPart=part.dataset.pcbSelectPart;this.render();return;}
    const pad=e.target.closest('[data-pcb-pad]');if(pad){this._selectPad(pad.dataset.pcbPad);return;}
    const canvas=e.target.closest('[data-pcb-canvas]');if(canvas){this._placeAt(e,canvas);}
  }
  _handleChange(e){
    if(e.target.matches('[data-pcb-setting]')){const key=e.target.dataset.pcbSetting;const value=Number(e.target.value);const limits={width:[10,500],height:[10,500],thickness:[0.4,4],copperOz:[0.5,4],minTrace:[0.1,2],clearance:[0.1,2]};const range=limits[key];if(Number.isFinite(value)&&range&&value>=range[0]&&value<=range[1]){this.state[key]=value;this._save();this.render();}else{this.message=`${key} must be between ${range?.[0]??'its minimum'} and ${range?.[1]??'its maximum'}.`;this.render();}return;}
    if(e.target.matches('[data-pcb-part]')){this.selectedPart=e.target.value;return;}
    if(e.target.matches('[data-pcb-search]')){this.search=e.target.value.toLowerCase();this._renderParts();return;}
    if(e.target.matches('[data-pcb-gerber]')){this._importFiles(e.target.files);e.target.value='';}
  }
  _action(a){
    if(a==='place'){this.tool='place';this.message='Select a footprint, then click the board to place it.';}
    else if(a==='route'){this.tool='route';this.pendingPad=null;this.message='Select a pad, then its destination pad to add a copper segment.';}
    else if(a==='via'){this.tool='via';this.message='Click the board to place a through via.';}
    else if(a==='undo'){if(this.state.traces.length)this.state.traces.pop();else if(this.state.components.length)this.state.components.pop();this.message='Removed the last trace or component.';}
    else if(a==='clear'){this.state.components=[];this.state.traces=[];this.state.vias=[];this.pendingPad=null;this.message='Board placement and routing cleared.';}
    else if(a==='drc'){const report=this._drc();this.message=report.length?`${report.length} design check warning(s): ${report.slice(0,3).join(' · ')}`:'Basic board checks passed. This is not a full IPC/manufacturer DRC.';}
    else if(a==='export')return this._exportBundle();
    else if(a==='inject3d')return this._inject3dAssembly();
    else if(a==='autoroute'){this.message='Experimental auto-route is not enabled yet: a netlist-aware, obstacle-avoiding autorouter is a separate implementation milestone. Use manual pad-to-pad routing for now.';}
    this._save();this.render();
  }

  _placeAt(event,svg){
    const rect=svg.getBoundingClientRect();const vb=svg.viewBox.baseVal;
    const px=(event.clientX-rect.left)/rect.width*vb.width,py=(event.clientY-rect.top)/rect.height*vb.height;
    const scale=Math.min(vb.width/this.state.width,vb.height/this.state.height);
    const marginX=(vb.width-this.state.width*scale)/2,marginY=(vb.height-this.state.height*scale)/2;
    const x=(px-marginX)/scale,y=(py-marginY)/scale;
    if(x<0||y<0||x>this.state.width||y>this.state.height)return;
    if(this.tool==='via'){this.state.vias.push({id:this._id('v'),x,y,drill:0.3,diameter:0.65});this.message=`Through via placed at ${x.toFixed(2)}, ${y.toFixed(2)} mm.`;}
    else if(this.tool==='place'){
      const fp=this.parts.find(p=>p.id===this.selectedPart);if(!fp)return;
      this.state.components.push({id:this._id('ref'),ref:`${this._prefix(fp.id)}${this.state.components.length+1}`,part:fp.id,x,y,rotation:0,pads:fp.pads.map((offset,i)=>({number:i+1,x:x+offset[0],y:y+offset[1],net:''}))});
      this.message=`${fp.name} placed. Use pad-to-pad route to draw copper.`;
    }
    this._save();this.render();
  }
  _prefix(id){return id.startsWith('R_')?'R':id.startsWith('C_')?'C':id==='LED_0603'?'D':id==='DIP14'?'U':id==='SOIC8'?'U':id==='TERM_2P'?'J':id==='USB_C'?'J':'X';}
  _padById(id){const [cid,idx]=id.split(':');const c=this.state.components.find(x=>x.id===cid);return c?.pads[Number(idx)]?{component:c,pad:c.pads[Number(idx)],id}:null;}
  _selectPad(id){if(this.tool!=='route'){this.message='Choose Route, then select two pads.';this.render();return;}if(!this.pendingPad){this.pendingPad=id;this.message=`Route start ${this._padById(id)?.component.ref || id}; select destination pad.`;this.render();return;}const a=this._padById(this.pendingPad),b=this._padById(id);if(!a||!b||a.id===b.id){this.message='Select a different valid destination pad.';this.render();return;}this.state.traces.push({id:this._id('t'),a:{x:a.pad.x,y:a.pad.y},b:{x:b.pad.x,y:b.pad.y},width:Math.max(this.state.minTrace,0.2),net:'NET'});this.pendingPad=null;this.message=`Copper segment added between ${a.component.ref}.${a.pad.number} and ${b.component.ref}.${b.pad.number}.`;this._save();this.render();}

  _drc(){const out=[];for(const c of this.state.components){const fp=this.parts.find(p=>p.id===c.part);for(const pad of c.pads){if(pad.x<0||pad.y<0||pad.x>this.state.width||pad.y>this.state.height)out.push(`${c.ref} pad ${pad.number} is outside board outline`);}}for(const t of this.state.traces){if(t.width<this.state.minTrace)out.push(`Trace ${t.id} is below minimum width`);for(const p of [t.a,t.b])if(p.x<0||p.y<0||p.x>this.state.width||p.y>this.state.height)out.push(`Trace ${t.id} leaves the board outline`);}for(const v of this.state.vias){if(v.drill<=0||v.diameter<=v.drill)out.push(`Via ${v.id} has invalid drill/diameter`);}return out;}

  _renderBoard(){
    const w=Number(this.state.width),h=Number(this.state.height),vbw=Math.max(600,w*6+80),vbh=Math.max(420,h*6+80),s=Math.min((vbw-80)/w,(vbh-80)/h),ox=(vbw-w*s)/2,oy=(vbh-h*s)/2;
    const xy=(p)=>({x:ox+p.x*s,y:oy+(h-p.y)*s});
    const imported=this.state.imported.flatMap(f=>f.primitives||[]).map(p=>{if(p.kind==='flash'){const q=xy({x:p.x,y:p.y});return `<circle cx="${q.x}" cy="${q.y}" r="${Math.max(1,p.diameter*s/2)}" fill="#a78bfa" opacity=".5"/>`;}const a=xy({x:p.x1,y:p.y1}),b=xy({x:p.x2,y:p.y2});return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#a78bfa" stroke-width="${Math.max(1,p.width*s)}" opacity=".65"/>`;}).join('');
    const traces=this.state.traces.map(t=>{const a=xy(t.a),b=xy(t.b);return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#d97706" stroke-width="${t.width*s}" stroke-linecap="round"/>`;}).join('');
    const vias=this.state.vias.map(v=>{const p=xy(v);return `<circle cx="${p.x}" cy="${p.y}" r="${v.diameter*s/2}" fill="#d97706" stroke="#fef3c7" stroke-width="1"/><circle cx="${p.x}" cy="${p.y}" r="${v.drill*s/2}" fill="#0f172a"/>`;}).join('');
    const pads=this.state.components.map(c=>{const fp=this.parts.find(p=>p.id===c.part);if(!fp)return'';return c.pads.map((pad,i)=>{const p=xy(pad);const [pw,ph]=fp.padSize;const ww=pw*s,hh=ph*s;return `<rect data-pcb-pad="${c.id}:${i}" x="${p.x-ww/2}" y="${p.y-hh/2}" width="${ww}" height="${hh}" rx="${fp.drill?ww/2:2}" fill="#d6a84b" stroke="${this.pendingPad===`${c.id}:${i}`?'#38bdf8':'#704214'}" stroke-width="${this.pendingPad===`${c.id}:${i}`?3:1}"/><text x="${p.x}" y="${p.y+3}" font-size="${Math.max(7,s*.75)}" text-anchor="middle" fill="#1f2937">${pad.number}</text>`;}).join('')+`<text x="${xy(c).x}" y="${xy(c).y-8}" font-size="${Math.max(8,s)}" text-anchor="middle" fill="#f8fafc">${this._esc(c.ref)}</text>`;}).join('');
    const outline=`<rect x="${ox}" y="${oy}" width="${w*s}" height="${h*s}" fill="#155e46" stroke="#f8fafc" stroke-width="2" rx="4"/>`;
    return `<svg class="pcb-canvas" data-pcb-canvas viewBox="0 0 ${vbw} ${vbh}" role="img" aria-label="PCB layout canvas">${outline}${imported}${traces}${vias}${pads}<text x="${ox+8}" y="${oy+16}" font-size="10" fill="#d1fae5">TOP VIEW · mm</text></svg>`;
  }

  _renderParts(){const host=this.root?.querySelector('[data-pcb-parts-list]');if(!host)return;const list=this.parts.filter(p=>`${p.name} ${p.id} ${p.category}`.toLowerCase().includes(this.search));host.innerHTML=list.map(p=>`<button class="pcb-part ${this.selectedPart===p.id?'active':''}" data-pcb-select-part="${p.id}"><b>${this._esc(p.name)}</b><small>${this._esc(p.category)} · ${p.pads.length} pads</small></button>`).join('')||'<small>No local footprints match the search.</small>';const digi=this.root.querySelector('#pcb-digikey-search');if(digi)digi.href=`https://www.digikey.com/en/products?keywords=${encodeURIComponent(this.search)}`;}

  async _importFiles(fileList){if(!fileList?.length)return;let imported=0;for(const file of Array.from(fileList)){try{const text=await file.text();const result=this._parseGerber(text,file.name);this.state.imported.push({name:file.name,layer:this._guessLayer(file.name),primitives:result.primitives,warnings:result.warnings});imported+=result.primitives.length;}catch(e){this.message=`Could not import ${file.name}: ${e.message}`;}}this._save();this.message=`Imported ${fileList.length} Gerber file(s), ${imported} supported artwork primitive(s). Unsupported arcs/regions/macros are reported in the import list.`;this.render();}
  _guessLayer(name){const n=name.toLowerCase();if(n.includes('edge')||n.includes('outline')||n.includes('gko')||n.includes('gm1'))return'Board outline';if(n.includes('mask')||n.includes('gts')||n.includes('gbs'))return'Solder mask';if(n.includes('silk')||n.includes('gto')||n.includes('gbo'))return'Silkscreen';if(n.includes('b_cu')||n.includes('bottom')||n.includes('gbl'))return'Bottom copper';return'Top copper';}
  _parseGerber(text,name){
    const primitives=[],warnings=[];let unit='mm',decimals=5,x=0,y=0,aperture=0.2,draw=false;
    for(const m of text.matchAll(/%ADD\d+([A-Z]),/gi))if(m[1].toUpperCase()!=='C')warnings.push(`Unsupported aperture shape ${m[1]} in ${name}`);
    const fs=text.match(/%FSLA?X(\d)(\d)Y(\d)(\d)\*%/i);if(fs)decimals=Number(fs[2]);
    if(/%MOIN\*%/i.test(text))unit='in';
    const aps=new Map();for(const m of text.matchAll(/%ADD(\d+)C,([0-9.]+)/gi))aps.set(Number(m[1]),Number(m[2])*(unit==='in'?25.4:1));
    const tokens=text.replace(/\r/g,'').split('*');let activeD=10;
    for(let raw of tokens){let t=raw.trim();if(!t)continue;if(/^G0?2|^G0?3|^G36|^G37/i.test(t)){warnings.push(`Unsupported Gerber command in ${name}: ${t.slice(0,12)}`);continue;}const dOnly=t.match(/^D(\d+)$/i);if(dOnly){const code=Number(dOnly[1]);if(code>=10){activeD=code;aperture=aps.get(code)||aperture;}else draw=code===1;continue;}
      const m=t.match(/(?:X(-?\d+))?(?:Y(-?\d+))?(?:D0?([123]))?/i);if(!m||(!m[1]&&!m[2]&&!m[3]))continue;
      const nx=m[1]!==undefined?Number(m[1])/10**decimals*(unit==='in'?25.4:1):x;
      const ny=m[2]!==undefined?Number(m[2])/10**decimals*(unit==='in'?25.4:1):y;
      const op=m[3]?Number(m[3]):(draw?1:undefined);
      if(op===2){x=nx;y=ny;}else if(op===1){primitives.push({kind:'line',x1:x,y1:y,x2:nx,y2:ny,width:aperture});x=nx;y=ny;}else if(op===3){primitives.push({kind:'flash',x:nx,y:ny,diameter:aperture});x=nx;y=ny;}
    }
    return {primitives,warnings};
  }

  _gerberHeader(name){return `G04 GeoParametric3D ${name}*\n%FSLAX45Y45*%\n%MOMM*%\n%LPD*%\n`;}
  _gcoord(v){return String(Math.round(Number(v)*100000)).padStart(9,'0');}
  _makeCopperGerber(){
    let out=this._gerberHeader('F_Cu');const padAps=new Map(),circleAps=new Map();let next=10;
    const padKey=(w,h)=>`${Number(w).toFixed(3)}x${Number(h).toFixed(3)}`;
    for(const c of this.state.components){const fp=this.parts.find(p=>p.id===c.part);if(!fp)continue;const key=padKey(fp.padSize[0],fp.padSize[1]);if(!padAps.has(key))padAps.set(key,next++);}
    for(const t of this.state.traces){const key=Number(t.width).toFixed(3);if(!circleAps.has(key))circleAps.set(key,next++);}
    for(const v of this.state.vias){const key=Number(v.diameter).toFixed(3);if(!circleAps.has(key))circleAps.set(key,next++);}
    for(const [key,d] of padAps){const [w,h]=key.split('x');out+=`%ADD${d}R,${w}X${h}*%\n`;}
    for(const [w,d] of circleAps)out+=`%ADD${d}C,${w}*%\n`;
    for(const c of this.state.components){const fp=this.parts.find(p=>p.id===c.part);if(!fp)continue;const d=padAps.get(padKey(fp.padSize[0],fp.padSize[1]));out+=`D${d}*\n`;for(const pad of c.pads)out+=`X${this._gcoord(pad.x)}Y${this._gcoord(pad.y)}D03*\n`;}
    for(const t of this.state.traces){const d=circleAps.get(Number(t.width).toFixed(3));out+=`D${d}*\nX${this._gcoord(t.a.x)}Y${this._gcoord(t.a.y)}D02*\nX${this._gcoord(t.b.x)}Y${this._gcoord(t.b.y)}D01*\n`;}
    for(const v of this.state.vias){const d=circleAps.get(Number(v.diameter).toFixed(3));out+=`D${d}*\nX${this._gcoord(v.x)}Y${this._gcoord(v.y)}D03*\n`;}
    return out+'M02*\n';
  }
  _makeOutlineGerber(){const w=this.state.width,h=this.state.height;return this._gerberHeader('Edge_Cuts')+'%ADD10C,0.100*%\nD10*\n'+`X${this._gcoord(0)}Y${this._gcoord(0)}D02*\nX${this._gcoord(w)}Y${this._gcoord(0)}D01*\nX${this._gcoord(w)}Y${this._gcoord(h)}D01*\nX${this._gcoord(0)}Y${this._gcoord(h)}D01*\nX${this._gcoord(0)}Y${this._gcoord(0)}D01*\nM02*\n`;}
  _makeMaskGerber(){let out=this._gerberHeader('F_Mask'),apertures=new Map(),next=10;const key=(w,h)=>`${(w+0.10).toFixed(3)}x${(h+0.10).toFixed(3)}`;for(const c of this.state.components){const fp=this.parts.find(p=>p.id===c.part);if(!fp)continue;const k=key(fp.padSize[0],fp.padSize[1]);if(!apertures.has(k))apertures.set(k,next++);}for(const [k,d] of apertures){const [w,h]=k.split('x');out+=`%ADD${d}R,${w}X${h}*%\n`;}for(const c of this.state.components){const fp=this.parts.find(p=>p.id===c.part);if(!fp)continue;out+=`D${apertures.get(key(fp.padSize[0],fp.padSize[1]))}*\n`;for(const p of c.pads)out+=`X${this._gcoord(p.x)}Y${this._gcoord(p.y)}D03*\n`;}return out+'M02*\n';}
  _makeDrill(){let out='M48\n; GeoParametric3D Excellon drill file\nMETRIC,TZ\n';const drills=[];for(const c of this.state.components){const fp=this.parts.find(p=>p.id===c.part);if(fp?.drill)for(const p of c.pads)drills.push({x:p.x,y:p.y,d:fp.drill});}for(const v of this.state.vias)drills.push({x:v.x,y:v.y,d:v.drill});const sizes=[...new Set(drills.map(x=>x.d))].sort((a,b)=>a-b);sizes.forEach((d,i)=>out+=`T${String(i+1).padStart(2,'0')}C${d.toFixed(3)}\n`);out+='%\n';drills.forEach(p=>{const i=sizes.indexOf(p.d)+1;out+=`T${String(i).padStart(2,'0')}\nX${(p.x*1000).toFixed(0)}Y${(p.y*1000).toFixed(0)}\n`;});return out+'M30\n';}
  _bom(){const counts={};for(const c of this.state.components)counts[c.part]=(counts[c.part]||0)+1;return 'Designator,Footprint,Quantity\n'+Object.entries(counts).map(([part,n])=>`${this.state.components.filter(c=>c.part===part).map(c=>c.ref).join(' ' )},${part},${n}`).join('\n')+'\n';}
  _placement(){return 'Designator,Footprint,X_mm,Y_mm,Rotation,Side\n'+this.state.components.map(c=>`${c.ref},${c.part},${c.x.toFixed(4)},${c.y.toFixed(4)},${c.rotation||0},Top`).join('\n')+'\n';}

  async _inject3dAssembly(){
    const basePath = window.location.pathname.endsWith('/')
      ? window.location.pathname.slice(0, -1)
      : window.location.pathname.replace(/\/index\.html$/, '');
    this.message = 'Injecting PCB 3D assembly into viewport DAG…';
    this.render();
    try {
      const resp = await fetch(`${basePath}/api/command`, {
        method: 'POST',
        headers: {'Content-Type':'application/json','Accept':'application/json'},
        body: JSON.stringify({
          command: 'PCB_INJECT_ASSEMBLY',
          params: {
            width_mm: this.state.width,
            height_mm: this.state.height,
            thickness_mm: this.state.thickness,
            soldermask: 'Green',
            components: this.state.components.map(c => ({ ref: c.ref, part: c.part, x: c.x, y: c.y })),
            vias: this.state.vias,
            traces: this.state.traces,
          }
        })
      });
      const data = await resp.json().catch(() => ({status:'error', error:`HTTP ${resp.status}`}));
      if (!resp.ok || data.status === 'error') throw new Error(data.error || `HTTP ${resp.status}`);
      if (typeof window.gp3dApplyCommandResponse === 'function') {
        window.gp3dApplyCommandResponse(data);
      }
      this.message = data.message || `Injected PCB assembly (${(data.created_part_ids || []).length} DAG objects).`;
    } catch (err) {
      this.message = `3D injection failed: ${err.message}`;
    }
    this.render();
  }

  async _exportBundle(){const drc=this._drc();if(drc.length){this.message=`Export blocked by ${drc.length} basic board check(s): ${drc[0]}`;this.render();return;}const files={
    'Gerber/F_Cu.gbr':this._makeCopperGerber(),
    'Gerber/Edge_Cuts.gbr':this._makeOutlineGerber(),
    'Gerber/F_Mask.gbr':this._makeMaskGerber(),
    'Drill/PTH.drl':this._makeDrill(),
    'Documents/BOM.csv':this._bom(),
    'Documents/Placement.csv':this._placement(),
    'Documents/Fabrication_Notes.txt':`Board: ${this.state.width} x ${this.state.height} mm\nFinished thickness target: ${this.state.thickness} mm\nCopper weight target: ${this.state.copperOz} oz per copper layer\nMinimum trace width target: ${this.state.minTrace} mm\nMinimum clearance target: ${this.state.clearance} mm\nThis starter export contains top copper, outline, top mask, PTH drill, BOM and placement. Validate in a production PCB CAD tool and with your fabricator before manufacture.\n`
  };const blob=this._zipStore(files);const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='GeoParametric3D_PCB_Manufacturing_Starter.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);this.message=`Exported ${Object.keys(files).length} manufacturing/document files. Review the fabrication notes: this is a starter output, not a certified production release.`;this.render();}

  _zipStore(files){const enc=new TextEncoder(),entries=[],local=[];let offset=0;const crc=(bytes)=>{let c=0xffffffff;for(const b of bytes){c^=b;for(let k=0;k<8;k++)c=(c>>>1)^((c&1)?0xedb88320:0);}return(c^0xffffffff)>>>0;};const u16=(n)=>[n&255,(n>>>8)&255],u32=(n)=>[n&255,(n>>>8)&255,(n>>>16)&255,(n>>>24)&255];for(const [name,content] of Object.entries(files)){const n=enc.encode(name),data=enc.encode(content),sum=crc(data),head=new Uint8Array([...u32(0x04034b50),...u16(20),...u16(0x0800),...u16(0),...u16(0),...u16(0),...u32(sum),...u32(data.length),...u32(data.length),...u16(n.length),...u16(0),...n]);local.push(head,data);entries.push({n,data,sum,offset});offset+=head.length+data.length;}const central=[];let centralSize=0;for(const e of entries){const h=new Uint8Array([...u32(0x02014b50),...u16(20),...u16(20),...u16(0x0800),...u16(0),...u16(0),...u16(0),...u32(e.sum),...u32(e.data.length),...u32(e.data.length),...u16(e.n.length),...u16(0),...u16(0),...u16(0),...u16(0),...u32(0),...u32(e.offset),...e.n]);central.push(h);centralSize+=h.length;}const end=new Uint8Array([...u32(0x06054b50),...u16(0),...u16(0),...u16(entries.length),...u16(entries.length),...u32(centralSize),...u32(offset),...u16(0)]);return new Blob([...local,...central,end],{type:'application/zip'});}

  render(){if(!this.root)return;const categories=[...new Set(this.parts.map(p=>p.category))];const selected=this.parts.find(p=>p.id===this.selectedPart);this.root.innerHTML=`
    <style>
      .pcb-shell{display:grid;grid-template-columns:minmax(0,1fr) 240px;gap:10px;align-items:start}.pcb-stage{background:#10231d;border:1px solid #526b60;border-radius:8px;padding:7px;overflow:auto;min-width:0}.pcb-canvas{display:block;width:100%;min-width:520px;height:auto;cursor:crosshair}.pcb-side{display:flex;flex-direction:column;gap:8px;max-height:calc(100vh - 290px);overflow:auto}.pcb-tools{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px}.pcb-tools button,.pcb-side button{background:#263445;color:#e5edf5;border:1px solid #536579;border-radius:5px;padding:6px 8px;font-size:10px;cursor:pointer}.pcb-tools button.active,.pcb-part.active{background:#075985;border-color:#38bdf8}.pcb-settings{display:grid;grid-template-columns:1fr 1fr;gap:6px}.pcb-settings label{font-size:9px;color:var(--text-muted);display:flex;flex-direction:column;gap:3px}.pcb-settings input,.pcb-side input{min-width:0;width:100%;background:#17212b;color:#f8fafc;border:1px solid #475569;border-radius:4px;padding:5px;font-size:10px}.pcb-part{display:flex;flex-direction:column;gap:3px;text-align:left;width:100%;margin:3px 0}.pcb-part small{color:#aebdca;font-size:9px}.pcb-section{border:1px solid var(--border-panel);border-radius:6px;padding:8px;display:flex;flex-direction:column;gap:6px}.pcb-section b{font-size:10px}.pcb-message{font-size:10px;color:var(--text-muted);line-height:1.45}.pcb-import{font-size:9px;color:var(--text-muted);border-top:1px solid var(--border-panel);padding-top:5px}.pcb-warning{font-size:9px;line-height:1.4;color:#fbbf24}.pcb-side input[type=file]{font-size:9px}@media(max-width:900px){.pcb-shell{grid-template-columns:1fr}.pcb-side{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));max-height:none}}
    </style>
    <div class="pcb-tools"><button data-pcb-action="place" class="${this.tool==='place'?'active':''}">Place</button><button data-pcb-action="route" class="${this.tool==='route'?'active':''}">Route pads</button><button data-pcb-action="via" class="${this.tool==='via'?'active':''}">Via</button><button data-pcb-action="autoroute">Auto-route</button><button data-pcb-action="undo">Undo</button><button data-pcb-action="drc">Basic DRC</button><button data-pcb-action="export">Export manufacturing ZIP</button><button data-pcb-action="inject3d" style="background:#0f766e;border-color:#2dd4bf;color:#f0fdfa">Inject 3D Assembly</button></div>
    <div class="pcb-shell"><div class="pcb-stage">${this._renderBoard()}</div><aside class="pcb-side">
      <section class="pcb-section"><b>Board & stackup</b><div class="pcb-settings">
        <label>Width (mm)<input type="number" min="10" max="500" step="1" data-pcb-setting="width" value="${this.state.width}"></label>
        <label>Height (mm)<input type="number" min="10" max="500" step="1" data-pcb-setting="height" value="${this.state.height}"></label>
        <label>Thickness (mm)<input type="number" min="0.4" max="4" step="0.1" data-pcb-setting="thickness" value="${this.state.thickness}"></label>
        <label>Copper (oz)<input type="number" min="0.5" max="4" step="0.5" data-pcb-setting="copperOz" value="${this.state.copperOz}"></label>
        <label>Min trace (mm)<input type="number" min="0.1" max="2" step="0.05" data-pcb-setting="minTrace" value="${this.state.minTrace}"></label>
        <label>Clearance (mm)<input type="number" min="0.1" max="2" step="0.05" data-pcb-setting="clearance" value="${this.state.clearance}"></label>
      </div><small class="pcb-warning">Single-layer starter editor. Thickness/copper are fabrication targets, not a completed multilayer stackup solver.</small></section>
      <section class="pcb-section"><b>Local footprint catalog</b><input data-pcb-search placeholder="Search category or footprint…" value="${this._esc(this.search)}"><select data-pcb-part style="background:#17212b;color:#fff;border:1px solid #475569;border-radius:4px;padding:5px;font-size:10px">${this.parts.map(p=>`<option value="${p.id}" ${p.id===this.selectedPart?'selected':''}>${this._esc(p.name)}</option>`).join('')}</select><div data-pcb-parts-list></div><small class="pcb-message">These are generic starter footprints. Verify pad dimensions and land patterns against the exact manufacturer datasheet before release.</small></section>
      <section class="pcb-section"><b>Supplier catalogs</b><small class="pcb-message">Online distributor data is not yet synchronized into the local library. Use the supplier catalogs to identify parts; exact manufacturer footprints and datasheets must be verified before using a footprint.</small><div style="display:flex;flex-wrap:wrap;gap:5px"><a style="font-size:10px;color:#7dd3fc" target="_blank" rel="noopener" href="https://www.lcsc.com/Products">LCSC catalog</a><a style="font-size:10px;color:#7dd3fc" target="_blank" rel="noopener" href="https://www.digikey.com/en/products?keywords=" id="pcb-digikey-search">DigiKey search</a><a style="font-size:10px;color:#7dd3fc" target="_blank" rel="noopener" href="https://www.mouser.com/en/searchtools/">Mouser search tools</a></div></section>
      <section class="pcb-section"><b>Gerber import</b><input type="file" data-pcb-gerber accept=".gbr,.ger,.gerber,.gtl,.gbl,.gto,.gbo,.gts,.gbs,.gko,.gm1,.pho" multiple><div class="pcb-import">${this.state.imported.length?this.state.imported.map(f=>`${this._esc(f.name)} · ${f.layer} · ${f.primitives.length} objects${f.warnings.length?` · ${f.warnings.length} warnings`:''}`).join('<br>'):'No Gerber artwork imported.'}</div><small class="pcb-warning">Importer currently visualizes standard circular-aperture flashes and straight draws. Arc interpolation, regions, macros and full layer-stack reconstruction are not yet supported.</small></section>
      <div class="pcb-message">${this._esc(this.message)}</div>
    </aside></div>`;
    this._renderParts();
  }
}




function gp3dExtractEasyEdaPads(detail = {}) {
  if (Array.isArray(detail.pads) && detail.pads.length) {
    return detail.pads.map((p, i) => ({
      number: String(p.number ?? p.pin ?? i + 1),
      x_mm: Number(p.x_mm ?? p.x ?? 0) || 0,
      y_mm: Number(p.y_mm ?? p.y ?? 0) || 0,
      radius_mm: Number(p.radius_mm ?? (Number(p.diameter_mm || 1.2) * 0.5)) || 0.6,
    }));
  }
  const rawShapes = detail.easyeda?.shape || detail.footprint?.shape || [];
  if (!Array.isArray(rawShapes)) return [];
  const pads = [];
  for (const entry of rawShapes) {
    if (typeof entry !== 'string' || !entry.startsWith('PAD~')) continue;
    const parts = entry.split('~');
    const xMil = Number(parts[3]);
    const yMil = Number(parts[4]);
    const dMil = Number(parts[5]) || 45;
    if (Number.isFinite(xMil) && Number.isFinite(yMil)) {
      pads.push({
        number: parts[2] || String(pads.length + 1),
        x_mm: Number((xMil * 0.0254).toFixed(4)),
        y_mm: Number((yMil * 0.0254).toFixed(4)),
        radius_mm: Number(((dMil * 0.0254) * 0.5).toFixed(4)),
      });
    }
  }
  return pads;
}



function gp3dApiBasePrefix() {
  const p = window.location?.pathname || '';
  if (p === '/cad' || p.startsWith('/cad/')) return '/cad';
  return '';
}

function gp3dNextDropGen() {
  window.__gp3dPcbLabDropGen = (Number(window.__gp3dPcbLabDropGen) || 0) + 1;
  return window.__gp3dPcbLabDropGen;
}

function gp3dInvalidatePcbLabDrop() {
  const nextGen = gp3dNextDropGen();
  if (window.__gp3dPcbLabAbortController) {
    try { window.__gp3dPcbLabAbortController.abort(); } catch (_) {}
    window.__gp3dPcbLabAbortController = null;
  }
  return nextGen;
}

if (typeof window !== 'undefined') {
  window.__gp3dInvalidatePcbLabDrop = gp3dInvalidatePcbLabDrop;
}

function gp3dIsCurrentDropGen(gen) {
  return gen === (Number(window.__gp3dPcbLabDropGen) || 0);
}

async function gp3dFetchEasyEdaPayload(componentId, timeoutMs = 1500, signal = null) {
  if (!componentId) return null;
  const controller = typeof AbortController !== 'undefined' ? new AbortController() : null;
  const onAbort = () => controller?.abort();
  if (signal && controller) {
    if (signal.aborted) return null;
    signal.addEventListener('abort', onAbort, { once: true });
  }
  const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;
  const url = `${gp3dApiBasePrefix()}/api/component-library/components/${encodeURIComponent(String(componentId))}/easyeda`;
  try {
    const resp = await fetch(url, {
      signal: controller?.signal,
      headers: { Accept: 'application/json' },
    });
    if (!resp.ok) return null;
    const data = await resp.json();
    return data && typeof data === 'object' ? data : null;
  } catch (_) {
    return null;
  } finally {
    if (timer) clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onAbort);
  }
}

if (typeof window !== 'undefined' && !window.__gp3dPcbLabBridgeBound) {
  window.__gp3dPcbLabBridgeBound = true;
  window.addEventListener('gp3d:send-to-pcb-lab', (event) => {
    const detail = event?.detail || {};
    const target = window.gp3dPcbWorkbench || window.pcbWorkbench;
    const componentId = detail.component_id || detail.id || null;
    const itemName = detail.name || detail.mpn || componentId || 'PCB Component';
    let pads = gp3dExtractEasyEdaPads(detail);

    // Supersede any in-flight /easyeda fetch from an earlier PCB Lab click or cancel
    const dropGen = typeof gp3dInvalidatePcbLabDrop === 'function'
      ? gp3dInvalidatePcbLabDrop()
      : gp3dNextDropGen();
    const fetchController = typeof AbortController !== 'undefined' ? new AbortController() : null;
    window.__gp3dPcbLabAbortController = fetchController;

    const applyToWorkbenchAndGhost = (mergedDetail, resolvedPads) => {
      if (!gp3dIsCurrentDropGen(dropGen)) return;

      const dims = mergedDetail.dimensions_mm || {
        shape: 'box',
        length_mm: resolvedPads.length ? Math.max(12, ...resolvedPads.map((p) => Math.abs(p.x_mm) * 2 + 4)) : 16,
        width_mm: resolvedPads.length ? Math.max(10, ...resolvedPads.map((p) => Math.abs(p.y_mm) * 2 + 4)) : 12,
        height_mm: 2.4,
      };

      if (target && typeof target.importComponent === 'function') {
        target.importComponent({ ...mergedDetail, pads: resolvedPads });
      } else if (target && target.state && Array.isArray(target.state.imported)) {
        target.state.imported.push({
          name: itemName,
          layer: 'component_library',
          primitives: resolvedPads,
          warnings: [],
          source: mergedDetail.easyeda_source || 'easyeda',
        });
        if (typeof target._save === 'function') target._save();
        if (typeof target.render === 'function') target.render();
      }

      if (!gp3dIsCurrentDropGen(dropGen)) return;
      if (typeof window.__gp3dStartGhostDrop === 'function') {
        window.__gp3dStartGhostDrop({
          kind: 'pcb',
          name: itemName,
          dimensions_mm: dims,
          pads: resolvedPads,
          detail: mergedDetail,
        });
      }
    };

    detail._handled = true;
    detail.pads = pads;
    event.preventDefault();

    if (pads.length > 0 || !componentId) {
      applyToWorkbenchAndGhost(detail, pads);
      return;
    }

    // Fetch cached/normalized EasyEDA pads before arming ghost-drop markers
    void (async () => {
      const fetched = await gp3dFetchEasyEdaPayload(componentId, 1500, fetchController?.signal);
      if (!gp3dIsCurrentDropGen(dropGen)) return;

      if (fetched) {
        const merged = {
          ...detail,
          name: fetched.name || detail.name,
          mpn: fetched.mpn || detail.mpn,
          model_3d: fetched.model_3d ?? detail.model_3d ?? null,
          easyeda_format: fetched.format || null,
          easyeda_source: fetched.source || null,
          pads: Array.isArray(fetched.pads) ? fetched.pads : [],
        };
        pads = gp3dExtractEasyEdaPads(merged);
        detail.pads = pads;
        applyToWorkbenchAndGhost(merged, pads);
      } else {
        applyToWorkbenchAndGhost(detail, pads);
      }
    })();
  });
}

