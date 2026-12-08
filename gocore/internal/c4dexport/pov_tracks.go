package c4dexport

import "avolition/gocore/internal/formats"

// Sample every ancestor affecting visible POV geometry, but avoid decomposing
// animation on discarded face/body branches. Keep the original evaluator and
// skeleton so inherited transforms and native hierarchy cleanup are unchanged.
func sampledBoneIndices(asset *formats.Asset, model *formats.Model) []int {
	all := make([]int, len(model.Bones))
	for i := range all {
		all[i] = i
	}
	pov, _ := SourceIdentity(asset.Path)
	if !pov || len(asset.Models) == 0 || model.ID != asset.Models[0].ID || len(model.Meshes) == 0 {
		return all
	}
	weighted := make(map[int]bool)
	for _, mesh := range model.Meshes {
		if mesh.SourceMeshIndex == nil || len(mesh.SkinWeights) == 0 || len(mesh.SkinIndices) != len(mesh.SkinWeights) {
			return all
		}
		for i, weight := range mesh.SkinWeights {
			if weight > 0 {
				weighted[int(mesh.SkinIndices[i])] = true
			}
		}
	}
	nodes := make(map[string]formats.Node, len(asset.ExportHierarchy))
	for _, node := range asset.ExportHierarchy {
		nodes[node.ID] = node
	}
	retained := make(map[string]bool)
	for _, node := range asset.ExportHierarchy {
		needed := node.Type == "mesh"
		if node.Type == "bone" && node.ModelID == model.ID && node.BoneIndex != nil {
			bone := model.Bones[*node.BoneIndex]
			needed = weighted[*node.BoneIndex] || bone.Name == "bone_0050" || bone.Name == "bone_0035"
		}
		if !needed {
			continue
		}
		for current := node.ID; current != "" && !retained[current]; {
			retained[current] = true
			parent := nodes[current].ParentID
			if parent == nil {
				break
			}
			current = *parent
		}
	}
	keep := make(map[int]bool)
	for _, node := range asset.ExportHierarchy {
		if node.Type == "bone" && node.ModelID == model.ID && node.BoneIndex != nil && retained[node.ID] {
			keep[*node.BoneIndex] = true
		}
	}
	indices := make([]int, 0, len(all))
	for i := range model.Bones {
		if keep[i] {
			indices = append(indices, i)
		}
	}
	return indices
}
