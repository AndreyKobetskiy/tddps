"use strict";
// Front elevations in one coordinate system. Each sensor owns a hit area.
const equipmentView = (() => {
  const dark = "#294854", steel = "url(#steel)", green = "url(#enamel)", gold = "#ffb352";
  const rect = (x,y,w,h,c=steel,r=5) =>
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${c}"/>`;
  const disk = (x,y,r,c=steel) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`;
  const line = (d,c=dark,w=3) => `<path d="${d}" stroke="${c}" stroke-width="${w}" fill="none"/>`;
  const repeat = (n,fn) => Array.from({length:n},(_,i)=>fn(i)).join("");
  const vent = (x,y,n,w) => repeat(n,i=>line(`M${x} ${y+i*9}h${w}`));
  const wheel = (x,y,r) => disk(x,y,r,dark)+disk(x,y,r-6)+disk(x,y,r*.6,green)+disk(x,y,r*.22,gold);
  const fan = (x,y,r) => disk(x,y,r,steel)+disk(x,y,r-6,dark)+
    `<g transform="translate(${x} ${y}) scale(${r/70})">`+
    repeat(6,i=>`<path transform="rotate(${60*i})" fill="#b8d6d8" d="M0 0 Q-44 -52 0 -59 Q30 -62 0 0"/>`)+disk(0,0,12,gold)+"</g>";
  const motor = (x,y) => rect(x+18,y+83,158,35,dark)+rect(x-10,y+14,210,75)+
    rect(x,y,185,103,green,17)+rect(x+52,y-28,79,30)+
    repeat(11,i=>line(`M${x+16+15*i} ${y+12}v79`,"#bcdfdb",4));
  const panel = (x,y) => rect(x,y,90,120)+rect(x+10,y+10,70,41,dark)+
    line(`M${x+16} ${y+32}h12l6 -13 9 22 7 -9h13`,"#7ce3c9",2)+
    repeat(3,i=>disk(x+20+i*24,y+70,7,[green,gold,"#e27352"][i]))+vent(x+15,y+93,2,60);
  const pipe = d => line(d,dark,30)+line(d,"#92afb7",24)+line(d,"#dce9e9",6);
  const art = {
    lathe: rect(85,251,150,78,green)+rect(476,251,130,78,green)+rect(62,216,576,53)+
      rect(65,70,178,153,green)+panel(79,83)+vent(187,94,7,35)+
      rect(240,96,45,96)+rect(281,111,23,67,dark)+rect(303,130,222,29)+
      rect(494,86,123,133,green)+wheel(560,152,39)+rect(353,192,109,68,dark)+
      rect(366,167,84,30)+rect(373,153,33,18,gold)+wheel(405,238,25)+
      line("M236 280h237","gray",8)+rect(103,273,112,43,dark)+vent(114,281,4,90),
    pump: pipe("M47 195H245V68H360")+rect(224,49,44,44)+rect(345,37,19,62)+
      rect(72,164,16,62)+rect(198,240,100,84,green)+rect(276,177,204,36)+
      motor(435,143)+rect(430,262,210,61,steel)+disk(240,194,100,green)+
      fan(240,194,74)+repeat(8,i=>disk(240+87*Math.cos(i*.785),194+87*Math.sin(i*.785),5)),
    compressor: rect(123,282,53,50,dark)+rect(530,282,53,50,dark)+
      rect(67,188,567,127,green,63)+rect(103,170,488,24)+motor(128,62)+
      pipe("M515 90H610V232")+rect(380,100,166,68,dark)+
      repeat(2,i=>rect(383+i*84,49,73,82)+vent(390+i*84,59,7,58))+
      wheel(461,140,41)+disk(356,250,46)+disk(356,250,36,"#fff")+
      line("M356 250l18 -21","#cc6331",5)+disk(356,250,5,dark)+rect(151,239,105,22,steel),
    furnace: rect(390,30,75,102)+rect(381,22,93,19,dark)+rect(110,90,478,236,green)+
      rect(136,110,290,197)+rect(154,125,254,168,dark)+rect(175,143,210,131,"#ad4a26")+
      repeat(5,i=>line(`M190 ${157+i*25}h178`,"#ffbf51",10))+rect(404,170,16,66,dark)+
      panel(463,109)+fan(506,275,40)+rect(124,324,60,10,dark)+rect(518,324,60,10,dark),
    conveyor: repeat(3,i=>rect(96+i*221,200,35,126)+rect(82+i*221,313,63,16,dark))+
      line("M112 310L323 216L555 310",dark,12)+rect(45,124,610,111,dark,55)+
      rect(54,134,592,91,steel,45)+repeat(8,i=>wheel(98+i*72,180,33))+
      repeat(3,i=>rect(190+i*112,48,96,76,"#d99c55")+rect(228+i*112,48,18,76,"#ffe0a9",1))+
      rect(454,253,168,63,green)+vent(467,266,5,69)+wheel(581,279,39),
    chiller: rect(107,61,478,256,steel)+rect(125,77,441,140,green)+
      repeat(3,i=>fan(201+i*144,147,63))+rect(124,231,300,64,dark)+
      repeat(5,i=>line(`M141 ${243+i*10}h264`,"#a3cecd",4))+
      rect(440,232,126,62,green)+vent(457,246,5,89)+
      pipe("M107 114H47V63")+pipe("M107 257H47V305")+pipe("M585 237H649V160")
  };
  // Sensor IDs are bound explicitly, independently of catalog ordering.
  const zones = {
    lathe: "speed_rpm 272 118;load_pct 369 143;motor_temp_c 198 118;current_a 99 157;voltage_v 143 105;power_kw 145 189;case_temp_c 150 293;vibration_x_mm_s 264 181;vibration_y_mm_s 405 237;vibration_z_mm_s 561 149",
    pump: "flow_l_min 70 194;outlet_pressure_bar 339 67;motor_temp_c 480 174;inlet_pressure_bar 151 195;impeller_speed_rpm 237 188;power_kw 571 202;fluid_temp_c 237 261;vibration_mm_s 361 192",
    compressor: "discharge_pressure_bar 357 251;airflow_m3_min 610 132;discharge_temp_c 511 78;intake_temp_c 405 73;shaft_speed_rpm 458 143;oil_pressure_bar 420 191;power_kw 202 107;vibration_mm_s 280 154;dew_point_c 173 253",
    furnace: "chamber_temp_c 283 192;heater_power_kw 198 247;exhaust_temp_c 426 53;wall_temp_c 144 152;fan_speed_rpm 507 276;airflow_m3_min 538 155;oxygen_pct 337 257;door_surface_temp_c 409 196",
    conveyor: "belt_speed_m_s 162 136;payload_kg 350 87;drive_temp_c 497 285;belt_tension_n 94 179;drive_torque_nm 581 278;drive_power_kw 560 220;roller_vibration_mm_s 315 185;tracking_offset_mm 476 135;throughput_kg_min 612 161",
    chiller: "supply_temp_c 53 94;return_temp_c 56 260;coolant_flow_l_min 642 208;evaporator_pressure_bar 201 263;condenser_pressure_bar 487 146;fan_speed_rpm 199 145;cooling_capacity_kw 333 263;power_kw 499 265"
  };
  // Component outlines shared by multiple sensors. Highest severity wins.
  const components = {
    lathe: [[65,70,178,153],[240,96,63,96],[303,129,190,34],[353,167,109,96],[494,86,123,133],[85,269,150,59]],
    pump: [[42,175,98,40],[280,40,82,56],[138,161,49,66],[189,139,101,91],[195,233,92,63],[314,167,100,58],[426,135,209,119]],
    compressor: [[306,202,100,99],[575,84,69,152],[467,47,74,85],[379,47,78,85],[422,101,82,76],[366,175,118,30],[124,56,202,112],[128,221,144,66]],
    furnace: [[238,133,112,89],[169,137,59,143],[387,20,85,75],[124,107,39,191],[462,231,91,90],[461,106,94,120],[288,228,98,51],[393,156,37,86]],
    conveyor: [[125,119,98,38],[302,46,96,78],[448,248,108,73],[58,141,76,76],[540,244,81,79],[509,202,110,34],[278,145,75,74],[414,117,111,39],[574,129,76,70]],
    chiller: [[27,46,86,85],[28,236,83,76],[583,147,85,108],[124,228,147,72],[419,80,134,134],[134,80,134,134],[274,228,149,72],[437,227,131,72]]
  };
  const tip = document.querySelector("#sensor-tip"), list = document.querySelector("#sensors");
  const sensors = new Map();
  let hover, origin, selected;
  const fmt = n => n.toLocaleString("ru-RU",{maximumFractionDigits:3});
  const states = ["Нет данных","Норма","Сигнал детектора","Признак диагноза"];
  function hide() { hover = null; tip.hidden = true; }
  function show(sensor, element) {
    hover = sensor;
    origin = element;
    describe();
  }
  function describe() {
    const {field, samples, point, status} = hover;
    const lines = [field.name, states[status]];
    if (samples.length) {
      const values = samples.map(s=>s.v);
      const last = samples.at(-1);
      lines.push(`${fmt(last.v)} ${field.unit} · медиана датчиков`,
        `За ${fmt((last.t-samples[0].t)/1000)} с · ${values.length} точек`,
        `Мин. ${fmt(Math.min(...values))}   Сред. ${fmt(values.reduce((a,b)=>a+b,0)/values.length)}   Макс. ${fmt(Math.max(...values))}`);
      for (const [id,v] of Object.entries(point.readings))
        if (Number.isFinite(v)) lines.push(`Наблюдатель №${id}    ${fmt(v)} ${field.unit}`);
      if (status===3) lines.push(point.diagnosis.title);
      if (point.predictions?.length)
        lines.push([...new Set(point.predictions.map(e=>ruleNames[e.method] || e.method))].join(", "));
    }
    tip.textContent = lines.join("\n");
    tip.hidden = false;
    const box = origin.getBoundingClientRect();
    tip.style.left = Math.max(6,Math.min(innerWidth-tip.offsetWidth-8,box.left))+"px";
    tip.style.top = Math.max(6,box.bottom+tip.offsetHeight+12 < innerHeight ?
      box.bottom+8 : box.top-tip.offsetHeight-8)+"px";
  }
  function paint(s,status) {
    s.status = status;
    for (const el of [s.node,s.row]) {
      el.dataset.status = status;
      el.setAttribute("aria-label",s.field.name+" · "+states[status]);
      el.setAttribute("aria-pressed",String(selected===s.field.id));
    }
    s.out.textContent = status ? fmt(s.samples.at(-1).v)+" "+s.field.unit : "—";
  }
  function select(id) {
    selected = id;
    for (const s of sensors.values()) paint(s,s.status);
  }
  function mount(machine, choose) {
    hide(); sensors.clear(); list.replaceChildren();
    document.querySelector("#machine-title").textContent = machine.name;
    const svg = document.querySelector("#illustration");
    svg.innerHTML = `<svg viewBox="0 0 700 365" aria-label="Схема оборудования">
      <defs><linearGradient id="steel" x2="0" y2="1"><stop stop-color="#ebf3f4"/><stop offset=".5" stop-color="#b3cbd0"/><stop offset="1" stop-color="#799ba4"/></linearGradient>
      <linearGradient id="enamel" x2="0" y2="1"><stop stop-color="#4cb6a8"/><stop offset="1" stop-color="#137676"/></linearGradient></defs>
      <g stroke="#284856" stroke-width="2" stroke-linejoin="round">
      ${rect(55,326,590,12,dark)}${art[machine.kind] || ""}</g></svg>`;
    const outlines = (components[machine.kind] || []).map(bounds => {
      const box = document.createElementNS("http://www.w3.org/2000/svg","rect");
      ["x","y","width","height"].forEach((key,i)=>box.setAttribute(key,bounds[i]));
      box.setAttribute("rx",10);
      box.setAttribute("class","component");
      svg.firstElementChild.append(box);
      return {bounds,box};
    });
    let n=0;
    for (const entry of (zones[machine.kind] || "").split(";")) {
      const [id,x,y] = entry.split(" ");
      const field = machine.fields.find(f=>f.id===id);
      if (!field) continue;
      const node = document.createElementNS("http://www.w3.org/2000/svg","g");
      node.setAttribute("transform",`translate(${x} ${y})`);
      node.setAttribute("role","button"); node.setAttribute("tabindex","0");
      node.innerHTML = `<circle r="25"/><circle r="16"/><text y="5">${++n}</text>`;
      svg.firstElementChild.append(node);
      const row = document.createElement("button");
      const out = document.createElement("strong");
      const index = document.createElement("b");
      index.textContent = n;
      row.append(index,field.name,out); list.append(row);
      const component = outlines.find(({bounds:[a,b,w,h]})=>x>=a && x<=a+w && y>=b && y<=b+h);
      const sensor = {field,node,row,out,component,samples:[],status:0};
      sensors.set(id,sensor);
      for (const el of [node,row]) {
        el.dataset.field = id;
        el.onmouseenter = el.onfocus = () => show(sensor,el);
        el.onmouseleave = el.onblur = hide;
        el.onclick = () => { choose(id); show(sensor,el); };
        el.onkeydown = e => {
          if (e.key==="Escape") hide();
          if (el===node && ["Enter"," "].includes(e.key)) {e.preventDefault(); el.onclick();}
        };
      }
    }
    pumpView.mount(machine.kind, sensors, choose, show, hide);
    select(fieldSelect.value);
  }
  function update(id,point) {
    const s = sensors.get(id);
    if (!s) return;
    const values = Object.values(point.readings).filter(Number.isFinite).sort((a,b)=>a-b);
    if (!values.length) {s.samples=[]; paint(s,0); return;}
    const i = Math.floor(values.length/2);
    const v = (values[i]+values[(values.length-1)>>1])/2;
    if (s.point?.t >= point.t) s.samples = [];
    s.point = point; s.seen = Date.now();
    s.samples.push({t:point.t,v});
    while (s.samples[0].t <= point.t-60000 || s.samples.length>600) s.samples.shift();
    const evidence = point.diagnosis?.evidence?.some(code=>code.slice(1)===id);
    const alarm = point.predictions?.length || point.events.some(e=>e.pred);
    s.status = evidence ? 3 : alarm ? 2 : 1;
    s.dirty = true;
  }
  if (tip && list) {
    setInterval(()=>{
      for (const s of sensors.values()) {
        if (s.status && Date.now()-s.seen>4000) {s.samples=[]; paint(s,0);}
        if (s.dirty) { paint(s,s.status); s.dirty=false; }
      }
      const severity = new Map();
      for (const s of sensors.values()) {
        if (s.component) severity.set(s.component,Math.max(severity.get(s.component)||0,s.status));
      }
      for (const [part,level] of severity) part.box.dataset.status = level;
      pumpView.refresh(selected);
      if (hover) describe();
    },150);
    window.addEventListener("scroll",hide,true);
  }
  function miniature(kind) {
    // Use flat fills so the overview does not depend on the selected SVG's IDs.
    return `<svg viewBox="0 0 700 365" aria-hidden="true"><g stroke="#284856" stroke-width="3">
      ${rect(55,326,590,12,dark)}${art[kind] || ""}</g></svg>`
      .replaceAll(steel,"#b6cdd1").replaceAll(green,"#329688");
  }
  return {mount,update,select,miniature};
})();
