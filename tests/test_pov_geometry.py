"""First-person visibility must preserve retained vertex data and saved mesh names."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from owpreview.formats import load_asset
from owpreview.object_names import apply_object_names
from owpreview.pov_geometry import filter_gameplay1p
from create_material_demo import look_bytes


def fixture_model():
    def mesh(name, key, joints):
        count = len(joints)
        return dict(name=name, materialKey=key,
                    positions=list(range(count*3)), normals=list(range(count*3)),
                    uvs=list(range(count*2)), uvs2=list(range(count*2)),
                    indices=list(range(count)),
                    skinIndices=[joint for joint in joints for _ in range(4)],
                    skinWeights=[weight for _ in joints for weight in (1., 0., 0., 0.)])
    return dict(name='Fixture', path='', guid='123', materialPath='ModelLooks/fixture.owmat',
                bones=[dict(name='bone_0001', sourceName='bone_0001', parent=-1, pos=[0,0,0], rot=[0,0,0,1], scale=[1,1,1]),
                       dict(name='bone_0050', sourceName='bone_0050', parent=0, pos=[0,0,0], rot=[0,0,0,1], scale=[1,1,1]),
                       dict(name='bone_0035', sourceName='bone_0035', parent=0, pos=[0,0,0], rot=[0,0,0,1], scale=[1,1,1])],
                sockets=[], meshes=[mesh('other look', '9', [1,1,1]), mesh('boots and arms', '1', [0,0,0,1,1,1]),
                                    mesh('mixed shoulder', '2', [1,0,0])])


class POVGeometryTests(unittest.TestCase):
    def test_components_preserve_attributes_weights_and_source_indices(self):
        model = fixture_model()
        original = deepcopy(model)
        filter_gameplay1p(model, {'1','2'}, [])
        self.assertEqual([m['sourceMeshIndex'] for m in model['meshes']], [1,2])
        arm, mixed = model['meshes']
        self.assertEqual(arm['indices'], [0,1,2])
        for field, width in [('positions',3),('normals',3),('uvs',2),('uvs2',2),('skinIndices',4),('skinWeights',4)]:
            self.assertEqual(arm[field], original['meshes'][1][field][3*width:])
            self.assertEqual(mixed[field], original['meshes'][2][field])

    def test_missing_look_or_clavicles_preserves_original(self):
        for keys, remove in [(None,False), ({'1'},True)]:
            model = fixture_model()
            if remove:
                model['bones'].pop()
            expected = deepcopy(model)
            warnings = []
            filter_gameplay1p(model, keys, warnings)
            self.assertEqual(model, expected)
            self.assertTrue(warnings)

    def test_loader_uses_declared_look_even_with_missing_materials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path = root/'Models'/'Body.00C'/'Body.owmdl'
            look = model_path.parent/'ModelLooks'/'fixture.owmat'
            look.parent.mkdir(parents=True)
            look.write_bytes(look_bytes([(1,'missing-one.owmat'),(2,'missing-two.owmat')]))
            entity = dict(name='Hero', model='Body.00C', materialLook='', relative='../../', children=[])
            def model(*_):
                data = fixture_model()
                data['path'] = str(model_path)
                return data
            with patch('owpreview.formats._read_entity', return_value=entity), \
                 patch('owpreview.formats._Resolver.find', return_value=model_path), \
                 patch('owpreview.formats._load_model', side_effect=model):
                for filename, count in [('Gameplay1P.owentity',2),('Gameplay3P.owentity',3)]:
                    path = root/filename
                    path.touch()
                    asset = load_asset(path, root)
                    self.assertEqual(len(asset['models'][0]['meshes']), count)
                    if count == 2:
                        nodes = [n for n in asset['exportHierarchy'] if n['type']=='mesh']
                        self.assertEqual([n['meshIndex'] for n in nodes], [0,1])
                        self.assertEqual([n['sourceMeshIndex'] for n in nodes], [1,2])
                        renamed = apply_object_names(asset, {'mesh:model-0:1':'Saved arms'})
                        self.assertEqual(renamed['models'][0]['meshes'][0]['name'], 'Saved arms')
                        self.assertEqual(next(n for n in renamed['exportHierarchy'] if n['type']=='mesh')['name'], 'Saved arms')


if __name__ == '__main__':
    unittest.main()
