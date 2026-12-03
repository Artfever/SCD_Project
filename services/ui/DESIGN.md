# Interface design rules

The whole interface uses the tokens at the top of `src/styles.css`. Read this page before adding a style, an animation or a 3D scene.

## Tokens

- **Colour:** every colour is a role (`--bg`, `--surface`, `--text`, `--muted`, `--border`, `--accent`, `--good`, `--warn`, `--bad`, `--unknown`) written as `light-dark(light, dark)`. No colour value may appear outside the token block; `src/styles.test.ts` fails if one does.
- **Themes:** the system setting applies until the user presses the toggle in the top bar (`src/theme.ts`). The choice is kept in `localStorage` and set as `data-theme` on `<html>`. Contrast of text, links and the four verdict colours is at least 4.5:1 in both themes, also checked by the test.
- **Shape and type:** `--radius`, `--radius-sm`, `--gap`, `--shadow`, `--text-sm`, `--text-lg`. Fonts are the system fonts: nothing is loaded from the internet.

## Motion

- Three durations (`--motion-fast` 120 ms, `--motion-base` 240 ms, `--motion-slow` 600 ms) and two easings (`--ease-out`, `--ease-in-out`). Use these, not new numbers.
- Reduced motion is handled once, in the last block of `styles.css`: under `prefers-reduced-motion: reduce` every CSS animation and transition becomes instant.
- Animation done in script calls `useReducedMotion()` (`src/components/useReducedMotion.ts`) and shows its end state at once. Animation is only visual. The same information must be in the text of the page for screen readers, and nothing may need a moving element to be read or used.

## 3D

- Every scene goes through `Scene` (`src/components/Scene.tsx`). The page passes a `fallback` that carries the same information, and the scene as a lazily loaded component. three.js is a separate chunk (`SceneCanvas.tsx`), so a page without a scene never downloads it.
- The fallback is shown instead of the scene when WebGL is missing, motion is reduced, the scene fails to start, or it holds fewer than 30 frames per second for 3 seconds (after a first second of warm-up). Drawing pauses while the tab or the canvas is out of sight, and the pixel ratio is capped at 1.5.
- A canvas is decorative (`aria-hidden`). Anything it shows is also in the page as text or a control, and keyboard users never need it.
- Scenes sit on the stage panel (`--stage-bg`), dark in both themes. A script cannot read `light-dark()` tokens, so scene colours are constants that mirror the dark theme.
- Budget: the main chunk may grow by at most 10 % over the 302.5 kB (94.2 kB gzip) measured before the 3D work. Check with `npm run build`.
- In tests there is no WebGL and motion is reduced (`src/test/setup.ts`), so no scene is loaded. To test a scene, set `motion.reduced = false` (`src/test/motion.ts`), set `gl.available = true` and mock the two modules with the stand-ins in `src/test/sceneMock.tsx` (its header shows how); the setup file resets both after each test. Animations are never timed in tests: use fake timers or leave motion reduced.

## Shell and pages

- Icons come from `src/components/icons.tsx` (inline SVG, no library); they are decorative, so the text beside them or the button's label is what is announced. `Illustration` draws the hexagon used on empty and error pages.
- Every page is loaded on demand (`React.lazy` in `App.tsx`) behind one skeleton; add a page there, not as a static import.
- Detail pages pass `crumbs` to `Page` for the way back. Unknown addresses show the "Page not found" page; a crash inside a page shows the `ErrorBoundary` page, cleared by opening another section.
- The account menu follows the menu pattern: it opens on its first item, arrow keys, Home and End move, Escape closes and returns focus. Below 48 rem the navigation folds behind the menu button.
- Tables sit in `.table-wrap`: on a narrow screen they scroll sideways instead of squeezing columns.

## Feedback and charts

- Confirm an action with `useToast()` (`src/components/Toast.tsx`): a polite live region that never takes the focus, closes by itself and has a Dismiss button. Use `'error'` for a failure the student should see.
- A busy button keeps its name, gets `aria-busy` and shows `Spinner`; it is disabled until the action ends.
- A page or section with nothing to show uses `EmptyState`: a picture, what is missing and the next step.
- Charts (`src/components/charts.tsx`) are SVG with an accessible name that says what the picture shows. They draw the numbers the engine returned (score, thresholds, confidence, counts) and never compute a verdict.

## Do not

- Add a colour, duration or easing outside the tokens.
- Fetch a font, script or image from another site.
- Make the verdict, a score or a gate depend on the interface: it shows what the engine returned.
- Start an animation that cannot be skipped or that hides focus.
