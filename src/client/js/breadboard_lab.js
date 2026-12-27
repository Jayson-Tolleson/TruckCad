/**
 * GeoParametric3D interactive breadboard laboratory.
 * The board uses explicit hole-to-net connectivity; LEDs and supported logic
 * devices are evaluated from those nets. This is a teaching/prototyping
 * digital simulator, not a SPICE or timing-accurate IC model.
 */
export class BreadboardLab {
  constructor() {
    this.storageKey = 'gp3d.electronics.breadboard.v1';
    this.state = this._load() || { wires: [], components: [], counter: 0 };
    this.tool = 'wire';
    this.wireRoute = 'orthogonal';
    this.wireColor = 'green';
    this.wireGauge = '22 AWG';
    this.routingPanelOpen = false;
    this.pendingHole = null;
    this.status = 'Choose a tool, then select breadboard holes.';
    this.root = null;
    this._click = (event) => this._handleClick(event);
  }

  _load() {
    try {
      const raw = localStorage.getItem(this.storageKey);
      if (!raw) return null;
      const data = JSON.parse(raw);
      if (data?.version !== 1 || !Array.isArray(data.wires) || !Array.isArray(data.components)) return null;
      return { wires: data.wires, components: data.components, counter: Number(data.counter) || 0 };
    } catch (_) { return null; }
  }

  _save() {
    try { localStorage.setItem(this.storageKey, JSON.stringify({ version: 1, ...this.state })); }
    catch (error) { this.status = `Local save unavailable: ${error.message}`; }
  }

  mount(root) {
    this.root = root;
    root.removeEventListener('click', this._click);
    root.addEventListener('click', this._click);
    this.render();
  }

  _esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  _hole(id) {
    const rail = id.match(/^([tb])([pn])(\d+)$/);
    if (rail) {
      const row = rail[1] === 't' ? (rail[2] === 'p' ? 0 : 1) : (rail[2] === 'p' ? 2 : 3);
      const y = [67, 94, 397, 424][row];
      return { x: 66 + (Number(rail[3]) - 1) * 26, y };
    }
    const m = id.match(/^([a-j])(\d+)$/);
    if (!m) return null;
    const row = 'abcdefghij'.indexOf(m[1]);
    const ys = [145, 165, 185, 205, 225, 274, 294, 314, 334, 354];
    return { x: 66 + (Number(m[2]) - 1) * 26, y: ys[row] };
  }

  _allHoles() {
    const out = [];
    for (let col = 1; col <= 30; col++) {
      for (const row of 'abcdefghij') out.push(`${row}${col}`);
      for (const rail of ['tp','tn','bp','bn']) out.push(`${rail}${col}`);
    }
    return out;
  }

  _dipPins(start, count = 16) {
    const half = count / 2;
    const pins = {};
    for (let i = 1; i <= half; i++) pins[i] = `e${start + i - 1}`;
    for (let i = half + 1; i <= count; i++) pins[i] = `f${start + count - i}`;
    return pins;
  }

  _newId(prefix) { return `${prefix}_${Date.now().toString(36)}_${Math.random().toString(36).slice(2,7)}`; }

  _addChip(type, start) {
    const count = type === 'NE555' ? 8 : (type === '74HC161' ? 16 : 14);
    const startCol = Math.min(30 - count / 2 + 1, Math.max(1, start));
    const pins = this._dipPins(startCol, count);
    this.state.components.push({ id: this._newId('u'), kind: 'chip', type, pins, start: startCol, pressed: false });
    this.status = `${type} placed across the center trench at column ${startCol}.`;
  }

  _addTwoPin(kind, first, second) {
    this.state.components.push({
      id: this._newId(kind), kind, pins: { 1: first, 2: second },
      pressed: false, ledOn: false
    });
    this.status = `${kind.toUpperCase()} placed between ${first} and ${second}.`;
  }

  _makeDemo() {
    this.state = { wires: [], components: [], counter: 0 };
    const chip = { id: this._newId('u'), kind: 'counter', type: '74HC161', pins: this._dipPins(4, 16), start: 4 };
    const lcdPins = { D0:'e22', D1:'e23', D2:'e24', D3:'e25', VCC:'e26', GND:'e27' };
    const lcd = { id: this._newId('lcd'), kind: 'lcd', type: 'INTEGER LCD', pins: lcdPins };
    const button = { id: this._newId('sw'), kind: 'button', pins: { 1:'e17', 2:'f17' }, pressed: false };
    this.state.components.push(chip, lcd, button);
    const p = 'tp1', n = 'tn1';
    const pin = (number) => chip.pins[number];
    const connect = (a,b,color='green') => this.state.wires.push({ id:this._newId('w'), a,b,color });
    // Supply and ground for the counter and the display.
    connect(pin(16), p, 'red'); connect(pin(8), n, 'black');
    connect(pin(1), p, 'red');  // active-low clear held inactive
    connect(pin(7), p, 'red');  // count enable
    connect(pin(9), p, 'red');  // parallel load inactive
    connect(pin(10), p, 'red'); // enable T
    connect('e17', p, 'red');   // pushbutton supply
    connect('f17', pin(2), 'yellow'); // pushbutton output to clock
    // QA..QD to the four bit integer display.
    connect(pin(14), lcdPins.D0, 'green');
    connect(pin(13), lcdPins.D1, 'green');
    connect(pin(12), lcdPins.D2, 'green');
    connect(pin(11), lcdPins.D3, 'green');
    connect(lcdPins.VCC, p, 'red');
    connect(lcdPins.GND, n, 'black');
    this.tool = 'wire'; this.pendingHole = null;
    this._save(); this.status = 'Counter demo loaded: 74HC161, clock button and 4-bit integer LCD are wired to the rails.';
    this.render();
  }

  _handleClick(event) {
    const holeEl = event.target.closest('[data-bb-hole]');
    const toolEl = event.target.closest('[data-bb-tool]');
    const actionEl = event.target.closest('[data-bb-action]');
    if (toolEl) {
      this.tool = toolEl.dataset.bbTool; this.pendingHole = null;
      this.status = this.tool.startsWith('chip:') ? `Place ${this.tool.slice(5)} by selecting a column on the upper terminal strip.` : `Tool selected: ${this.tool}. Select the required hole(s).`;
      this.render(); return;
    }
    if (actionEl) {
      this._action(actionEl.dataset.bbAction); return;
    }
    if (holeEl) this._selectHole(holeEl.dataset.bbHole);
    const componentEl = event.target.closest('[data-bb-component]');
    if (componentEl) this._toggleComponent(componentEl.dataset.bbComponent);
  }

  _selectHole(hole) {
    if (this.tool.startsWith('chip:')) {
      if (!/^e\d+$/.test(hole) && !/^f\d+$/.test(hole)) { this.status = 'Place DIP ICs on the center trench at rows E/F.'; this.render(); return; }
      const col = Number(hole.slice(1));
      this._addChip(this.tool.slice(5), col);
      this.pendingHole = null; this._save(); this.render(); return;
    }
    if (this.tool === 'lcd') {
      this.status = 'Use the Counter Demo to place a fully pinned integer LCD module, or wire your own logic chips.';
      this.render(); return;
    }
    if (!this.pendingHole) {
      this.pendingHole = hole; this.status = `First endpoint ${hole} selected. Choose the second endpoint.`; this.render(); return;
    }
    const first = this.pendingHole; this.pendingHole = null;
    if (first === hole) { this.status = 'Choose a different second hole.'; this.render(); return; }
    if (this.tool === 'wire') {
      this.state.wires.push({ id:this._newId('w'), a:first, b:hole, color:this.wireColor || 'green', gauge:this.wireGauge || '22 AWG', route:this.wireRoute || 'orthogonal' });
      this.status = `Jumper connected ${first} to ${hole}.`;
    } else if (['led','resistor','button'].includes(this.tool)) {
      this._addTwoPin(this.tool, first, hole);
    }
    this._save(); this._simulate(); this.render();
  }

  _action(action) {
    if (action === 'demo') return this._makeDemo();
    if (action === 'clear') {
      this.state = { wires:[], components:[], counter:0 }; this.pendingHole=null;
      this._save(); this.status='Breadboard cleared.'; this.render(); return;
    }
    if (action === 'wire-routing') {
      this.routingPanelOpen = !this.routingPanelOpen;
      this.tool = 'wire';
      this.status = this.routingPanelOpen
        ? `Wire Routing open: ${this.wireRoute} · ${this.wireColor} · ${this.wireGauge}. Click two holes to place a routed jumper.`
        : 'Wire Routing panel closed.';
      this.render(); return;
    }
    if (action === 'apply-route-all') {
      this.state.wires.forEach(w => { w.route = this.wireRoute; });
      this._save();
      this.status = `Applied ${this.wireRoute} routing to all ${this.state.wires.length} jumper wire(s).`;
      this.render(); return;
    }
    if (action === 'send-3d') {
      this._sendWiresTo3D(); return;
    }
    if (action === 'undo') {
      if (this.state.wires.length) this.state.wires.pop();
      else if (this.state.components.length) this.state.components.pop();
      this._save(); this._simulate(); this.status='Removed the most recently added wire or component.'; this.render(); return;
    }
    if (action.startsWith('press:')) {
      const id = action.slice(6); const button=this.state.components.find(c=>c.id===id && c.kind==='button');
      if (!button) return;
      this._pressButton(button); return;
    }
    if (action === 'pulse') {
      const button=this.state.components.find(c=>c.kind==='button');
      if (!button) { this.status='Add a pushbutton and wire it to a logic input or counter clock before pulsing.'; this.render(); return; }
      this._pressButton(button);
    }
  }

  async _sendWiresTo3D() {
    if (!this.state.wires.length) {
      this.status = 'No breadboard jumper wires to send to 3D yet.';
      this.render(); return;
    }
    const base = window.GP3D_BASE_PATH || (window.location.pathname.endsWith('/') ? window.location.pathname.slice(0, -1) : window.location.pathname.replace(/\/index\.html$/, ''));
    const styleMap = { orthogonal: '90-Deg L-Bend', s_bend: 'S-Bend', curved: 'U-Loop', direct: 'Direct' };
    const colorMap = { red: 'Red (+)', black: 'Black (-)', yellow: 'Yellow', green: 'Green (GND)', blue: 'Blue', orange: 'Orange (HV)' };
    let sent = 0;
    for (const w of this.state.wires) {
      const a = this._hole(w.a), b = this._hole(w.b);
      if (!a || !b) continue;
      const runX = Number(((b.x - a.x) * (2.54 / 26)).toFixed(2)) || 10;
      const runY = Number(((b.y - a.y) * (2.54 / 26)).toFixed(2)) || 10;
      try {
        await fetch(`${base}/api/toolbar/execute`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            command: 'WIRE_ROUTE',
            params: {
              gauge: w.gauge || this.wireGauge || '22 AWG',
              route_style: styleMap[w.route || this.wireRoute] || '90-Deg L-Bend',
              run_x_mm: Math.abs(runX) * 4,
              run_y_mm: Math.abs(runY) * 4,
              run_z_mm: 18,
              insulation: colorMap[String(w.color || 'green').toLowerCase()] || 'Green (GND)',
              quality: 'Clean',
            },
          }),
        });
        sent++;
      } catch (_) {}
    }
    this.status = `Sent ${sent}/${this.state.wires.length} routed breadboard wire(s) to 3D Viewport via WIRE_ROUTE.`;
    this.render();
  }

  _nets() {
    const parent = new Map(this._allHoles().map(h => [h,h]));
    const find = (x) => { let p=parent.get(x); if (!p) return x; while (p!==parent.get(p)) p=parent.get(p); let cur=x; while (parent.has(cur) && parent.get(cur)!==p) { const next=parent.get(cur); parent.set(cur,p); cur=next; } return p; };
    const union = (a,b) => { if (!parent.has(a) || !parent.has(b)) return; const ra=find(a), rb=find(b); if (ra!==rb) parent.set(rb,ra); };
    for (let col=1; col<=30; col++) {
      for (const group of ['abcde','fghij']) for (let i=1;i<group.length;i++) union(`${group[0]}${col}`,`${group[i]}${col}`);
      union(`tp${col}`,`tp${col===30?1:col+1}`); union(`tn${col}`,`tn${col===30?1:col+1}`);
      union(`bp${col}`,`bp${col===30?1:col+1}`); union(`bn${col}`,`bn${col===30?1:col+1}`);
    }
    this.state.wires.forEach(w => union(w.a,w.b));
    this.state.components.filter(c=>c.kind==='button' && c.pressed).forEach(c=>union(c.pins[1],c.pins[2]));
    return { find, union };
  }

  _pressButton(button) {
    const counter=this.state.components.find(c=>c.kind==='counter' || (c.kind==='chip' && c.type==='74HC161'));
    if(counter) {
      this._pulseButton(button); this._save(); this._simulate(); this.render(); return;
    }
    button.pressed=true; this._save(); this._simulate(); this.status='Pushbutton contact closed; connected logic nets are being evaluated.'; this.render();
    setTimeout(()=>{button.pressed=false;this._save();this._simulate();this.status='Pushbutton released.';this.render();},350);
  }

  _pulseButton(button) {
    const nets=this._nets();
    const counter=this.state.components.find(c=>c.kind==='counter' || (c.kind==='chip' && c.type==='74HC161'));
    if (!counter) { this.status='No 74HC161 counter is placed.'; return; }
    const clockHole=counter.pins[2];
    const clockRoot=nets.find(clockHole);
    const plusRoot=nets.find('tp1');
    const buttonRoots=[nets.find(button.pins[1]),nets.find(button.pins[2])];
    if (!buttonRoots.includes(plusRoot) || !buttonRoots.includes(clockRoot)) {
      this.status='Clock button is not electrically connected between +5 V and the 74HC161 clock input.'; return;
    }
    const highNets=new Set([plusRoot]);
    const lowNets=new Set([nets.find('tn1')]);
    const vcc=nets.find(counter.pins[16]), gnd=nets.find(counter.pins[8]);
    const controls=[1,7,9,10].map(p=>nets.find(counter.pins[p]));
    if (vcc!==plusRoot || !lowNets.has(gnd) || controls.some(root=>root!==plusRoot)) {
      this.status='Counter did not advance: check VCC, GND, CLR, ENP, LOAD and ENT connections.'; return;
    }
    this.state.counter=(Number(this.state.counter||0)+1)&15;
    this.status=`Clock rising edge accepted. Counter = ${this.state.counter}.`;
  }

  _simulate() {
    const nets=this._nets();
    const high=new Set([nets.find('tp1')]);
    const low=new Set([nets.find('tn1')]);
    const chips=this.state.components.filter(c=>c.kind==='chip');
    const counter=this.state.components.find(c=>c.kind==='counter' || (c.kind==='chip' && c.type==='74HC161'));
    if (counter && nets.find(counter.pins[16])===nets.find('tp1') && nets.find(counter.pins[8])===nets.find('tn1')) {
      [14,13,12,11].forEach((pin,bit)=>{ const root=nets.find(counter.pins[pin]); if ((this.state.counter>>bit)&1) high.add(root); else low.add(root); });
    }
    const gateMap={
      '74HC08': {fn:'and', gates:[[1,2,3],[4,5,6],[9,10,8],[12,13,11]]},
      '74HC00': {fn:'nand',gates:[[1,2,3],[4,5,6],[9,10,8],[12,13,11]]},
      '74HC32': {fn:'or',gates:[[1,2,3],[4,5,6],[9,10,8],[12,13,11]]},
      '74HC86': {fn:'xor',gates:[[1,2,3],[4,5,6],[9,10,8],[12,13,11]]},
      '74HC02': {fn:'nor',gates:[[2,3,1],[5,6,4],[8,9,10],[11,12,13]]},
      '74HC04': {fn:'not',gates:[[1,2],[3,4],[5,6],[9,8],[11,10],[13,12]]},
    };
    const value=(root)=>high.has(root)?true:(low.has(root)?false:undefined);
    for(let pass=0;pass<8;pass++){
      let changed=false;
      for(const chip of chips){
        const spec=gateMap[chip.type]; if(!spec) continue;
        if(nets.find(chip.pins[14])!==nets.find('tp1') || nets.find(chip.pins[7])!==nets.find('tn1')) continue;
        for(const gate of spec.gates){
          const [a,b,out]=gate; const av=value(nets.find(chip.pins[a]));
          const bv=spec.fn==='not'?undefined:value(nets.find(chip.pins[b]));
          if(av===undefined || (spec.fn!=='not' && bv===undefined)) continue;
          let result;
          if(spec.fn==='and') result=av&&bv; else if(spec.fn==='nand') result=!(av&&bv);
          else if(spec.fn==='or') result=av||bv; else if(spec.fn==='nor') result=!(av||bv);
          else if(spec.fn==='xor') result=av!==bv; else result=!av;
          const root=nets.find(chip.pins[out]);
          if(result && !high.has(root)){high.add(root);changed=true;}
          if(!result && !low.has(root)){low.add(root);changed=true;}
        }
      }
      if(!changed) break;
    }
    this.state.components.filter(c=>c.kind==='led').forEach(c=>{
      c.ledOn=value(nets.find(c.pins[1]))===true && value(nets.find(c.pins[2]))===false;
    });
    const lcd=this.state.components.find(c=>c.kind==='lcd');
    if(lcd){
      const powered=value(nets.find(lcd.pins.VCC))===true && value(nets.find(lcd.pins.GND))===false;
      const bits=['D0','D1','D2','D3'].map(p=>value(nets.find(lcd.pins[p])));
      lcd.displayValue=powered && bits.every(v=>v!==undefined) ? bits.reduce((sum,v,i)=>sum+(v?1<<i:0),0) : null;
    }
    return {nets,high,low};
  }

  _svg() {
    const p=(x,y)=>`${x},${y}`;
    const wires=this.state.wires.map((w,idx)=>{
      const a=this._hole(w.a),b=this._hole(w.b);if(!a||!b)return'';
      const route=w.route||this.wireRoute||'orthogonal';
      const lane=((idx%5)-2)*5;
      const midX=(a.x+b.x)/2+lane, midY=(a.y+b.y)/2+lane;
      let d='';
      if(route==='direct'){d=`M ${p(a.x,a.y)} L ${p(b.x,b.y)}`;}
      else if(route==='orthogonal'){d=`M ${p(a.x,a.y)} L ${midX},${a.y} L ${midX},${b.y} L ${p(b.x,b.y)}`;}
      else if(route==='s_bend'){d=`M ${p(a.x,a.y)} C ${a.x} ${midY-18}, ${b.x} ${midY+18}, ${p(b.x,b.y)}`;}
      else{d=`M ${p(a.x,a.y)} C ${a.x} ${midY-12}, ${b.x} ${midY+12}, ${p(b.x,b.y)}`;}
      const label=`${w.gauge||'22 AWG'} ${w.color||'green'} ${route} jumper from ${w.a} to ${w.b}`;
      const dash=(String(w.color||'').toLowerCase()==='black')?' stroke-dasharray="6 3"':'';
      return `<g role="img" aria-label="${this._esc(label)}"><title>${this._esc(label)}</title><path d="${d}" fill="none" stroke="#0f172a" stroke-width="6.5" stroke-linecap="round" stroke-linejoin="round" opacity=".55"/><path d="${d}" fill="none" stroke="${this._esc(w.color||'green')}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"${dash} opacity=".95"/></g>`;
    }).join('');
    const parts=this.state.components.map(c=>{
      if(c.kind==='chip'||c.kind==='counter'){
        const half=Object.keys(c.pins).length/2;const x1=this._hole(c.pins[1])?.x||0;const x2=this._hole(c.pins[half])?.x||0;
        return `<rect x="${Math.min(x1,x2)-10}" y="232" width="${Math.abs(x2-x1)+20}" height="35" rx="5" fill="#1f2937" stroke="#9ca3af" stroke-width="2"/><text x="${(x1+x2)/2}" y="254" text-anchor="middle" fill="#f8fafc" font-size="10">${this._esc(c.type)}</text>`;
      }
      if(c.kind==='lcd') return '';
      const a=this._hole(c.pins[1]),b=this._hole(c.pins[2]);if(!a||!b)return'';
      if(c.kind==='led')return `<path d="M ${p(a.x,a.y)} L ${p(b.x,b.y)}" stroke="#cbd5e1" stroke-width="3"/><circle cx="${(a.x+b.x)/2}" cy="${(a.y+b.y)/2}" r="9" fill="${c.ledOn?'#fde047':'#334155'}" stroke="${c.ledOn?'#facc15':'#94a3b8'}" stroke-width="2"/>`;
      if(c.kind==='resistor')return `<path d="M ${p(a.x,a.y)} L ${a.x+7} ${a.y-5} L ${a.x+15} ${a.y+5} L ${a.x+23} ${a.y-5} L ${a.x+31} ${a.y+5} L ${a.x+39} ${a.y-5} L ${p(b.x,b.y)}" fill="none" stroke="#f59e0b" stroke-width="4"/>`;
      if(c.kind==='button')return `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="#e2e8f0" stroke-width="3"/><rect x="${(a.x+b.x)/2-10}" y="${(a.y+b.y)/2-9}" width="20" height="18" rx="4" fill="${c.pressed?'#16a34a':'#475569'}" stroke="#cbd5e1"/>`;
      return '';
    }).join('');
    let holes='';
    for(let col=1;col<=30;col++){
      const x=66+(col-1)*26;
      for(const row of 'abcdefghij'){
        const h=this._hole(`${row}${col}`);holes+=`<circle data-bb-hole="${row}${col}" tabindex="0" role="button" aria-label="Hole ${row}${col}${this.pendingHole===`${row}${col}`?' (selected)':''}" cx="${h.x}" cy="${h.y}" r="5.5" fill="${this.pendingHole===`${row}${col}`?'#facc15':'#d1d5db'}" stroke="#475569" stroke-width="1"/>`;
      }
      for(const id of [`tp${col}`,`tn${col}`,`bp${col}`,`bn${col}`]){
        const h=this._hole(id);holes+=`<circle data-bb-hole="${id}" cx="${h.x}" cy="${h.y}" r="4.5" fill="${id.endsWith('p')?'#ef4444':'#64748b'}" stroke="#0f172a" stroke-width="1"/>`;
      }
      if(col===1||col%5===0) holes+=`<text x="${x}" y="122" text-anchor="middle" fill="#64748b" font-size="9">${col}</text>`;
    }
    return `<svg class="bb-board" viewBox="0 0 860 465" role="img" aria-label="Interactive solderless breadboard. Click holes to connect wires and place parts.">
      <rect x="14" y="28" width="832" height="420" rx="18" fill="#e8e5d9" stroke="#a8a29e" stroke-width="3"/>
      <rect x="35" y="45" width="790" height="72" rx="8" fill="#dedbd0"/><rect x="35" y="128" width="790" height="107" rx="7" fill="#f5f3eb"/>
      <rect x="35" y="254" width="790" height="112" rx="7" fill="#f5f3eb"/><rect x="35" y="380" width="790" height="52" rx="7" fill="#dedbd0"/>
      <rect x="35" y="238" width="790" height="12" rx="5" fill="#c2beb2"/>
      <text x="42" y="63" fill="#dc2626" font-size="11" font-weight="bold">+ POWER</text><text x="42" y="91" fill="#475569" font-size="11" font-weight="bold">− GND</text>
      <text x="42" y="394" fill="#dc2626" font-size="11" font-weight="bold">+ POWER</text><text x="42" y="421" fill="#475569" font-size="11" font-weight="bold">− GND</text>
      <text x="42" y="136" fill="#64748b" font-size="9">A–E TERMINAL STRIP</text><text x="42" y="263" fill="#64748b" font-size="9">F–J TERMINAL STRIP</text>
      ${wires}${parts}${holes}</svg>`;
  }

  render() {
    if(!this.root) return;
    this._simulate();
    const lcd=this.state.components.find(c=>c.kind==='lcd');
    const leds=this.state.components.filter(c=>c.kind==='led');
    const chipOptions=['74HC00','74HC02','74HC04','74HC08','74HC32','74HC86','74HC161','NE555'];
    this.root.innerHTML=`
      <style>
        .bb-shell{display:grid;grid-template-columns:minmax(0,1fr) 220px;gap:10px;align-items:start}
        .bb-board-wrap{min-width:0;background:#111827;border:1px solid #475569;border-radius:9px;padding:6px;overflow:auto}
        .bb-board{width:100%;min-width:650px;height:auto;display:block}.bb-board [data-bb-hole]{cursor:crosshair}.bb-board [data-bb-hole]:hover{stroke:#facc15;stroke-width:3}
        .bb-tools{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:8px}.bb-tools button,.bb-side button{background:#263445;color:#e5edf5;border:1px solid #536579;border-radius:5px;padding:6px 8px;font-size:10px;cursor:pointer}.bb-tools button.active{background:#075985;border-color:#38bdf8}
        .bb-side{display:flex;flex-direction:column;gap:8px}.bb-lcd{background:#c7d7b3;color:#17251b;border:5px solid #334155;border-radius:8px;padding:10px;font-family:ui-monospace,monospace;min-height:88px}.bb-lcd strong{display:block;font-size:22px;letter-spacing:2px;margin-top:8px}.bb-list{display:flex;flex-direction:column;gap:5px}.bb-part{font-size:10px;padding:6px;border:1px solid var(--border-panel);border-radius:5px;display:flex;justify-content:space-between;gap:5px}.bb-part button{padding:3px 6px}.bb-status{font-size:10px;color:var(--text-muted);line-height:1.5}.bb-note{font-size:10px;line-height:1.4;color:var(--text-muted);padding:7px;border-left:3px solid #d97706;background:rgba(217,119,6,.08)}
        @media(max-width:950px){.bb-shell{grid-template-columns:1fr}.bb-side{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}}
      </style>
      <div class="bb-tools">
        <button data-bb-tool="wire" class="${this.tool==='wire'?'active':''}">Jumper wire</button>
        <button data-bb-action="wire-routing" class="${this.routingPanelOpen?'active':''}" title="Configure jumper route style, color, gauge & 3D export">Wire Routing</button>
        <button data-bb-tool="led" class="${this.tool==='led'?'active':''}">LED</button>
        <button data-bb-tool="resistor" class="${this.tool==='resistor'?'active':''}">Resistor</button>
        <button data-bb-tool="button" class="${this.tool==='button'?'active':''}">Pushbutton</button>
        <select data-bb-chip-select aria-label="Logic IC" style="background:#263445;color:#fff;border:1px solid #536579;border-radius:5px;padding:5px;font-size:10px"><option value="">Choose IC…</option>${chipOptions.map(x=>`<option value="${x}">${x}</option>`).join('')}</select>
        <button data-bb-action="demo">Load counter + LCD demo</button>
        <button data-bb-action="pulse">Pulse clock</button>
        <button data-bb-action="undo">Undo</button>
        <button data-bb-action="clear">Clear</button>
      </div>
      ${this.routingPanelOpen ? `<div class="bb-tools" role="region" aria-label="Breadboard Wire Routing Controls" style="padding:6px 8px;border:1px solid #38bdf8;border-radius:7px;background:rgba(14,165,233,0.08);align-items:center;">
        <label style="font-size:10px;color:#7dd3fc;">Route:
          <select data-bb-wire-route style="background:#1e293b;color:#fff;border:1px solid #38bdf8;border-radius:4px;padding:3px 5px;font-size:10px;margin-left:3px;">
            ${[['orthogonal','Orthogonal (90°)'],['s_bend','S-Bend'],['curved','Curved'],['direct','Direct']].map(([v,l])=>`<option value="${v}" ${this.wireRoute===v?'selected':''}>${l}</option>`).join('')}
          </select>
        </label>
        <label style="font-size:10px;color:#7dd3fc;">Color:
          <select data-bb-wire-color style="background:#1e293b;color:#fff;border:1px solid #38bdf8;border-radius:4px;padding:3px 5px;font-size:10px;margin-left:3px;">
            ${[['green','Green (GND)'],['red','Red (+)'],['black','Black (-)'],['yellow','Yellow'],['blue','Blue'],['orange','Orange (HV)']].map(([v,l])=>`<option value="${v}" ${this.wireColor===v?'selected':''}>${l}</option>`).join('')}
          </select>
        </label>
        <label style="font-size:10px;color:#7dd3fc;">Gauge:
          <select data-bb-wire-gauge style="background:#1e293b;color:#fff;border:1px solid #38bdf8;border-radius:4px;padding:3px 5px;font-size:10px;margin-left:3px;">
            ${['24 AWG','22 AWG','20 AWG','18 AWG','16 AWG','14 AWG','12 AWG'].map(g=>`<option value="${g}" ${this.wireGauge===g?'selected':''}>${g}</option>`).join('')}
          </select>
        </label>
        <button data-bb-action="apply-route-all">Apply route to all</button>
        <button data-bb-action="send-3d" style="background:#0284c7;border-color:#38bdf8;color:#fff;">Send to 3D</button>
      </div>` : ''}
      <div class="bb-shell"><div class="bb-board-wrap">${this._svg()}</div>
        <div class="bb-side">
          <div class="bb-lcd"><span>SIMULATED INTEGER DISPLAY · 4-BIT</span><strong>${lcd?.displayValue==null?'----':String(lcd.displayValue).padStart(4,'0')}</strong><small>${lcd?.displayValue==null?'BUS FLOATING / UNPOWERED':'D0–D3 CONNECTED'}</small></div>
          <div class="bb-list"><b style="font-size:10px">Placed components</b>${this.state.components.length?this.state.components.map(c=>`<div class="bb-part"><span>${this._esc(c.type||c.kind.toUpperCase())}${c.kind==='led'?(c.ledOn?' · ON':' · OFF'):''}</span>${c.kind==='button'?`<button data-bb-action="press:${c.id}">Pulse</button>`:''}</div>`).join(''):'<span class="bb-status">No parts placed yet.</span>'}</div>
          <div class="bb-status" role="status" aria-live="polite">${this._esc(this.status)}</div>
          <div class="bb-note">The board models terminal-strip continuity, jumper connections, pushbutton contacts, supported 74HC gate truth tables, LED state and a 74HC161 counter demo. This is a digital prototyping model, not timing-accurate analog/SPICE simulation.</div>
        </div>
      </div>`;
    const select=this.root.querySelector('[data-bb-chip-select]');
    select?.addEventListener('change',()=>{if(select.value){this.tool=`chip:${select.value}`;this.pendingHole=null;this.status=`Place ${select.value} on rows E/F.`;this.render();}});
    this.root.querySelector('[data-bb-wire-route]')?.addEventListener('change',(e)=>{this.wireRoute=e.target.value;this.status=`Wire route set to ${this.wireRoute}.`;this.render();});
    this.root.querySelector('[data-bb-wire-color]')?.addEventListener('change',(e)=>{this.wireColor=e.target.value;this.status=`Wire color set to ${this.wireColor}.`;this.render();});
    this.root.querySelector('[data-bb-wire-gauge]')?.addEventListener('change',(e)=>{this.wireGauge=e.target.value;this.status=`Wire gauge set to ${this.wireGauge}.`;this.render();});
    this.root.querySelectorAll('[data-bb-hole]').forEach(el=>{
      el.addEventListener('keydown',(e)=>{
        if(e.key==='Enter'||e.key===' '){e.preventDefault();this._handleHole(el.dataset.bbHole);}
        else if(e.key==='Escape'){this.pendingHole=null;this.status='Selection cancelled.';this.render();}
      });
    });
  }
}
