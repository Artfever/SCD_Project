// Colours for 3D scenes. A script cannot read the light-dark() tokens of styles.css, and scenes sit
// on the dark stage panel in both themes, so these mirror the dark theme (see DESIGN.md).
export const palette = {
  accent: '#8aa6ff',
  go: '#6fd294',
  pivot: '#f0bd5c',
  noGo: '#ff8d85',
  unknown: '#a3afc0',
  line: '#2a3550',
} as const;
