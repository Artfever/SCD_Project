# Interface design rules

The whole interface uses the tokens at the top of `src/styles.css`. Read this page before adding a style, an animation or a 3D scene.

## Tokens

- **Colour:** every colour is a role (`--bg`, `--surface`, `--text`, `--muted`, `--border`, `--accent`, `--good`, `--warn`, `--bad`, `--unknown`) written as `light-dark(light, dark)`. No colour value may appear outside the token block; `src/styles.test.ts` fails if one does.
- **Themes:** the system setting applies until the user presses the toggle in the top bar (`src/theme.ts`). The choice is kept in `localStorage` and set as `data-theme` on `<html>`. Contrast of text, links and the four verdict colours is at least 4.5:1 in both themes, also checked by the test.
- **Shape and type:** `--radius`, `--radius-sm`, `--gap`, `--shadow`, `--text-sm`, `--text-lg`. Fonts are the system fonts: nothing is loaded from the internet.

## Motion

- Three durations (`--motion-fast` 120 ms, `--motion-base` 240 ms, `--motion-slow` 600 ms) and two easings (`--ease-out`, `--ease-in-out`). Use these, not new numbers.
- Reduced motion is handled once, in the last block of `styles.css`: under `prefers-reduced-motion: reduce` every CSS animation and transition becomes instant.
- Animation is only visual. The same information must be in the text of the page for screen readers, and nothing may need a moving element to be read or used.

## Do not

- Add a colour, duration or easing outside the tokens.
- Fetch a font, script or image from another site.
- Make the verdict, a score or a gate depend on the interface: it shows what the engine returned.
- Start an animation that cannot be skipped or that hides focus.
