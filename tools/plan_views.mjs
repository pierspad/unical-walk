import {readFileSync, writeFileSync, mkdirSync} from "node:fs";
import {plan} from "../web/src/orbits.js";
const root = new URL("../", import.meta.url);
const {buildings} = JSON.parse(readFileSync(new URL("web/public/survey/campus_map.json", root)));
const views = plan(buildings);
if (new Set(views.map(v => v.id + "_" + v.dir)).size !== buildings.length * 8 ||
    views.some(v => !Number.isFinite(v.dist_m + v.alt_m + v.lat + v.lon))) throw Error("Invalid camera plan");
mkdirSync(new URL("exports/", root), {recursive:true});
writeFileSync(new URL("exports/earth-views.json", root), JSON.stringify(views, null, 2));
console.log(buildings.length, "buildings,", views.length, "camera poses");
