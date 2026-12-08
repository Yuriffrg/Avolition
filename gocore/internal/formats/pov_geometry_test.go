package formats

import (
	"reflect"
	"testing"
)

func povFixture() *Model {
	mesh := func(name, key string, joints []uint16) *Mesh {
		m := &Mesh{Name: name, MaterialKey: key}
		for i, joint := range joints {
			m.Positions = append(m.Positions, float32(i*3), float32(i*3+1), float32(i*3+2))
			m.Normals = append(m.Normals, 0, 1, 0)
			m.UVs = append(m.UVs, float32(i*2), float32(i*2+1))
			m.UVs2 = append(m.UVs2, float32(i*2+10), float32(i*2+11))
			m.Indices = append(m.Indices, uint32(i))
			m.SkinIndices = append(m.SkinIndices, joint, joint, joint, joint)
			m.SkinWeights = append(m.SkinWeights, 1, 0, 0, 0)
		}
		return m
	}
	return &Model{Bones: []Bone{{Name: "bone_0001", Parent: -1}, {Name: "bone_0050", Parent: 0}, {Name: "bone_0035", Parent: 0}},
		Meshes: []*Mesh{mesh("other look", "9", []uint16{1, 1, 1}), mesh("boots and arms", "1", []uint16{0, 0, 0, 1, 1, 1}), mesh("mixed shoulder", "2", []uint16{1, 0, 0})}}
}

func TestGameplay1PComponentsPreserveVertexData(t *testing.T) {
	m := povFixture()
	original := m.Clone()
	var warnings []string
	filterGameplay1P(m, map[string]bool{"1": true, "2": true}, &warnings)
	if len(m.Meshes) != 2 || *m.Meshes[0].SourceMeshIndex != 1 || *m.Meshes[1].SourceMeshIndex != 2 {
		t.Fatalf("meshes %#v", m.Meshes)
	}
	arm, mixed := m.Meshes[0], m.Meshes[1]
	if !reflect.DeepEqual(arm.Indices, []uint32{0, 1, 2}) || !reflect.DeepEqual(arm.Positions, original.Meshes[1].Positions[9:]) || !reflect.DeepEqual(arm.Normals, original.Meshes[1].Normals[9:]) || !reflect.DeepEqual(arm.UVs, original.Meshes[1].UVs[6:]) || !reflect.DeepEqual(arm.UVs2, original.Meshes[1].UVs2[6:]) || !reflect.DeepEqual(arm.SkinIndices, original.Meshes[1].SkinIndices[12:]) || !reflect.DeepEqual(arm.SkinWeights, original.Meshes[1].SkinWeights[12:]) {
		t.Fatal("retained vertex data changed")
	}
	mixed.SourceMeshIndex = nil
	if !reflect.DeepEqual(mixed, original.Meshes[2]) {
		t.Fatal("mixed shoulder changed")
	}
}

func TestGameplay1PMissingMetadataRetainsMeshes(t *testing.T) {
	for _, missingLook := range []bool{true, false} {
		m := povFixture()
		keys := map[string]bool{"1": true}
		if missingLook {
			keys = nil
		} else {
			m.Bones = m.Bones[:2]
		}
		expected := m.Clone()
		var warnings []string
		filterGameplay1P(m, keys, &warnings)
		if !reflect.DeepEqual(m, expected) || len(warnings) != 1 {
			t.Fatal("missing metadata lost geometry")
		}
	}
}
