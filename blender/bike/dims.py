"""Reference geometry of the BMW M 1000 RR (model year 2025, K66 platform).

Figures marked [BMW] are published BMW Motorrad technical data (see
docs/REFERENCE.md for sources).  Figures marked [derived] are computed from
published data; [est] are estimates measured from photographs / typical
superbike practice, used where BMW publishes nothing.

Coordinate frame: X forward, Y left, Z up, metres. Rear axle at X = 0.
"""
import math

import numpy as np

# ---------------------------------------------------------------- chassis [BMW]
WHEELBASE = 1.457            # [BMW] 1457 mm
STEER_HEAD_ANGLE = 66.1      # [BMW] steering head angle (deg from horizontal)
TRAIL = 0.0998               # [BMW-2023 data] ~99.8 mm
LENGTH = 2.085               # [BMW / spec sheets] overall length
SEAT_HEIGHT = 0.865          # [BMW UK] unladen
HEIGHT = 1.228               # [spec sheet] overall height (without mirrors)

# tyres: 120/70 ZR17 front, 200/55 ZR17 rear  [BMW]
RIM_R = 17 * 0.0254 / 2      # 215.9 mm bead seat radius
FRONT_TYRE_W = 0.120
REAR_TYRE_W = 0.200
R_FRONT = RIM_R + 0.70 * FRONT_TYRE_W   # [derived] 299.9 mm
R_REAR = RIM_R + 0.55 * REAR_TYRE_W     # [derived] 325.9 mm
FRONT_RIM_W = 3.50 * 0.0254  # [BMW] 3.50 x 17
REAR_RIM_W = 6.00 * 0.0254   # [BMW] 6.00 x 17

# brakes [BMW / widely reported]
FRONT_DISC_R = 0.160         # 320 mm floating discs
REAR_DISC_R = 0.110          # 220 mm

# chain 525, 17/46 sprockets [BMW: secondary ratio 2.706 = 46/17]
CHAIN_PITCH = 0.015875
FRONT_SPROCKET_T = 17
REAR_SPROCKET_T = 46

# ---------------------------------------------------------------- derived geometry
EPS = math.radians(90 - STEER_HEAD_ANGLE)          # rake from vertical 23.9 deg
AXIS_DIR = np.array([-math.sin(EPS), 0.0, math.cos(EPS)])  # up the steering axis
AXIS_NRM = np.array([math.cos(EPS), 0.0, math.sin(EPS)])   # forward, normal to axis
A_REAR = np.array([0.0, 0.0, R_REAR])
A_FRONT = np.array([WHEELBASE, 0.0, R_FRONT])
# fork offset from trail: trail = (R sin e - off) / cos e
FORK_OFFSET = R_FRONT * math.sin(EPS) - TRAIL * math.cos(EPS)   # [derived] ~31 mm
STEER_P0 = A_FRONT - FORK_OFFSET * AXIS_NRM        # steering axis point at axle level
FORK_Y = 0.105                                     # [est] half spacing of fork tubes


def on_axis(s):
    """Point on the steering axis, s metres above STEER_P0."""
    return STEER_P0 + s * AXIS_DIR


def on_fork(t, side=1):
    """Point on a fork tube axis, t metres above the front axle."""
    p = A_FRONT + t * AXIS_DIR
    return np.array([p[0], side * FORK_Y, p[2]])


LOWER_CLAMP_T = 0.50       # [est] fork leg station of lower triple clamp
UPPER_CLAMP_T = 0.655      # [est] top triple clamp
FORK_TOP_T = 0.70

SWINGARM_PIVOT = np.array([0.598, 0.0, 0.405])     # [est] from side photos
SWINGARM_LEN = float(np.linalg.norm(SWINGARM_PIVOT[[0, 2]] - A_REAR[[0, 2]]))

FRONT_SPROCKET = np.array([0.665, 0.098, 0.372])   # [est] left side, ahead of pivot
REAR_SPROCKET_Y = 0.098

CRANK = np.array([0.835, 0.0, 0.365])              # [est]
CYL_TILT = math.radians(32)                        # [est] forward cylinder inclination
CYL_DIR = np.array([math.sin(CYL_TILT), 0.0, math.cos(CYL_TILT)])

FRONT_TRAVEL = 0.120       # [BMW 2021 data] 120 mm
REAR_TRAVEL = 0.117        # [BMW 2021 data] 117 mm


def sprocket_radius(teeth, pitch=CHAIN_PITCH):
    return pitch / (2 * math.sin(math.pi / teeth))


if __name__ == "__main__":
    print("rake (deg from vertical)", math.degrees(EPS))
    print("fork offset", FORK_OFFSET)
    print("steer P0", STEER_P0)
    print("upper clamp", on_axis(UPPER_CLAMP_T))
    print("swingarm length", SWINGARM_LEN)
    print("sprockets", sprocket_radius(17), sprocket_radius(46))
    print("length check", (A_FRONT[0] + R_FRONT) - (-0.33))
