shader_type spatial;
// Holo Tactical Sobel outlines (SPEC.md "Full-screen view"): the outlines a model shows from where
// the camera stands, which the traced feature edges (holo_wireframe.gd) cannot give: the rim of a
// round hull has no crease. holo_world.gd draws every traced contact's solid twin in its flat tint,
// and this pass, on a quad covering the screen, runs a 3x3 Sobel filter over the depth those twins
// left. It paints the twins over with the background and adds a line in the nearest twin's tint
// wherever the depth jumps. It is drawn before the hologram's lines, which add on top.
// shaders/holo_sobel.glsl is the same for other engines.
render_mode unshaded, depth_test_disabled, depth_draw_never, cull_disabled, fog_disabled;

uniform sampler2D depth_texture : hint_depth_texture, filter_nearest, repeat_disable;
uniform sampler2D screen_texture : hint_screen_texture, filter_nearest, repeat_disable;
uniform vec3 background : source_color = vec3(.008, .02, .035);
// A line starts where the Sobel depth step is this share of the distance to the nearer surface,
// and is full at twice that.
uniform float threshold = .02;
// Distance between the filter's taps, in pixels.
uniform float thickness = 1.0;
uniform float strength = .9;

void vertex() {
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);
}

// Distance in front of the camera (m) at a screen position.
float metres(vec2 uv, mat4 unproject) {
	float depth = texture(depth_texture, uv).x;
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	vec4 view = unproject * vec4(vec3(uv, depth) * 2.0 - 1.0, 1.0);
#else
	vec4 view = unproject * vec4(uv * 2.0 - 1.0, depth, 1.0);
#endif
	return -view.z / view.w;
}

void fragment() {
	vec2 step = thickness / VIEWPORT_SIZE;
	float d[9];
	float nearest = 1e20;
	vec3 tint = vec3(0.0);
	for (int i = 0; i < 9; i++) {
		vec2 uv = SCREEN_UV + vec2(float(i % 3 - 1), float(i / 3 - 1)) * step;
		d[i] = metres(uv, INV_PROJECTION_MATRIX);
		if (d[i] < nearest) {
			nearest = d[i];
			tint = texture(screen_texture, uv).rgb;
		}
	}
	float gx = d[2] + 2.0 * d[5] + d[8] - d[0] - 2.0 * d[3] - d[6];
	float gy = d[6] + 2.0 * d[7] + d[8] - d[0] - 2.0 * d[1] - d[2];
	float edge = smoothstep(threshold, threshold * 2.0, length(vec2(gx, gy)) / (4.0 * nearest));
	// A twin under this pixel is painted over; empty background (depth 0, the far end in every
	// renderer) is left as it is.
	float twin = float(texture(depth_texture, SCREEN_UV).x > 0.0);
	ALBEDO = background + tint * edge * strength;
	ALPHA = max(edge, twin);
}
