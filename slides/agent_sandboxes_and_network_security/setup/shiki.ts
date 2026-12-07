// Code highlighting. slidev-theme-dracula sets the 'dracula' Shiki theme for light and dark,
// which is unreadable on this deck's white slides (style.css recolours Dracula to tahta's
// "minimal" palette). Use Slidev's default themes instead, as the deck had under tahta.
import { defineShikiSetup } from '@slidev/types'

export default defineShikiSetup(() => ({
  themes: {
    light: 'vitesse-light',
    dark: 'vitesse-dark',
  },
}))
