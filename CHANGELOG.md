# Changelog

## Unreleased

- Add Sobel outlines to the full-screen hologram: a screen-space depth pass over solid twins of the traced models draws the view-dependent outlines that feature edges miss (`sobel` in `palette.json`, on by default; Godot shader and plain GLSL).
- Document the exact portable snapshot/mesh, coordinate, silhouette, table, history, rendering and dump contracts (English/Korean).
- Add a versioned JSON schema, fixed numeric fixtures, a diagnostic binary/image and Python/Godot verification runners; no engine port is included.
- Fix the contour `--self-test` option; match Python feature-edge rounding/degenerate handling to Godot and handle empty meshes.
- Correct spec details for grid welding, table alpha floor, altitude threshold/action signals, animation clocks and blast colours.
- Tag new line dumps with v1/little-endian metadata; validate dump size, camera basis and numeric values while retaining legacy headers.
- Licence: MIT for code, CC BY 4.0 for models, images, documentation and data (credit is all that is asked).

## 0.1.0

- First release, extracted from the Theseus naval game.
- Engine-neutral spec (English and Korean), palette and symbol data.
- Godot 4.7 addon: feed interface, full-screen hologram, miniature table, wireframe tracer, contours, glow, headless line dump.
- Demo with a made-up battle (primitive models) and a trial scene with six game models.
- Python reference: feature edges, contours, line-dump renderer.
