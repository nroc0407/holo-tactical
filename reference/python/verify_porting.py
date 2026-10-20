"""Check portable fixtures and reference algorithms. Run from any directory; exits nonzero on failure.

  python reference/python/verify_porting.py
  python reference/python/verify_porting.py --snapshot path/to/export.json
"""
import argparse
import copy
import json
import math
from pathlib import Path
import tempfile
import unittest

import jsonschema
import numpy as np

from holo_contours import island_rings, shoal_lines
from holo_edges import feature_edges, weld_cells
from holo_geometry import (convert_position, heading_direction, silhouette, table_drag,
                           table_pick, table_project, transform_points)
from holo_render import load, project, to_camera

FIXTURES = Path(__file__).resolve().parents[1] / 'fixtures'


def read_json(path):
    def invalid(value):
        raise ValueError(f'non-finite JSON number: {value}')
    return json.loads(Path(path).read_text(encoding='utf8'), parse_constant=invalid)


def validate_snapshot(snapshot):
    """Schema plus relationships that JSON Schema cannot express."""
    schema = read_json(FIXTURES / 'snapshot.schema.json')
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(snapshot)

    def finite(value):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError('snapshot numbers must be finite')
        if isinstance(value, dict):
            for child in value.values():
                finite(child)
        elif isinstance(value, list):
            for child in value:
                finite(child)
    finite(snapshot)
    for key in ('contacts', 'rounds'):
        ids = [entry['id'] for entry in snapshot[key]]
        if len(set(ids)) != len(ids):
            raise ValueError(f'duplicate {key} id')
    events = [entry['id'] for entry in snapshot['events']]
    if events != sorted(set(events)):
        raise ValueError('events must have strictly increasing IDs')
    for name, model in snapshot['models'].items():
        if any(index >= len(model['vertices']) for tri in model['triangles'] for index in tri):
            raise ValueError(f'model {name}: triangle index out of range')
    for contact in snapshot['contacts']:
        if 'model_key' not in contact:
            continue
        if contact['model_key'] not in snapshot['models']:
            raise ValueError(f"unresolved model_key: {contact['model_key']}")
        matrix = np.asarray(contact['model_to_world'], float)
        if not np.allclose(matrix[3], [0, 0, 0, 1], atol=1e-8, rtol=0):
            raise ValueError('model_to_world must be affine')
        if not np.allclose(matrix[:3, 3], contact['position'], atol=1e-5, rtol=0):
            raise ValueError('model translation must equal contact position')


def segments_sorted(segments):
    """Ignore edge order and endpoint direction, retain geometry and multiplicity."""
    return np.array(sorted(tuple(sorted(tuple(np.round(p, 5)) for p in edge)) for edge in segments)).reshape(-1, 2, 3)


def validate_axes_dump(path):
    """Compare another writer's diagnostic axes dump with the fixed camera/colour vectors."""
    cases = read_json(FIXTURES / 'cases.json')
    case = cases['dump']
    path = Path(path)
    header, vertices, colours = load(path.parent, path.stem)
    local = to_camera(header, vertices)
    # ImmediateMesh stores vertex colours with 8-bit channel precision in the reference engine.
    np.testing.assert_allclose(colours, case['colours'], atol=cases['colour_tolerance'], rtol=0)
    for actual, expected in [(local, case['camera_points']),
                             (project(local, header['fov'], case['width'], case['height']), case['pixels'])]:
        np.testing.assert_allclose(actual, expected, atol=1e-5, rtol=0)


class PortingChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = read_json(FIXTURES / 'snapshot.json')
        cls.cases = read_json(FIXTURES / 'cases.json')

    def close(self, actual, expected):
        np.testing.assert_allclose(actual, expected, atol=self.cases['absolute_tolerance'], rtol=0)

    def test_snapshot_contract(self):
        validate_snapshot(self.snapshot)

    def test_invalid_snapshot_rejected(self):
        variants = []
        def variant():
            value = copy.deepcopy(self.snapshot)
            variants.append(value)
            return value
        variant()['version'] = 2
        variant()['contacts'][0]['kind'] = 'unknown'
        variant()['contacts'][0]['position'] = [0, 0]
        variant()['contacts'][1]['model_key'] = 'missing'
        variant()['contacts'][1]['model_to_world'][3][0] = 1
        variant()['contacts'][1]['model_to_world'][0][3] = 0
        variant()['contacts'][1]['id'] = 'own'
        variant()['models']['box']['triangles'][0][0] = 99
        variant()['events'].reverse()
        variant()['time'] = float('inf')
        for value in variants:
            with self.subTest(value=value), self.assertRaises((ValueError, jsonschema.ValidationError)):
                validate_snapshot(value)

    def test_coordinate_and_heading_vectors(self):
        for case in self.cases['coordinates']:
            for target in ('unity', 'unreal'):
                self.close(convert_position(case['point'], target), case[target])
        for case in self.cases['headings']:
            self.close(heading_direction(case['heading']), case['direction'])
        case = self.cases['model_transform']
        contact = next(c for c in self.snapshot['contacts'] if c['id'] == case['contact'])
        self.close(transform_points([case['point']], contact['model_to_world'])[0], case['world'])

    def test_quantization_ties(self):
        for case in self.cases['quantization']:
            np.testing.assert_array_equal(weld_cells(case['point']), case['cell'])
        # Points < 1 cm apart can occupy different cells; > 1 cm apart can share one 3D cell.
        self.assertFalse(np.array_equal(weld_cells([.0049, 0, 0]), weld_cells([.0051, 0, 0])))
        np.testing.assert_array_equal(weld_cells([-.004, -.004, -.004]), weld_cells([.004, .004, .004]))

    def test_feature_edge_sets_and_empty_meshes(self):
        case = self.cases['edges']
        model = self.snapshot['models'][case['model_key']]
        expected = np.asarray(model['vertices'])[case['index_pairs']]
        for crease in (32, 48):
            self.close(segments_sorted(feature_edges(model['vertices'], model['triangles'], crease)), segments_sorted(expected))
        for name in ('tiny_triangle', 'degenerate', 'near_degenerate'):
            mesh = case[name]
            self.assertEqual(len(feature_edges(mesh['vertices'], mesh['triangles'])), mesh['segments'])
        wedge = case['crease_wedge']
        for setting in wedge['counts']:
            self.assertEqual(len(feature_edges(wedge['vertices'], wedge['triangles'], setting['crease'])), setting['segments'])
        self.assertEqual(feature_edges([], []).shape, (0, 2, 3))
        self.assertEqual(feature_edges([[0, 0, 0]], []).shape, (0, 2, 3))

    def test_table_projection_pick_and_drag(self):
        table, origin = self.cases['table'], self.snapshot['origin']
        args = (origin, table['offset'], table['radius'], table['reach'])
        for point in table['points']:
            self.close(table_project(point['position'], *args, floor=point['floor']), point['expected'])
        for pick in table['picks']:
            self.assertEqual(table_pick(self.snapshot['contacts'], pick['at'], *args), pick['id'])
        self.close(table_drag(table['offset'], table['drag']['delta'], origin['heading'], table['radius'], table['reach']), table['drag']['expected_offset'])
        moved = table_drag([0, 0], [100, 0], 0, table['radius'], table['reach'])
        self.close(moved, [-30000, 0])
        # Exact radius excluded; stable list order resolves equal distances; own is ignored.
        contacts = [{'id': 'own', 'kind': 'own', 'position': [0, 0, 0]},
                    {'id': 'first', 'kind': 'boat', 'position': [1, 0, 0]},
                    {'id': 'second', 'kind': 'boat', 'position': [1, 0, 0]}]
        zero = {'position': [0, 0, 0], 'heading': 0}
        self.assertEqual(table_pick(contacts, [0, 0], zero, [0, 0], 1, 1, 1), '')
        self.assertEqual(table_pick(contacts, [1, 0], zero, [0, 0], 1, 1), 'first')

    def test_silhouette_dimensions(self):
        for case in self.cases['shapes']:
            points = silhouette(case['kind'], case['size'], case.get('beam', 0))
            self.assertEqual(len(points), case['segments'])
            self.close(points.reshape(-1, 3).min(axis=0), case['minimum'])
            self.close(points.reshape(-1, 3).max(axis=0), case['maximum'])

    def test_contour_geometry(self):
        case = self.cases['contours']
        cone = lambda x, z: 100 - math.hypot(x, z) / 5
        rings = island_rings(cone, [0, 0], 1000, [50])
        self.assertLess(np.max(np.abs(np.linalg.norm(rings[0]['ring'], axis=1) - case['cone_radius'])), case['radius_tolerance'])
        bowl = lambda x, z: min(60, math.hypot(x, z) / 10)
        lines = shoal_lines(bowl, [0, 0], 1000, [20])
        self.assertGreater(len(lines), 20)
        self.assertLess(np.max(np.abs(np.linalg.norm(lines, axis=2) - case['shoal_radius'])), case['shoal_tolerance'])

    def test_dump_camera_and_projection(self):
        case = self.cases['dump']
        path = FIXTURES / case['path']
        header, vertices, colours = load(path.parent, path.name)
        self.assertEqual(colours.shape, (6, 4))
        self.close(colours, case['colours'])
        local = to_camera(header, vertices)
        self.close(local, case['camera_points'])
        self.close(project(local, header['fov'], case['width'], case['height']), case['pixels'])

    def test_invalid_dumps_rejected(self):
        case = self.cases['dump']
        path = FIXTURES / case['path']
        original = read_json(path.with_suffix('.json'))
        data = path.with_suffix('.bin').read_bytes()
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for field, value in [('vertices', 5), ('fov', 180), ('fov', True), ('near', 0), ('near', True),
                                 ('byte_order', 'big'), ('format_version', 2), ('format_version', True),
                                 ('basis', [0] * 9), ('basis', ['1'] * 9)]:
                header = dict(original, **{field: value})
                (folder / 'bad.json').write_text(json.dumps(header), encoding='utf8')
                (folder / 'bad.bin').write_bytes(data)
                with self.subTest(field=field), self.assertRaises(ValueError):
                    load(folder, 'bad')
            for header in ([], None):
                (folder / 'bad.json').write_text(json.dumps(header), encoding='utf8')
                with self.subTest(header=header), self.assertRaises(ValueError):
                    load(folder, 'bad')
            (folder / 'bad.json').write_text(json.dumps(original), encoding='utf8')
            (folder / 'bad.bin').write_bytes(data[:-4])
            with self.assertRaises(ValueError):
                load(folder, 'bad')

    def test_legacy_dump_header(self):
        path = FIXTURES / self.cases['dump']['path']
        header = read_json(path.with_suffix('.json'))
        del header['format_version']
        del header['byte_order']
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / 'legacy.json').write_text(json.dumps(header), encoding='utf8')
            (folder / 'legacy.bin').write_bytes(path.with_suffix('.bin').read_bytes())
            _, points, colours = load(folder, 'legacy')
            self.assertEqual(points.shape, (6, 3))
            self.close(colours, self.cases['dump']['colours'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--snapshot', type=Path, help='validate another engine\'s snapshot instead of running fixture checks')
    group.add_argument('--dump', type=Path, help='compare a diagnostic axes dump header with the fixed vectors')
    args = parser.parse_args()
    if args.snapshot:
        validate_snapshot(read_json(args.snapshot))
        print(f'snapshot valid: {args.snapshot}')
    elif args.dump:
        validate_axes_dump(args.dump)
        print(f'axes dump matches: {args.dump}')
    else:
        unittest.main(argv=['verify_porting'], verbosity=2)
