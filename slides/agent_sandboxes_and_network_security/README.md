# Welcome to [Slidev](https://github.com/slidevjs/slidev)!

To start the slide show:

- `npm install`
- `npm run dev`
- visit <http://localhost:3030>

Edit the [slides.md](./slides.md) to see the changes.

To test the built deck (as CI does): `npm run build && npx playwright install chromium && npm test`, or `make slides/test` from the repository root. It opens every slide in Chromium and fails on a JavaScript or console error, a missing file or diagram, or an empty slide.

Learn more about Slidev at the [documentation](https://sli.dev/).

The deck is published to GitHub Pages at <https://candiedcode.github.io/agent_sandboxes/> by the Slides workflow ([.github/workflows/slides.yml](../../.github/workflows/slides.yml)) on every push to `main` that changes the slides or diagrams, once the build and smoke test pass. It's built for that path (`--base /agent_sandboxes/`); to test such a build locally: `npx slidev build --base /agent_sandboxes/ && BASE_PATH=/agent_sandboxes/ npm test`.
