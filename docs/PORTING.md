# Portable contract and verification, v1

This supplements [SPEC.md](../SPEC.md) with exact data and behavior conventions. English is the
normative text; [PORTING.ko.md](PORTING.ko.md) is the Korean companion. This repository ships a
Godot 4.7.1 reference and Python checks; it does not ship Unity or Unreal implementations.

## 1. Boundaries and coordinates

```text
game/scene adapter -> repeatable feed snapshot -> history + geometry -> coloured segments
                 -> model vertex/index arrays -> feature edges     -> renderer + glow
                                                                    -> optional line dump
```

Scene traversal, input devices, camera culling, GPU resources, worker scheduling and post-process
integration belong to the adapter. Geometry uses plain numbers; no scene handle belongs in an
interchange file. Gather immutable vertex/index arrays on the main thread before tracing on a
worker. A cache key must distinguish model revision and crease setting (Godot appends `@table`
for the 48-degree version). Use a new key for changed geometry while an older job is pending.

Canonical coordinates are right-handed: metres, seconds, radians, +X ahead, +Y up, +Z right.
Heading zero is +X, positive heading turns toward +Z. For model point `(x,y,z)` and heading `h`:

```text
forward(h) = (cos(h), 0, sin(h))
rotated(x,y,z,h) = (x*cos(h)-z*sin(h), y, x*sin(h)+z*cos(h))
world_point = contact_position + rotated(model_point, h)
```

These are canonical model axes, not a requirement to reorient an entire game's world. One useful
adapter convention is:

| Target convention | Canonical position `(x,y,z)` converted to target |
|---|---|
| Unity, +Z ahead, +Y up, metres | `(z,y,x)` |
| Unreal, +X ahead, +Z up, centimetres | `100*(x,z,y)` |

Apply the same axis mapping to velocities and directions (unit conversion only for velocity).
Transform rotations with a change-of-basis matrix, not by copying Euler angles. If `Q` is the
axis permutation and `s` the unit scale, the affine target transform is `C*M*inverse(C)` where
`C = diag-block(s*Q, 1)` and both local and world coordinates use that target convention. Both
permutations reverse handedness: account for normals, triangle winding and front-face culling.
Different imported model axes need their own adapter transform.

Official convention references: [Unity rotation/axes](https://docs.unity3d.com/6000.0/Documentation/Manual/QuaternionAndEulerRotationsInUnity.html),
[Unreal axes](https://dev.epicgames.com/documentation/en-us/unreal-engine/coordinate-system-and-spaces-in-unreal-engine),
[Unreal units](https://dev.epicgames.com/documentation/en-us/unreal-engine/units-of-measurement-in-unreal-engine).
The mappings above are this contract's adapter choices; no target engine was used to test them.

## 2. Snapshot and mesh interchange

[snapshot.schema.json](../reference/fixtures/snapshot.schema.json) is JSON Schema Draft 2020-12.
[snapshot.json](../reference/fixtures/snapshot.json) is a complete example. It is an optional
interchange/debug format, not a new requirement for the live Godot feed API.

| Field | Convention |
|---|---|
| `version` | Integer 1; reject unsupported versions |
| `time` | Finite, nonnegative seconds; view update delta is passed separately |
| `origin` | `position: [x,y,z]`, `heading: radians` |
| `contacts` | Required `id`, `kind`, `position`, `velocity`, `heading`, positive `size`; optional `beam`, `closing`, model fields |
| `rounds`, `runners`, `events` | Shapes from SPEC section 2, vectors encoded as numeric arrays |
| `terrain_contours` | `level` in metres and `ring: [[x,z],...]`; do not repeat the closing vertex |
| `shoals` | Explicit segment pairs `[[[x1,z1],[x2,z2]],...]`; flatten endpoints for the Godot feed |
| `models` | Object keyed by `model_key`; each value has `vertices: [[x,y,z],...]`, `triangles: [[i,j,k],...]` |

All top-level lists and `models` are present, even when empty. Numbers must be finite. Contact IDs
are unique within contacts; round IDs within rounds. IDs persist for the entity's lifetime.
Events have strictly increasing unique nonnegative integer IDs in each snapshot and across new
events in a session. JSON Schema checks structure; `verify_porting.py --snapshot` also checks
IDs, event ordering, index bounds, model references and affine transforms.

Flatten selected triangle surfaces into the model's local frame, applying child transforms before
export, and offset each surface's indices. Preserve source triangle order and original positions;
shared-cell welding happens later. Exclude invisible meshes, effects, decal planes/quads and
adapter-configured excluded subtrees. No skeleton deformation or animated child tracing is
specified: a cached trace is a snapshot of mesh arrays. Rebuild with a new key when shape changes.

Portable contacts use `model_key` and `model_to_world` together. The referenced model must exist.
`model_to_world` is a row-major 4x4 affine matrix, last row `[0,0,0,1]`, acting on column vectors;
translation is the last column and agrees with `position`. Full-view wireframes follow this entire
transform. Fallbacks use position and heading instead. The table uses the model's orthonormalized
orientation, the head-up rotation and its own display scale, discarding model-basis scale. Bake
authored scale into vertices when consistent dimensions in both views are required. The example's
scaled box transform deliberately exercises the full-view affine convention.

Feed reads are non-consuming and repeatable within a frame; several subsystems query them.
Events are retained for all readers, not removed by the first view. Full-view activation marks
currently available events as already seen; only newer IDs animate. Terrain contours are loaded
at view setup; static-grid rebuilds do not reload them. Recreate/reinitialize views when terrain
changes. Replay rewind starts fresh views/history and a new event-ID session.

## 3. Silhouettes and feature edges

`holo_geometry.silhouette` returns segment endpoints `(n,2,3)`. All dimensions below are metres.
Segment ordering and endpoint direction are immaterial when comparing geometry.

For a ship of length `L`, beam `B` (`0` or omitted -> `0.13*L`), let `h=L/2`, `b=B/2`,
`F=0.06*L`, `T=0.12*L`. Its closed xz hull outline is:

```text
(h,0), (.62*h,b), (-.9*h,b), (-h,.7*b), (-h,-.7*b), (-.9*h,-b), (.62*h,-b)
```

Draw this loop at y=0 and y=F, and connect corresponding vertices. Add the 12 edges of an
axis-aligned box with bottom centre `(-.04*L,F,0)` and size `(.22*L,T,.55*B)`.
Add a mast from `(-.02*L,F+T,0)` to `(-.02*L,F+1.8*T,0)`: **34 segments** total.

Aircraft/drone endpoints below are multiplied by wingspan `S`: **8 segments**.

| From / S | To / S |
|---|---|
| `(.44,0,0)` | `(-.36,0,0)` |
| `(.096,0,0)` | `(-.064,0,.5)` |
| `(.096,0,0)` | `(-.064,0,-.5)` |
| `(-.064,0,.5)` | `(-.016,0,0)` |
| `(-.064,0,-.5)` | `(-.016,0,0)` |
| `(-.288,0,0)` | `(-.36,0,.19)` |
| `(-.288,0,0)` | `(-.36,0,-.19)` |
| `(-.256,0,0)` | `(-.36,.16,0)` |

Missile endpoints are multiplied by length `L`: body `(.5,0,0)` to `(-.5,0,0)`;
four fins from `(-.35,0,0)` to `(-.5,+/-.14,0)` and `(-.5,0,+/-.14)`: **5 segments**.
For fallback aircraft/drone/missile yaw, use `atan2(velocity.z,velocity.x)` when horizontal speed
exceeds 0.5 m/s, otherwise the contact heading. Other kinds always use heading.

Feature-edge rules supplement SPEC section 6:

- Cell size 0.01 m. Component quantizer is `sign(v)*floor(abs(v)/0.01+0.5)`; keep the first
  original vertex in each integer xyz cell, not the cell centre. No neighbour-cell search.
- Skip welded repeated-index triangles and normals with squared length `< 1e-12`.
- Keep boundary edges and creases with `dot(first_normal,other_normal) < cos(crease_degrees)`.
  Equality is excluded. For nonmanifold edges, any later normal exceeding the crease retains it.
- The geometric edge multiset matters, not its ordering. Brightness floors are 0.18 full-screen
  and 0.15 table. Cache parameters must not mix 32-degree and 48-degree results.

Island rings require a single summit and a height crossing inside the supplied reach along each
ray. They do not describe arbitrary disconnected/multiple-peak terrain. Shoal marching squares
visits corners `(0,0),(1,0),(1,1),(0,1)` and edges in that order; crossing test is `(a<level)!=(b<level)`.
Two crossings form one segment; four crossings are paired `[0,1]` and `[2,3]`, without an asymptotic
decider. Preserve this choice to match ambiguous saddle cells.

## 4. Table projection and actions

Let `O` be origin xz, `V` the world-space view offset, `h` origin heading, `r=.62`, `R` selected
range and `s=r/R`. A 2D rotation uses `(x*cos(a)-z*sin(a), x*sin(a)+z*cos(a))`.

```text
plan(P) = rotate(P.xz - O - V, -h) * s
height_scale = max(.45/4000, s)
y(P,floor) = floor                                  if P.y < 5
             min(floor + .04 + P.y*height_scale, 1)  otherwise
drag_offset = limit_length(start_offset - rotate((at-start_at)/s, h), 30000)
terrain_y = .013 + level*max((.45/4000)*1.3, s)
```

Default contact floor is .012 for own ship, .02 for other contacts. Only horizontal distance
determines inclusion (`length(plan)<=r`) and selection. Selected text is horizontal distance to
origin, formatted to one decimal kilometre; altitude does not affect it. `pick` itself does not
perform a disc inclusion test: the input adapter normally limits hits to the table.

The fit is a multiplier of a silhouette already in metres. Let `d=max(size,1)`:

| Kind | Fit |
|---|---|
| own | `max(.055/d,s)` |
| boat | `max(clamp(size/270*.055,.02,.042)/d,s)` |
| boss | Same boat minimum times 1.3, then max with `s` |
| aircraft/drone | `max(.024/d,s)` |
| missile | `max(.016/d,s)` |

`pick(at)` excludes own ship, tests strict distance `<.035`, and keeps the first item on a tie.
Empty picks clear selection and still emit `pick`. `begin_drag` emits `pan`; `drag_to` emits `pan`
only with an active drag. `end_drag` emits `pick` only when maximum displacement is `<.012`, after
restoring the original offset; otherwise no additional event. `recenter` emits `center`.
`step_range` clamps to the range list and emits `zoom` even at a limit. Only zoom uses `inward`;
other actions pass false. Action points are table-local points transformed into world space.

`table_hit` transforms the world ray into the table frame, intersects y=.03 and accepts
`abs(direction.y)>=.0001`, `0<t<=4`, horizontal hit radius `<=1.05*r`. Supply a unit world ray
and a table transform with unit scale so `t` is in metres. A miss returns no hit (Godot uses INF).
There is no action event for this query. Current table clipping keeps a contour/trail segment only
when both endpoints are inside; it does not intersect segments with the circular border.

## 5. Time and history lifecycle

The full-screen view accumulates `dt` only while active; hiding freezes that animation clock.
The table uses feed time. Its floor flicker is `.85+.15*sin(time*23)`, distinct from the full-screen
palette flicker. Both views record wakes/tracks on every update, including while hidden/unwatched.
The table redraw timer runs only while watched, at most once per update, resetting to .15 seconds.

For wake sampling (boat/boss/own) and round sampling independently:

```text
timer starts at 0
timer -= dt
if timer <= 0:
    timer = interval                 # .5 wake; .08 round
    append current position once     # no interpolation or catch-up after a long frame
    keep newest capacity samples     # 60 wake; 40 round
    remove IDs absent in this read
```

The first update samples even if dt=0. Removed entities' histories disappear at the next sampling
tick; they do not fade out after deletion. Keep dt nonnegative. Using the exact update sequence,
not only the final feed time, is necessary when comparing histories across engines.

## 6. Rendering and line-dump comparison

For a comparable baseline use linear RGBA from palette JSON, unshaded vertex colours, alpha-weighted
additive RGB (`dst + src.rgb*src.a`), no shadows, no face culling, depth testing against opaque
scene depth and no depth writes from transparent lines. This corresponds to the Godot material's
unshaded/ADD/ALPHA settings and its default opaque-only depth draw. The selected range label bypasses
depth testing. Full-view mode isolates the hologram layer and disables fog/underwater effects.

With Sobel outlines on (SPEC section 8; the default), the full-screen view differs: opaque solid
twins write depth, the Sobel pass is drawn first among the transparent passes, and the full-screen
lines skip the depth test so the twins hide none of them. Sobel outlines exist only in the
rendered picture; a line dump does not contain them.

Use a nominal one-pixel line baseline, fixed viewport/FOV and fixed exposure, with auto-exposure,
motion blur and temporal jitter disabled during comparison. Line thickness/antialiasing are
backend choices in the current runtime, not portable pixel guarantees. Apply glow to the 3D view,
then the HUD; avoid a second bloom pass when comparing the supplied glow. The GLSL is an algorithm
reference; each target needs a matching render-pass/shader integration.

The CPU renderer has a separate three-Gaussian glow, exponential tone curve, seeded dither and
vignette. Its [axes.png](../reference/fixtures/line_dump/axes.png) is a visual diagnostic, not an
exact runtime shader screenshot. Geometry and colour vectors are the normative comparison.

Line dump v1 layout:

- UTF-8 JSON header plus little-endian IEEE-754 float32 binary; metadata `format_version=1`,
  `byte_order="little"`. Readers accept absent metadata as the legacy v1 layout.
- `vertices=N` is an even nonnegative integer. Binary length is exactly `28*N` bytes: all `3*N`
  position floats followed by all `4*N` RGBA floats, with no interleaving or padding.
- Position and camera share one canonical frame. Full view uses world; table uses table-local.
  Table transforms for this camera format must have unit scale (rigid transforms).
- `basis=[right.xyz,up.xyz,back.xyz]`; axes are unit, orthogonal and right-handed. Camera looks -Z.
  If `B` is the 3x3 matrix whose **rows** are those axes, `camera_point=B*(point-origin)` for column
  vectors, or `(points-origin) @ B.T` for row-vector arrays. This is storage of basis axes, not
  storage of an arbitrary engine's matrix memory.
- `fov` is vertical degrees, `near>0`, all numbers finite. With `f=1/tan(fov*pi/360)`,
  `depth=-camera.z`, `x_pixel=(camera.x*f/(width/height)/depth*.5+.5)*width`,
  `y_pixel=(.5-camera.y*f/depth*.5)*height`. Convert horizontal FOV before exporting.

V1 describes a centred symmetric perspective camera, not orthographic/off-axis/XR projections.
The current Godot writer reads `camera.fov` directly: use `KEEP_HEIGHT`, zero h/v offsets and a
unit-scale camera. Other adapters convert their projection into the v1 convention before export.
See the [Godot Camera3D FOV contract](https://docs.godotengine.org/en/stable/classes/class_camera3d.html#class-camera3d-property-fov).

The fixed axes fixture uses a rotated, translated camera to expose transpose/sign errors. A target
writer can reconstruct world endpoints as `origin + right*cx + up*cy + back*cz` from its documented
camera points and export colours in the same order.

## 7. Verification commands and limits

From the repository root, with Python 3.10+:

```bash
python -m pip install -r reference/python/requirements.txt
python reference/python/holo_edges.py --self-test
python reference/python/holo_contours.py --self-test
python reference/python/verify_porting.py
python reference/python/verify_porting.py --snapshot reference/fixtures/snapshot.json
python reference/python/verify_porting.py --dump reference/fixtures/line_dump/axes.json
python reference/python/holo_render.py reference/fixtures/line_dump out/verification --width 320 --height 180
```

`verify_porting.py` runs without Godot. [cases.json](../reference/fixtures/cases.json) stores expected
results independently of the evaluated functions: axes/heading transforms, rounding ties, exact
cube edge sets, empty/degenerate triangles, silhouette counts/bounds, head-up projection including
the 5 m threshold/cap, picking/dragging, cone/shoal contours and camera/colour/pixel vectors.
Default absolute tolerance is `1e-5`, relative tolerance zero; contours state their looser tolerances.
When comparing a target's diagnostic dump, RGBA allows `1/255` absolute error per channel because
Godot ImmediateMesh quantizes vertex colours to 8-bit channels before the float32 dump. Camera and
pixel vectors still use `1e-5`; the stored float32 fixture colours themselves are checked at `1e-5`.
Triangle/segment ordering is ignored for geometric edge comparisons; multiplicity is preserved.
Negative tests reject malformed snapshots, unresolved IDs/indices and malformed/truncated dumps.

To check the actual Godot code, use **4.7.1**. On this Windows workspace the supported headless
command is below; all runtime/cache/log paths stay project-local:

```powershell
$project = (Resolve-Path ./godot).Path
$runtime = Join-Path $project '.runtime'
New-Item -ItemType Directory -Force -Path "$runtime/appdata", "$runtime/localappdata", "$runtime/logs" | Out-Null
$env:APPDATA = "$runtime/appdata"
$env:LOCALAPPDATA = "$runtime/localappdata"
& 'C:\Users\Choi\Downloads\Godot_v4.7.1-stable_win64.exe\Godot_v4.7.1-stable_win64_console.exe' --headless --path $project --log-file "$runtime/logs/verify-porting.log" --script res://tools/verify_porting.gd
python reference/python/verify_porting.py --dump out/verification/godot_axes.json
```

On another machine use its Godot 4.7.1 console executable, always with `--headless --path` pointing
to the folder containing `project.godot`. Do not substitute the retired Godot 4.6.1 executable.
The GDScript checks use the same case file against the existing table, shapes, tracer and contours;
they additionally check history lifecycle, action signals, material depth settings and the actual
dump writer. The resulting axes dump is checked independently in Python. Scripts exit nonzero on
failure; compare the process exit code, not merely the presence of output files.

These checks cover the listed contract behaviors, not every contact type or complete scene. They
do not certify target-engine GPU passes, animated/skinned meshes, full battle determinism, large
scene performance or pixel equality. Existing `docs/preview/` images are art-direction references.
Before accepting a target port, replay the same input/update sequence, compare geometry first,
then assess the two rendered views at fixed camera/exposure using the rendering baseline above.
