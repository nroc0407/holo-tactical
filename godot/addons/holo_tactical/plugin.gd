@tool
extends EditorPlugin

func _enter_tree() -> void:
	add_custom_type("HoloTable3D", "Node3D", preload("holo_table.gd"), get_editor_interface().get_base_control().get_theme_icon("Node3D", "EditorIcons"))
	add_custom_type("HoloWorld3D", "Node3D", preload("holo_world.gd"), get_editor_interface().get_base_control().get_theme_icon("Node3D", "EditorIcons"))

func _exit_tree() -> void:
	remove_custom_type("HoloWorld3D")
	remove_custom_type("HoloTable3D")
