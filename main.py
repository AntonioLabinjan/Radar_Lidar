import math
import random
import tkinter as tk
from dataclasses import dataclass


CANVAS_W = 980
HEIGHT = 760
CONTROL_W = 360
PANEL_W = CANVAS_W // 2
FPS = 30

CENTER_Y = HEIGHT // 2 + 30
PAD = 38
WORLD_VIEW = 380.0
WORLD_BOUND = 345.0
DT = 1.0 / FPS

BG = "#0b1020"
CONTROL_BG = "#111827"
CONTROL_CARD = "#0f172a"
CARD_BG = "#172033"
TEXT = "#e5edf7"
MUTED = "#94a3b8"
GRID = "#25314d"
GROUND = "#334155"
GROUND_OUTLINE = "#64748b"
LIDAR = "#5eead4"
LIDAR_DIM = "#1b5f85"
RADAR = "#fb923c"
RADAR_LIGHT = "#fed7aa"
ROBOT = "#60a5fa"
ROBOT_OUTLINE = "#bfdbfe"


@dataclass
class Obstacle:
    x: float
    y: float
    r: float
    vx: float
    vy: float
    name: str
    rcs: float


class ToolTip:
    def __init__(self, widget, text, delay=350):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.after_id = None
        self.window = None

        widget.bind("<Enter>", self.schedule)
        widget.bind("<Leave>", self.hide)
        widget.bind("<ButtonPress>", self.hide)

    def schedule(self, event=None):
        self.cancel()
        self.after_id = self.widget.after(self.delay, self.show)

    def cancel(self):
        if self.after_id is not None:
            self.widget.after_cancel(self.after_id)
            self.after_id = None

    def show(self):
        if self.window is not None:
            return

        x = self.widget.winfo_rootx() + 22
        y = self.widget.winfo_rooty() + 24

        self.window = tk.Toplevel(self.widget)
        self.window.wm_overrideredirect(True)
        self.window.wm_geometry(f"+{x}+{y}")

        label = tk.Label(
            self.window,
            text=self.text,
            justify="left",
            bg="#020617",
            fg="#e2e8f0",
            relief="solid",
            borderwidth=1,
            padx=10,
            pady=8,
            wraplength=290,
            font=("Arial", 9),
        )
        label.pack()

    def hide(self, event=None):
        self.cancel()
        if self.window is not None:
            self.window.destroy()
            self.window = None


class RadarVsLidarDemo:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Radar vs Lidar Robotics Demo")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.heading = 0.0
        self.obstacles = []

        self.create_variables()
        self.create_layout()
        self.reset_world()

        self.root.bind("<space>", self.toggle_pause)
        self.root.bind("r", self.reset_world)
        self.root.bind("R", self.reset_world)
        self.root.bind("l", self.toggle_rays)
        self.root.bind("L", self.toggle_rays)
        self.root.bind("<Left>", lambda event: self.rotate(-0.12))
        self.root.bind("<Right>", lambda event: self.rotate(0.12))
        self.root.bind("a", lambda event: self.rotate(-0.12))
        self.root.bind("d", lambda event: self.rotate(0.12))

    def create_variables(self):
        self.paused_var = tk.BooleanVar(value=False)
        self.auto_rotate_var = tk.BooleanVar(value=True)
        self.show_rays_var = tk.BooleanVar(value=True)
        self.show_truth_var = tk.BooleanVar(value=True)
        self.show_cards_var = tk.BooleanVar(value=True)

        self.speed_var = tk.DoubleVar(value=1.0)

        self.lidar_rays_var = tk.IntVar(value=260)
        self.lidar_range_var = tk.DoubleVar(value=280.0)
        self.lidar_noise_var = tk.DoubleVar(value=0.45)
        self.lidar_dropout_var = tk.DoubleVar(value=0.025)

        self.radar_range_var = tk.DoubleVar(value=350.0)
        self.radar_fov_var = tk.DoubleVar(value=120.0)
        self.radar_range_noise_var = tk.DoubleVar(value=3.0)
        self.radar_angle_noise_var = tk.DoubleVar(value=2.2)
        self.radar_detection_strength_var = tk.DoubleVar(value=1.0)

    def create_layout(self):
        main = tk.Frame(self.root, bg=BG)
        main.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(
            main,
            width=CANVAS_W,
            height=HEIGHT,
            bg=BG,
            highlightthickness=0,
        )
        self.canvas.pack(side="left")

        self.control_shell = tk.Frame(main, width=CONTROL_W, height=HEIGHT, bg=CONTROL_BG)
        self.control_shell.pack(side="right", fill="y")
        self.control_shell.pack_propagate(False)

        self.control_canvas = tk.Canvas(
            self.control_shell,
            width=CONTROL_W - 16,
            height=HEIGHT,
            bg=CONTROL_BG,
            highlightthickness=0,
        )
        self.control_scrollbar = tk.Scrollbar(
            self.control_shell,
            orient="vertical",
            command=self.control_canvas.yview,
            bg="#1f2937",
            troughcolor=CONTROL_BG,
            activebackground="#334155",
        )
        self.control_canvas.configure(yscrollcommand=self.control_scrollbar.set)

        self.control_canvas.pack(side="left", fill="both", expand=True)
        self.control_scrollbar.pack(side="right", fill="y")

        self.controls = tk.Frame(self.control_canvas, bg=CONTROL_BG)
        self.control_window = self.control_canvas.create_window(
            (0, 0),
            window=self.controls,
            anchor="nw",
            width=CONTROL_W - 16,
        )

        self.controls.bind("<Configure>", self.update_scroll_region)
        self.control_canvas.bind("<Configure>", self.update_control_width)
        self.bind_mousewheel(self.control_canvas)

        self.build_controls()

    def update_scroll_region(self, event=None):
        self.control_canvas.configure(scrollregion=self.control_canvas.bbox("all"))

    def update_control_width(self, event):
        self.control_canvas.itemconfigure(self.control_window, width=event.width)

    def bind_mousewheel(self, widget):
        widget.bind_all("<MouseWheel>", self.on_mousewheel)
        widget.bind_all("<Button-4>", lambda event: self.control_canvas.yview_scroll(-1, "units"))
        widget.bind_all("<Button-5>", lambda event: self.control_canvas.yview_scroll(1, "units"))

    def on_mousewheel(self, event):
        self.control_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def build_controls(self):
        self.section_title("Robotics Sensor Demo")

        self.body_text(
            "Left: lidar creates many precise distance samples.\n"
            "Right: radar gives rougher detections, but also estimates relative velocity."
        )

        self.status_label = tk.Label(
            self.controls,
            text="",
            bg=CONTROL_BG,
            fg=TEXT,
            font=("Arial", 10, "bold"),
            anchor="w",
        )
        self.status_label.pack(fill="x", padx=14, pady=(4, 8))

        button_row = tk.Frame(self.controls, bg=CONTROL_BG)
        button_row.pack(fill="x", padx=14, pady=(0, 8))

        self.button(button_row, "Pause", self.toggle_pause).pack(
            side="left", fill="x", expand=True, padx=(0, 5)
        )
        self.button(button_row, "Reset Scene", self.reset_world).pack(
            side="left", fill="x", expand=True, padx=(5, 0)
        )

        self.toggle_row(
            "Show ground truth objects",
            self.show_truth_var,
            "The gray circles are the real objects in the scene. Turn this off to see only what the sensors measure.",
        )
        self.toggle_row(
            "Show lidar rays",
            self.show_rays_var,
            "Displays individual lidar beams. This makes line-of-sight behavior and surface sampling easier to understand.",
        )
        self.toggle_row(
            "Show explanation cards",
            self.show_cards_var,
            "Shows short explanation cards inside the visualization. Useful when presenting to people who are new to robotics sensors.",
        )
        self.toggle_row(
            "Auto-rotate radar heading",
            self.auto_rotate_var,
            "The radar does not have to cover 360 degrees. Rotating the heading makes its field of view easier to notice.",
        )

        self.section_title("Scene")
        self.slider(
            "Object speed",
            self.speed_var,
            0.1,
            3.0,
            0.1,
            "{:.1f}x",
            "Controls how fast all simulated objects move. Radar reacts strongly because it visualizes radial velocity.",
        )

        self.section_title("Lidar Parameters")
        self.slider(
            "Number of rays",
            self.lidar_rays_var,
            40,
            720,
            10,
            "{:.0f}",
            "More rays create a denser point cloud and smoother object outlines, but require more computation.",
        )
        self.slider(
            "Max range",
            self.lidar_range_var,
            120,
            360,
            10,
            "{:.0f} m",
            "Maximum distance where the lidar can return a measurement. Objects beyond this range are invisible to lidar.",
        )
        self.slider(
            "Distance noise",
            self.lidar_noise_var,
            0.0,
            3.0,
            0.05,
            "{:.2f} m",
            "Adds noise to measured distance. Real sensors are not perfect, although lidar is usually geometrically precise.",
        )
        self.slider(
            "Dropout probability",
            self.lidar_dropout_var,
            0.0,
            0.25,
            0.005,
            "{:.3f}",
            "Probability that a lidar ray fails to return a hit. This creates holes in the point cloud.",
        )

        self.section_title("Radar Parameters")
        self.slider(
            "Max range",
            self.radar_range_var,
            150,
            380,
            10,
            "{:.0f} m",
            "Radar can have strong range, but its position estimate is usually less detailed than lidar geometry.",
        )
        self.slider(
            "Field of view",
            self.radar_fov_var,
            30,
            180,
            5,
            "{:.0f} deg",
            "Angular sector covered by the radar. Objects outside the orange sector are not detected.",
        )
        self.slider(
            "Range noise",
            self.radar_range_noise_var,
            0.0,
            20.0,
            0.5,
            "{:.1f} m",
            "Noise in radar distance estimation. Increase it and radar detections become visibly messier.",
        )
        self.slider(
            "Angle noise",
            self.radar_angle_noise_var,
            0.0,
            10.0,
            0.25,
            "{:.2f} deg",
            "Noise in radar bearing estimation. A small angular error becomes a large spatial error at long distance.",
        )
        self.slider(
            "Detection strength",
            self.radar_detection_strength_var,
            0.2,
            2.0,
            0.1,
            "{:.1f}x",
            "Higher values make radar detections more likely. Lower values simulate a weaker radar or harder conditions.",
        )

        self.button(self.controls, "Reset Parameters", self.reset_parameters).pack(
            fill="x", padx=14, pady=(12, 8)
        )

        self.section_title("Keyboard")
        self.body_text("Space: pause | R: reset scene | L: toggle rays\nA/D or arrow keys: rotate radar manually")

        bottom_spacer = tk.Frame(self.controls, height=18, bg=CONTROL_BG)
        bottom_spacer.pack(fill="x")

    def section_title(self, text):
        label = tk.Label(
            self.controls,
            text=text,
            bg=CONTROL_BG,
            fg="#dbeafe",
            font=("Arial", 12, "bold"),
            anchor="w",
        )
        label.pack(fill="x", padx=14, pady=(13, 5))

    def body_text(self, text):
        label = tk.Label(
            self.controls,
            text=text,
            bg=CONTROL_BG,
            fg=MUTED,
            font=("Arial", 9),
            justify="left",
            anchor="w",
            wraplength=310,
        )
        label.pack(fill="x", padx=14, pady=(0, 8))

    def button(self, parent, text, command):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg="#1d4ed8",
            fg="#eff6ff",
            activebackground="#2563eb",
            activeforeground="#ffffff",
            relief="flat",
            padx=8,
            pady=8,
            cursor="hand2",
            font=("Arial", 9, "bold"),
        )

    def info_badge(self, parent, tooltip):
        badge = tk.Label(
            parent,
            text="i",
            bg="#243044",
            fg="#bfdbfe",
            width=2,
            font=("Arial", 9, "bold"),
            relief="flat",
            cursor="question_arrow",
        )
        ToolTip(badge, tooltip)
        return badge

    def toggle_row(self, text, var, tooltip):
        row = tk.Frame(
            self.controls,
            bg=CONTROL_CARD,
            highlightthickness=1,
            highlightbackground="#334155",
        )
        row.pack(fill="x", padx=14, pady=3)

        mark = tk.Label(
            row,
            width=2,
            bg="#1d4ed8",
            fg="#eff6ff",
            font=("Arial", 9, "bold"),
        )
        mark.pack(side="left", padx=(0, 8), fill="y")

        label = tk.Label(
            row,
            text=text,
            bg=CONTROL_CARD,
            fg=TEXT,
            font=("Arial", 9),
            anchor="w",
            cursor="hand2",
        )
        label.pack(side="left", fill="x", expand=True, pady=5)

        self.info_badge(row, tooltip).pack(side="right", padx=(6, 6))

        def redraw(*_):
            if var.get():
                mark.configure(text="✓", bg="#1d4ed8")
            else:
                mark.configure(text="", bg="#020617")

        def toggle(event=None):
            var.set(not var.get())

        for widget in (row, mark, label):
            widget.bind("<Button-1>", toggle)

        var.trace_add("write", redraw)
        redraw()

    def slider(self, text, var, low, high, resolution, fmt, tooltip):
        outer = tk.Frame(self.controls, bg=CONTROL_BG)
        outer.pack(fill="x", padx=14, pady=(5, 3))

        top = tk.Frame(outer, bg=CONTROL_BG)
        top.pack(fill="x")

        label = tk.Label(
            top,
            text=text,
            bg=CONTROL_BG,
            fg=TEXT,
            font=("Arial", 9),
            anchor="w",
        )
        label.pack(side="left", fill="x", expand=True)

        value_label = tk.Label(
            top,
            text=fmt.format(float(var.get())),
            bg=CONTROL_BG,
            fg="#bfdbfe",
            font=("Arial", 9, "bold"),
            width=10,
            anchor="e",
        )
        value_label.pack(side="left")

        self.info_badge(top, tooltip).pack(side="right", padx=(6, 0))

        def update_value(*_):
            value_label.configure(text=fmt.format(float(var.get())))

        scale = tk.Scale(
            outer,
            from_=low,
            to=high,
            resolution=resolution,
            orient="horizontal",
            variable=var,
            showvalue=False,
            command=lambda value: update_value(),
            bg=CONTROL_BG,
            fg=TEXT,
            troughcolor="#1f2937",
            activebackground="#60a5fa",
            highlightthickness=0,
            bd=0,
            sliderrelief="flat",
            length=300,
        )
        scale.pack(fill="x")

        var.trace_add("write", update_value)

    def reset_parameters(self):
        self.paused_var.set(False)
        self.auto_rotate_var.set(True)
        self.show_rays_var.set(True)
        self.show_truth_var.set(True)
        self.show_cards_var.set(True)
        self.speed_var.set(1.0)
        self.lidar_rays_var.set(260)
        self.lidar_range_var.set(280.0)
        self.lidar_noise_var.set(0.45)
        self.lidar_dropout_var.set(0.025)
        self.radar_range_var.set(350.0)
        self.radar_fov_var.set(120.0)
        self.radar_range_noise_var.set(3.0)
        self.radar_angle_noise_var.set(2.2)
        self.radar_detection_strength_var.set(1.0)

    def reset_world(self, event=None):
        self.obstacles = [
            Obstacle(-180, 120, 22, 13, -5, "car", 1.25),
            Obstacle(140, 95, 17, -7, -4, "bike", 0.85),
            Obstacle(75, -155, 26, -4, 11, "van", 1.45),
            Obstacle(-120, -110, 14, 9, 8, "person", 0.55),
            Obstacle(230, -20, 20, -11, 3, "truck", 1.70),
            Obstacle(-245, -10, 16, 8, -7, "scooter", 0.75),
        ]

    def toggle_pause(self, event=None):
        self.paused_var.set(not self.paused_var.get())

    def toggle_rays(self, event=None):
        self.show_rays_var.set(not self.show_rays_var.get())

    def rotate(self, amount):
        self.auto_rotate_var.set(False)
        self.heading = wrap_angle(self.heading + amount)

    def run(self):
        self.tick()
        self.root.mainloop()

    def tick(self):
        if not self.paused_var.get():
            self.update_world()

        self.draw()
        self.root.after(int(1000 / FPS), self.tick)

    def update_world(self):
        speed = self.speed_var.get()

        if self.auto_rotate_var.get():
            self.heading = wrap_angle(self.heading + 0.006 * max(0.25, speed))

        for obj in self.obstacles:
            obj.x += obj.vx * DT * speed
            obj.y += obj.vy * DT * speed

            if obj.x > WORLD_BOUND - obj.r:
                obj.x = WORLD_BOUND - obj.r
                obj.vx *= -1

            if obj.x < -WORLD_BOUND + obj.r:
                obj.x = -WORLD_BOUND + obj.r
                obj.vx *= -1

            if obj.y > WORLD_BOUND - obj.r:
                obj.y = WORLD_BOUND - obj.r
                obj.vy *= -1

            if obj.y < -WORLD_BOUND + obj.r:
                obj.y = -WORLD_BOUND + obj.r
                obj.vy *= -1

    def draw(self):
        self.canvas.delete("all")
        self.draw_background()
        lidar_hits = self.draw_lidar_panel()
        radar_hits = self.draw_radar_panel()
        self.draw_footer(lidar_hits, radar_hits)
        self.update_status(lidar_hits, radar_hits)

    def draw_background(self):
        self.canvas.create_rectangle(0, 0, CANVAS_W, HEIGHT, fill=BG, outline="")
        self.canvas.create_rectangle(0, 0, PANEL_W, HEIGHT, fill="#08111f", outline="")
        self.canvas.create_rectangle(PANEL_W, 0, CANVAS_W, HEIGHT, fill="#100f1f", outline="")
        self.canvas.create_line(PANEL_W, 0, PANEL_W, HEIGHT, fill="#26314f", width=2)

        self.panel_header(
            0,
            "LIDAR",
            "Precise distance rays -> dense point cloud",
            LIDAR,
        )
        self.panel_header(
            1,
            "RADAR",
            "Noisy detections -> range + relative velocity",
            RADAR,
        )

    def panel_header(self, panel, title, subtitle, color):
        left = panel * PANEL_W
        self.canvas.create_text(
            left + PANEL_W // 2,
            30,
            text=title,
            fill=TEXT,
            font=("Arial", 23, "bold"),
        )
        self.canvas.create_text(
            left + PANEL_W // 2,
            58,
            text=subtitle,
            fill=MUTED,
            font=("Arial", 10),
        )
        self.canvas.create_line(
            left + 70,
            78,
            left + PANEL_W - 70,
            78,
            fill=color,
            width=2,
        )

    def draw_lidar_panel(self):
        panel = 0
        lidar_range = self.lidar_range_var.get()

        self.draw_lidar_coverage(panel, lidar_range)
        self.draw_grid(panel)
        self.draw_range_rings(panel, lidar_range, "#20304e")

        if self.show_truth_var.get():
            self.draw_true_scene(panel)

        self.draw_robot(panel)
        points = self.simulate_lidar()

        if self.show_rays_var.get():
            for x, y, hit in points[::3]:
                sx0, sy0 = self.to_screen(0, 0, panel)
                sx1, sy1 = self.to_screen(x, y, panel)
                color = LIDAR_DIM if hit else "#12314f"
                self.canvas.create_line(sx0, sy0, sx1, sy1, fill=color)

        hits = 0
        for x, y, hit in points:
            if hit:
                hits += 1
                sx, sy = self.to_screen(x, y, panel)
                self.canvas.create_oval(
                    sx - 2,
                    sy - 2,
                    sx + 2,
                    sy + 2,
                    fill=LIDAR,
                    outline="",
                )

        if self.show_cards_var.get():
            self.info_card(
                panel,
                18,
                96,
                "What lidar shows",
                [
                    "Cyan dots are measured surface points.",
                    "More rays create a denser point cloud.",
                    "Object shape is clear; velocity is not direct.",
                ],
                LIDAR,
            )

        self.metric_card(
            panel,
            f"Lidar hits: {hits}",
            f"Rays: {int(self.lidar_rays_var.get())} | Noise: {self.lidar_noise_var.get():.2f} m",
            LIDAR,
        )
        return hits

    def draw_radar_panel(self):
        panel = 1

        self.draw_radar_fov(panel)
        self.draw_grid(panel)
        self.draw_range_rings(panel, self.radar_range_var.get(), "#38263b")

        if self.show_truth_var.get():
            self.draw_true_scene(panel)

        self.draw_robot(panel)
        detections = self.simulate_radar()

        for det in detections:
            x, y, measured_range, radial_velocity, confidence, name = det
            sx, sy = self.to_screen(x, y, panel)

            size = 7 + confidence * 11
            self.canvas.create_oval(
                sx - size,
                sy - size,
                sx + size,
                sy + size,
                outline=RADAR,
                width=2,
            )
            self.canvas.create_oval(
                sx - 3,
                sy - 3,
                sx + 3,
                sy + 3,
                fill=RADAR_LIGHT,
                outline="",
            )

            bearing = math.atan2(y, x)
            ux = math.cos(bearing)
            uy = math.sin(bearing)
            arrow_len = clamp(radial_velocity * 3.5, -42, 42)
            ex, ey = self.to_screen(x + ux * arrow_len, y + uy * arrow_len, panel)

            self.canvas.create_line(
                sx,
                sy,
                ex,
                ey,
                fill=RADAR,
                width=2,
                arrow=tk.LAST,
            )

            label = f"{name}: {measured_range:4.0f} m | vr={radial_velocity:+4.1f} m/s"
            self.canvas.create_text(
                sx + 9,
                sy - 17,
                text=label,
                anchor="w",
                fill=RADAR_LIGHT,
                font=("Arial", 9),
            )

        if self.show_cards_var.get():
            self.info_card(
                panel,
                18,
                96,
                "What radar shows",
                [
                    "Orange rings are approximate detections.",
                    "Position is noisier than lidar geometry.",
                    "Arrows show radial velocity: toward or away.",
                ],
                RADAR,
            )

        self.metric_card(
            panel,
            f"Radar detections: {len(detections)}",
            f"FOV: {self.radar_fov_var.get():.0f} deg | Noise: {self.radar_range_noise_var.get():.1f} m",
            RADAR,
        )
        return len(detections)

    def draw_lidar_coverage(self, panel, lidar_range):
        sx, sy = self.to_screen(0, 0, panel)
        sr = self.scale(lidar_range)
        self.canvas.create_oval(
            sx - sr,
            sy - sr,
            sx + sr,
            sy + sr,
            fill="#092334",
            outline="#164e63",
            stipple="gray12",
        )

    def draw_radar_fov(self, panel):
        radar_range = self.radar_range_var.get()
        radar_fov = math.radians(self.radar_fov_var.get())

        points = []
        sx, sy = self.to_screen(0, 0, panel)
        points.extend([sx, sy])

        steps = 40
        start = self.heading - radar_fov / 2
        end = self.heading + radar_fov / 2

        for i in range(steps + 1):
            a = start + (end - start) * i / steps
            x = math.cos(a) * radar_range
            y = math.sin(a) * radar_range
            px, py = self.to_screen(x, y, panel)
            points.extend([px, py])

        self.canvas.create_polygon(
            points,
            fill="#3b1f16",
            outline="#9a3412",
            stipple="gray25",
        )

    def draw_grid(self, panel):
        for value in [-300, -200, -100, 0, 100, 200, 300]:
            x1, y1 = self.to_screen(value, -WORLD_VIEW, panel)
            x2, y2 = self.to_screen(value, WORLD_VIEW, panel)
            self.canvas.create_line(x1, y1, x2, y2, fill="#132039")

            x1, y1 = self.to_screen(-WORLD_VIEW, value, panel)
            x2, y2 = self.to_screen(WORLD_VIEW, value, panel)
            self.canvas.create_line(x1, y1, x2, y2, fill="#132039")

        x1, y1 = self.to_screen(-WORLD_VIEW, 0, panel)
        x2, y2 = self.to_screen(WORLD_VIEW, 0, panel)
        self.canvas.create_line(x1, y1, x2, y2, fill=GRID, width=2)

        x1, y1 = self.to_screen(0, -WORLD_VIEW, panel)
        x2, y2 = self.to_screen(0, WORLD_VIEW, panel)
        self.canvas.create_line(x1, y1, x2, y2, fill=GRID, width=2)

    def draw_range_rings(self, panel, max_range, color):
        for ratio in [0.25, 0.5, 0.75, 1.0]:
            radius = max_range * ratio
            sx, sy = self.to_screen(0, 0, panel)
            sr = self.scale(radius)

            self.canvas.create_oval(
                sx - sr,
                sy - sr,
                sx + sr,
                sy + sr,
                outline=color,
                width=1,
            )
            self.canvas.create_text(
                sx + sr + 4,
                sy,
                text=f"{int(radius)} m",
                fill="#64748b",
                font=("Arial", 8),
                anchor="w",
            )

    def draw_true_scene(self, panel):
        for obj in self.obstacles:
            sx, sy = self.to_screen(obj.x, obj.y, panel)
            sr = self.scale(obj.r)

            self.canvas.create_oval(
                sx - sr,
                sy - sr,
                sx + sr,
                sy + sr,
                fill=GROUND,
                outline=GROUND_OUTLINE,
                width=2,
            )

            speed = self.speed_var.get()
            vx_end = obj.x + obj.vx * speed * 2.0
            vy_end = obj.y + obj.vy * speed * 2.0
            ex, ey = self.to_screen(vx_end, vy_end, panel)

            self.canvas.create_line(
                sx,
                sy,
                ex,
                ey,
                fill="#94a3b8",
                width=2,
                arrow=tk.LAST,
            )
            self.canvas.create_text(
                sx,
                sy + sr + 13,
                text=obj.name,
                fill="#cbd5e1",
                font=("Arial", 9),
            )

    def draw_robot(self, panel):
        sx, sy = self.to_screen(0, 0, panel)

        points = []
        shape = [(20, 0), (-14, 12), (-8, 0), (-14, -12)]

        for px, py in shape:
            rx = px * math.cos(self.heading) - py * math.sin(self.heading)
            ry = px * math.sin(self.heading) + py * math.cos(self.heading)
            qx, qy = self.to_screen(rx, ry, panel)
            points.extend([qx, qy])

        self.canvas.create_polygon(points, fill=ROBOT, outline=ROBOT_OUTLINE, width=2)

        hx, hy = self.to_screen(
            math.cos(self.heading) * 36,
            math.sin(self.heading) * 36,
            panel,
        )
        self.canvas.create_line(sx, sy, hx, hy, fill="#dbeafe", width=3, arrow=tk.LAST)

    def info_card(self, panel, x, y, title, lines, accent):
        left = panel * PANEL_W + x
        top = y
        width = 320
        height = 126

        self.canvas.create_rectangle(
            left,
            top,
            left + width,
            top + height,
            fill=CARD_BG,
            outline=accent,
            width=1,
        )
        self.canvas.create_text(
            left + 12,
            top + 16,
            text=title,
            anchor="w",
            fill=TEXT,
            font=("Arial", 10, "bold"),
        )

        y_pos = top + 45
        for line in lines:
            self.canvas.create_text(
                left + 14,
                y_pos,
                text=f"• {line}",
                anchor="w",
                fill=MUTED,
                font=("Arial", 9),
            )
            y_pos += 22

    def metric_card(self, panel, title, subtitle, accent):
        left = panel * PANEL_W + 18
        top = HEIGHT - 126
        width = PANEL_W - 36
        height = 56

        self.canvas.create_rectangle(
            left,
            top,
            left + width,
            top + height,
            fill="#101827",
            outline="#25314d",
        )
        self.canvas.create_rectangle(left, top, left + 5, top + height, fill=accent, outline="")
        self.canvas.create_text(
            left + 16,
            top + 17,
            text=title,
            anchor="w",
            fill=TEXT,
            font=("Arial", 11, "bold"),
        )
        self.canvas.create_text(
            left + 16,
            top + 39,
            text=subtitle,
            anchor="w",
            fill=MUTED,
            font=("Arial", 9),
        )

    def draw_footer(self, lidar_hits, radar_hits):
        status = "PAUSED" if self.paused_var.get() else "RUNNING"
        text = (
            f"{status} | Lidar hits: {lidar_hits} | Radar detections: {radar_hits} | "
            "Space: pause | R: reset | L: rays | A/D: radar heading"
        )
        self.canvas.create_text(
            CANVAS_W // 2,
            HEIGHT - 32,
            text=text,
            fill="#e2e8f0",
            font=("Arial", 10, "bold"),
        )

    def update_status(self, lidar_hits, radar_hits):
        status = "Paused" if self.paused_var.get() else "Running"
        heading = math.degrees(self.heading)
        self.status_label.configure(
            text=f"Status: {status} | Heading: {heading:+.0f} deg | Lidar: {lidar_hits} | Radar: {radar_hits}"
        )

    def simulate_lidar(self):
        points = []
        rays = max(20, int(self.lidar_rays_var.get()))
        max_range = self.lidar_range_var.get()
        noise = self.lidar_noise_var.get()
        dropout = self.lidar_dropout_var.get()

        for i in range(rays):
            angle = 2 * math.pi * i / rays
            best_t = max_range

            for obj in self.obstacles:
                t = ray_circle_intersection(0, 0, angle, obj)
                if t is not None and 0 <= t < best_t:
                    best_t = t

            hit = best_t < max_range

            if hit and random.random() < dropout:
                hit = False
                best_t = max_range

            if hit:
                best_t += random.gauss(0, noise)
                best_t = clamp(best_t, 0, max_range)

            x = math.cos(angle) * best_t
            y = math.sin(angle) * best_t
            points.append((x, y, hit))

        return points

    def simulate_radar(self):
        detections = []
        radar_range = self.radar_range_var.get()
        radar_fov = math.radians(self.radar_fov_var.get())
        range_noise_base = self.radar_range_noise_var.get()
        angle_noise_base = math.radians(self.radar_angle_noise_var.get())
        detection_strength = self.radar_detection_strength_var.get()
        speed = self.speed_var.get()

        for obj in self.obstacles:
            distance = math.hypot(obj.x, obj.y)
            if distance > radar_range:
                continue

            bearing = math.atan2(obj.y, obj.x)
            relative_angle = wrap_angle(bearing - self.heading)

            if abs(relative_angle) > radar_fov / 2:
                continue

            distance_factor = 1.0 - distance / radar_range
            detect_prob = (0.18 + 0.56 * distance_factor + 0.18 * obj.rcs) * detection_strength
            detect_prob = clamp(detect_prob, 0.03, 0.98)

            if random.random() > detect_prob:
                continue

            range_noise = random.gauss(0, range_noise_base + distance * 0.018)
            angle_noise = random.gauss(0, angle_noise_base + math.radians(distance * 0.006))

            measured_range = clamp(distance + range_noise, 0, radar_range)
            measured_bearing = bearing + angle_noise

            measured_x = math.cos(measured_bearing) * measured_range
            measured_y = math.sin(measured_bearing) * measured_range

            ux = math.cos(bearing)
            uy = math.sin(bearing)
            radial_velocity = (obj.vx * speed) * ux + (obj.vy * speed) * uy
            radial_velocity += random.gauss(0, 0.8)

            confidence = clamp(detect_prob, 0.0, 1.0)

            detections.append(
                (
                    measured_x,
                    measured_y,
                    measured_range,
                    radial_velocity,
                    confidence,
                    obj.name,
                )
            )

        return detections

    def to_screen(self, x, y, panel):
        left = panel * PANEL_W
        cx = left + PANEL_W / 2
        cy = CENTER_Y
        s = self.scale(1.0)
        return cx + x * s, cy - y * s

    def scale(self, value):
        usable = PANEL_W / 2 - PAD
        return value * usable / WORLD_VIEW


def ray_circle_intersection(ox, oy, angle, obj):
    dx = math.cos(angle)
    dy = math.sin(angle)

    fx = ox - obj.x
    fy = oy - obj.y

    b = 2 * (fx * dx + fy * dy)
    c = fx * fx + fy * fy - obj.r * obj.r

    disc = b * b - 4 * c
    if disc < 0:
        return None

    root = math.sqrt(disc)
    t1 = (-b - root) / 2
    t2 = (-b + root) / 2

    if t1 >= 0:
        return t1

    if t2 >= 0:
        return t2

    return None


def wrap_angle(angle):
    while angle > math.pi:
        angle -= 2 * math.pi

    while angle < -math.pi:
        angle += 2 * math.pi

    return angle


def clamp(value, low, high):
    return max(low, min(high, value))


if __name__ == "__main__":
    demo = RadarVsLidarDemo()
    demo.run()
