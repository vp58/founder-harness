# Agent town

Serve this directory as static files. Open `index.html` over HTTP. The local three.js modules and their MIT licence are in `vendor`. No build or web fonts are required. Use one town per page. For an existing site you can put the page in a same-origin iframe and size it to its container.

From the parent folder you can run `python3 -m http.server 8000` and visit `/town/` on that server. For a public installation, copy `index.html`, `engine.js`, `town.css`, `demo-agents.json`, `themes/` and `vendor/` together. Keep the licence with the modules.

```html
<iframe title="Agent town" src="/town/index.html?theme=cats&amp;feed=/agents.json"
  style="width:100%;height:90dvh;border:0" allowfullscreen></iframe>
```

## Pick a world

Use the name at top left. Only the chosen scene module loads at first. The picker saves the choice in this browser. An explicit query takes priority over the saved choice, then the mount option, then dogs.

| Query | World | What to look for |
| --- | --- | --- |
| `?theme=dogs` | Dog Town | Dogs typing at standing desks |
| `?theme=cats` | Purr Quay | Fishing cats on rope reels |
| `?theme=humans` | Tram Square | Planners at rooftop drawing boards |
| `?theme=aliens` | Phase Basin | Orrals, little green aliens, tuning crystals with their antennae |
| `?theme=crimps` | Crimp Yard | Pleated metalworkers with hammers and tongs |
| `?theme=velts` | Loom Hollow | Winged weavers making a shared quilt |

View controls day and night, the tour, floating labels, place names and the strip of working faces. The strip starts hidden in Dog Town. Drag to move, pinch or scroll to zoom, twist or right-drag to turn. Use `?full=1` for a window-filling view.

## Supply a feed

Use `?feed=/path/to/agents.json` on the standalone page. Relative query paths start at the site root. Only same-origin HTTP or HTTPS paths are accepted. A query value never imports script. The default feed is the included demo.

```json
[
  {"id":"1","name":"Willow","state":"working","engine":"North","function":"Research"},
  {"id":"2","name":"Pearl","state":"standby","engine":"West","function":"Design"}
]
```

Keep each id unique and stable between updates. A snapshot replaces the previous list. You can wrap the list in `{"agents":[...]}` or send a full `sessions` snapshot. The first GET adds `wake=1`. The town asks every 20 seconds, every five while waking, and pauses when hidden. After an hour the wake button reloads the page. Serve JSON directly without a redirect.

| State | Meaning |
| --- | --- |
| working | On a rising platform |
| standby | Waiting at the engine's home |
| on | Always on |
| resting | Between runs |
| failed | Last run failed |
| late | Overdue |
| off | Switched off |
| needs_you | Waiting for you |

A full snapshot can include `now_ms`, `hosts` with `host`, `generated_ms` and `fresh`, and `feed` with `state`, `wake_ms`, `idle_ms` and `wake_error`. Feed states include live, waking, asleep, napping and stuck. Times are milliseconds since the Unix epoch. Each session has an id and engine and can include host, kind, account, schedule, started_ms, tower_runtime and thread_url. A session's `plain` card supplies name, state, function, area, kind, state_label, line, is, doing, ask, note, since, since_ms, last, next and schedule. With `plain.background` set, short working checks stay off the stage. Towers use elapsed time since since_ms or started_ms against now_ms, or the browser clock if omitted.

## Set up your page

Keep the markup, stylesheet and import map in the example. Replace the module script's call to `mount` with your settings. Every setting is optional. Configuration paths resolve relative to the page.

```js
mount({
  feed: "./agents.json",
  theme: "dogs",
  titles: {dogs: "Our dogs"},
  descriptions: {dogs: "Tap a dog to see what it is doing."},
  links: [{name:"List", href:"./list.html"}],
  engines: [{name:"North", engines:["North","North 2"], color:"#517bea"}, "West"],
  functions: {Research:"#4084ed",Design:"#df6654"},
  areas: {Studio:"Design"},
  machines: [{id:"desk",name:"Desk"}, {id:"lab",name:"Lab"}]
})
```

Without a machine list, all agents share one town. Machine ids match host values. Supply a `machine` function taking a row and returning its machine id for custom grouping. Colours are CSS hex strings or numbers. Unlisted functions get consistent colours. Homes follow engines in order of discovery. A newly discovered engine can change the layout, so configure `engines` for fixed homes. With more than five groups the last home gathers the remaining engines. Use `timeZone` and `timeSuffix` for a specific display zone. The default is browser time.

## Test a change

For repeatable checks, open the page with `?freeze` to fetch only one snapshot. The mount promise returns the same controls as `window.__town`. After `window.__ready` becomes true, try these calls in the page console.

```js
const town = window.__town
town.freeze(3)
await town.switchTheme("velts")
town.setNight(true)
town.home()
await town.settle()
console.log(town.info(), town.memory())
```

`town.feedRaw(snapshot)` applies a new snapshot in memory. `town.roster()` lists assignments and `town.moving()` lists journeys in progress. `town.freeze(null)` resumes the animation clock. The normal feed interval resumes on a fresh page without the query.

A private page can import its own extension and pass it as `extension` when mounting. Omit the private directory from a public copy.
