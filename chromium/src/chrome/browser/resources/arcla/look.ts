// Copyright 2026 The Arcla Authors
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at http://mozilla.org/MPL/2.0/.

// A space's colours, light or dark, as the Firefox build's applyTheme
// (arcla.js) makes them (docs/firefox-design.md, "Light and dark"). Each of
// Arcla's pages (the sidebar, the command bar) calls followLook() once; the
// window's own background and buttons are painted by the browser with the
// same numbers (arcla_window_background.cc).

export interface SpaceColour {
  id: string;
  h: number;
  s: number;
}

// The eight colours a space can have (THEMES in arcla.js).
export const COLOURS: SpaceColour[] = [
  {id: 'lavender', h: 258, s: 72},
  {id: 'rose', h: 336, s: 78},
  {id: 'peach', h: 16, s: 88},
  {id: 'sand', h: 42, s: 72},
  {id: 'mint', h: 152, s: 46},
  {id: 'sky', h: 204, s: 78},
  {id: 'ocean', h: 228, s: 74},
  {id: 'graphite', h: 230, s: 7},
];

// Light: the design's lavender is #CFC2F2 with #2A2340 text and #4E4669 for
// quiet text. Dark: a deep shade of the same hue with near-white text.
export function lookOf(c: SpaceColour, dark: boolean): Record<string, string> {
  const {h, s} = c;
  if (dark) {
    return {
      '--arcla-bg1': `hsl(${h} ${s * 0.42}% 19%)`,
      '--arcla-bg2': `hsl(${h + 26} ${s * 0.46}% 13%)`,
      '--arcla-fg': `hsl(${h} 35% 96%)`,
      '--arcla-muted': `hsl(${h} 25% 78%)`,
      '--arcla-active-bg': `hsl(${h} 30% 96% / 0.2)`,
      '--arcla-accent': `hsl(${h} ${Math.max(s * 0.8, 8)}% 56%)`,
    };
  }
  return {
    '--arcla-bg1': `hsl(${h} ${s * 0.9}% 85%)`,
    '--arcla-bg2': `hsl(${h + 28} ${s * 0.9}% 84%)`,
    '--arcla-fg': `hsl(${h} 29% 19%)`,
    // The Firefox build's palette nudges hsl(h 20% 34%) for contrast; for
    // lavender that is this.
    '--arcla-muted': c.id === 'lavender' ? 'rgb(78 69 104)' :
                                           `hsl(${h} 20% 34%)`,
    '--arcla-active-bg': 'rgb(255 255 255 / 70%)',
    '--arcla-accent': `hsl(${h} ${Math.max(s * 0.8, 8)}% 52%)`,
  };
}

export function applyLook(c: SpaceColour, dark: boolean) {
  const root = document.documentElement;
  for (const [name, value] of Object.entries(lookOf(c, dark))) {
    root.style.setProperty(name, value);
  }
  root.setAttribute('arcla-mode', dark ? 'dark' : 'light');
}

// The colour of the space on screen; light or dark as the window is (the
// browser sets the window's colour mode from the space's Appearance: Auto
// leaves the browser's own, which follows the system by default).
let colour: SpaceColour = COLOURS[0]!;
const darkQuery = window.matchMedia('(prefers-color-scheme: dark)');

export function followLook() {
  const apply = () => applyLook(colour, darkQuery.matches);
  apply();
  darkQuery.addEventListener('change', apply);
}

// The window is on a space of this colour now.
export function setLookColour(id: string) {
  colour = COLOURS.find(c => c.id === id) ?? COLOURS[0]!;
  applyLook(colour, darkQuery.matches);
}

// The swatch a colour is shown with in the space's menu (swatchColor in
// arcla.js).
export function swatchOf(c: SpaceColour): string {
  return `linear-gradient(140deg, hsl(${c.h} ${c.s}% 80%), hsl(${c.h + 26} ${
      c.s}% 70%))`;
}
