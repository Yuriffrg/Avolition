"""Detached Gameplay3P cleanup; real skin/NLA save tests run in Cinema 4D."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from owpreview.c4d_cleanup import clean_gameplay3p
from owpreview.c4d_scene import _build_detached, build_scene
from test_c4d_scene import Document, Matrix, Node, Polygon, Vec, fixture, make_api


class Affine(Matrix):
    def array(self):
        result = np.eye(4)
        for index, vector in enumerate((self.v1, self.v2, self.v3, self.off)):
            result[:3, index] = vector.x, vector.y, vector.z
        return result

    @classmethod
    def from_array(cls, values):
        return cls(off=Vec(*values[:3, 3]), v1=Vec(*values[:3, 0]),
                   v2=Vec(*values[:3, 1]), v3=Vec(*values[:3, 2]))

    def __invert__(self):
        return self.from_array(np.linalg.inv(self.array()))

    def __mul__(self, other):
        return self.from_array(self.array() @ other.array())


class WorldTransforms:
    def GetMg(self):
        local = Affine(self.matrix.off, self.matrix.v1, self.matrix.v2, self.matrix.v3)
        return self.parent.GetMg() * local if self.parent else local

    def SetMg(self, matrix):
        self.matrix = ~self.parent.GetMg() * matrix if self.parent else matrix

    def Remove(self):
        if self.parent:
            super().Remove()
        else:
            roots = self.document.roots
            roots.remove(self)
            for index, root in enumerate(roots):
                root.next = roots[index + 1] if index + 1 < len(roots) else None
            self.next = None


class Object(WorldTransforms, Node):
    pass


class Mesh(WorldTransforms, Polygon):
    pass


class Scene(Document):
    def InsertObject(self, obj, pred=None):
        index = self.roots.index(pred) + 1 if pred else len(self.roots)
        self.roots.insert(index, obj)
        obj.document = self
        for index, root in enumerate(self.roots):
            root.next = self.roots[index + 1] if index + 1 < len(self.roots) else None


def api_fixture():
    api = make_api()
    api.Matrix, api.BaseObject, api.PolygonObject = Affine, Object, Mesh
    api.documents.BaseDocument = Scene
    return api


def payload_fixture():
    payload = fixture()
    payload['heroName'] = 'Widowmaker'
    payload['asset']['path'] = r'C:\library\Heroes\Widowmaker\Skin\Classic\Entities\Gameplay3P\Gameplay3P.owentity'
    payload['asset']['exportHierarchy'][0]['name'] = 'Gameplay3P'
    payload['asset']['exportHierarchy'] += [
        dict(id='empty', type='entity', name='00000000130D', parentId='entity', modelId='helper'),
        dict(id='nested', type='model', name='000000004CD6', parentId='empty', modelId='helper'),
    ]
    return payload


def raw_scene(api, payload):
    doc, objects = Scene(), {}
    for node in payload['asset']['exportHierarchy']:
        obj = Object(api.Ojoint if node['type'] == 'bone' else api.Onull)
        obj.SetName(node['name'])
        parent = objects.get(node.get('parentId'))
        if parent is None:
            doc.InsertObject(obj)
        else:
            obj.InsertUnderLast(parent)
        objects[node['id']] = obj
    return doc, objects


class Gameplay3PCleanupTests(unittest.TestCase):
    def test_promotes_body_preserving_attached_branches_and_world_transforms(self):
        api, payload = api_fixture(), payload_fixture()
        graph = payload['asset']['exportHierarchy']
        graph += [dict(id='socket', type='entity', name='Weapon', parentId='bone', modelId='weapon'),
                  dict(id='weapon', type='skeleton', name='Weapon joints', parentId='socket', modelId='weapon'),
                  dict(id='sibling', type='model', name='Prop', parentId='entity', modelId='prop'),
                  dict(id='propmesh', type='mesh', name='Prop mesh', parentId='sibling', modelId='prop')]
        doc, objects = raw_scene(api, payload)
        objects['entity'].SetMl(Affine(off=Vec(25, 10, -4), v1=Vec(0, 0, -1), v3=Vec(1, 0, 0)))
        objects['model'].SetMl(Affine(off=Vec(3, 4, 5)))
        objects['sibling'].SetMl(Affine(off=Vec(20, 30, 40)))
        before = {ident: obj.GetMg().array() for ident, obj in objects.items()}
        cleaned, report = clean_gameplay3p(api, doc, payload, graph, objects, [])
        self.assertEqual(set(objects) - set(cleaned), {'entity', 'empty', 'nested'})
        self.assertEqual(doc.roots, [objects['model']])
        self.assertEqual(objects['model'].name, 'Widowmaker_Gameplay3P')
        self.assertIs(objects['socket'].GetUp(), objects['bone'])
        self.assertIs(objects['sibling'].GetUp(), objects['model'])
        self.assertEqual(report['removedEmptyNulls'], 2)
        for ident, obj in cleaned.items():
            np.testing.assert_allclose(obj.GetMg().array(), before[ident], atol=1e-12)

    def test_keeps_leaf_skeletons_joints_tagged_and_animated_helpers(self):
        api, payload = api_fixture(), payload_fixture()
        graph = payload['asset']['exportHierarchy']
        doc, objects = raw_scene(api, payload)
        objects['nested'].InsertTag(Node())
        objects['empty'].InsertTrackSorted(Node())
        cleaned, report = clean_gameplay3p(api, doc, payload, graph, objects, [])
        self.assertEqual(set(cleaned), set(objects))
        self.assertEqual(report['removedEmptyNulls'], 0)
        self.assertIs(objects['bone'].GetUp(), objects['skeleton'])
        self.assertIs(doc.roots[0], objects['entity'])

    def test_unsafe_composed_scale_keeps_wrapper_and_original_matrices(self):
        api, payload = api_fixture(), payload_fixture()
        doc, objects = raw_scene(api, payload)
        objects['entity'].SetMl(Affine(v1=Vec(2, 0, 0)))
        factor = 2 ** -.5
        objects['model'].SetMl(Affine(v1=Vec(factor, factor, 0), v2=Vec(-factor, factor, 0)))
        before = objects['model'].GetMg().array()
        warnings = []
        cleaned, report = clean_gameplay3p(api, doc, payload, payload['asset']['exportHierarchy'], objects, warnings)
        self.assertIn('entity', cleaned)
        self.assertIs(objects['model'].GetUp(), objects['entity'])
        np.testing.assert_allclose(objects['model'].GetMg().array(), before)
        self.assertIn('nonuniform', warnings[0])

    def test_pov_maps_and_independent_model_exports_are_unchanged(self):
        for path in ('Gameplay1P.owentity', 'Watchpoint.owmap', 'Body.owmdl'):
            api, payload = api_fixture(), payload_fixture()
            payload['asset']['path'] = path
            doc, objects = raw_scene(api, payload)
            cleaned, report = clean_gameplay3p(api, doc, payload, payload['asset']['exportHierarchy'], objects, [])
            self.assertIs(cleaned, objects)
            self.assertEqual(report, {})
        api, payload = api_fixture(), payload_fixture()
        payload['asset']['exportHierarchy'] = [n for n in payload['asset']['exportHierarchy']
                                                if n['modelId'] == 'body' and n['type'] != 'entity']
        payload['asset']['exportHierarchy'][0]['parentId'] = None
        doc, objects = raw_scene(api, payload)
        cleaned, report = clean_gameplay3p(api, doc, payload, payload['asset']['exportHierarchy'], objects, [])
        self.assertIs(cleaned, objects)
        self.assertEqual(report, {})

    def test_saved_scene_has_clean_root_original_skin_links_and_native_action(self):
        api, payload = api_fixture(), payload_fixture()
        payload.update(motionClip=True, motionClipName='Idle')
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {'c4d': api, 'c4d.modules': api.modules}):
            report = build_scene(payload, Path(temp) / 'scene.c4d')
        root, = api.saved[0].roots
        self.assertEqual(root.name, 'Widowmaker_Gameplay3P')
        skeleton, mesh = root.children
        self.assertEqual(skeleton.name, 'Joints')
        self.assertEqual(report['motionSourceNames'], ['Idle'])
        self.assertEqual((report['meshCount'], report['skinCount'], report['boneCount']), (1, 1, 1))
        weight_tag = next(tag for tag in mesh.tags if hasattr(tag, 'joints'))
        self.assertEqual(weight_tag.joints, skeleton.children)
        self.assertEqual(weight_tag.weights, {0: [1, 1, 1]})
        self.assertTrue(report['verifiedNativeScene'])

    def test_action_only_staging_keeps_identical_nonmesh_ids(self):
        api, payload = api_fixture(), payload_fixture()
        # A static sibling mesh's container must survive an action-only build.
        payload['asset']['exportHierarchy'] += [
            dict(id='prop', type='model', name='Prop', parentId='entity', modelId='body'),
            dict(id='propmesh', type='mesh', name='Prop mesh', parentId='prop', modelId='body', meshIndex=0)]
        # The primary is the sole model sharing the entity's modelId.
        payload['asset']['exportHierarchy'][-2]['modelId'] = 'propmodel'
        payload['asset']['exportHierarchy'][-1]['modelId'] = 'propmodel'
        prop_mesh = dict(payload['asset']['models'][0]['meshes'][0], skinIndices=[], skinWeights=[])
        payload['asset']['models'].append(dict(id='propmodel', bones=[], meshes=[prop_mesh]))
        seen = []
        def consume(doc, objects, report):
            seen.append({ident: obj.GetName() for ident, obj in objects.items()})
            self.assertEqual(doc.GetFirstObject().GetName(), 'Widowmaker_Gameplay3P')
            return report
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {'c4d': api, 'c4d.modules': api.modules}):
            for include_mesh in (True, False):
                _build_detached(dict(payload, includeMesh=include_mesh), Path(temp) / 'unused.c4d', consume)
        self.assertEqual({k: v for k, v in seen[0].items() if k not in ('mesh', 'propmesh')}, seen[1])
        self.assertIn('prop', seen[1])
        self.assertNotIn('entity', seen[1])
        self.assertEqual(api.saved, [])


if __name__ == '__main__':
    unittest.main()
