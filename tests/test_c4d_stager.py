"""Checks for mixed-coverage sources in a shared, zero-scale-key library."""
import copy
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from owpreview import c4d_stager as stager
from owpreview.c4d_scene import IDENTITY


class StagerSourceTests(unittest.TestCase):
    def setUp(self):
        self.arm = dict(id='arms:0', type='bone', modelId='arms', boneIndex=0,
                        name='bone_00DE', matrix=list(IDENTITY))
        self.gun = dict(self.arm, id='gun:0', modelId='gun', name='Weapon')
        self.payload = dict(asset=dict(exportHierarchy=[self.arm, self.gun]))

    def action(self, name, scale):
        frame = list(IDENTITY)
        # A quarter turn and a translation make accidental TRS changes visible.
        frame[:3] = [0, scale, 0]
        frame[4:7] = [-scale, 0, 0]
        frame[10] = scale
        frame[12:15] = [1, 2, 3]
        return dict(name=name, animation=dict(fps=60, lastFrame=2, tracks=[
            dict(modelId='arms', boneIndex=0, frames=[frame] * 3)]))

    def test_idle_scale_is_shared_and_each_source_keeps_its_position_rotation_and_rate(self):
        idle = self.action('Idle', 1.197265625)
        down = self.action('ADS Down', 1.)
        original = copy.deepcopy(down)
        scales = stager._rig_scales(self.payload, idle)
        candidate = stager._action_payload(self.payload, down, False, scales)
        self.assertEqual(down, original)
        self.assertEqual(candidate['animation']['fps'], 60)
        arm, gun = candidate['animation']['tracks']
        self.assertEqual(arm['frames'], idle['animation']['tracks'][0]['frames'])
        self.assertEqual(gun, dict(modelId='gun', boneIndex=0, frames=[IDENTITY] * 3))
        self.assertIn('ADS Down: bone_00DE', candidate['warnings'][0])
        self.assertFalse(candidate['includeMesh'])

    def test_missing_joint_does_not_silently_become_a_rest_track(self):
        row = self.action('Reload', 1)
        scales = stager._rig_scales(self.payload, row)
        row['animation']['tracks'][0]['modelId'] = 'other'
        with self.assertRaisesRegex(ValueError, 'missing joint'):
            stager._action_payload(self.payload, row, True, scales)

    def test_switched_document_cannot_consume_review(self):
        doc = SimpleNamespace(GetDocumentName=lambda: 'Watchpoint', GetFirstObject=lambda: None)
        other = SimpleNamespace(GetDocumentName=lambda: 'Watchpoint', GetFirstObject=lambda: None)
        active = [doc]
        c4d = SimpleNamespace(documents=SimpleNamespace(GetActiveDocument=lambda: active[0]))
        with tempfile.TemporaryDirectory() as folder, patch.dict('sys.modules', c4d=c4d), \
                patch.object(stager, '_get_registration'), patch.object(stager, '_reviewed_document', None), \
                patch.object(stager, '_review_token', None), patch.object(stager, '_create') as insert:
            destination = Path(folder) / 'scene.c4d'
            review = stager.dispatch({'operation': 'stagerDestination'}, destination)
            active[0] = other
            with self.assertRaisesRegex(ValueError, 'project changed'):
                stager.dispatch(dict(operation='createStagerRig', documentId=review['documentId']), destination)
            insert.assert_not_called()

    def test_closed_review_can_be_replaced_after_reopening_project(self):
        class ClosedDocument:
            def __eq__(self, other):
                raise ReferenceError('document is not alive')

        reopened = SimpleNamespace(GetDocumentName=lambda: 'Watchpoint', GetFirstObject=lambda: None)
        with patch.object(stager, '_reviewed_document', ClosedDocument()), patch.object(stager, '_review_token', 'old'):
            self.assertFalse(stager._same_review(reopened))
            review = stager._destination(None, reopened)
            self.assertNotEqual(review['documentId'], 'old')
            self.assertTrue(stager._same_review(reopened))

    def test_missing_registration_does_not_claim_a_surviving_take_clone(self):
        info = dict(root=None, target=None, sources={'idle': None})
        registration = SimpleNamespace(registered_rig=lambda *args: info, REGISTRATION_REPAIR_VERSION=1)
        marker = SimpleNamespace(GetString=lambda field: {1: 'rig', 2: 'root'}[field])
        clone = SimpleNamespace(GetDataInstance=lambda: SimpleNamespace(GetContainerInstance=lambda key: marker))
        with patch.dict('sys.modules', whitehound_camera=SimpleNamespace(registration=registration)), \
                patch.object(stager, '_walk', return_value=[((), clone)]):
            with self.assertRaisesRegex(ValueError, 'copy or part'):
                stager._library_state(None, SimpleNamespace(GetFirstObject=lambda: clone), {'rigId': 'rig'})

    def test_unassigned_library_requires_new_registration_interface(self):
        register = Mock()
        registration = SimpleNamespace(register_rig=register)
        with patch.dict('sys.modules', whitehound_camera=SimpleNamespace(registration=registration)):
            self.assertIs(stager._get_registration(), register)
            with self.assertRaisesRegex(RuntimeError, 'unassigned Motion Sources'):
                stager._get_registration(True)
            registration.REGISTRATION_SOURCE_LIBRARY_VERSION = 1
            self.assertIs(stager._get_registration(True), register)
            register.assert_not_called()

    def test_review_checks_source_library_capability(self):
        doc = SimpleNamespace(GetDocumentName=lambda: 'Watchpoint', GetFirstObject=lambda: None)
        c4d = SimpleNamespace(documents=SimpleNamespace(GetActiveDocument=lambda: doc))
        with patch.dict('sys.modules', c4d=c4d), patch.object(stager, '_get_registration') as registration, \
                patch.object(stager, '_reviewed_document', None), patch.object(stager, '_review_token', None):
            stager.dispatch(dict(operation='stagerDestination', sourceLibrary=True), Path('scene.c4d'))
            registration.assert_called_once_with(True)

    def test_library_reimport_reuses_exact_links_without_staging_or_binding(self):
        root = SimpleNamespace(GetName=lambda: 'Renamed character')
        target = SimpleNamespace(GetName=lambda: 'Renamed Joints')
        sources = {'reload': object(), 'left': object()}
        rows = [dict(id=ident, name=name, role='unassigned', fingerprint=ident)
                for ident, name in [('reload', 'Reload'), ('left', 'Left')]]
        payload = dict(sourceLibrary=True, kind='actor', rigId='rig', rigFingerprint='geometry', actions=rows)
        doc = SimpleNamespace(GetDocumentName=lambda: 'Saved.c4d', StartUndo=Mock(return_value=True),
                              AddUndo=Mock(return_value=True), EndUndo=Mock(), DoUndo=Mock(return_value=True))
        c4d = SimpleNamespace(documents=SimpleNamespace(GetActiveDocument=lambda: doc),
                             StopAllThreads=Mock(), EventAdd=Mock(), UNDOTYPE_CHANGE_SMALL='change')
        register = Mock(return_value={})
        marker = SimpleNamespace(GetString=lambda field: '{}')
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(stager, '_get_registration', return_value=register), \
                patch.object(stager, '_marker', return_value=marker), \
                patch.object(stager, '_library_state', return_value=(root, target, sources, [], False)), \
                patch.object(stager, '_stage') as stage:
            result = stager._create(c4d, doc, payload, Path(folder) / 'scene.c4d')
        stage.assert_not_called()
        self.assertTrue(result['reusedRig'])
        self.assertEqual(result['addedSources'], 0)
        self.assertEqual(result['sourceCount'], 2)
        options = register.call_args.kwargs
        self.assertTrue(options['source_library'])
        self.assertIs(options['root'], root)
        self.assertIs(options['target'], target)
        self.assertIs(options['root_motion'], target)
        self.assertEqual(options['assignments'], [dict(id=row['id'], name=row['name'], role='unassigned',
                                                     source=sources[row['id']]) for row in rows])
        # The artist's source names and bindings are handled by Stager's native
        # registration; the exporter supplies stable IDs and real source links.
        doc.StartUndo.assert_called_once()
        doc.EndUndo.assert_called_once()
        doc.DoUndo.assert_not_called()

    def test_library_stages_one_mesh_and_all_sources_without_a_timeline_clip(self):
        class Node:
            def __init__(self, name):
                self.name, self.parent, self.children, self.values = name, None, [], {}
                self.matrix = (name, 'validated first-frame pose')
            def __getitem__(self, key): return self.values[key]
            def __setitem__(self, key, value): self.values[key] = value
            def GetName(self): return self.name
            def GetDown(self): return next(iter(self.children), None)
            def GetNext(self):
                if self.parent is None: return None
                index = self.parent.children.index(self) + 1
                return self.parent.children[index] if index < len(self.parent.children) else None
            def InsertUnderLast(self, parent):
                self.parent = parent
                parent.children.append(self)
            def Remove(self):
                self.parent.children.remove(self)
                self.parent = None
            def GetMl(self): return self.matrix
            def SetMl(self, matrix): self.matrix = matrix

        calls, clips, candidates = [], [], []
        rows = [dict(self.action(name, 1), id=ident, role='unassigned')
                for ident, name in [('reload', 'Reload'), ('left', 'Left'), ('cinematic', 'cinematic 3')]]
        rows[1]['animation'].update(fps=30, lastFrame=2)
        payload = dict(self.payload, actions=rows, sourceLibrary=True)
        c4d = SimpleNamespace(ID_MT_CLIP_SOURCE='source', ID_MT_CLIP_END='end',
                             BaseTime=lambda value: value, BUILDFLAGS_NONE=0)

        def build(action_payload, destination, publish):
            calls.append(action_payload)
            root, joint, nla, layer = (Node(name) for name in ('Character', 'Joints', 'sources', 'Layer 0'))
            joint.InsertUnderLast(root)
            source, clip = Node(action_payload['motionClipName']), Node('temporary clip')
            source[stager.SOURCE_END] = action_payload['animation']['lastFrame'] / action_payload['animation']['fps']
            source.InsertUnderLast(nla)
            clip[c4d.ID_MT_CLIP_SOURCE] = source
            clip.InsertUnderLast(layer)
            joint.clip = clip
            clips.append(clip)
            doc = SimpleNamespace(GetFirstObject=lambda: root, GetNLARoot=lambda *args: nla,
                                  SetTime=Mock(), ExecutePasses=Mock())
            candidates.append(doc)
            return publish(doc, {'joint': joint}, dict(fps=action_payload['animation']['fps'], warnings=[]))

        def publish(doc, root, target, objects, sources, report):
            self.assertIs(doc, candidates[0])
            self.assertEqual([source.GetName() for source in sources.values()], ['Reload', 'Left', 'cinematic 3'])
            self.assertEqual(len(list(stager._children(doc.GetNLARoot().GetDown()))), 3)
            self.assertIsNone(clips[0].parent)
            self.assertEqual(target.GetMl(), ('Joints', 'validated first-frame pose'))
            self.assertEqual(sources['left'][stager.SOURCE_END], 2 / 30)
            self.assertEqual(sources['reload'][stager.SOURCE_END], 2 / 60)
            return 'published'

        with patch.object(stager, '_build_detached', side_effect=build), \
                patch.object(stager, '_one_target', side_effect=lambda c4d, root: root.GetDown()), \
                patch.object(stager, '_layer_clip', side_effect=lambda c4d, target: target.clip), \
                patch.object(stager, '_pose_snapshots', side_effect=lambda c, d, frames, fps, objects: [[IDENTITY] for _ in frames]), \
                patch.object(stager, '_persist_textures'):
            result = stager._stage(c4d, payload, Path('scene.c4d'), publish,
                                   stager._rig_scales(payload, rows[0]), True)
        self.assertEqual(result, 'published')
        self.assertEqual([call['includeMesh'] for call in calls], [True, False, False])
        self.assertEqual([call['motionClipName'] for call in calls], ['Reload', 'Left', 'cinematic 3'])
