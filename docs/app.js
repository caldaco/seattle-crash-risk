import * as maplibregl from "./vendor/maplibre-gl.mjs";

const CLASSES = { 1: "Principal arterial", 2: "Minor arterial", 3: "Collector arterial", 4: "Local street", 5: "Other" };
const PHRASES = { m: "the model's top streets", f: "streets with the highest five-year count", l: "last year's worst streets" };
const $ = (id) => document.getElementById(id);
const phone = window.matchMedia("(max-width: 640px)").matches;
const state = { method: "m", share: 5 };

const map = new maplibregl.Map({
  container: "map",
  style: "https://tiles.openfreemap.org/styles/positron",
  bounds: [[-122.44, 47.49], [-122.23, 47.74]],
  fitBoundsOptions: { padding: phone ? { top: 10, bottom: 220, left: 10, right: 10 } : { top: 20, bottom: 20, left: 350, right: 20 } },
  minZoom: 9, maxZoom: 18, dragRotate: false, pitchWithRotate: false,
  attributionControl: false,
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "Crashes and streets: City of Seattle" }),
  phone ? "top-left" : "bottom-right");
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new maplibregl.ScaleControl({ unit: "imperial" }), phone ? "top-left" : "bottom-right");

const color = (key) => ["step", ["get", key], "#0e3d7e", 1, "#2370cd", 5, "#519ced", 10, "#9dc8f7", 20, "#c9c9c5"];
// Zoom must be the outermost expression, so the treated test sits inside each stop.
const width = (key, share) => {
  const pick = (on, off) => ["case", ["<=", ["get", key], share], on, off];
  return ["interpolate", ["linear"], ["zoom"], 10, pick(2, 0.4), 13, pick(4, 1), 16, pick(9, 3)];
};
const opacity = (key, share) => ["case", ["<=", ["get", key], share], 1, 0.55];

function treatedMiles(summary) { return Math.round((summary.miles * state.share) / 100); }

function update(summary) {
  const i = summary.shares.indexOf(state.share);
  const value = (key) => summary.captured[key][i];
  $("captured").textContent = `${(100 * value(state.method)).toFixed(1)}%`;
  $("sentence").textContent = `of ${summary.year} injury crashes were on ${PHRASES[state.method]} ` +
    `(about ${Math.round(value(state.method) * summary.injury_crashes).toLocaleString()} of ${summary.injury_crashes.toLocaleString()})`;
  $("share-label").textContent = `${state.share}%`;
  $("miles").textContent = `(${treatedMiles(summary)} of ${Math.round(summary.miles).toLocaleString()} mi)`;
  $("share").setAttribute("aria-valuetext", `${state.share}% of street-miles`);
  document.querySelectorAll("output").forEach((o) => { o.textContent = `${(100 * value(o.dataset.method)).toFixed(1)}%`; });
  if (map.getLayer("streets")) {
    map.setPaintProperty("streets", "line-color", color(state.method));
    map.setPaintProperty("streets", "line-width", width(state.method, state.share));
    map.setPaintProperty("streets", "line-opacity", opacity(state.method, state.share));
    map.setLayoutProperty("streets", "line-sort-key", ["-", 0, ["get", state.method]]);
  }
}

function titleCase(text) {
  return text.toLowerCase().replace(/\b(\w)/g, (c) => c.toUpperCase())
    .replace(/\b(Between|And|Of)\b/g, (w) => w.toLowerCase())
    .replace(/\b(Ne|Nw|Se|Sw|Nb|Sb|Eb|Wb|Sr)\b/g, (w) => w.toUpperCase())
    .replace(/(\d)(St|Nd|Rd|Th)\b/g, (_, d, s) => d + s.toLowerCase());
}

function popup(p, year) {
  const box = document.createElement("div");
  const h = box.appendChild(document.createElement("h2"));
  h.textContent = titleCase(p.n);
  const dl = box.appendChild(document.createElement("dl"));
  const rows = [
    ["Model rank", `top ${p.m < 0.1 ? "0.1" : p.m.toFixed(1)}% of miles`],
    [`Predicted crashes, ${year}`, p.p.toFixed(2)],
    [`Actual crashes, ${year}`, p.y],
    [`Crashes, ${year - 5}\u2013${year - 1}`, p.h],
    ["Hot spot", p.g ? "Yes" : "No"],
    ["Road type", CLASSES[p.c]],
    ["Speed limit", p.s ? `${p.s} mph` : "Not recorded"],
    ["Length", `${p.ft.toLocaleString()} ft`],
  ];
  for (const [k, v] of rows) {
    dl.appendChild(document.createElement("dt")).textContent = k;
    dl.appendChild(document.createElement("dd")).textContent = v;
  }
  const note = box.appendChild(document.createElement("p"));
  note.className = "note";
  note.textContent = "Injury crashes only. Intersection crashes are split among the streets that meet there, so counts can be fractions.";
  return box;
}

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

$("more").addEventListener("click", () => {
  const open = $("details").classList.toggle("open");
  $("more").setAttribute("aria-expanded", open);
  $("more").textContent = open ? "Hide options" : "Options and legend";
});

try {
  const [summary, streets] = await Promise.all([
    getJSON("data/summary.json"), getJSON("data/streets.geojson"), map.once("style.load")]);
  const labels = map.getStyle().layers.find((l) => l.type === "symbol")?.id;
  map.addSource("streets", { type: "geojson", data: streets, tolerance: 0.2 });
  map.addLayer({ id: "hot", type: "line", source: "streets", filter: ["==", ["get", "g"], 1],
    layout: { visibility: "none", "line-cap": "round" },
    paint: { "line-color": "#f47230", "line-opacity": 0.55, "line-width": ["interpolate", ["linear"], ["zoom"], 10, 4, 13, 10, 16, 22] } }, labels);
  map.addLayer({ id: "streets", type: "line", source: "streets", layout: { "line-cap": "round" }, paint: {} }, labels);
  update(summary);
  $("share").disabled = false;
  $("share").addEventListener("input", (e) => { state.share = Number(e.target.value); update(summary); });
  document.querySelectorAll("input[name=method]").forEach((r) =>
    r.addEventListener("change", () => { state.method = r.value; update(summary); }));
  $("hot").addEventListener("change", (e) => map.setLayoutProperty("hot", "visibility", e.target.checked ? "visible" : "none"));

  // A generous hit area so thin lines can be tapped.
  const near = ({ x, y }, pad) => map.queryRenderedFeatures([[x - pad, y - pad], [x + pad, y + pad]], { layers: ["streets"] });
  map.on("click", (e) => {
    const hits = near(e.point, 2).concat(near(e.point, 10));
    if (hits.length) {
      // On a phone the panel covers the lower half, so move the street to the top and hang the popup below it.
      if (phone) map.easeTo({ center: e.lngLat, offset: [0, 24 - map.getContainer().clientHeight / 2], duration: 300 });
      new maplibregl.Popup({ maxWidth: "320px", anchor: phone ? "top" : undefined }).setLngLat(e.lngLat)
        .setDOMContent(popup(hits[0].properties, summary.year)).addTo(map);
    }
  });
  map.on("mousemove", (e) => { map.getCanvas().style.cursor = near(e.point, 4).length ? "pointer" : ""; });
  if (phone) document.querySelector(".maplibregl-ctrl-attrib")?.classList.remove("maplibregl-compact-show");
  document.body.dataset.ready = "true";
} catch (error) {
  console.error(error);
  $("captured").textContent = "";
  $("sentence").textContent = "The map data did not load. Refresh the page to try again.";
}
