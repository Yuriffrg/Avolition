import math
import unittest
from owpreview.formats import build_export_hierarchy
from owpreview.c4d_export import make_set_payload, _sampled_bone_indices


class POVTrackTests(unittest.TestCase):
    def test_discarded_face_shear_and_attachment_ancestors(self):
        bones = [dict(name=name, sourceName=name, parent=parent, pos=[0,0,0], rot=[0,0,0,1], scale=[1,1,1])
                 for name,parent in [('root',-1),('bone_0050',0),('bone_0035',0),('face',0),('lash',3),('attachment',0)]]
        mesh = dict(name='Arms', positions=[0,0,0], skinIndices=[1,0,0,0], skinWeights=[1,0,0,0], sourceMeshIndex=7)
        model = dict(id='body', name='body', bones=bones, meshes=[mesh], parentId=None)
        gun = dict(id='gun',name='gun',parentId='body',attachmentBone='attachment',bones=[],meshes=[dict(name='gun')])
        asset = dict(path='Gameplay1P.owentity',models=[model,gun])
        asset['exportHierarchy'] = build_export_hierarchy(asset)
        clip = dict(name='clip', fps=30,lastFrame=1,bones=[dict(name='face',scales=dict(frames=[0],values=[2,1,1])),
            dict(name='lash',rotations=dict(frames=[0],values=[0,0,math.sin(math.pi/8),math.cos(math.pi/8)]))])
        self.assertEqual(_sampled_bone_indices(asset,model),[0,1,2,5])
        payload=make_set_payload(asset,[dict(modelId='body',clip=clip)],{},include_mesh=False)
        self.assertEqual([t['boneIndex'] for t in payload['animation']['tracks']],[0,1,2,5])
        asset['path']='Gameplay3P.owentity'
        with self.assertRaisesRegex(ValueError,'nonuniform scale'):
            make_set_payload(asset,[dict(modelId='body',clip=clip)],{},include_mesh=False)
        asset['path']='Gameplay1P.owentity'
        mesh['skinIndices'][0]=4
        with self.assertRaisesRegex(ValueError,'nonuniform scale'):
            make_set_payload(asset,[dict(modelId='body',clip=clip)],{},include_mesh=False)


if __name__=='__main__': unittest.main()
