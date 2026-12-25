---
type: reference
tags: [design, internal-tools, liquid-glass]
created: 2026-12-09
source: https://liquidglass.onemorethink.dev/docs
rule: liquid-glass-internal-design-default
---

# Liquid Glass: Internal Design Language

**Decision:** Use Liquid Glass as the default design language for internal tools and dashboards. Source: [Liquid Glass UI docs](https://liquidglass.onemorethink.dev/docs). Rule id `liquid-glass-internal-design-default` in `x_System/Assistant/bootstrap/rules.yaml`.

## What it is

- **Liquid Glass UI**: 21 React components, each drawn in WebGL2 with its own refraction, specular light and spring motion. Behaviour (keyboard, focus, forms, ARIA) comes from a headless UI layer.
- **Not an npm package.** You copy the files into the project and own them. MIT licensed. See the public documentation for the source repository and optional sponsorship information.
- **Components:** Button, Action Button, Tabs, Badge, Slide to Confirm, Card, Slider, Switch, Checkbox, Select, Button Group, Dropdown Menu, Popover, Menu, Search, Input, Dialog, Accordion, Toast, Date Reel, Sweep.
- **No token file.** The glass reads its colours from the nearest opaque background and the element's own colours, so it follows whatever theme the app uses, light or dark. Clear glass picks a readable text tone from what sits behind it.
- **Agent docs:** [llms.txt](https://liquidglass.onemorethink.dev/llms.txt), [llms-full.txt](https://liquidglass.onemorethink.dev/llms-full.txt), every page as `/docs/<page>.md`, registry items at `/r/<item>.json`.

## Where it applies

| Surface | Look |
|---|---|
| Internal tools, dashboards, admin panels, ops consoles, the owner's own apps | **Liquid Glass** |
| Staff-facing document generation tools | Use **Liquid Glass** when rebuilding if the owner has adopted it for internal tools. |
| Reports, explainers and teardowns on owner-pages, if used | If the owner adopts this design system, use **Paper** for reading surfaces and Liquid Glass controls on a Paper or themed page for interactive dashboards. |
| Marketing sites | Use each site's brand system. Use Liquid Glass only with the owner's approval. |
| Anything a customer or prospect sees (proposal pages, YourProduct product UI, emails, decks) | Their own brand systems. |

## How to use it, per stack

### Web, React (the native home)

Requirements: React 19 (Next.js 15+, Vite, TanStack Start or React Router), Tailwind CSS v4, an `@/` import alias, WebGL2 in the browser (it falls back to plain CSS without it).

```
npx shadcn@4.24.1 add https://liquidglass.onemorethink.dev/r/liquid-glass.json
```

That puts every component in `components/liquid-glass/`. Pin the shadcn version the docs pin, never `@latest`. Or copy `src/components/liquid-glass/` from the repo by hand. Then:

```tsx
import { GlassButton } from '@/components/liquid-glass'

<GlassButton material="tinted" className="bg-sky-500 text-white">Run</GlassButton>
```

### Web, not React (Astro, plain HTML, Python-served dashboards)

- **Astro:** add `@astrojs/react` and render the glass controls as React islands (`client:load`).
- **Plain HTML or a Python-served page:** build the UI as a small Vite plus React app instead. Do not hand-roll a CSS imitation of the glass; the docs say never to re-implement or "simplify" the engine.

### React Native and Expo

The kit is web-only. Use Expo's native glass, `expo-glass-effect` (`GlassView`), which draws Apple's real Liquid Glass on iOS 26 and falls back to a plain view elsewhere. Follow the same layout rules below.

### SwiftUI and native Apple apps

Use Apple's own Liquid Glass: `.glassEffect()`, `GlassEffectContainer` and the glass button styles on iOS 26 and macOS 26.

## Rules that make it look right (from the docs)

1. **Never edit the engine.** Customise only through props and classes (`className`, `bg-*`, `text-*`, `--glass-tint`). Never modify `components/liquid-glass/`.
2. **Glass is for controls, not layout.** Buttons, toolbars, tabs, sliders, menus are glass. Sidebars, inspectors, tables and timelines are plain elements. `GlassCard` is never a layout box.
3. **Glass needs something behind it.** Clear glass over a flat empty panel reads as a grey pill; use `material="tinted"` with a `bg-*` class there. Colour, images, text, linear and radial gradients and inline SVG show through. Shadows, pseudo-elements, conic gradients, masks and CSS filters do not.
4. **One `GlassActionButton` per screen.**
5. **Fixed heights.** One `size` per row, 40 or 48 px (32 px compact). Never scale or override height.
6. **Spacing:** 8 px between controls in a row (never under 6 px, or they melt into one body), 12 px between rows, 16 px panel padding, 12 px between panels.
7. **Icons:** the kit ships none; examples use Hugeicons. Icon-only buttons need an `aria-label`. Do not set icon size.
8. **Full-screen apps:** `grid-rows-[auto_minmax(0,1fr)]` and `min-h-0` on panels so each column scrolls on its own.
9. **Badges:** one short word only.
10. **Menus:** `GlassSelect` for form values, `GlassDropdownMenu` for a few actions, `GlassMenu` for checkboxes, submenus and shortcuts, `GlassPopover` for detail, `GlassDialog` for a task the page waits on.
11. **Example text, data and links are placeholders.** Never carry an example URL into our app.
12. Read `/docs/layout.md` before building a whole screen.

## Adoption guidelines

Adopt the design language when existing tools are next rebuilt or when the owner requests a restyle.

1. **Internal mobile apps** built with Expo should use `expo-glass-effect`.
2. **Document generation tools** use glass for internal dashboards and settings. Customer-facing documents retain the company brand.
3. **Executive dashboards** use glass for interactive controls if the owner adopts Liquid Glass.
4. **Interactive owner-pages dashboards** (usage charts, trackers) can use glass controls while keeping Paper reading pages unchanged if the owner adopts this combination.
5. **New internal tools** use Liquid Glass from the first build if the owner selects it as the internal design system.
