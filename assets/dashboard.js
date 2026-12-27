// ============================================================
// CONFIG
// ============================================================
"use strict";
const esc = v => String(v ?? "—").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
const GROWTH_STAGES = ["Germination","Seedling","Tillering","Stem extension","Booting","Heading","Ripening"];

// ============================================================
// 4-PHASE CROP GROWTH MODEL (mirrors crop_phase_model.py)
// ============================================================
const GDD_BASE_TEMP = 4.5;
const CROP_PHASES = [
  { phase: 1, name: "Germination & Emergence", min: 0,    max: 150 },
  { phase: 2, name: "Vegetative Growth",        min: 150,  max: 600 },
  { phase: 3, name: "Reproductive Growth",      min: 600,  max: 1000 },
  { phase: 4, name: "Grain Filling & Maturation", min: 1000, max: 1600 },
];

function classifyCropPhase(cumulativeGdd) {
  for (const p of CROP_PHASES) {
    if (cumulativeGdd >= p.min && cumulativeGdd < p.max) {
      const span = p.max - p.min;
      const progress = Math.round(((cumulativeGdd - p.min) / span) * 1000) / 10;
      return { ...p, progress, gddToNext: Math.round((p.max - cumulativeGdd) * 10) / 10 };
    }
  }
  const last = CROP_PHASES[CROP_PHASES.length - 1];
  return { ...last, name: last.name + " (mature)", progress: 100, gddToNext: 0 };
}

function updatePhaseModel() {
  const days = parseFloat(document.getElementById('s_days').value);
  const avgTemp = parseFloat(document.getElementById('s_avgtemp').value);
  document.getElementById('v_days').textContent = days;
  document.getElementById('v_avgtemp').textContent = `${avgTemp}°C`;

  const gdd = Math.round(days * Math.max(0, avgTemp - GDD_BASE_TEMP) * 10) / 10;
  const result = classifyCropPhase(gdd);

  document.getElementById('phaseGddVal').textContent = gdd;
  document.getElementById('phaseCurrentLabel').textContent = `Phase ${result.phase} — ${result.name}`;
  document.getElementById('phaseNextLabel').textContent =
    result.gddToNext > 0 ? `${result.gddToNext} GDD to next phase` : 'Fully matured';

  const track = document.getElementById('phaseTrack');
  track.innerHTML = CROP_PHASES.map(p => {
    let cls = '';
    let fillPct = 0;
    if (gdd >= p.max) { cls = 'done'; fillPct = 100; }
    else if (gdd >= p.min) { cls = 'current'; fillPct = Math.round(((gdd - p.min) / (p.max - p.min)) * 100); }
    return `
      <div class="phase-block ${cls}">
        <div class="pnum">PHASE ${p.phase}</div>
        <div class="pname">${p.name}</div>
        <div class="pbar-track"><div class="pbar-fill" style="width:${fillPct}%"></div></div>
        <div class="prange">${p.min}\u2013${p.max} GDD</div>
      </div>
    `;
  }).join('');
  renderPhasePlant(result);
}

// ============================================================
// DIGITAL TWIN SCORING MODEL
// (mirrors digital_twin_model.py exactly, so the simulator matches
// the real cloud-side model)
// ============================================================
function scoreRange(value, lowOk, highOk, lowFail, highFail) {
  if (value >= lowOk && value <= highOk) return 100;
  if (value < lowOk) {
    if (value <= lowFail) return 0;
    return Math.round(((value - lowFail) / (lowOk - lowFail)) * 1000) / 10;
  } else {
    if (value >= highFail) return 0;
    return Math.round(((highFail - value) / (highFail - highOk)) * 1000) / 10;
  }
}
const scoreMoisture = v => scoreRange(v, 30, 50, 15, 65);
const scorePh = v => scoreRange(v, 6.0, 7.0, 5.0, 8.0);
const scoreNpk = (n,p,k) => Math.round(((scoreRange(n,40,70,15,90) + scoreRange(p,20,40,8,55) + scoreRange(k,150,220,90,260)) / 3) * 10) / 10;
const scoreTemp = v => scoreRange(v, 15, 25, 5, 38);
const scoreHumidity = v => scoreRange(v, 40, 70, 20, 90);
const scoreSolar = v => scoreRange(v, 400, 900, 100, 1000);

const WEIGHTS = { moisture: 0.25, npk: 0.25, temperature: 0.20, humidity: 0.15, solar: 0.15 };

function classifyHealth(score) {
  if (score >= 80) return "Healthy";
  if (score >= 60) return "Moderate stress";
  if (score >= 40) return "Stressed";
  return "Critical";
}

function computeFlags(r) {
  const flags = [];
  if (r.moisture < 25) flags.push("Drought stress: soil moisture critically low");
  else if (r.moisture > 55) flags.push("Waterlogging risk: soil moisture too high");

  if (r.ph < 5.8) flags.push("Soil too acidic for optimal wheat growth");
  else if (r.ph > 7.3) flags.push("Soil too alkaline for optimal wheat growth");

  if (r.n < 30) flags.push("Nitrogen deficiency detected");
  if (r.p < 15) flags.push("Phosphorus deficiency detected");
  if (r.k < 120) flags.push("Potassium deficiency detected");

  if (r.temp > 32 && ["Booting","Heading","Ripening"].includes(r.stage)) {
    flags.push(`Heat stress risk during ${r.stage} – may affect grain fill`);
  } else if (r.temp > 34) flags.push("General heat stress risk");
  else if (r.temp < 10) flags.push("Cold stress risk");

  if (r.hum > 75) flags.push("High humidity – elevated fungal disease risk");
  if (r.solar < 150) flags.push("Low sunlight – reduced photosynthesis expected");

  if (flags.length === 0) flags.push("No stress conditions detected – field healthy");
  return flags;
}

function computeScore(r) {
  const sub = {
    moisture: scoreMoisture(r.moisture),
    npk: scoreNpk(r.n, r.p, r.k),
    temperature: scoreTemp(r.temp),
    humidity: scoreHumidity(r.hum),
    solar: scoreSolar(r.solar),
  };
  const overall = Object.keys(sub).reduce((sum,k) => sum + sub[k]*WEIGHTS[k], 0);
  return Math.round(overall * 10) / 10;
}

// ============================================================
// PLANT VISUALIZATION (height reference + growth/wilt state)
// ============================================================
const STAGE_HEIGHT_CM = {
  "Germination": 3,
  "Seedling": 12,
  "Tillering": 22,
  "Stem extension": 45,
  "Booting": 70,
  "Heading": 85,
  "Ripening": 90,
};

// Realistic height ranges for each of the 4 GDD-based phenological
// phases (approximate wheat height progression in cm).
const PHASE_HEIGHT_CM = {
  1: { min: 0,  max: 5  },   // Germination & Emergence
  2: { min: 5,  max: 45 },   // Vegetative Growth
  3: { min: 45, max: 85 },   // Reproductive Growth
  4: { min: 85, max: 95 },   // Grain Filling & Maturation
};

function healthColor(score, ripe) {
  if (score >= 80) return ripe ? "#E8B94B" : "#8FA85E";   // healthy: gold if ripe, green otherwise
  if (score >= 60) return "#C7B15A";                       // moderate: olive-yellow
  if (score >= 40) return "#A67C3D";                       // stressed: yellow-brown
  return "#6B4A2E";                                         // critical: wilted brown
}

/**
 * Draws the wheat plant + height ruler into the given container.
 * Shared by both the stage-based What-If simulator and the GDD-based
 * 4-phase crop growth model, so the two views stay visually consistent.
 */
function drawPlantSvg(wrapId, heightLabelId, heightCm, ripe, healthScore, showHead) {
  document.getElementById(heightLabelId).textContent = heightCm;

  const color = healthColor(healthScore, ripe);
  const droopDeg = Math.round((100 - healthScore) / 100 * 28); // 0-28 degrees

  const W = 220, H = 380, groundY = 350, baseX = 150;
  const pxPerCm = 3.0;
  const heightPx = Math.min(heightCm * pxPerCm, groundY - 20);
  const topY = groundY - heightPx;

  let ruler = '';
  for (let cm = 0; cm <= 100; cm += 10) {
    const y = groundY - cm * pxPerCm;
    ruler += `<line x1="20" y1="${y}" x2="${cm % 50 === 0 ? 30 : 26}" y2="${y}" stroke="#5A5644" stroke-width="1"/>`;
    if (cm % 50 === 0) {
      ruler += `<text x="14" y="${y + 4}" font-family="IBM Plex Mono, monospace" font-size="9" fill="#8A836C" text-anchor="end">${cm}</text>`;
    }
  }
  ruler += `<line x1="20" y1="${groundY - 100*pxPerCm}" x2="20" y2="${groundY}" stroke="#3A3728" stroke-width="1"/>`;

  const heightLine = `<line x1="20" y1="${topY}" x2="${baseX}" y2="${topY}" stroke="${color}" stroke-width="1" stroke-dasharray="3,3" opacity="0.6"/>`;

  const bendY = groundY - heightPx * 0.65;
  const bendX = baseX + Math.sin(droopDeg * Math.PI / 180) * heightPx * 0.35;
  const tipX = bendX + Math.sin(droopDeg * Math.PI / 180) * heightPx * 0.35;
  const tipY = bendY - Math.cos(droopDeg * Math.PI / 180) * heightPx * 0.35;

  const stem = `
    <path d="M ${baseX-4} ${groundY} L ${baseX+4} ${groundY} L ${bendX+2} ${bendY} L ${tipX} ${tipY} Z"
          fill="${color}" stroke="none"/>
  `;

  let leaves = '';
  const leafCount = heightCm > 8 ? 3 : (heightCm > 3 ? 1 : 0);
  for (let i = 0; i < leafCount; i++) {
    const t = 0.3 + i * 0.22;
    const ly = groundY - heightPx * t;
    const lx = baseX;
    const side = i % 2 === 0 ? 1 : -1;
    leaves += `<path d="M ${lx} ${ly} Q ${lx + side*28} ${ly - 10} ${lx + side*38} ${ly - 24}"
                 stroke="${color}" stroke-width="3" fill="none" stroke-linecap="round" opacity="0.85"/>`;
  }

  let head = '';
  if (showHead) {
    const headColor = healthColor(healthScore, true);
    let awns = '';
    for (let i = -4; i <= 4; i++) {
      const ay = tipY + i * 6;
      awns += `<line x1="${tipX}" y1="${ay}" x2="${tipX + (i%2===0?10:-10)}" y2="${ay-6}" stroke="${headColor}" stroke-width="1.5"/>`;
    }
    head = `<ellipse cx="${tipX}" cy="${tipY-8}" rx="6" ry="16" fill="${headColor}" transform="rotate(${droopDeg} ${tipX} ${tipY-8})"/>${awns}`;
  }

  const svg = `
    <svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:220px">
      <line x1="20" y1="${groundY}" x2="${W-10}" y2="${groundY}" stroke="#3A3728" stroke-width="2"/>
      ${ruler}
      ${heightLine}
      ${stem}
      ${leaves}
      ${head}
    </svg>
  `;
  document.getElementById(wrapId).innerHTML = svg;
}

// ---- Caller 1: stage-based What-If simulator (existing) ----
function renderPlant(stage, healthScore) {
  const baseCm = STAGE_HEIGHT_CM[stage] ?? 3;
  // Stress stunts growth: at score 0 the plant reaches ~55% of normal height
  const heightCm = Math.round(baseCm * (0.55 + 0.45 * (healthScore / 100)));
  const ripe = (stage === "Heading" || stage === "Ripening");
  const showHead = ["Booting","Heading","Ripening"].includes(stage);
  drawPlantSvg('plantSvgWrap', 'plantHeightVal', heightCm, ripe, healthScore, showHead);
}

// ---- Caller 2: GDD-based 4-phase crop growth model (new) ----
function renderPhasePlant(phaseResult) {
  const range = PHASE_HEIGHT_CM[phaseResult.phase] ?? PHASE_HEIGHT_CM[1];
  const frac = phaseResult.progress / 100;
  const heightCm = Math.round(range.min + (range.max - range.min) * frac);
  const ripe = phaseResult.phase === 4;
  const showHead = phaseResult.phase >= 3;
  // This panel simulates ideal/expected growth over time (no stress
  // sliders here), so health is treated as 100 - full expected height.
  drawPlantSvg('phasePlantSvgWrap', 'phasePlantHeightVal', heightCm, ripe, 100, showHead);
}


let latestBySensor = Object.create(null);
let requestNumber=0;
const scenarioSelect=document.getElementById('fieldScenario');
async function loadDashboard() {
  const number=++requestNumber, dot=document.getElementById('statusDot'), text=document.getElementById('statusText'), button=document.getElementById('refreshField');
  dot.className='dot loading';text.textContent='Computing snapshot…';button.disabled=true;
  document.getElementById('snapshotMessage').textContent='Computing the selected snapshot…';
  try {
    const res=await fetch('/api/snapshot?scenario='+encodeURIComponent(scenarioSelect.value),{cache:'no-store'});
    if(!res.ok) throw new Error('Snapshot unavailable');
    const data=await res.json();
    if(number!==requestNumber)return;
    const operator=data.mode==='operator';
    scenarioSelect.disabled=operator;
    document.getElementById('modeLabel').textContent=operator?'Local operator mode':'Synthetic field simulation';
    document.getElementById('modeNote').textContent=operator?'Authorized local Firestore readings. Weather metadata, if collected, is separate from the score.':'Three fictional sensor zones computed by the real Python scoring and GDD models. No cloud database, live weather or physical devices.';
    if(!data.statuses.length){
      latestBySensor=Object.create(null);
      document.getElementById('zoneGrid').textContent='No readings available.';
      document.getElementById('loadButtons').replaceChildren();
      document.getElementById('heroScore').textContent='—';
      document.getElementById('heroClass').textContent='No readings';
      document.getElementById('heroSub').textContent='Run the local sensor simulator and refresh.';
      document.getElementById('stageTrack').replaceChildren();
      text.textContent='No field data';dot.className='dot err';return;
    }
    latestBySensor=Object.create(null);
    for(const status of data.statuses)latestBySensor[status.sensor_id]=status;
    renderHero(data.summary, latestBySensor);renderStages(latestBySensor);renderZones(latestBySensor);renderLoadButtons(latestBySensor);
    dot.className='dot';text.textContent=(operator?'Local snapshot':'Simulation')+' · '+data.statuses.length+' zones';
    document.getElementById('snapshotMessage').textContent=operator?'Read-only snapshot refreshed.':'Python field and crop models computed the preset.';
  }catch(error){
    if(number!==requestNumber)return;
    dot.className='dot err';text.textContent='Snapshot unavailable';
    document.getElementById('snapshotMessage').textContent='Could not load the snapshot. Retry; what-if controls remain available.';
  }finally{if(number===requestNumber)button.disabled=false;}
}
scenarioSelect.addEventListener('change',loadDashboard);
document.getElementById('refreshField').addEventListener('click',loadDashboard);

function renderHero(summary, bySensor) {
  const score = summary ? summary.average_health_score : (
    Object.values(bySensor).reduce((s,z) => s + z.health_score, 0) / Object.keys(bySensor).length
  );
  document.getElementById('heroScore').innerHTML = `${score.toFixed(1)}<span>/100</span>`;
  const cls = summary ? summary.field_classification : classifyHealth(score);
  document.getElementById('heroClass').textContent = cls;
  document.getElementById('heroSub').textContent =
    `Averaged across ${Object.keys(bySensor).length} field zones. Snapshot time ${new Date(summary ? summary.timestamp : Date.now()).toLocaleString()}.`;
}

function renderStages(bySensor) {
  const stages = Object.values(bySensor).map(s => s.growth_stage);
  const currentStage = stages[0] || "Germination";
  const currentIdx = GROWTH_STAGES.indexOf(currentStage);
  const track = document.getElementById('stageTrack');
  track.innerHTML = GROWTH_STAGES.map((name, i) => {
    let cls = '';
    if (i < currentIdx) cls = 'passed';
    if (i === currentIdx) cls = 'active';
    return `<div class="stage-step ${cls}"><div class="node"></div><div class="name">${name}</div></div>`;
  }).join('');
}

function classBadge(cls) {
  const map = { "Healthy": "healthy", "Moderate stress": "moderate", "Stressed": "stressed", "Critical": "critical" };
  return Object.hasOwn(map,cls) ? map[cls] : "moderate";
}

function renderZones(bySensor) {
  const grid = document.getElementById('zoneGrid');
  const ids = Object.keys(bySensor).sort();
  grid.innerHTML = ids.map(id => {
    const z = bySensor[id];
    const sub = z.sub_scores || {};
    const flagsHtml = (z.stress_flags || []).map(f =>
      `<li class="${String(f).toLowerCase().includes('healthy') ? 'ok' : ''}">${esc(f)}</li>`
    ).join('');
    const phaseHtml = z.crop_phase_name ? `
        <div class="phase-chip">
          <span class="pname">Phase ${esc(z.crop_phase_number)}: ${esc(z.crop_phase_name)}</span>
          <span class="pgdd">${esc(z.cumulative_gdd)} GDD</span>
        </div>` : '';
    return `
      <div class="zone-card">
        <div class="zone-head">
          <span class="zone-name">${esc(id.replace('_',' '))}</span>
          <span class="zone-score">${esc(z.health_score)}</span>
        </div>
        <span class="badge ${classBadge(z.health_classification)}">${esc(z.health_classification)}</span>
        ${phaseHtml}
        <p class="component-label">Component scores (0–100)</p>
        <div class="readouts">
          <div>Moisture <b>${esc(sub.moisture ?? '—')}</b></div>
          <div>NPK <b>${esc(sub.npk ?? '—')}</b></div>
          <div>Temp <b>${esc(sub.temperature ?? '—')}</b></div>
          <div>Humidity <b>${esc(sub.humidity ?? '—')}</b></div>
          <div>Solar <b>${esc(sub.solar ?? '—')}</b></div>
          <div>Preset stage <b>${esc(z.growth_stage ?? '—')}</b></div>
        </div>
        ${z.complete_reading ? "" : "<p class=\"empty-note\">Incomplete reading; unavailable values omitted.</p>"}
        <ul class="flags">${flagsHtml}</ul>
      </div>
    `;
  }).join('');
}

function renderLoadButtons(bySensor) {
  const container = document.getElementById('loadButtons');
  const ids = Object.keys(bySensor).sort();
  container.innerHTML = ids.map(id =>
    `<button data-load="${esc(id)}">Load ${esc(id.replace('_',' '))}</button>`
  ).join('');
  container.querySelectorAll('button').forEach(btn => {
    btn.addEventListener('click', () => loadIntoSimulator(bySensor[btn.dataset.load]));
  });
}

// ============================================================
// WHAT-IF SIMULATOR
// ============================================================
const sliderIds = ['moisture','ph','n','p','k','temp','hum','solar'];
const sliderEls = {};
sliderIds.forEach(id => sliderEls[id] = document.getElementById('s_' + id));
const stageEl = document.getElementById('s_stage');

const displayFmt = {
  moisture: v => `${v}%`, ph: v => v, n: v => v, p: v => v, k: v => v,
  temp: v => `${v}°C`, hum: v => `${v}%`, solar: v => `${v} W/m²`,
};

function readSimInputs() {
  return {
    moisture: parseFloat(sliderEls.moisture.value),
    ph: parseFloat(sliderEls.ph.value),
    n: parseFloat(sliderEls.n.value),
    p: parseFloat(sliderEls.p.value),
    k: parseFloat(sliderEls.k.value),
    temp: parseFloat(sliderEls.temp.value),
    hum: parseFloat(sliderEls.hum.value),
    solar: parseFloat(sliderEls.solar.value),
    stage: stageEl.value,
  };
}

let evalGeneration=0, evalTimer=null;
function showEvaluation(r,score,cls,flags){
  document.getElementById('simScore').textContent=score.toFixed(1);
  const clsEl=document.getElementById('simClass');clsEl.textContent=cls;
  clsEl.style.color={Healthy:'var(--green)','Moderate stress':'var(--wheat)',Stressed:'var(--rust)',Critical:'var(--rust)'}[cls];
  document.getElementById('simFlags').innerHTML=flags.map(f=>`<li class="${String(f).toLowerCase().includes('healthy')?'ok':''}">${esc(f)}</li>`).join('');
  renderPlant(r.stage,score);
}
function updateSimulator() {
  const r = readSimInputs();
  sliderIds.forEach(id => {
    document.getElementById('v_' + id).textContent = displayFmt[id](sliderEls[id].value);
  });

  // Browser preview is immediate; the original Python model verifies the settled inputs.
  showEvaluation(r,computeScore(r),classifyHealth(computeScore(r)),computeFlags(r));
  const token=++evalGeneration, state=document.getElementById('whatIfState');
  state.textContent='Local preview · verifying with Python…';
  clearTimeout(evalTimer);
  evalTimer=setTimeout(async()=>{
    const body={growth_stage:r.stage};
    for(const key of sliderIds)body[rawField[key]]=r[key];
    try{
      const response=await fetch('/api/what-if',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      if(!response.ok)throw new Error('Verification unavailable');
      const result=await response.json();
      if(token!==evalGeneration)return;
      showEvaluation(r,result.health_score,result.health_classification,result.stress_flags);
      state.textContent='Verified by the Python field model · not stored';
    }catch(error){if(token===evalGeneration)state.textContent='Local preview · Python verification unavailable';}
  },180);
}

sliderIds.forEach(id => sliderEls[id].addEventListener('input', updateSimulator));
stageEl.addEventListener('change', updateSimulator);

const rawField={moisture:"soil_moisture_percent",ph:"soil_ph",n:"nitrogen_ppm",p:"phosphorus_ppm",k:"potassium_ppm",temp:"temperature_celsius",hum:"humidity_percent",solar:"solar_radiation_wm2"};
const defaultInputs={moisture:40,ph:6.5,n:55,p:30,k:185,temp:20,hum:55,solar:650};
function loadIntoSimulator(status) {
  const values=status.sensor_values||{};
  for(const key of sliderIds){
    const value=values[rawField[key]];
    sliderEls[key].value=typeof value==="number"&&Number.isFinite(value)?value:defaultInputs[key];
  }
  stageEl.value=GROWTH_STAGES.includes(status.growth_stage)?status.growth_stage:"Stem extension";
  updateSimulator();
  document.getElementById('snapshotMessage').textContent=status.complete_reading?'Zone copied to what-if sliders.':'Zone copied; missing values use the default synthetic sliders.';
  document.querySelector('.simulator').scrollIntoView({behavior:'smooth',block:'start'});
}
document.getElementById('resetSim').addEventListener('click',()=>{
  for(const key of sliderIds)sliderEls[key].value=defaultInputs[key];
  stageEl.value="Stem extension";updateSimulator();
});
// ============================================================
// INIT
// ============================================================
document.getElementById('s_days').addEventListener('input', updatePhaseModel);
document.getElementById('s_avgtemp').addEventListener('input', updatePhaseModel);

updateSimulator();
updatePhaseModel();
loadDashboard();
