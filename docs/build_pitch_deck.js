// India Climate Twin — pitch deck (numbers from VALIDATION.md). Run: node build.js <out.pptx>
const pptxgen = require("pptxgenjs");
const out = process.argv[2] || "deck.pptx";

const INK = "07101F", PANEL = "0F1B30", LINE = "22324F", TEXT = "E8EEF7", MUTED = "9FB0C8";
const SAFFRON = "F6A623", CYAN = "38D6E8", RED = "F05D5E", GREEN = "4CC38A";
const HEAD = "Cambria", BODY = "Calibri";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5 in
pres.title = "India Climate Twin";
pres.author = "Team India Climate Twin";
pres.theme = { headFontFace: HEAD, bodyFontFace: BODY };

pres.defineSlideMaster({
  title: "DARK",
  background: { color: INK },
  objects: [{ text: { text: "India Climate Twin · BAH 2026 · PS-5", options: {
    x: 0.6, y: 7.0, w: 6, h: 0.3, fontFace: BODY, fontSize: 10, color: MUTED, margin: 0 } } }],
  slideNumber: { x: 12.3, y: 7.0, w: 0.5, h: 0.3, fontFace: BODY, fontSize: 10, color: MUTED },
});

function title(slide, t, sub) {
  slide.addText(t, { x: 0.6, y: 0.45, w: 12.1, h: 0.8, fontFace: HEAD, fontSize: 36, bold: true, color: TEXT,
    margin: 0, isTextBox: true, fit: "shrink" });
  if (sub) slide.addText(sub, { x: 0.6, y: 1.25, w: 12.1, h: 0.5, fontFace: BODY, fontSize: 16, color: MUTED,
    margin: 0, isTextBox: true, fit: "shrink" });
}

function card(slide, x, y, w, h, head, body, accent) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, fill: { color: PANEL }, line: { color: LINE, width: 1 },
    rectRadius: 0.12 });
  slide.addShape(pres.shapes.OVAL, { x: x + 0.3, y: y + 0.3, w: 0.32, h: 0.32, fill: { color: accent || SAFFRON },
    line: { color: accent || SAFFRON } });
  slide.addText(head, { x: x + 0.8, y: y + 0.22, w: w - 1.0, h: 0.5, fontFace: HEAD, fontSize: 18, bold: true,
    color: TEXT, margin: 0, isTextBox: true, fit: "shrink", valign: "middle" });
  const runs = Array.isArray(body)
    ? body.map((t, i) => ({ text: t, options: { bullet: { indent: 16 }, color: MUTED, breakLine: i < body.length - 1,
        paraSpaceAfter: 8 } }))
    : body;
  slide.addText(runs, { x: x + 0.3, y: y + 0.85, w: w - 0.6, h: h - 1.05, fontFace: BODY,
    fontSize: Array.isArray(body) ? 16 : 14, color: MUTED, margin: 0, isTextBox: true, fit: "shrink", valign: "top" });
}

function stat(slide, x, y, w, big, label, color) {
  slide.addText(big, { x, y, w, h: 1.0, fontFace: HEAD, fontSize: 54, bold: true, color: color || SAFFRON,
    margin: 0, isTextBox: true, fit: "shrink" });
  slide.addText(label, { x, y: y + 1.05, w, h: 0.8, fontFace: BODY, fontSize: 14, color: MUTED, margin: 0,
    isTextBox: true, fit: "shrink", valign: "top" });
}

const chartText = { catAxisLabelColor: MUTED, valAxisLabelColor: MUTED, catAxisLabelFontFace: BODY,
  valAxisLabelFontFace: BODY, catAxisLabelFontSize: 12, valAxisLabelFontSize: 11, dataLabelColor: TEXT,
  dataLabelFontFace: BODY, dataLabelFontSize: 12, titleColor: TEXT, titleFontFace: BODY, titleFontSize: 14 };

// 1. Title
{
  const s = pres.addSlide({ masterName: "DARK" });
  s.addText("India Climate Twin", { x: 0.6, y: 2.2, w: 12.1, h: 1.2, fontFace: HEAD, fontSize: 54, bold: true,
    color: TEXT, margin: 0, isTextBox: true });
  s.addText("Forecast  →  satellite correction  →  consequences  →  decisions", { x: 0.6, y: 3.45, w: 12.1, h: 0.6,
    fontFace: BODY, fontSize: 22, color: SAFFRON, margin: 0, isTextBox: true });
  s.addText("A digital twin of India's weather on India's own data — test a decision before anyone builds, burns or drains.",
    { x: 0.6, y: 4.3, w: 10.5, h: 0.9, fontFace: BODY, fontSize: 18, color: MUTED, margin: 0, isTextBox: true, fit: "shrink" });
  s.addText("Bharatiya Antariksh Hackathon 2026 · Problem statement 5", { x: 0.6, y: 5.6, w: 10, h: 0.4,
    fontFace: BODY, fontSize: 14, color: CYAN, margin: 0, isTextBox: true });
  s.addNotes("One line: a twin that forecasts India's next three days, corrects itself with NASA satellite rain, and turns weather into consequences — flooded streets, buildings at risk, smoke, heat, crop stress — so decisions can be tested first.");
}

// 2. Problem
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "Weather maps don't make decisions", "Windy shows the weather. A city engineer needs to know what it will do to their streets.");
  card(s, 0.6, 2.2, 3.85, 3.9, "India-specific", "Runs on IMD gridded and real-time data, BBMP storm drains and lakes and NASA satellites over India — not a global model's 9–25 km view.", SAFFRON);
  card(s, 4.74, 2.2, 3.85, 3.9, "Consequences, not maps", "Which streets flood, how many buildings and people, where smoke goes, where heat and crop stress build.", CYAN);
  card(s, 8.88, 2.2, 3.85, 3.9, "Decisions you can test", "Fill a lake, narrow a drain, build a factory, burn parali — see the effect before it happens. In Hinglish or English.", GREEN);
  s.addNotes("Problem statement asks for a twin used for experimentation. The value is consequences and decisions, India-specific.");
}

// 3. Pipeline
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "How the twin works", "Every box is running code in the repo; every claim on later slides is scored on data it never saw.");
  const steps = [["Observe", "IMD 1990–2025 + real-time 2026, NASA IMERG, ERA5, FIRMS, CPCB, MODIS, BBMP/OSM"],
    ["Forecast", "UNet, 10-member ensemble, India 0.25°, 3 days"],
    ["Correct", "Blend NASA IMERG satellite rain into the forecast"],
    ["Consequences", "Flood · smoke · heat · crops · people and buildings exposed"],
    ["Decide", "Decision Lab: any edit, ranked risks and actions"]];
  const w = 2.25, gap = 0.21;
  steps.forEach(([h, b], i) => {
    const x = 0.6 + i * (w + gap);
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: 2.4, w, h: 3.2, fill: { color: PANEL },
      line: { color: i % 2 ? CYAN : SAFFRON, width: 1.5 }, rectRadius: 0.12 });
    s.addText(String(i + 1), { x: x + 0.25, y: 2.6, w: 0.6, h: 0.6, fontFace: HEAD, fontSize: 28, bold: true,
      color: i % 2 ? CYAN : SAFFRON, margin: 0, isTextBox: true });
    s.addText(h, { x: x + 0.25, y: 3.25, w: w - 0.5, h: 0.5, fontFace: HEAD, fontSize: 18, bold: true, color: TEXT,
      margin: 0, isTextBox: true, fit: "shrink" });
    s.addText(b, { x: x + 0.25, y: 3.85, w: w - 0.5, h: 1.6, fontFace: BODY, fontSize: 13, color: MUTED, margin: 0,
      isTextBox: true, fit: "shrink", valign: "top" });
    if (i < steps.length - 1) s.addShape(pres.shapes.RIGHT_ARROW, { x: x + w + 0.01, y: 3.85, w: gap - 0.02, h: 0.3,
      fill: { color: MUTED }, line: { color: MUTED } });
  });
  s.addNotes("Pipeline: observe, forecast, correct with satellite, compute consequences, decide. Live data refresh with scripts/prepare_demo.py.");
}

// 4. Forecast skill
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "The forecast beats the honest baselines", "Test years 2021–2024, all Indian land cells, never used for training or model choice");
  s.addChart(pres.charts.BAR, [{ name: "Next-day rain error (mm)", labels: ["Same as today", "Seasonal median", "Never rains", "AI twin"],
    values: [3.81, 3.14, 3.28, 2.85] }], { x: 0.6, y: 2.0, w: 6.6, h: 4.6, barDir: "bar", chartColors: [MUTED, MUTED, MUTED, CYAN],
    varyColors: true, showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.00", showLegend: false,
    showTitle: true, title: "Next-day rain, mean absolute error (mm) — lower is better", valAxisMinVal: 0, valAxisMaxVal: 4.5,
    valGridLine: { color: LINE, size: 0.5 }, catGridLine: { style: "none" }, ...chartText });
  stat(s, 7.7, 2.1, 2.4, "53 %", "better than seasonal average: next-day minimum temperature", SAFFRON);
  stat(s, 10.3, 2.1, 2.4, "48 %", "better: next-day maximum temperature", SAFFRON);
  stat(s, 7.7, 4.3, 2.4, "9 %", "better than the seasonal median for next-day rain (25 % vs persistence)", CYAN);
  stat(s, 10.3, 4.3, 2.4, "0.17", "heavy-rain alarm skill (CSI) vs 0.13 for persistence", CYAN);
  s.addNotes("Honest framing: temperature skilful to day 3; rain skilful on day 1 against the fair median baseline, not by day 3. Heatwave alarms do not beat persistence on the test years — in VALIDATION.md.");
}

// 5. Satellite correction
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "NASA satellite rain corrects the forecast", "Tuned on 48 days of 2023, then tested on the latest 28 days of 2026 (IMERG Late, near real time)");
  stat(s, 0.6, 2.3, 4.0, "−14 %", "forecast error after blending satellite rain, scored against IMD rain gauges", CYAN);
  stat(s, 4.9, 2.3, 4.0, "75 %", "of the 28 live test days improved", SAFFRON);
  stat(s, 9.2, 2.3, 3.6, "~14 h", "after the day, IMERG Late is available: a live correction loop", GREEN);
  s.addText("IMD day D = 24 h to 08:30 IST = IMERG UTC day D−1 — the date shift is built in, otherwise the correction lands on the wrong day.",
    { x: 0.6, y: 5.0, w: 12.1, h: 0.8, fontFace: BODY, fontSize: 16, color: MUTED, margin: 0, isTextBox: true, fit: "shrink" });
  s.addNotes("Assimilation: optimal-interpolation style blend; settings chosen on 2023 Final, scored on independent 2026 Late days.");
}

// 6. Sept 2022 replay
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "Replaying the 5 Sept 2022 Bengaluru flood", "Scored against 36 places the news reported flooded — each with a source URL; none used for tuning");
  s.addChart(pres.charts.BAR, [
    { name: "Reported spots caught", labels: ["Gauge rain, lakes full", "Satellite rain only", "Lakes assumed empty"], values: [60, 40, 5] },
    { name: "Random placement", labels: ["Gauge rain, lakes full", "Satellite rain only", "Lakes assumed empty"], values: [39, 21, 17] }],
    { x: 0.6, y: 2.0, w: 7.2, h: 4.6, barDir: "col", barGrouping: "clustered", chartColors: [SAFFRON, LINE],
      showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0\"%\"", showLegend: true, legendPos: "b",
      legendColor: MUTED, legendFontFace: BODY, legendFontSize: 12, showTitle: true,
      title: "Named flood spots caught within 300 m (%) vs random", valAxisMinVal: 0, valAxisMaxVal: 80,
      valGridLine: { color: LINE, size: 0.5 }, catGridLine: { style: "none" }, ...chartText });
  stat(s, 8.3, 2.1, 4.4, "12 / 20", "named flood spots caught (60 % vs 39 % by chance); satellite rain alone 1.9× chance", SAFFRON);
  stat(s, 8.3, 4.3, 4.4, "742,000", "residents and ~33,000 buildings in the cells the twin floods", CYAN);
  s.addNotes("Lakes were full before the storm (BBMP: 162 lakes full after 5x normal rain). With empty lakes the same storm catches 1 of 20 spots: lake level is the switch. Caveat: 20 spots, several clustered near Bellandur — indicative.");
}

// 7. Decision Lab
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "Decision Lab: test it before you build it", "Click, draw on the map, or type — Hinglish or English, works offline when no AI service is reachable");
  card(s, 0.6, 2.2, 5.9, 1.95, "“Bellandur lake pe factory bana do”", "2 ha site in the lake: ~50,000 m³ of storage lost, drain capacity halved under the footprint, more flooding downstream, hotter surface, a new smoke source.", SAFFRON);
  card(s, 6.83, 2.2, 5.9, 1.95, "“saare naale 30 % patle karo”", "Encroached drains carry less: the flood map, people and buildings exposed and the ranked list of underpasses and hospitals update.", CYAN);
  card(s, 0.6, 4.45, 5.9, 1.95, "“jheelein pehle se bhari, 130 mm 4 ghante”", "Lake state from the last 10 days of IMD rain or set by hand — the variable that decided Sept 2022.", GREEN);
  card(s, 6.83, 4.45, 5.9, 1.95, "“agar bhukamp aaye to?”", "Refused: the twin says what it does not model instead of guessing. Unclear requests get a question back (\"kaunsa naala?\").", RED);
  s.addNotes("Every decision is an edit on the city layers; engines re-run. Rule-based parser is unit-tested; LLM path used when an API key is present.");
}

// 8. Smoke, heat, crops
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "Smoke, heat and crops on the same twin", "Each engine checked against independent observations");
  stat(s, 0.6, 2.2, 3.9, "r = 0.75", "forest-fire smoke vs CPCB PM2.5, Rishikesh, Apr–May 2024 (NASA FIRMS fires + ERA5 winds)", SAFFRON);
  stat(s, 4.75, 2.2, 3.9, "−9.3 °C", "per unit of vegetation index: cooling measured from NASA MODIS land temperature (literature −10)", CYAN);
  stat(s, 8.9, 2.2, 3.9, "0.28 vs 0.07", "kharif water-stress index, Karnataka 2023 drought vs 2022", GREEN);
  s.addText("Said openly: Delhi's winter smog correlates only 0.23 — it is mostly local emissions trapped under a shallow boundary layer, which a fire-smoke model does not include.",
    { x: 0.6, y: 4.9, w: 12.1, h: 0.9, fontFace: BODY, fontSize: 16, color: MUTED, margin: 0, isTextBox: true, fit: "shrink" });
  s.addNotes("MODIS also showed concrete does not add daytime heat once vegetation is accounted for; concrete heats through the trees it removes.");
}

// 9. Validation and limits
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "Validated without leakage — and honest about limits", "Whatever fits or chooses a model never scores it. Full method in VALIDATION.md");
  card(s, 0.6, 2.2, 5.9, 4.2, "How it was tested", ["Forecast: train 1990–2018, choose on 2019–20, score 2021–24",
    "Satellite blend: tune on 2023, score on 2026", "Flood: tune on the BBMP flood-prone list, score on news-reported Sept 2022 places",
    "Smoke background from the 30 days before each event", "Independent code review: no leakage found"], CYAN);
  card(s, 6.83, 2.2, 5.9, 4.2, "Limits", ["Screening models, not full hydraulics or chemistry",
    "Rain skill fades by day 3; heatwave alarms do not beat persistence", "Flood test: 20 spots, partly clustered — indicative",
    "Delhi smog needs local emissions in the model", "Real-time IMD data is provisional"], RED);
  s.addNotes("Use this slide for hard questions. Point to VALIDATION.md.");
}

// 10. Next
{
  const s = pres.addSlide({ masterName: "DARK" });
  title(s, "Live today, ready to grow", "One command refreshes IMD real-time and IMERG Late and recomputes the live outlook");
  card(s, 0.6, 2.2, 3.85, 3.9, "ISRO data next", "INSAT-3D/3DR rain, land temperature and aerosol from MOSDAC plug into the same loaders once access is approved.", SAFFRON);
  card(s, 4.74, 2.2, 3.85, 3.9, "Lake levels live", "Sept 2022 showed lake state decides the flood: satellite water extent or BBMP sensors as a live input.", CYAN);
  card(s, 8.88, 2.2, 3.85, 3.9, "More cities", "The flood engine needs a DEM, drains, lakes and a flood list — Mumbai, Chennai, Guwahati next.", GREEN);
  s.addNotes("Close: forecast → satellite correction → consequences → decision. Validated on events, honest about limits, runs from the latest IMD and ISRO data every day.");
}

pres.writeFile({ fileName: out }).then(f => console.log("wrote", f));
