"""Rest-model export is independent of the clip and persistent animation queue."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import test_export_queue_api as queue
import test_c4d_api as textured
from owpreview.c4d_export import make_model_payload
from owpreview.c4d_scene import build_scene, _walk
from owpreview.formats import load_asset
from test_c4d_scene import make_api
from test_selected_object_export import fixture


class ModelExportAPITests(unittest.TestCase):
    setUp = queue.ExportQueueAPITests.setUp
    write = queue.ExportQueueAPITests.write
    save = queue.ExportQueueAPITests.save

    def test_complete_rest_hierarchy_without_clip_reads_or_queue_changes(self):
        self.save()
        before = self.api.bootstrap()['data']['exportQueue']
        options = dict(self.options, includeMesh=False)
        with patch('app.load_clip', side_effect=AssertionError('model export read a clip')):
            result = self.api.export_model(str(self.entity), 'Rest model.c4d', None, options)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['data']['c4dPath'], str(self.output/'Rest model.c4d'))
        self.assertEqual(result['data']['assignments'], [])
        payload = self.bridge.calls[-1]['payload']
        self.assertTrue(payload['includeMesh'])
        self.assertFalse(payload['motionClip'])
        self.assertEqual(payload['animation'], dict(fps=30, lastFrame=0, tracks=[], matchedBones=0))
        self.assertEqual(payload['asset']['exportHierarchy'], load_asset(self.entity, self.root)['exportHierarchy'])
        self.assertEqual(len(payload['asset']['models']), 3)
        self.assertEqual(self.api.bootstrap()['data']['exportQueue'], before)
        self.assertEqual([p.name for p in self.output.iterdir()], ['Rest model.c4d'])

    def test_direct_model_with_empty_queue(self):
        result = self.api.export_model(str(self.root/'Body.owmdl'), 'Body', str(self.output), self.options)
        self.assertTrue(result['ok'], result)
        self.assertEqual(len(self.bridge.calls[-1]['payload']['asset']['models']), 1)
        self.assertEqual(self.api.bootstrap()['data']['exportQueue'], [])

    def test_collision_and_partial_failure_preserve_existing_output(self):
        self.output.mkdir()
        existing = self.output/'Rest.c4d';existing.write_bytes(b'artist scene')
        result = self.api.export_model(str(self.entity), 'Rest', str(self.output), self.options)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['data']['c4dPath'], str(self.output/'Rest (2).c4d'))
        before = {p:p.read_bytes() for p in self.output.rglob('*') if p.is_file()}
        self.bridge.fail = True
        self.assertFalse(self.api.export_model(str(self.entity),'Failed',str(self.output),self.options)['ok'])
        self.assertEqual({p:p.read_bytes() for p in self.output.rglob('*') if p.is_file()},before)
        self.assertFalse(list(self.output.glob('.whitehound-export-*')))

    def test_invalid_request_never_contacts_bridge_or_creates_output(self):
        for path, name, options in [('relative.owmdl','Rest',self.options),(str(self.entity),'../bad',self.options),
                                    (str(self.entity),'Rest',42),(str(self.entity),'Rest',dict(self.options,rootPath='relative'))]:
            with self.subTest(path=path,name=name,options=options):
                self.assertFalse(self.api.export_model(path,name,str(self.output),options)['ok'])
        self.assertFalse(self.bridge.calls)
        self.assertFalse(self.output.exists())


class ModelMaterialTests(unittest.TestCase):
    setUp = textured.C4DAPITests.setUp

    def test_saved_names_and_bake_texture_choice(self):
        for bake in (True,False):
            folder = self.output/str(bake)
            options = dict(self.options, includeMesh=False, bakeTextures=bake, objectNames={'model:model-0':'Custom body'})
            result = self.api.export_model(str(self.entity),'Model',str(folder),options)
            self.assertTrue(result['ok'], result)
            payload = self.bridge.calls[-1]['payload']
            self.assertEqual(next(n['name'] for n in payload['asset']['exportHierarchy'] if n['id']=='model-0:model'), 'Custom body')
            self.assertEqual(result['data']['textureCount']>0,bake)


class ModelPayloadTests(unittest.TestCase):
    def test_native_writer_keeps_skins_without_any_animation_objects(self):
        asset, _ = fixture();original=copy.deepcopy(asset)
        payload=make_model_payload(asset,{},name='Rest model')
        self.assertEqual(asset,original)
        api=make_api()
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules,{'c4d':api,'c4d.modules':api.modules}):
            result=build_scene(payload,Path(temp)/'Rest.c4d')
        doc=api.saved[0]
        self.assertEqual(result['trackCount'],0)
        self.assertGreater(result['skinCount'],0)
        self.assertTrue(doc.nla is None or not doc.nla.children)
        for _,node in _walk(doc.GetFirstObject()):
            self.assertFalse(node.tracks)
            self.assertFalse(any(tag.GetType()==api.Tmotionsystem for tag in node.tags))

    def test_rigid_model_without_skeleton_is_allowed(self):
        asset,_=fixture();asset=copy.deepcopy(asset)
        asset['models']=asset['models'][:1];model=asset['models'][0];model['bones']=[]
        for mesh in model['meshes']:
            mesh['skinIndices']=[];mesh['skinWeights']=[]
        asset['exportHierarchy']=[n for n in asset['exportHierarchy'] if n['modelId']==model['id'] and n['type'] not in ('bone','skeleton')]
        payload=make_model_payload(asset,{})
        self.assertEqual(payload['animation']['tracks'],[])
        self.assertFalse(payload['motionClip'])
