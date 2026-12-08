"""Model-only primary skeleton naming must not alter attachment source paths."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from owpreview.c4d_export import make_model_payload, make_set_payload, select_model_asset
from owpreview.c4d_scene import _build_detached, _walk, build_scene
from test_c4d_scene import fixture as native_fixture, make_api
from test_c4d_cleanup import api_fixture as cleanup_api
from test_combined_export import assigned_fixture
from test_selected_object_export import fixture as asset_fixture


class StaticJointsTests(unittest.TestCase):
    def test_static_gameplay3p_saves_joints_without_animation_or_motion_objects(self):
        api, payload = cleanup_api(), native_fixture()
        payload['asset']['path'] = 'Heroes/Widowmaker/Entities/Gameplay3P/Gameplay3P.owentity'
        payload['heroName'] = 'Widowmaker'
        payload['animation'] = dict(fps=30, lastFrame=0, tracks=[])
        payload['motionClip'] = False
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {
                'c4d': api, 'c4d.modules': api.modules}):
            result = build_scene(payload, Path(temp) / 'Model.c4d')
        doc = api.saved[0]
        root, = doc.roots
        self.assertEqual(root.GetName(), 'Widowmaker_Gameplay3P')
        skeleton, mesh = root.children
        self.assertEqual(skeleton.GetName(), 'Joints')
        self.assertEqual([n.GetName() for n in skeleton.children], ['Wrist_R'])
        tag = next(t for t in mesh.tags if hasattr(t, 'joints'))
        self.assertEqual(tag.joints, skeleton.children)
        self.assertTrue(doc.nla is None or not doc.nla.children)
        for _, node in _walk(doc.GetFirstObject()):
            self.assertFalse(node.tracks)
            self.assertFalse(any(t.GetType() == api.Tmotionsystem for t in node.tags))
        self.assertEqual(result['trackCount'], 0)
        self.assertTrue(result['verifiedNativeScene'])

    def test_static_primary_name_leaves_nested_skeletons_and_bones_unchanged(self):
        asset, _ = asset_fixture()
        asset['path'] = 'Character.owentity'
        original = copy.deepcopy(asset)
        graph = {node['id']: node for node in asset['exportHierarchy']}
        api = make_api()

        def inspect(doc, objects, report):
            self.assertEqual(objects['arms:skeleton'].GetName(), 'Joints')
            for ident, node in graph.items():
                if ident != 'arms:skeleton':
                    self.assertEqual(objects[ident].GetName(), node['name'])
                if node.get('parentId'):
                    self.assertIs(objects[ident].GetUp(), objects[node['parentId']])
            self.assertEqual(report['skinCount'], 3)

        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {
                'c4d': api, 'c4d.modules': api.modules}):
            _build_detached(make_model_payload(asset, {}), Path(temp) / 'Model.c4d', inspect)
        self.assertEqual(asset, original)

    def test_static_direct_selected_model_names_its_own_primary_skeleton(self):
        asset, _ = asset_fixture()
        asset['path'] = 'Character.owentity'
        selected = select_model_asset(asset, 'gun')
        api = make_api()

        def inspect(doc, objects, report):
            self.assertEqual(objects['gun:skeleton'].GetName(), 'Joints')
            self.assertEqual(report['skinCount'], 1)
            self.assertFalse(any(ident.startswith(('arms:', 'charm:')) for ident in objects))

        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {
                'c4d': api, 'c4d.modules': api.modules}):
            _build_detached(make_model_payload(selected, {}), Path(temp) / 'Model.c4d', inspect)

    def test_animated_multi_rig_keeps_existing_nested_source_paths(self):
        asset, assignments = assigned_fixture()
        asset['path'] = 'Character.owentity'
        api = make_api()

        def inspect(doc, objects, report):
            self.assertEqual(objects['arms:skeleton'].GetName(), 'Joints')
            self.assertEqual(report['motionClipCount'], 1)
            expected = {node['id']: node['name'] for node in asset['exportHierarchy']}
            for ident in ('gun:skeleton', 'charm:skeleton'):
                self.assertEqual(objects[ident].GetName(), expected[ident])
            source, = doc.nla.children
            self.assertEqual(source.GetName(), 'Reload')
            source_names = [node.GetName() for _, node in _walk(source)]
            self.assertIn(expected['gun:skeleton'], source_names)

        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {
                'c4d': api, 'c4d.modules': api.modules}):
            _build_detached(make_set_payload(asset, assignments, {}, name='Reload'),
                            Path(temp) / 'Model.c4d', inspect)


if __name__ == '__main__':
    unittest.main()
