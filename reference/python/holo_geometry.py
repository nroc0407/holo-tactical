"""Engine-neutral geometry reference. Contract: docs/PORTING.md; no scene or renderer required."""
import math

import numpy as np


def heading_direction(heading):
    return np.array([math.cos(heading), 0.0, math.sin(heading)])


def rotate_plan(point, angle):
    x, z = point
    c, s = math.cos(angle), math.sin(angle)
    return np.array([x * c - z * s, x * s + z * c])


def convert_position(point, target):
    """Canonical +X ahead/+Y up/+Z right -> target's conventional axes and units."""
    x, y, z = point
    if target == 'unity':
        return np.array([z, y, x])
    if target == 'unreal':
        return np.array([x, z, y]) * 100.0
    raise ValueError(f'unknown target: {target}')


def transform_points(vertices, matrix):
    """Row-major 4x4 affine matrix, column-vector convention; translation in last column."""
    points = np.asarray(vertices, float).reshape(-1, 3)
    matrix = np.asarray(matrix, float).reshape(4, 4)
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def table_project(position, origin, offset, radius, reach, floor=.012, height=.45):
    p = np.asarray(position, float)
    centre = np.asarray(origin['position'], float)[[0, 2]] + offset
    plan = rotate_plan(p[[0, 2]] - centre, -origin['heading']) * (radius / reach)
    y = floor if p[1] < 5.0 else min(floor + .04 + p[1] * max(height / 4000.0, radius / reach), 1.0)
    return np.array([plan[0], y, plan[1]])


def table_drag(offset, delta, heading, radius, reach, limit=30000.0):
    moved = np.asarray(offset, float) - rotate_plan(np.asarray(delta) / (radius / reach), heading)
    length = np.linalg.norm(moved)
    return moved * (limit / length) if length > limit else moved


def table_pick(contacts, at, origin, offset, radius, reach, pick_radius=.035):
    """First contact wins equal distances; own ship excluded; radius test is strict."""
    best, nearest = '', pick_radius
    for contact in contacts:
        if contact['kind'] == 'own':
            continue
        point = table_project(contact['position'], origin, offset, radius, reach)[[0, 2]]
        distance = np.linalg.norm(point - at)
        if distance < nearest:
            best, nearest = contact['id'], distance
    return best


def _box(base, size):
    x, y, z = np.asarray(size) * [.5, 1.0, .5]
    corners = np.array([[x, 0, z], [-x, 0, z], [-x, 0, -z], [x, 0, -z]]) + base
    top = np.array([0, y, 0])
    return [[a, b] for i, a in enumerate(corners) for b in [corners[(i + 1) % 4]]] + [
        [a + top, corners[(i + 1) % 4] + top] for i, a in enumerate(corners)
    ] + [[a, a + top] for a in corners]


def silhouette(kind, size, beam=0.0):
    """Segment endpoints (n, 2, 3), canonical model frame. Order is not significant."""
    if kind in ('plane', 'drone'):
        s, l = size * .5, size * .8
        segments = [
            [[l * .55, 0, 0], [-l * .45, 0, 0]],
            [[l * .12, 0, 0], [-l * .08, 0, s]],
            [[l * .12, 0, 0], [-l * .08, 0, -s]],
            [[-l * .08, 0, s], [-l * .02, 0, 0]],
            [[-l * .08, 0, -s], [-l * .02, 0, 0]],
            [[-l * .36, 0, 0], [-l * .45, 0, s * .38]],
            [[-l * .36, 0, 0], [-l * .45, 0, -s * .38]],
            [[-l * .32, 0, 0], [-l * .45, s * .32, 0]],
        ]
    elif kind == 'missile':
        h, f = size * .5, size * .14
        segments = [[[h, 0, 0], [-h, 0, 0]]] + [
            [[-h * .7, 0, 0], tip] for tip in ([-h, f, 0], [-h, -f, 0], [-h, 0, f], [-h, 0, -f])
        ]
    else:
        h, b = size * .5, (beam if beam > 0 else size * .13) * .5
        freeboard, tower = size * .06, size * .12
        outline = [(h, 0), (h * .62, b), (-h * .9, b), (-h, b * .7),
                   (-h, -b * .7), (-h * .9, -b), (h * .62, -b)]
        bottom = np.array([[x, 0, z] for x, z in outline])
        lift = np.array([0, freeboard, 0])
        segments = []
        for i, a in enumerate(bottom):
            c = bottom[(i + 1) % len(bottom)]
            segments.extend([[a, c], [a + lift, c + lift], [a, a + lift]])
        segments.extend(_box(np.array([-size * .04, freeboard, 0]), [size * .22, tower, b * 2 * .55]))
        segments.append([[-size * .02, freeboard + tower, 0], [-size * .02, freeboard + tower * 1.8, 0]])
    return np.asarray(segments, float).reshape(-1, 2, 3)
