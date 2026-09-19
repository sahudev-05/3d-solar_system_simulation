"""
CIS2708 Coursework 2 – 3D Solar System Animation
=================================================
A fully interactive 3D solar system built with PyOpenGL and pygame.

Controls:
  Mouse drag (LMB)  – orbit camera
  Scroll wheel      – zoom in / out
  W / S             – increase / decrease global animation speed
  P                 – pause / resume animation
  1-9               – focus camera on a planet (1=Mercury … 8=Neptune, 9=Sun)
  0                 – reset to default camera
  F                 – toggle wireframe / solid
  L                 – toggle lighting on/off
  I                 – toggle info overlay
  ESC               – quit
"""

import sys, math, os, time
import pygame
from pygame.locals import *

# ---------- OpenGL imports ----------
from OpenGL.GL import *
from OpenGL.GLU import *

# ============================================================
#  TEXTURE LOADER  (procedural fallback if no image files)
# ============================================================

def load_texture(filename):
    """Load a texture from disk; return a procedural checkerboard on failure."""
    try:
        surface = pygame.image.load(filename)
        surface = pygame.transform.flip(surface, False, True)
        data = pygame.image.tostring(surface, "RGBA", True)
        w, h = surface.get_size()
    except Exception:
        # Procedural 64×64 noise texture as fallback
        w, h = 64, 64
        pixels = []
        import random
        rng = random.Random(abs(hash(filename)))
        for _ in range(w * h):
            v = rng.randint(80, 255)
            pixels += [v, v // 2, 0, 255]
        data = bytes(pixels)

    tex_id = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tex_id)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, data)
    glGenerateMipmap(GL_TEXTURE_2D)
    return tex_id


def make_procedural_texture(r, g, b, noise=40, seed=0):
    """
    Generate a simple procedural texture with colour + noise
    and upload it to OpenGL. Returns a texture id.
    """
    import random
    rng = random.Random(seed)
    w, h = 128, 128
    pixels = []
    for _ in range(w * h):
        dr = rng.randint(-noise, noise)
        dg = rng.randint(-noise, noise)
        db = rng.randint(-noise, noise)
        pixels += [
            max(0, min(255, r + dr)),
            max(0, min(255, g + dg)),
            max(0, min(255, b + db)),
            255
        ]
    data = bytes(pixels)

    tex_id = glGenTextures(1)
    glBindTexture(GL_TEXTURE_2D, tex_id)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, data)
    glGenerateMipmap(GL_TEXTURE_2D)
    return tex_id


# ============================================================
#  SPHERE DRAWING  (UV-mapped so textures work correctly)
# ============================================================

_sphere_cache = {}

def draw_sphere(radius, slices=32, stacks=32):
    """Draw a UV-mapped sphere using a cached display list."""
    key = (radius, slices, stacks)
    if key not in _sphere_cache:
        dl = glGenLists(1)
        glNewList(dl, GL_COMPILE)
        for i in range(stacks):
            lat0 = math.pi * (-0.5 + i / stacks)
            lat1 = math.pi * (-0.5 + (i + 1) / stacks)
            z0, zr0 = math.sin(lat0), math.cos(lat0)
            z1, zr1 = math.sin(lat1), math.cos(lat1)
            glBegin(GL_QUAD_STRIP)
            for j in range(slices + 1):
                lng = 2 * math.pi * j / slices
                x, y = math.cos(lng), math.sin(lng)
                glNormal3f(x * zr0, y * zr0, z0)
                glTexCoord2f(j / slices, i / stacks)
                glVertex3f(radius * x * zr0, radius * y * zr0, radius * z0)
                glNormal3f(x * zr1, y * zr1, z1)
                glTexCoord2f(j / slices, (i + 1) / stacks)
                glVertex3f(radius * x * zr1, radius * y * zr1, radius * z1)
            glEnd()
        glEndList()
        _sphere_cache[key] = dl
    glCallList(_sphere_cache[key])

def draw_irregular(radius, noise=0.2):
    for i in range(20):
        glBegin(GL_TRIANGLE_FAN)
        for j in range(20):
            theta = 2 * math.pi * j / 20
            phi = math.pi * i / 20

            r = radius * (1 + random.uniform(-noise, noise))

            x = r * math.sin(phi) * math.cos(theta)
            y = r * math.cos(phi)
            z = r * math.sin(phi) * math.sin(theta)

            glVertex3f(x, y, z)
        glEnd()


# ============================================================
#  ORBIT RING  (thin line ring at a given radius)
# ============================================================

def draw_orbit_ring(radius, segments=128):
    glDisable(GL_LIGHTING)
    glDisable(GL_TEXTURE_2D)
    glColor4f(0.5, 0.5, 0.6, 0.4)
    glBegin(GL_LINE_LOOP)
    for i in range(segments):
        a = 2 * math.pi * i / segments
        glVertex3f(radius * math.cos(a), 0.0, radius * math.sin(a))
    glEnd()
    glEnable(GL_LIGHTING)


# ============================================================
#  STAR FIELD  (random points on a large sphere)
# ============================================================

def build_star_field(count=2000, radius=900.0, seed=42):
    """Return a display list id that draws a star field."""
    import random
    rng = random.Random(seed)
    dl = glGenLists(1)
    glNewList(dl, GL_COMPILE)
    glDisable(GL_LIGHTING)
    glDisable(GL_TEXTURE_2D)
    glPointSize(1.5)
    glBegin(GL_POINTS)
    for _ in range(count):
        theta = rng.uniform(0, 2 * math.pi)
        phi   = rng.uniform(0, math.pi)
        x = radius * math.sin(phi) * math.cos(theta)
        y = radius * math.sin(phi) * math.sin(theta)
        z = radius * math.cos(phi)
        bright = rng.uniform(0.6, 1.0)
        glColor3f(bright, bright, bright)
        glVertex3f(x, y, z)
    glEnd()
    glEnable(GL_LIGHTING)
    glEndList()
    return dl


# ============================================================
#  SATURN'S RINGS
# ============================================================

def draw_rings(inner, outer, tex_id, segments=200):
    glDisable(GL_LIGHTING)
    glEnable(GL_TEXTURE_2D)

    glBindTexture(GL_TEXTURE_2D, tex_id)
    glColor4f(1, 1, 1, 0.9)

    glBegin(GL_QUAD_STRIP)
    for i in range(segments + 1):
        angle = 2 * math.pi * i / segments
        x = math.cos(angle)
        z = math.sin(angle)

        # texture coordinates stretch across ring width
        glTexCoord2f(0, i / segments)
        glVertex3f(inner * x, 0, inner * z)

        glTexCoord2f(1, i / segments)
        glVertex3f(outer * x, 0, outer * z)

    glEnd()

    glEnable(GL_LIGHTING)

def draw_skybox(tex_id, radius=1000):
        glDisable(GL_LIGHTING)
        glDisable(GL_DEPTH_TEST)
        glEnable(GL_TEXTURE_2D)

        glPushMatrix()

        glBindTexture(GL_TEXTURE_2D, tex_id)
        glColor3f(1, 1, 1)

        quad = gluNewQuadric()
        gluQuadricTexture(quad, GL_TRUE)

        # Draw inside of sphere
        gluQuadricOrientation(quad, GLU_INSIDE)
        gluSphere(quad, radius, 64, 64)

        gluDeleteQuadric(quad)

        glPopMatrix()

        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)


# ============================================================
#  DATA CLASSES
# ============================================================

class Moon:
    """Represents a moon orbiting a planet."""
    def __init__(self, name, radius, orbital_distance, orbit_speed,
                 spin_speed, tex_id, tilt=0.0):
        self.name              = name
        self.radius            = radius
        self.orbital_distance  = orbital_distance
        self.orbit_speed       = orbit_speed   # degrees / sec
        self.spin_speed        = spin_speed    # degrees / sec
        self.tex_id            = tex_id
        self.tilt              = tilt          # orbital tilt (degrees)

        # Runtime state
        self.orbital_angle     = 0.0           # current angle around planet
        self.spin_angle        = 0.0           # current self-rotation

        # World position (updated each frame)
        self.world_x = 0.0
        self.world_y = 0.0
        self.world_z = 0.0

    def update(self, dt):
        self.orbital_angle = (self.orbital_angle + self.orbit_speed * dt) % 360.0
        self.spin_angle    = (self.spin_angle    + self.spin_speed  * dt) % 360.0

    def draw(self, parent_x, parent_y, parent_z):


        """Draw the moon relative to its parent planet's position."""
        glPushMatrix()
        glTranslatef(parent_x, parent_y, parent_z)
        glRotatef(self.tilt, 0, 0, 1)
        glRotatef(self.orbital_angle, 0, 1, 0)
        glTranslatef(self.orbital_distance, 0, 0)

        # Store world position for camera focus
        mv = glGetDoublev(GL_MODELVIEW_MATRIX)
        self.world_x = mv[3][0]
        self.world_y = mv[3][1]
        self.world_z = mv[3][2]

        # Spin the moon on its axis
        glRotatef(self.spin_angle, 0, 1, 0)
        glEnable(GL_TEXTURE_2D)
        glBindTexture(GL_TEXTURE_2D, self.tex_id)
        draw_sphere(self.radius)
        glPopMatrix()

class Planet:
    """Represents a planet (or the Sun) in the solar system."""
    def __init__(self, name, radius, orbital_distance, orbit_speed,
                 spin_speed, tex_id, tilt=0.0, has_rings=False,
                 emissive=False, colour=(1, 1, 1)):
        self.name              = name
        self.radius            = radius
        self.orbital_distance  = orbital_distance
        self.orbit_speed       = orbit_speed   # degrees / sec
        self.spin_speed        = spin_speed    # degrees / sec
        self.tex_id            = tex_id
        self.tilt              = tilt          # axial tilt (degrees)
        self.has_rings         = has_rings
        self.emissive          = emissive      # True for Sun
        self.colour            = colour

        # Runtime state
        self.orbital_angle     = 0.0
        self.spin_angle        = 0.0
        self.moons: list[Moon] = []

        # World position (updated each frame)
        self.world_x = 0.0
        self.world_y = 0.0
        self.world_z = 0.0

    def add_moon(self, moon: Moon):
        self.moons.append(moon)

    def update(self, dt):
        self.orbital_angle = (self.orbital_angle + self.orbit_speed * dt) % 360.0
        self.spin_angle    = (self.spin_angle    + self.spin_speed  * dt) % 360.0
        for m in self.moons:
            m.update(dt)

    def _get_position(self):
        """Elliptical orbit with slight inclination"""
        a = self.orbital_distance  # semi-major axis
        e = 0.1  # eccentricity (0 = circle)
        b = a * math.sqrt(1 - e ** 2)  # semi-minor axis

        angle = math.radians(self.orbital_angle)

        x = a * math.cos(angle)
        z = b * math.sin(angle)

        # small vertical tilt for realism
        y = math.sin(angle * 0.5) * 0.5

        return x, y, z


    def draw(self, lighting_on=True):
        x, y, z = self._get_position()
        self.world_x, self.world_y, self.world_z = x, y, z


        # Draw orbit ring (skip for Sun)
        if self.orbital_distance > 0:
            draw_orbit_ring(self.orbital_distance)

        glPushMatrix()
        glTranslatef(x, y, z)

        # Axial tilt
        glRotatef(self.tilt, 0, 0, 1)
        # Self-rotation
        glRotatef(self.spin_angle, 0, 1, 0)

        # ---------- Material / shading ----------
        if self.emissive:
            glDisable(GL_LIGHTING)
            glColor3f(*self.colour)
        else:
            if lighting_on:
                glEnable(GL_LIGHTING)

                glMaterialfv(GL_FRONT, GL_AMBIENT, [0.2, 0.2, 0.2, 1.0])
                glMaterialfv(GL_FRONT, GL_DIFFUSE, [1.0, 1.0, 1.0, 1.0])
                glMaterialfv(GL_FRONT, GL_SPECULAR, [0.5, 0.5, 0.5, 1.0])
                glMateriali(GL_FRONT, GL_SHININESS, 32)

            glColor3f(1, 1, 1)

        glEnable(GL_TEXTURE_2D)
        glBindTexture(GL_TEXTURE_2D, self.tex_id)
        draw_sphere(self.radius)

        if self.emissive and lighting_on:
            glEnable(GL_LIGHTING)

        # Saturn's rings
        if self.has_rings:
            glPushMatrix()
            glRotatef(90, 1, 0, 0)
            draw_rings(self.radius * 1.4, self.radius * 2.5, self.ring_texture)
            glPopMatrix()

        glPopMatrix()

        # Draw moons
        for m in self.moons:
            m.draw(x, y, z)

        if self.name in ["Mercury", "Mars"]:
            glMaterialfv(GL_FRONT, GL_SPECULAR, [0.05, 0.05, 0.05, 1.0])
            glMateriali(GL_FRONT, GL_SHININESS, 2)

        if self.name in ["Jupiter", "Saturn"]:
            glMaterialfv(GL_FRONT, GL_SPECULAR, [0.2, 0.2, 0.2, 1.0])
            glMateriali(GL_FRONT, GL_SHININESS, 10)

# ============================================================
#  INFO OVERLAY  (pygame HUD)
# ============================================================

class InfoOverlay:
    def __init__(self, screen_w, screen_h):
        self.w = screen_w
        self.h = screen_h
        self.font_large = pygame.font.SysFont("monospace", 18, bold=True)
        self.font_small = pygame.font.SysFont("monospace", 14)

    def draw(self, screen, planets, speed_mult, paused, focused_name,
             lighting_on, wireframe, fps):
        """Render the HUD onto the pygame surface (called after OpenGL swap)."""
        # --- top-left info ---
        lines = [
            f"FPS: {fps:.0f}",
            f"Speed: x{speed_mult:.1f}  {'[PAUSED]' if paused else ''}",
            f"Focus: {focused_name}",
            f"Lighting: {'ON' if lighting_on else 'OFF'}  "
            f"Wireframe: {'ON' if wireframe else 'OFF'}",
        ]
        y = 8
        for line in lines:
            surf = self.font_large.render(line, True, (220, 220, 255))
            screen.blit(surf, (10, y))
            y += 22

        # --- bottom-left controls ---
        controls = [
            "Mouse drag: orbit camera",
            "Scroll: zoom   W/S: speed",
            "P: pause   L: lighting",
            "F: wireframe   I: toggle HUD",
            "1-8: focus planet  9: Sun  0: reset",
            "ESC: quit",
        ]
        y = self.h - len(controls) * 18 - 10
        for c in controls:
            surf = self.font_small.render(c, True, (160, 200, 160))
            screen.blit(surf, (10, y))
            y += 18

        # --- planet list (right side) ---
        x_r = self.w - 220
        y = 8
        header = self.font_large.render("Bodies", True, (255, 220, 100))
        screen.blit(header, (x_r, y))
        y += 24
        for i, p in enumerate(planets):
            label = f"[{i+1 if i < 8 else ' '}] {p.name}"
            col = (255, 255, 100) if p.name == focused_name else (200, 200, 200)
            surf = self.font_small.render(label, True, col)
            screen.blit(surf, (x_r, y))
            y += 18
            for m in p.moons:
                surf = self.font_small.render(f"     ↳ {m.name}", True, (160, 160, 160))
                screen.blit(surf, (x_r, y))
                y += 16


# ============================================================
#  CAMERA
# ============================================================

class Camera:
    def __init__(self):
        self.reset()
        self.target_current = [0.0, 0.0, 0.0]
        self.target_goal = [0.0, 0.0, 0.0]

        self.distance_current = 180.0
        self.distance_goal = 180.0

        self.smooth_speed = 0.08

    def reset(self):
        self.distance_current = 180.0
        self.distance_goal = 180.0
        self.yaw = 30.0
        self.pitch = 25.0
        self.target_current = [0.0, 0.0, 0.0]
        self.target_goal = [0.0, 0.0, 0.0]

    def apply(self):
        # Smooth interpolation
        for i in range(3):
            self.target_current[i] += (self.target_goal[i] - self.target_current[i]) * self.smooth_speed

        self.distance_current += (self.distance_goal - self.distance_current) * self.smooth_speed

        glLoadIdentity()

        rad_yaw = math.radians(self.yaw)
        rad_pitch = math.radians(self.pitch)

        ex = self.target_current[0] + self.distance_current * math.cos(rad_pitch) * math.sin(rad_yaw)
        ey = self.target_current[1] + self.distance_current * math.sin(rad_pitch)
        ez = self.target_current[2] + self.distance_current * math.cos(rad_pitch) * math.cos(rad_yaw)

        gluLookAt(
            ex, ey, ez,
            self.target_current[0], self.target_current[1], self.target_current[2],
            0, 1, 0
        )

    def orbit(self, dx, dy):
        self.yaw   += dx * 0.4
        self.pitch  = max(-89, min(89, self.pitch + dy * 0.4))

    def zoom(self, delta):
        self.distance_goal = max(20, min(800, self.distance_goal - delta * 10))

    def focus_on(self, planet: Planet):
        self.target = [planet.world_x, planet.world_y, planet.world_z]
        self.distance = planet.radius * 6


# ============================================================
#  SOLAR SYSTEM  – scene assembly
# ============================================================

class SolarSystem:
    def __init__(self):
        self.planets: list[Planet] = []
        self._setup_textures()
        self._build_scene()
        self.star_list = build_star_field()

    # ---- texture creation ----
    def _setup_textures(self):
        # Try to load real textures; fall back to procedural ones
        tex_dir = os.path.join(os.path.dirname(__file__), "textures")
        def t(fname, r, g, b, noise=30, seed=0):
            path = os.path.join(tex_dir, fname)
            if os.path.isfile(path):
                return load_texture(path)
            return make_procedural_texture(r, g, b, noise, seed)

        self.tex = {
            "milkyway": t("milkyway.jpg", 10, 10, 30, 5, 30),
            "sun":      t("sun.jpg",      255, 160,  30, 60, 1),
            "mercury":  t("mercury.jpg",  140, 130, 115, 20, 2),
            "venus":    t("venus.jpg",    200, 160,  80, 30, 3),
            "earth":    t("earth.jpg",     30,  80, 200, 50, 4),
            "mars":     t("mars.jpg",     180,  70,  30, 25, 5),
            "jupiter":  t("jupiter.jpg",  200, 160, 100, 50, 6),
            "saturn":   t("saturn.jpg",   200, 170, 110, 40, 7),
            "uranus":   t("uranus.jpg",   100, 180, 200, 20, 8),
            "neptune":  t("neptune.jpg",   50,  80, 200, 20, 9),
            "moon":     t("moon.jpg",     180, 175, 165, 15, 10),
            "phobos":   t("phobos.jpg",   130, 110,  90, 15, 11),
            "deimos":   t("deimos.jpg",   120, 105,  85, 15, 12),
            "io":       t("io.jpg",       220, 200,  60, 40, 13),
            "europa":   t("europa.jpg",   160, 180, 200, 20, 14),
            "ganymede": t("ganymede.jpg", 150, 140, 120, 20, 15),
            "callisto": t("callisto.jpg", 100,  95,  85, 20, 16),
            "titan":    t("titan.jpg",    180, 130,  60, 25, 17),
            "saturn_ring": t("saturn_ring.png", 200, 170, 120, 10, 20),
        }

    # ---- scene data ----
    def _build_scene(self):
        T = self.tex

        # Sun (emissive, at origin)
        sun = Planet("Sun", radius=18, orbital_distance=0,
                     orbit_speed=0, spin_speed=5,
                     tex_id=T["sun"], emissive=True,
                     colour=(1.0, 0.9, 0.3))
        self.planets.append(sun)

        # ------ INNER PLANETS ------
        mercury = Planet("Mercury", radius=2.0, orbital_distance=30,
                         orbit_speed=47.9, spin_speed=3,
                         tex_id=T["mercury"], tilt=0.03)

        venus = Planet("Venus", radius=4.5, orbital_distance=50,
                       orbit_speed=35.0, spin_speed=-1.5,
                       tex_id=T["venus"], tilt=177.4)

        earth = Planet("Earth", radius=5.0, orbital_distance=72,
                       orbit_speed=29.8, spin_speed=20,
                       tex_id=T["earth"], tilt=23.4)
        earth.add_moon(Moon("Moon", radius=1.4, orbital_distance=10,
                            orbit_speed=120, spin_speed=5,
                            tex_id=T["moon"]))

        mars = Planet("Mars", radius=3.0, orbital_distance=100,
                      orbit_speed=24.1, spin_speed=18,
                      tex_id=T["mars"], tilt=25.2)
        mars.add_moon(Moon("Phobos", radius=0.5, orbital_distance=6,
                           orbit_speed=280, spin_speed=10,
                           tex_id=T["phobos"]))
        mars.add_moon(Moon("Deimos", radius=0.3, orbital_distance=9,
                           orbit_speed=180, spin_speed=8,
                           tex_id=T["deimos"]))

        # ------ OUTER PLANETS ------
        jupiter = Planet("Jupiter", radius=12.0, orbital_distance=145,
                         orbit_speed=13.1, spin_speed=50,
                         tex_id=T["jupiter"], tilt=3.1)
        for name, dist, spd in [("Io", 17, 200), ("Europa", 22, 150),
                                 ("Ganymede", 29, 100), ("Callisto", 37, 70)]:
            jupiter.add_moon(Moon(name, radius=1.2, orbital_distance=dist,
                                  orbit_speed=spd, spin_speed=8,
                                  tex_id=T[name.lower()]))

        saturn = Planet("Saturn", radius=10.0, orbital_distance=195,
                        orbit_speed=9.7, spin_speed=45,
                        tex_id=T["saturn"], tilt=26.7, has_rings=True)
        saturn.ring_texture = T["saturn_ring"]

        saturn.add_moon(Moon("Titan", radius=1.5, orbital_distance=22,
                             orbit_speed=80, spin_speed=6,
                             tex_id=T["titan"]))

        uranus = Planet("Uranus", radius=7.0, orbital_distance=245,
                        orbit_speed=6.8, spin_speed=30,
                        tex_id=T["uranus"], tilt=97.8)

        neptune = Planet("Neptune", radius=6.5, orbital_distance=290,
                         orbit_speed=5.4, spin_speed=28,
                         tex_id=T["neptune"], tilt=28.3)


        for p in [mercury, venus, earth, mars,
                  jupiter, saturn, uranus, neptune]:
            self.planets.append(p)

    # ---- update & draw ----
    def update(self, dt):
        for p in self.planets:
            p.update(dt)


    def draw(self, lighting_on=True):
        draw_skybox(self.tex["milkyway"])
        # Stars (always)
        glCallList(self.star_list)

        # Planets
        for p in self.planets:
            p.draw(lighting_on)


# ============================================================
#  MAIN APPLICATION
# ============================================================

def main():
    pygame.init()
    screen_w, screen_h = 1280, 720
    screen = pygame.display.set_mode(
        (screen_w, screen_h),
        DOUBLEBUF | OPENGL
    )
    pygame.display.set_caption("CIS2708 – 3D Solar System")

    # ---------- OpenGL setup ----------
    glEnable(GL_DEPTH_TEST)
    glEnable(GL_TEXTURE_2D)
    glEnable(GL_BLEND)
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
    glShadeModel(GL_SMOOTH)

    # Projection
    glMatrixMode(GL_PROJECTION)
    glLoadIdentity()
    gluPerspective(60.0, screen_w / screen_h, 0.5, 2000.0)
    glMatrixMode(GL_MODELVIEW)

    # ---------- Improved Lighting ----------
    glEnable(GL_LIGHTING)
    glEnable(GL_LIGHT0)

    # Sun as light source
    glLightfv(GL_LIGHT0, GL_POSITION, [0.0, 0.0, 0.0, 1.0])

    # Ambient (soft base light)
    glLightfv(GL_LIGHT0, GL_AMBIENT, [0.15, 0.15, 0.15, 1.0])

    # Diffuse (main brightness)
    glLightfv(GL_LIGHT0, GL_DIFFUSE, [1.0, 0.95, 0.85, 1.0])

    # Specular (shiny highlights)
    glLightfv(GL_LIGHT0, GL_SPECULAR, [1.0, 1.0, 1.0, 1.0])

    # Material response
    glEnable(GL_COLOR_MATERIAL)
    glColorMaterial(GL_FRONT, GL_AMBIENT_AND_DIFFUSE)

    glMaterialfv(GL_FRONT, GL_SPECULAR, [0.1, 0.1, 0.1, 1.0])
    glMateriali(GL_FRONT, GL_SHININESS, 5)

    # ---------- Scene & camera ----------
    solar_system = SolarSystem()
    camera       = Camera()
    overlay      = InfoOverlay(screen_w, screen_h)

    # ---------- App state ----------
    speed_mult   = 1.0
    paused       = False
    lighting_on  = True
    wireframe    = False
    show_info    = True
    focused_idx  = None          # None = no specific focus (default view)
    focused_name = "Free camera"

    mouse_dragging = False
    last_mouse     = (0, 0)
    clock          = pygame.time.Clock()
    prev_time      = time.time()

    # Spread planets' initial orbital angles so they're not all in a line
    for i, p in enumerate(solar_system.planets[1:], 1):
        p.orbital_angle = i * 40.0

    # ===================== MAIN LOOP =====================
    running = True
    while running:
        now = time.time()
        dt  = min(now - prev_time, 0.05) * speed_mult
        prev_time = now

        # ---------- Events ----------
        for event in pygame.event.get():
            if event.type == QUIT:
                running = False

            elif event.type == KEYDOWN:
                if event.key == K_ESCAPE:
                    running = False
                elif event.key == K_p:
                    paused = not paused
                elif event.key == K_w:
                    speed_mult = min(20.0, speed_mult + 0.5)
                elif event.key == K_s:
                    speed_mult = max(0.1, speed_mult - 0.5)
                elif event.key == K_l:
                    lighting_on = not lighting_on
                    if lighting_on:  glEnable(GL_LIGHTING)
                    else:            glDisable(GL_LIGHTING)
                elif event.key == K_f:
                    wireframe = not wireframe
                    glPolygonMode(GL_FRONT_AND_BACK,
                                  GL_LINE if wireframe else GL_FILL)
                elif event.key == K_i:
                    show_info = not show_info
                elif event.key == K_0:
                    camera.reset()
                    focused_name = "Free camera"
                    focused_idx  = None
                elif event.key in [K_1, K_2, K_3, K_4, K_5, K_6, K_7, K_8, K_9]:

                    if event.key == K_9:
                        # 9 = Sun
                        idx = 0
                    else:
                        # 1–8 = Mercury–Neptune
                        idx = (event.key - K_1) + 1

                    idx = min(idx, len(solar_system.planets) - 1)

                    focused_idx = idx
                    planet = solar_system.planets[idx]
                    focused_name = planet.name

                    # Zoom to planet
                    camera.target_goal = [planet.world_x, planet.world_y, planet.world_z]
                    camera.distance_goal = planet.radius * 6

                elif event.key == K_EQUALS:  # zoom in
                         camera.zoom(-1)

                elif event.key == K_MINUS:  # zoom out
                        camera.zoom(+1)

            elif event.type == MOUSEBUTTONDOWN:
                if event.button == 1:
                    mouse_dragging = True
                    last_mouse = event.pos
                elif event.button == 4:
                    camera.zoom(+1)
                elif event.button == 5:
                    camera.zoom(-1)

            elif event.type == MOUSEBUTTONUP:
                if event.button == 1:
                    mouse_dragging = False

            elif event.type == MOUSEMOTION:
                if mouse_dragging:
                    dx = event.pos[0] - last_mouse[0]
                    dy = event.pos[1] - last_mouse[1]
                    camera.orbit(dx, dy)
                    last_mouse = event.pos
                    focused_idx = None        # free the camera on drag
                    focused_name = "Free camera"



        # ---------- Update ----------
        if not paused:
            solar_system.update(dt)

        # If a planet is focused, keep camera locked on it
        # If a planet is focused, keep camera locked and smoothly zoom
        if focused_idx is not None:
            planet = solar_system.planets[focused_idx]
            camera.target_goal = [planet.world_x, planet.world_y, planet.world_z]
            camera.distance_goal = planet.radius * 6

            # Smooth zoom effect (feels more professional)
            desired_distance = planet.radius * 6


        # ---------- Draw (OpenGL) ----------
        glClearColor(0.0, 0.0, 0.02, 1.0)
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glMatrixMode(GL_MODELVIEW)
        camera.apply()

        # Sun glow (point light stays at origin always)
        glLightfv(GL_LIGHT0, GL_POSITION, [0.0, 0.0, 0.0, 1.0])


        solar_system.draw(lighting_on)

        # ---------- HUD (pygame surface overlay) ----------
        # ---------- HUD (pygame surface overlay) ----------
        if show_info:
            glDisable(GL_DEPTH_TEST)
            glDisable(GL_LIGHTING)
            glDisable(GL_TEXTURE_2D)

            # --- switch to 2D projection ---
            glMatrixMode(GL_PROJECTION)
            glPushMatrix()
            glLoadIdentity()
            glOrtho(0, screen_w, 0, screen_h, -1, 1)

            glMatrixMode(GL_MODELVIEW)
            glPushMatrix()
            glLoadIdentity()

            # --- draw pygame HUD ---
            hud = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
            overlay.draw(
                hud,
                solar_system.planets,
                speed_mult,
                paused,
                focused_name,
                lighting_on,
                wireframe,
                clock.get_fps()
            )

            hud_data = pygame.image.tostring(hud, "RGBA", True)
            glRasterPos2i(0, 0)
            glDrawPixels(screen_w, screen_h, GL_RGBA, GL_UNSIGNED_BYTE, hud_data)

            # --- restore matrices (IMPORTANT: only once each) ---


            # --- restore OpenGL state ---
            glEnable(GL_DEPTH_TEST)
            if lighting_on:
                glEnable(GL_LIGHTING)

            glMatrixMode(GL_PROJECTION)
            glPopMatrix()
            glMatrixMode(GL_MODELVIEW)
            glPopMatrix()

        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()