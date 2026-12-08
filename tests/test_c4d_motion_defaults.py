"""Motion System presentation defaults must retain native source bindings."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from owpreview.c4d_motion import create_motion_clips, motion_snapshot
from owpreview.c4d_scene import build_scene
from test_c4d_scene import BaseTime, DescID, DescLevel, Document, Node, Track, fixture, make_api


class MotionDefaultsTests(unittest.TestCase):
    def _animated_joint(self, api, parent, name):
        joint = Node(api.Ojoint)
        joint.SetName(name)
        joint.InsertUnderLast(parent)
        track = Track(joint, DescID(DescLevel(api.ID_BASEOBJECT_REL_POSITION),
                                   DescLevel(api.VECTOR_Y)))
        for frame, value in ((0, 2.0), (1, 3.0)):
            key = track.AddKey(BaseTime(frame, 60))['key']
            key.value, key.mode = value, api.CINTERPOLATION_LINEAR
        joint.InsertTrackSorted(track)
        return joint

    def test_nested_weapon_keeps_source_binding_and_keys_under_joints(self):
        api, doc = make_api(), Document()
        model = Node(api.Onull)
        model.SetName('Widowmaker_Gameplay3P')
        doc.InsertObject(model)
        skeleton = Node(api.Onull)
        skeleton.SetName('00000000011F_Skeleton')
        skeleton.InsertUnderLast(model)
        arm = self._animated_joint(api, skeleton, 'Wrist_R')
        weapon = Node(api.Onull)
        weapon.SetName('Weapon_Skeleton')
        weapon.InsertUnderLast(arm)
        bolt = self._animated_joint(api, weapon, 'Bolt')
        expected = [(key.time, key.value, key.mode) for key in bolt.tracks[0].keys]

        result = create_motion_clips(api, doc, 'Reload', BaseTime(1, 60),
                                     [(skeleton, [arm]), (weapon, [bolt])])

        self.assertEqual(result['motionClipCount'], 1)
        self.assertEqual(model.GetName(), 'Widowmaker_Gameplay3P')
        self.assertEqual(skeleton.GetName(), 'Joints')
        self.assertIs(weapon.GetUp(), arm)
        self.assertEqual(weapon.GetName(), 'Weapon_Skeleton')
        self.assertEqual(weapon.tags, [])
        source = doc.nla.children[0]
        source_bolt = source.children[0].children[0].children[0]
        self.assertEqual(source.GetName(), 'Reload')
        self.assertEqual(source_bolt.GetName(), 'Bolt')
        self.assertEqual([(key.time, key.value, key.mode) for key in source_bolt.tracks[0].keys], expected)
        self.assertEqual(bolt.tracks, [])
        snapshot = motion_snapshot(api, doc, 2)
        self.assertEqual(snapshot['clips'][0]['ownerName'], 'Joints')
        self.assertFalse(snapshot['clips'][0]['showMotionClipGhosts'])

    def test_disjoint_rigs_share_joints_without_renaming_child_sources(self):
        api, doc = make_api(), Document()
        model = Node(api.Onull)
        model.SetName('Character')
        doc.InsertObject(model)
        rigs = []
        for name in ('Body_Skeleton', 'Weapon_Skeleton'):
            skeleton = Node(api.Onull)
            skeleton.SetName(name)
            skeleton.InsertUnderLast(model)
            rigs.append((skeleton, [self._animated_joint(api, skeleton, name + '_joint')]))

        create_motion_clips(api, doc, 'Idle', BaseTime(1, 60), rigs)

        target, = model.children
        self.assertEqual(target.GetName(), 'Joints')
        self.assertEqual([node.GetName() for node in target.children], ['Body_Skeleton', 'Weapon_Skeleton'])
        self.assertEqual([node.GetName() for node in doc.nla.children[0].children],
                         [node.GetName() for node in target.children])
        self.assertFalse(target.tags[0][api.ID_MT_TAG_SHOWGHOSTS])

    def test_save_reopen_rejects_changed_ghost_display(self):
        api, payload = make_api(), fixture()
        payload.update(name='Idle', motionClip=True)

        def load(*args):
            doc = copy.deepcopy(api.saved[-1])
            skeleton = doc.roots[0].children[0].children[0]
            skeleton.tags[0][api.ID_MT_TAG_SHOWGHOSTS] = True
            return doc

        api.documents.LoadDocument = load
        with tempfile.TemporaryDirectory() as temp, patch.dict(sys.modules, {
                'c4d': api, 'c4d.modules': api.modules}):
            with self.assertRaisesRegex(RuntimeError, 'changed the Motion Clip'):
                build_scene(payload, Path(temp) / 'scene.c4d')


if __name__ == '__main__':
    unittest.main()
