bl_info = {
    "name": "Sakuga Bridge",
    "author": "Sakuga contributors",
    "version": (0, 1, 0),
    "blender": (4, 0, 0),
    "location": "3D Viewport > Sidebar > Sakuga",
    "description": "Localhost bridge for the Sakuga AI anime animation studio",
    "category": "Animation",
}

import bpy
from bpy.props import IntProperty, StringProperty

from . import bridge_server


class SakugaProps(bpy.types.PropertyGroup):
    host: StringProperty(name="Host", default="127.0.0.1", description="Loopback only")
    port: IntProperty(name="Port", default=9876, min=1024, max=65535)
    last_ping: StringProperty(name="Last ping", default="")


class SAKUGA_OT_start(bpy.types.Operator):
    bl_idname = "sakuga.start_server"
    bl_label = "Start Server"

    def execute(self, context):
        p = context.scene.sakuga
        try:
            bridge_server.start(p.host, p.port)
        except OSError as e:
            self.report({"ERROR"}, f"Could not bind port {p.port}: {e}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Sakuga listening on 127.0.0.1:{p.port}")
        return {"FINISHED"}


class SAKUGA_OT_stop(bpy.types.Operator):
    bl_idname = "sakuga.stop_server"
    bl_label = "Stop Server"

    def execute(self, context):
        bridge_server.stop()
        return {"FINISHED"}


class SAKUGA_OT_ping(bpy.types.Operator):
    bl_idname = "sakuga.test_ping"
    bl_label = "Test Ping"

    def execute(self, context):
        import json
        import socket
        p = context.scene.sakuga
        try:
            with socket.create_connection(("127.0.0.1", p.port), timeout=0.5) as s:
                # Handled by the timer on this very thread's next tick would deadlock,
                # so only verify the TCP listener accepts connections.
                s.sendall(b"")
            p.last_ping = "Listener reachable"
            self.report({"INFO"}, "Sakuga bridge reachable")
        except OSError as e:
            p.last_ping = f"Unreachable: {e}"
            self.report({"WARNING"}, p.last_ping)
        return {"FINISHED"}


class SAKUGA_PT_panel(bpy.types.Panel):
    bl_label = "Sakuga"
    bl_idname = "SAKUGA_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Sakuga"

    def draw(self, context):
        layout = self.layout
        p = context.scene.sakuga
        running = bridge_server.is_running()
        row = layout.row()
        row.label(text="Status:")
        row.label(text="Running" if running else "Stopped",
                  icon="CHECKMARK" if running else "X")
        col = layout.column()
        col.enabled = not running
        col.prop(p, "host")
        col.prop(p, "port")
        row = layout.row(align=True)
        row.operator("sakuga.start_server", icon="PLAY")
        row.operator("sakuga.stop_server", icon="PAUSE")
        layout.operator("sakuga.test_ping", icon="DRIVER")
        if p.last_ping:
            layout.label(text=p.last_ping)


_classes = (SakugaProps, SAKUGA_OT_start, SAKUGA_OT_stop, SAKUGA_OT_ping, SAKUGA_PT_panel)


def register():
    for c in _classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.sakuga = bpy.props.PointerProperty(type=SakugaProps)


def unregister():
    bridge_server.stop()
    del bpy.types.Scene.sakuga
    for c in reversed(_classes):
        bpy.utils.unregister_class(c)
