#version 300 es
// Holo Tactical Sobel outlines (SPEC.md "Full-screen view") as a plain GLSL ES 3.0 full-screen pass,
// for engines other than Godot (godot/addons/holo_tactical/holo_sobel.gdshader is the same).
// Before it, draw every traced contact's solid model in its flat tint, with depth, on the
// background: `tints` is that picture and `distance_map` the distance in front of the camera (m)
// of each of its pixels, with empty background at the far plane or beyond. Blend the result over
// the background with its alpha, then add the hologram's lines without a depth test, then the glow.
// A 3x3 Sobel filter over the distance finds where it jumps; the line takes the tint of the
// nearest surface under the filter, and the solid models are painted over with the background.
precision highp float;

uniform sampler2D tints;
uniform sampler2D distance_map;
uniform vec2 resolution;          // pixels
uniform vec3 background;          // palette "background"
uniform float far;                // distances from here on are empty background
uniform float threshold;          // .02  Sobel step as a share of the nearest distance
uniform float thickness;          // 1.0  pixels between the filter's taps
uniform float strength;           // .9   times the flicker

in vec2 uv;
out vec4 colour;

void main() {
	vec2 step = thickness / resolution;
	float d[9];
	float nearest = 1e20;
	vec3 tint = vec3(0.0);
	for (int i = 0; i < 9; i++) {
		vec2 at = uv + vec2(float(i % 3 - 1), float(i / 3 - 1)) * step;
		d[i] = min(texture(distance_map, at).r, far);
		if (d[i] < nearest) {
			nearest = d[i];
			tint = texture(tints, at).rgb;
		}
	}
	float gx = d[2] + 2.0 * d[5] + d[8] - d[0] - 2.0 * d[3] - d[6];
	float gy = d[6] + 2.0 * d[7] + d[8] - d[0] - 2.0 * d[1] - d[2];
	float edge = smoothstep(threshold, threshold * 2.0, length(vec2(gx, gy)) / (4.0 * nearest));
	float twin = float(d[4] < far);
	colour = vec4(background + tint * edge * strength, max(edge, twin));
}
