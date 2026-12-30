extends RefCounted
## The look's data (data/palette.json) and the map symbols (data/symbols.json), loaded once.
## Games may change `palette` entries before building views.

static var _dir := ""
static var _palette: Dictionary = {}
static var _symbols: Dictionary = {}


static func _data_path(file: String) -> String:
	if _dir.is_empty():
		var inst := new()
		_dir = (inst.get_script() as Script).resource_path.get_base_dir().path_join("data")
	return _dir.path_join(file)


static func palette() -> Dictionary:
	if _palette.is_empty():
		_palette = JSON.parse_string(FileAccess.get_file_as_string(_data_path("palette.json")))
	return _palette


static func colour(name: String) -> Color:
	var value: Array = palette()[name]
	return Color(float(value[0]), float(value[1]), float(value[2]), float(value[3]) if value.size() > 3 else 1.0)


## A symbol's segments as pairs of Vector2 in its unit square.
static func symbol(kind: String) -> PackedVector2Array:
	if _symbols.is_empty():
		var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(_data_path("symbols.json")))
		for key: String in data:
			if key.begins_with("_"): continue
			var pairs := PackedVector2Array()
			for segment: Array in data[key]:
				pairs.append(Vector2(float(segment[0]), float(segment[1])))
				pairs.append(Vector2(float(segment[2]), float(segment[3])))
			_symbols[key] = pairs
	return _symbols.get(kind, _symbols.get("boat", PackedVector2Array()))
