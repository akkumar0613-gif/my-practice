# 🎬 Blender Python Script — Neon Raat Scene Setup
# Run this inside Blender's Scripting tab (PC required)
# Creates a basic neon street scene for your documentary

import bpy
import math

# Clear existing mesh objects
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)

# --- Ground Plane ---
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
ground = bpy.context.active_object
ground.name = "WetStreet"

# Wet asphalt material
mat_ground = bpy.data.materials.new(name="WetAsphalt")
mat_ground.use_nodes = True
bsdf = mat_ground.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.05, 0.05, 0.08, 1)
bsdf.inputs["Roughness"].default_value = 0.15
bsdf.inputs["Specular"].default_value = 1.0
ground.data.materials.append(mat_ground)

# --- Neon Sign (Plane with Emission) ---
bpy.ops.mesh.primitive_plane_add(size=4, location=(5, 5, 3))
neon = bpy.context.active_object
neon.name = "NeonSign"
neon.rotation_euler = (math.radians(90), 0, math.radians(30))

mat_neon = bpy.data.materials.new(name="NeonPink")
mat_neon.use_nodes = True
bsdf_n = mat_neon.node_tree.nodes["Principled BSDF"]
bsdf_n.inputs["Emission Color"].default_value = (1.0, 0.0, 1.0, 1)  # Neon pink
bsdf_n.inputs["Emission Strength"].default_value = 15.0
bsdf_n.inputs["Roughness"].default_value = 0.0
neon.data.materials.append(mat_neon)

# --- Streetlamp (Point Light) ---
bpy.ops.object.light_add(type='POINT', location=(-5, -5, 4))
lamp = bpy.context.active_object
lamp.name = "Streetlamp"
lamp.data.energy = 100
lamp.data.color = (1.0, 0.85, 0.6)  # Warm yellow

# --- Fill Light (Blue ambient) ---
bpy.ops.object.light_add(type='AREA', location=(10, -10, 6))
fill = bpy.context.active_object
fill.name = "BlueFill"
fill.data.energy = 50
fill.data.color = (0.2, 0.4, 1.0)
fill.data.size = 10

# --- Camera ---
bpy.ops.object.camera_add(location=(0, -12, 3))
cam = bpy.context.active_object
cam.name = "CinematicCam"
cam.rotation_euler = (math.radians(75), 0, 0)
bpy.context.scene.camera = cam

# --- Render Settings ---
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.render.resolution_x = 1080
scene.render.resolution_y = 1920  # 9:16 vertical
scene.render.fps = 24
scene.frame_end = 24 * 15  # 15 seconds
scene.cycles.samples = 128

# --- Output ---
scene.render.filepath = "//neon_raat_render/"

print("✅ Neon Raat scene ready! Press F12 to render.")
print("📐 Resolution: 1080x1920 (9:16 vertical)")
print("🎬 Frames: 360 (15 seconds at 24fps)")