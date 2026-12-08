package c4dexport

import (
	"avolition/gocore/internal/formats"
	"math"
	"reflect"
	"testing"
)

func povPtr[T any](value T) *T { return &value }

func TestPOVSkipsDiscardedShearedFaceTracks(t *testing.T) {
	bones := []formats.Bone{{Name: "root", Parent: -1}, {Name: "bone_0050", Parent: 0}, {Name: "bone_0035", Parent: 0}, {Name: "face", Parent: 0}, {Name: "lash", Parent: 3}, {Name: "attachment", Parent: 0}}
	for i := range bones {
		bones[i].Rot = [4]float64{0, 0, 0, 1}
		bones[i].Scale = [3]float64{1, 1, 1}
	}
	mesh := &formats.Mesh{Name: "Arms", Positions: []float32{0, 0, 0}, SkinIndices: []uint16{1, 0, 0, 0}, SkinWeights: []float64{1, 0, 0, 0}, SourceMeshIndex: povPtr(7)}
	m := &formats.Model{ID: "body", Bones: bones, Meshes: []*formats.Mesh{mesh}}
	gun := &formats.Model{ID: "gun", ParentID: povPtr("body"), AttachmentBone: povPtr("attachment"), Meshes: []*formats.Mesh{{Name: "gun"}}}
	a := &formats.Asset{Path: "Gameplay1P.owentity", Models: []*formats.Model{m, gun}}
	graph, err := formats.BuildExportHierarchy(a)
	if err != nil {
		t.Fatal(err)
	}
	a.ExportHierarchy = graph
	clip := &formats.Clip{ClipHeader: formats.ClipHeader{FPS: 30, DurationFrames: 2, LastFrame: 1}, Bones: []formats.ClipBone{
		{Name: "face", Scales: &formats.Track{Frames: []uint32{0}, Values: []float64{2, 1, 1}}},
		{Name: "lash", Rotations: &formats.Track{Frames: []uint32{0}, Values: []float64{0, 0, math.Sin(math.Pi / 8), math.Cos(math.Pi / 8)}}},
	}}
	if got := sampledBoneIndices(a, m); !reflect.DeepEqual(got, []int{0, 1, 2, 5}) {
		t.Fatalf("retained %v", got)
	}
	p, err := MakeSetPayload(a, []Assignment{{ModelID: "body", Clip: clip}}, nil, SetOptions{RootMotion: true})
	if err != nil {
		t.Fatal(err)
	}
	if len(p.Animation.Tracks) != 4 {
		t.Fatal("wrong number of tracks")
	}
	a.Path = "Gameplay3P.owentity"
	if _, err = MakeSetPayload(a, []Assignment{{ModelID: "body", Clip: clip}}, nil, SetOptions{RootMotion: true}); err == nil {
		t.Fatal("P3 shear was silently dropped")
	}
	a.Path = "Gameplay1P.owentity"
	mesh.SkinIndices[0] = 4
	if _, err = MakeSetPayload(a, []Assignment{{ModelID: "body", Clip: clip}}, nil, SetOptions{RootMotion: true}); err == nil {
		t.Fatal("weighted shear was silently dropped")
	}
}
