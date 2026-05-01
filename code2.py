from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple, Union

import tkinter as tk
from tkinter import messagebox, simpledialog

from PIL import Image, ImageDraw, ImageFont, ImageTk

@dataclass(frozen=True)
class Color:
    #简单的RGB颜色容器，实现绘图功能的颜色设置需求
    r: int
    g: int
    b: int

    def clamp(self) -> "Color":
        return Color(*(max(0, min(255, c)) for c in (self.r, self.g, self.b)))

    def to_tuple(self) -> Tuple[int, int, int]:
        return (self.r, self.g, self.b)

    def to_hex(self) -> str:
        return f"#{self.r:02x}{self.g:02x}{self.b:02x}"

@dataclass(frozen=True)
class Point:
    x: int
    y: int

@dataclass(frozen=True)
class Point3D:
    x: float
    y: float
    z: float

# ---------------------------------------------------------------------------
# 场景元素数据类
# ---------------------------------------------------------------------------

@dataclass
class RectangleItem:
    start: Point
    end: Point
    color: Color

@dataclass
class CircleItem:
    center: Point
    radius: int
    color: Color

@dataclass
class PolygonFillItem:
    points: List[Point]
    digits: str
    digit_color: Color
    border_color: Color

@dataclass
class PolylineItem:
    points: List[Point]
    color: Color

@dataclass
class CubeState:
    """保存立方体的变换矩阵与投影视距。"""
    matrix: List[List[float]]
    viewer_distance: float = 600.0

# ---------------------------------------------------------------------------
# 应用全局配置
# ---------------------------------------------------------------------------

@dataclass
class AppConfig:
    shape_color: Color = field(default_factory=lambda: Color(0, 0, 0))
    polygon_digit_color: Color = field(default_factory=lambda: Color(0, 0, 0))
    polygon_border_color: Color = field(default_factory=lambda: Color(0, 0, 0))
    student_digits: str = "000000000"
    translation_step: float = 1.0
    rotation_angle: float = 10.0

# ---------------------------------------------------------------------------
# 绘图表面与底层算法
# ---------------------------------------------------------------------------

class DrawingSurface:
    #封装PIL图像并提供光栅算法

    def __init__(self, canvas: tk.Canvas, width: int, height: int, background: Color):
        self.canvas = canvas
        self.background = background
        self.font = ImageFont.load_default()
        self.image = Image.new("RGB", (width, height), background.to_tuple())
        self.draw = ImageDraw.Draw(self.image)
        self.photo = ImageTk.PhotoImage(self.image)
        self.canvas_item = self.canvas.create_image(0, 0, anchor="nw", image=self.photo)
        self.width = width
        self.height = height

    def resize(self, width: int, height: int) -> None:
        self.width = max(1, width)
        self.height = max(1, height)
        self.image = Image.new("RGB", (self.width, self.height), self.background.to_tuple())
        self.draw = ImageDraw.Draw(self.image)
        self.refresh()

    def clear(self) -> None:
        self.draw.rectangle([(0, 0), (self.width, self.height)], fill=self.background.to_tuple())

    def refresh(self) -> None:
        self.photo = ImageTk.PhotoImage(self.image)
        self.canvas.itemconfig(self.canvas_item, image=self.photo)

    def put_pixel(self, x: int, y: int, color: Color) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.image.putpixel((x, y), color.to_tuple())

    def draw_line(self, p0: Point, p1: Point, color: Color) -> None:
        #Bresenham 直线算法
        x0, y0 = p0.x, p0.y
        x1, y1 = p1.x, p1.y
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.put_pixel(x0, y0, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def draw_rectangle(self, item: RectangleItem) -> None:
        #矩形的光栅化
        x0, y0 = item.start.x, item.start.y
        x1, y1 = item.end.x, item.end.y
        left, right = sorted((x0, x1))
        top, bottom = sorted((y0, y1))
        for y in range(top, bottom + 1):
            for x in range(left, right + 1):
                self.put_pixel(x, y, item.color)

    def draw_circle(self, item: CircleItem) -> None:
        #中点圆算法配合水平填充
        cx, cy = item.center.x, item.center.y
        r = max(0, item.radius)
        if r == 0:
            self.put_pixel(cx, cy, item.color)
            return
        x = r
        y = 0
        decision = 1 - r

        def draw_horizontal(cx0: int, cx1: int, y_pos: int) -> None:
            left, right = sorted((cx0, cx1))
            for x_pos in range(left, right + 1):
                self.put_pixel(x_pos, y_pos, item.color)

        while x >= y:
            draw_horizontal(cx - x, cx + x, cy + y)
            draw_horizontal(cx - x, cx + x, cy - y)
            draw_horizontal(cx - y, cx + y, cy + x)
            draw_horizontal(cx - y, cx + y, cy - x)
            y += 1
            if decision <= 0:
                decision += 2 * y + 1
            else:
                x -= 1
                decision += 2 * (y - x) + 1

    def draw_polygon_border(self, points: Sequence[Point], color: Color) -> None:
        for a, b in zip(points, points[1:] + points[:1]):
            self.draw_line(a, b, color)

    def scanline_fill(self, points: Sequence[Point], color: Color) -> None:
        if len(points) < 3:
            return
        edges = []
        min_y = min(p.y for p in points)
        max_y = max(p.y for p in points)
        for p1, p2 in zip(points, points[1:] + points[:1]):
            if p1.y == p2.y: continue
            if p1.y < p2.y:
                ymin, ymax, x_at_ymin = p1.y, p2.y, p1.x
                inv_slope = (p2.x - p1.x) / (p2.y - p1.y)
            else:
                ymin, ymax, x_at_ymin = p2.y, p1.y, p2.x
                inv_slope = (p1.x - p2.x) / (p1.y - p2.y)
            edges.append((ymin, ymax, x_at_ymin, inv_slope))
        for y in range(min_y, max_y + 1):
            intersections: List[float] = []
            for ymin, ymax, x0, inv_slope in edges:
                if ymin <= y < ymax:
                    intersections.append(x0 + (y - ymin) * inv_slope)
            intersections.sort()
            for i in range(0, len(intersections), 2):
                if i + 1 >= len(intersections): break
                x_start = math.ceil(intersections[i])
                x_end = math.floor(intersections[i + 1])
                for x in range(x_start, x_end + 1):
                    self.put_pixel(x, y, color)

    def draw_text(self, position: Tuple[int, int], text: str, color: Color) -> None:
        self.draw.text(position, text, fill=color.to_tuple(), font=self.font)

    def render(self, items: Iterable[object], preview: Optional[object] = None) -> None:
        self.clear()
        all_items = list(items)
        if preview: all_items.append(preview)
        for item in all_items:
            if isinstance(item, RectangleItem):
                self.draw_rectangle(item)
            elif isinstance(item, CircleItem):
                self.draw_circle(item)
            elif isinstance(item, PolylineItem):
                if len(item.points) >= 2:
                    for a, b in zip(item.points, item.points[1:]):
                        self.draw_line(a, b, item.color)
            elif isinstance(item, PolygonFillItem):
                self._draw_polygon_fill(item)
            elif isinstance(item, CubeState):
                self._draw_cube(item)
        self.refresh()

    def _draw_polygon_fill(self, item: PolygonFillItem) -> None:
        if len(item.points) < 3: return
        self.scanline_fill(item.points, self.background)
        self.draw_polygon_border(item.points, item.border_color)
        digits = item.digits.strip()
        if not digits: return
        
        text_width = len(digits) * 6
        text_height = 10
        min_x = max(0, min(p.x for p in item.points))
        max_x = min(self.width - 1, max(p.x for p in item.points))
        min_y = max(0, min(p.y for p in item.points))
        max_y = min(self.height - 1, max(p.y for p in item.points))

        for y in range(min_y, max_y + 1, text_height + 4):
            for x in range(min_x, max_x + 1, text_width + 6):
                if self._point_in_polygon(x + text_width//2, y + text_height//2, item.points):
                    self.draw_text((x, y), digits, item.digit_color)

    def _draw_cube(self, cube_state: CubeState) -> None:
        transformed_vertices = [apply_matrix(cube_state.matrix, v) for v in CUBE_VERTICES]
        projected = []
        for v in transformed_vertices:
            denom = cube_state.viewer_distance - v.z
            factor = cube_state.viewer_distance / (denom if denom > 1e-3 else 1e-3)
            projected.append(Point(int(self.width/2 + v.x*factor), int(self.height/2 - v.y*factor)))

        faces_to_draw = []
        for i, face in enumerate(CUBE_FACES):
            v0, v1, v2, v3 = [transformed_vertices[idx] for idx in face]
            normal = face_normal(v0, v1, v2)
            center = Point3D((v0.x+v1.x+v2.x+v3.x)/4, (v0.y+v1.y+v2.y+v3.y)/4, (v0.z+v1.z+v2.z+v3.z)/4)
            if dot_product(normal, center) < 0:
                faces_to_draw.append(((v0.z+v1.z+v2.z+v3.z)/4, i))

        faces_to_draw.sort()
        for _, idx in faces_to_draw:
            poly = [projected[vi] for vi in CUBE_FACES[idx]]
            self.scanline_fill(poly, CUBE_FACE_COLORS[idx])
            self.draw_polygon_border(poly, Color(0, 0, 0))

    @staticmethod
    def _point_in_polygon(x: int, y: int, points: Sequence[Point]) -> bool:
        inside = False
        j = len(points) - 1
        for i in range(len(points)):
            if ((points[i].y > y) != (points[j].y > y)) and \
               (x < (points[j].x - points[i].x) * (y - points[i].y) / (points[j].y - points[i].y) + points[i].x):
                inside = not inside
            j = i
        return inside

# ---------------------------------------------------------------------------
# 场景管理
# ---------------------------------------------------------------------------

class SceneManager:
    GROUPS = ("graphics", "fill", "cube")

    def __init__(self) -> None:
        self.layers: Dict[str, List[object]] = {group: [] for group in self.GROUPS}
        self.cube_state: Optional[CubeState] = None

    def clear_all(self) -> None:
        for items in self.layers.values(): items.clear()
        self.cube_state = None

    def add_rectangle(self, item: RectangleItem) -> None:
        self.layers["graphics"].append(item)

    def add_circle(self, item: CircleItem) -> None:
        self.layers["graphics"].append(item)

    def add_polygon_fill(self, item: PolygonFillItem) -> None:
        self.layers["fill"] = [item]

    def set_cube_state(self, state: CubeState) -> None:
        self.cube_state = state

    def has_content(self) -> bool:
        return any(self.layers[g] for g in self.GROUPS if g != "cube") or self.cube_state is not None

    def collect_items(self) -> List[object]:
        items = []
        for g in ["graphics", "fill"]: items.extend(self.layers[g])
        if self.cube_state: items.append(self.cube_state)
        return items

# ---------------------------------------------------------------------------
# 工具与交互逻辑
# ---------------------------------------------------------------------------

class Tool:
    def __init__(self, app: "GraphicsApp"): self.app = app
    def start(self): pass
    def finish(self): pass
    def on_mouse_down(self, e): pass
    def on_mouse_move(self, e): pass
    def on_mouse_up(self, e): pass
    def on_right_click(self, e): pass
    def on_double_click(self, e): pass
    def on_key_press(self, e): pass

class RectangleTool(Tool):
    def __init__(self, app):
        super().__init__(app)
        self.start_p = None

    def start(self): self.app.set_status("矩形：拖动左键创建，Esc 取消。")
    
    def on_mouse_down(self, e): self.start_p = Point(int(e.x), int(e.y))
    
    def on_mouse_move(self, e):
        if self.start_p:
            self.app.redraw(preview=RectangleItem(self.start_p, Point(int(e.x), int(e.y)), self.app.settings.shape_color))

    def on_mouse_up(self, e):
        if self.start_p:
            end_p = Point(int(e.x), int(e.y))
            if end_p != self.start_p:
                self.app.scene.add_rectangle(RectangleItem(self.start_p, end_p, self.app.settings.shape_color))
            self.start_p = None
            self.app.redraw()

class CircleTool(Tool):
    def __init__(self, app):
        super().__init__(app)
        self.center = None

    def start(self): self.app.set_status("圆：拖动左键设置半径，Esc 取消。")
    
    def on_mouse_down(self, e): self.center = Point(int(e.x), int(e.y))
    
    def on_mouse_move(self, e):
        if self.center:
            r = int(math.hypot(e.x - self.center.x, e.y - self.center.y))
            self.app.redraw(preview=CircleItem(self.center, r, self.app.settings.shape_color))

    def on_mouse_up(self, e):
        if self.center:
            r = int(math.hypot(e.x - self.center.x, e.y - self.center.y))
            if r > 0:
                self.app.scene.add_circle(CircleItem(self.center, r, self.app.settings.shape_color))
            self.center = None
            self.app.redraw()

class PolygonTool(Tool):
    def __init__(self, app):
        super().__init__(app)
        self.points = []

    def start(self): self.app.set_status("多边形：左键添加点，右键结束，Esc 取消。")
    
    def on_mouse_down(self, e):
        p = Point(int(e.x), int(e.y))
        self.points.append(p)
        self.app.redraw(preview=PolylineItem(self.points, Color(100, 100, 100)))

    def on_right_click(self, e):
        if len(self.points) >= 3:
            s = self.app.settings
            self.app.scene.add_polygon_fill(PolygonFillItem(list(self.points), s.student_digits, s.polygon_digit_color, s.polygon_border_color))
        self.points.clear()
        self.app.redraw()

class CubeTransformTool(Tool):
    def __init__(self, app, mode):
        super().__init__(app)
        self.mode = mode

    def start(self): self.app.set_status(f"变换：按 A 正向，L 负向，Esc 退出。")
    
    def on_key_press(self, e):
        k = e.keysym.lower()
        if k in ("a", "l"):
            d = 1.0 if k == "a" else -1.0
            cfg = self.app.settings
            if "translate" in self.mode:
                self.app.cube_controller.translate(self.mode[-1], cfg.translation_step * d)
            else:
                self.app.cube_controller.rotate(self.mode[-1], cfg.rotation_angle * d)
            self.app.scene.set_cube_state(self.app.cube_controller.state)
            self.app.redraw()
        elif e.keysym == "Escape": self.app.set_tool("cube", None, "就绪")

# ---------------------------------------------------------------------------
# 对话框与辅助函数
# ---------------------------------------------------------------------------

class RGBDialog(simpledialog.Dialog):
    def __init__(self, parent, title, initial):
        self.initial, self.result_color = initial, None
        self.vars = [tk.IntVar(value=getattr(initial, c)) for c in "rgb"]
        super().__init__(parent, title)
    def body(self, m):
        for i, l in enumerate("RGB"):
            tk.Label(m, text=l).grid(row=i, column=0)
            tk.Spinbox(m, from_=0, to=255, textvariable=self.vars[i]).grid(row=i, column=1)
    def apply(self): self.result_color = Color(*[v.get() for v in self.vars]).clamp()

class PolygonStyleDialog(simpledialog.Dialog):
    def __init__(self, parent, config):
        self.config, self.result = config, None
        self.d_var = tk.StringVar(value=config.student_digits)
        super().__init__(parent, "配置填充样式")
    def body(self, m):
        tk.Label(m, text="学号:").pack()
        tk.Entry(m, textvariable=self.d_var).pack()
    def apply(self): self.result = self.d_var.get()

# ---------------------------------------------------------------------------
# 矩阵运算与立方体定义
# ---------------------------------------------------------------------------

Matrix4 = List[List[float]]

def identity_matrix() -> Matrix4: return [[1 if i==j else 0 for j in range(4)] for i in range(4)]
def multiply_matrices(a, b): return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def translation_matrix(dx, dy, dz): return [[1,0,0,dx],[0,1,0,dy],[0,0,1,dz],[0,0,0,1]]
def scale_matrix(s): return [[s,0,0,0],[0,s,0,0],[0,0,s,0],[0,0,0,1]]
def rotation_matrix_x(a): c, s = math.cos(a), math.sin(a); return [[1,0,0,0],[0,c,-s,0],[0,s,c,0],[0,0,0,1]]
def rotation_matrix_y(a): c, s = math.cos(a), math.sin(a); return [[c,0,s,0],[0,1,0,0],[-s,0,c,0],[0,0,0,1]]
def rotation_matrix_z(a): c, s = math.cos(a), math.sin(a); return [[c,-s,0,0],[s,c,0,0],[0,0,1,0],[0,0,0,1]]

def apply_matrix(m, p):
    v = [p.x, p.y, p.z, 1.0]
    res = [sum(m[i][j]*v[j] for j in range(4)) for i in range(4)]
    return Point3D(res[0]/res[3], res[1]/res[3], res[2]/res[3])

CUBE_VERTICES = [Point3D(x,y,z) for x in [-1,1] for y in [-1,1] for z in [-1,1]]
CUBE_FACES = [(0,1,3,2), (4,6,7,5), (0,4,5,1), (2,3,7,6), (0,2,6,4), (1,5,7,3)]
CUBE_FACE_COLORS = [Color(255,100,100), Color(100,255,100), Color(100,100,255), Color(255,255,100), Color(255,100,255), Color(100,255,255)]

def face_normal(a, b, c):
    ux, uy, uz = b.x-a.x, b.y-a.y, b.z-a.z
    vx, vy, vz = c.x-a.x, c.y-a.y, c.z-a.z
    return Point3D(uy*vz-uz*vy, uz*vx-ux*vz, ux*vy-uy*vx)

def dot_product(a, b): return a.x*b.x + a.y*b.y + a.z*b.z

class CubeController:
    def __init__(self):
        self.pos, self.rot = [0.0, 0.0, 200.0], identity_matrix()
        self.state = CubeState(matrix=identity_matrix())
        self._update()
    def _update(self):
        t = translation_matrix(*self.pos)
        self.state.matrix = multiply_matrices(t, multiply_matrices(self.rot, scale_matrix(120)))
    def translate(self, axis, d):
        self.pos[{"x":0,"y":1,"z":2}[axis]] += d
        self._update()
    def rotate(self, axis, deg):
        m = {"x":rotation_matrix_x, "y":rotation_matrix_y, "z":rotation_matrix_z}[axis](math.radians(deg))
        self.rot = multiply_matrices(m, self.rot)
        self._update()

# ---------------------------------------------------------------------------
# 主程序
# ---------------------------------------------------------------------------

class GraphicsApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(" 图形绘制系统")
        self.geometry("800x600")
        self.settings, self.scene, self.cube_controller = AppConfig(), SceneManager(), CubeController()
        self.active_tool, self.status_var = None, tk.StringVar(value="就绪")
        
        self.canvas = tk.Canvas(self, bg="white")
        self.canvas.pack(fill="both", expand=True)
        self.surface = DrawingSurface(self.canvas, 800, 600, Color(255,255,255))
        tk.Label(self, textvariable=self.status_var, relief="sunken", anchor="w").pack(fill="x")
        
        self._build_menu()
        self.canvas.bind("<Button-1>", lambda e: self.active_tool and self.active_tool.on_mouse_down(e))
        self.canvas.bind("<B1-Motion>", lambda e: self.active_tool and self.active_tool.on_mouse_move(e))
        self.canvas.bind("<ButtonRelease-1>", lambda e: self.active_tool and self.active_tool.on_mouse_up(e))
        self.canvas.bind("<Button-3>", lambda e: self.active_tool and self.active_tool.on_right_click(e))
        self.bind("<Key>", lambda e: self.active_tool and self.active_tool.on_key_press(e))

    def _build_menu(self):
        m = tk.Menu(self)
        
        g_m = tk.Menu(m, tearoff=0)
        g_m.add_command(label="绘制矩形", command=lambda: self.set_tool("graphics", RectangleTool(self), "矩形"))
        g_m.add_command(label="绘制圆形", command=lambda: self.set_tool("graphics", CircleTool(self), "圆"))
        g_m.add_command(label="设置颜色", command=self.set_color)
        m.add_cascade(label="图形绘制", menu=g_m)

        f_m = tk.Menu(m, tearoff=0)
        f_m.add_command(label="绘制多边形", command=lambda: self.set_tool("fill", PolygonTool(self), "多边形"))
        f_m.add_command(label="设置学号", command=self.set_fill)
        m.add_cascade(label="区域填充", menu=f_m)

        c_m = tk.Menu(m, tearoff=0)
        c_m.add_command(label="绘制立方体", command=self.draw_cube)
        for a in "xyz": c_m.add_command(label=f"平移 {a}", command=lambda ax=a: self.set_tool("cube", CubeTransformTool(self, f"translate_{ax}"), "平移"))
        for a in "xyz": c_m.add_command(label=f"旋转 {a}", command=lambda ax=a: self.set_tool("cube", CubeTransformTool(self, f"rotate_{ax}"), "旋转"))
        m.add_cascade(label="三维变换", menu=c_m)

        m.add_command(label="清屏", command=self.clear)
        self.config(menu=m)

    def set_tool(self, group, tool, status):
        if self.active_tool: self.active_tool.finish()
        if self.scene.has_content() and group != "cube": self.clear()
        self.active_tool = tool
        self.active_tool.start()
        self.status_var.set(status)

    def redraw(self, preview=None): self.surface.render(self.scene.collect_items(), preview)
    
    def clear(self):
        self.scene.clear_all()
        self.redraw()
        self.status_var.set("画布已清空")

    def set_color(self):
        d = RGBDialog(self, "颜色", self.settings.shape_color)
        if d.result_color: self.settings.shape_color = d.result_color

    def set_fill(self):
        d = PolygonStyleDialog(self, self.settings)
        if d.result: 
            self.settings.student_digits = d.result
            self.title(f"CGWORK{d.result}")

    def draw_cube(self):
        self.scene.clear_all()
        self.scene.set_cube_state(self.cube_controller.state)
        self.redraw()

    def set_status(self, t): self.status_var.set(t)

if __name__ == "__main__":
    GraphicsApp().mainloop()