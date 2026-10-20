extends SceneTree
## Verify the actual Godot implementation against the same portable vectors used by Python.
## Godot 4.7.1 --headless --path godot --script res://tools/verify_porting.gd
const Table = preload("res://addons/holo_tactical/holo_table.gd")
const Shapes = preload("res://addons/holo_tactical/holo_shapes.gd")
const Wireframe = preload("res://addons/holo_tactical/holo_wireframe.gd")
const Contours = preload("res://addons/holo_tactical/holo_contours.gd")
const History = preload("res://addons/holo_tactical/holo_history.gd")
const Capture = preload("res://addons/holo_tactical/holo_capture.gd")
const World = preload("res://addons/holo_tactical/holo_world.gd")
var failures := 0
var checks := 0
var tolerance := .00001


class SnapshotFeed:
	extends "res://addons/holo_tactical/holo_feed.gd"
	var data: Dictionary = {}
	func origin() -> Dictionary:
		var p: Array = data.origin.position
		return {"position": Vector3(p[0], p[1], p[2]), "heading": data.origin.heading}
	func contacts() -> Array[Dictionary]:
		return _entries(data.contacts)
	func rounds() -> Array[Dictionary]:
		return _entries(data.rounds)
	func _entries(source: Array) -> Array[Dictionary]:
		var result: Array[Dictionary] = []
		for entry: Dictionary in source:
			var item := entry.duplicate(true)
			var p: Array = item.position
			item.position = Vector3(p[0], p[1], p[2])
			result.append(item)
		return result


func _initialize() -> void:
	call_deferred("_run")


func _check(ok: bool, label: String) -> void:
	checks += 1
	if not ok:
		failures += 1
		push_error("FAIL: " + label)


func _v3(p: Array) -> Vector3:
	return Vector3(p[0], p[1], p[2])


func _v2(p: Array) -> Vector2:
	return Vector2(p[0], p[1])


func _read(path: String) -> Dictionary:
	var value: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not value is Dictionary or (value as Dictionary).is_empty():
		push_error("Cannot read fixture: " + path)
		quit(1)
		return {}
	return value


func _trace(model: Dictionary, crease: float = 32.0) -> PackedVector3Array:
	var vertices := PackedVector3Array()
	for p: Array in model.vertices: vertices.append(_v3(p))
	var indices := PackedInt32Array()
	for triangle: Array in model.triangles:
		for index: float in triangle: indices.append(int(index))
	return Wireframe.trace([[vertices, indices]], crease)


func _run() -> void:
	var fixtures := ProjectSettings.globalize_path("res://../reference/fixtures")
	var snapshot := _read(fixtures.path_join("snapshot.json"))
	var cases := _read(fixtures.path_join("cases.json"))
	if snapshot.is_empty() or cases.is_empty(): return
	tolerance = float(cases.absolute_tolerance)
	var material := World.glow_material(Color.WHITE, true)
	_check(material.depth_draw_mode == BaseMaterial3D.DEPTH_DRAW_OPAQUE_ONLY and not material.no_depth_test, "line material depth policy")
	for case: Dictionary in cases.headings:
		_check((Basis(Vector3.UP, -float(case.heading)) * Vector3.RIGHT).distance_to(_v3(case.direction)) < tolerance, "heading direction")
	for case: Dictionary in cases.quantization:
		_check(Vector3i((_v3(case.point) / Wireframe.WELD).round()) == Vector3i(_v3(case.cell)), "quantization ties")
	var model: Dictionary = snapshot.models[cases.edges.model_key]
	for crease: float in [32.0, 48.0]:
		var lines := _trace(model, crease)
		_check(lines.size() / 2 == cases.edges.index_pairs.size(), "cube feature count")
		for pair: Array in cases.edges.index_pairs:
			var a := _v3(model.vertices[int(pair[0])])
			var b := _v3(model.vertices[int(pair[1])])
			var found := false
			for i: int in range(0, lines.size(), 2):
				if (lines[i].distance_to(a) < tolerance and lines[i + 1].distance_to(b) < tolerance) or (lines[i].distance_to(b) < tolerance and lines[i + 1].distance_to(a) < tolerance): found = true
			_check(found, "cube edge geometry")
	for key: String in ["tiny_triangle", "degenerate", "near_degenerate"]:
		_check(_trace(cases.edges[key]).size() / 2 == cases.edges[key].segments, key)
	for setting: Dictionary in cases.edges.crease_wedge.counts:
		_check(_trace(cases.edges.crease_wedge, float(setting.crease)).size() / 2 == setting.segments, "32/48 degree crease distinction")
	_check(Wireframe.trace([]).is_empty(), "empty mesh")
	for case: Dictionary in cases.shapes:
		var points := Shapes.for_contact({"kind": case.kind, "size": case.size, "beam": case.get("beam", 0.0)})
		var low := Vector3.INF
		var high := -Vector3.INF
		for point: Vector3 in points:
			low = low.min(point)
			high = high.max(point)
		_check(points.size() / 2 == case.segments, "silhouette segment count")
		_check(low.distance_to(_v3(case.minimum)) < tolerance and high.distance_to(_v3(case.maximum)) < tolerance, "silhouette bounds")
	var feed := SnapshotFeed.new()
	feed.data = snapshot
	var table := Table.new()
	root.add_child(table)
	table.feed = feed
	table.radius = float(cases.table.radius)
	table.holo_range = float(cases.table.reach)
	table.view_offset = _v2(cases.table.offset)
	for case: Dictionary in cases.table.points:
		_check(table._point(_v3(case.position), float(case.floor)).distance_to(_v3(case.expected)) < tolerance, "table projection")
	var actions: Array[String] = []
	table.acted.connect(func(kind: String, _at: Vector3, _inward: bool) -> void: actions.append(kind))
	for case: Dictionary in cases.table.picks:
		_check(str(table.pick(_v2(case.at)).get("id", "")) == str(case.id), "table pick")
	_check(actions.size() == cases.table.picks.size() and actions.all(func(action: String) -> bool: return action == "pick"), "pick signal")
	table.begin_drag(Vector2.ZERO)
	table.drag_to(_v2(cases.table.drag.delta))
	_check(table.view_offset.distance_to(_v2(cases.table.drag.expected_offset)) < .001, "head-up drag")
	table.end_drag()
	table.recenter()
	_check(table.view_offset == Vector2.ZERO and actions.back() == "center", "recenter")
	var rings := Contours.island_rings(func(p: Vector2) -> float: return 100.0 - p.length() / 5.0, Vector2.ZERO, 1000.0, [50.0])
	for p: Vector2 in rings[0].ring:
		_check(absf(p.length() - float(cases.contours.cone_radius)) < float(cases.contours.radius_tolerance), "cone contour")
	var shoals := Contours.shoal_lines(func(p: Vector2) -> float: return minf(60.0, p.length() / 10.0), Vector2.ZERO, 1000.0, [20.0])
	_check(shoals.size() > 40, "shoal segments")
	for p: Vector2 in shoals:
		_check(absf(p.length() - float(cases.contours.shoal_radius)) < float(cases.contours.shoal_tolerance), "shoal contour")
	# Actual history lifecycle: immediate sample, one sample after a long frame, prune on sampling.
	var history := History.new()
	history.record(feed, 0.0)
	_check(history.wakes.size() == 2 and history.tracks.size() == 1, "initial history")
	history.record(feed, 2.0)
	_check(history.wakes.own.points.size() == 2 and history.tracks.r1.points.size() == 2, "no history catch-up")
	feed.data = snapshot.duplicate(true)
	feed.data.contacts = []
	feed.data.rounds = []
	history.record(feed, .51)
	_check(history.wakes.is_empty() and history.tracks.is_empty(), "history prune")
	# Check the portable matrix's column-vector interpretation against Transform3D.
	var m: Array = snapshot.contacts[1].model_to_world
	var frame := Transform3D(Basis(Vector3(m[0][0], m[1][0], m[2][0]), Vector3(m[0][1], m[1][1], m[2][1]), Vector3(m[0][2], m[1][2], m[2][2])), Vector3(m[0][3], m[1][3], m[2][3]))
	_check((frame * _v3(cases.model_transform.point)).distance_to(_v3(cases.model_transform.world)) < tolerance, "model transform")
	# Capture the actual Godot writer into ignored local output; Python can read it independently.
	var camera := Camera3D.new()
	root.add_child(camera)
	camera.position = Vector3(10, 0, 0)
	camera.basis = Basis(Vector3(0, 0, -1), Vector3.UP, Vector3.RIGHT)
	camera.fov = 90.0
	camera.near = .1
	table.setup(feed)
	table._mesh.surface_begin(Mesh.PRIMITIVE_LINES)
	for i: int in cases.dump.camera_points.size():
		var c: Array = cases.dump.colours[i]
		table._mesh.surface_set_color(Color(c[0], c[1], c[2], c[3]))
		table._mesh.surface_add_vertex(camera.global_transform * _v3(cases.dump.camera_points[i]))
	table._mesh.surface_end()
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://../out/verification"))
	Capture.dump(table, camera, ProjectSettings.globalize_path("res://../out/verification/godot_axes"))
	print("porting fixtures: %d checks, %d failures" % [checks, failures])
	quit(1 if failures else 0)
