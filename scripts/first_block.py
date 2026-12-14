"""Run in Blender's Scripting workspace. Only update objects created by this lesson."""
import bpy

tag = "shanghai-guide/first-block"
collection = next((c for c in bpy.context.scene.collection.children if c.get("lesson") == tag), None)
if collection is None:
    collection = bpy.data.collections.new("City Lab · 01")
    collection["lesson"] = tag
    bpy.context.scene.collection.children.link(collection)
for obj in list(collection.objects):
    if obj.get("lesson") == tag and len(obj.users_collection) == 1:
        data = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if data and data.users == 0 and isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)
for i, h in enumerate([12, 24, 42]):
    vertices = [(x,y,z) for z in (0,h) for x,y in [(-5,-4),(5,-4),(5,4),(-5,4)]]
    faces = [(3,2,1,0),(4,5,6,7)]
    for a in range(4):
        b=(a+1)%4
        faces.append((a,b,b+4,a+4))
    mesh=bpy.data.meshes.new("Footprint")
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    tower=bpy.data.objects.new(f"Tower {h} m",mesh)
    collection.objects.link(tower)
    tower["lesson"]=tag
    tower["height_m"]=h
    tower.location=(i*16,12,0)
print("City Lab: 3 towers, 12 / 24 / 42 m")
