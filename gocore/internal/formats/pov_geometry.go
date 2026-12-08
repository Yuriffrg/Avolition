package formats

import "strings"

// Keep complete connected pieces that touch either arm. A mixed-weight arm
// piece retains all of its original weights, including non-arm influences.
func filterGameplay1P(model *Model, lookKeys map[string]bool, warnings *[]string) {
	arms := make(map[int]bool)
	for i, bone := range model.Bones {
		name := strings.ToLower(bone.Name)
		if name == "bone_0050" || name == "bone_0035" {
			arms[i] = true
		}
	}
	if lookKeys == nil || len(arms) != 2 {
		*warnings = append(*warnings, "Gameplay1P geometry selection needs a readable material look and both clavicles; source geometry was retained.")
		return
	}
	for i := range model.Bones {
		seen := make(map[int]bool)
		for current := i; current >= 0 && current < len(model.Bones) && !seen[current]; current = model.Bones[current].Parent {
			if arms[current] {
				arms[i] = true
				break
			}
			seen[current] = true
		}
	}
	meshes := make([]*Mesh, 0, len(model.Meshes))
	for index, mesh := range model.Meshes {
		if !lookKeys[mesh.MaterialKey] {
			continue
		}
		selected := armComponents(mesh, arms)
		if selected != nil {
			if selected.SourceMeshIndex == nil {
				selected.SourceMeshIndex = ptr(index)
			}
			meshes = append(meshes, selected)
		}
	}
	if len(meshes) == 0 {
		*warnings = append(*warnings, "Gameplay1P geometry selection found no arm geometry; source geometry was retained.")
		return
	}
	model.Meshes = meshes
}

func armComponents(mesh *Mesh, arms map[int]bool) *Mesh {
	count := len(mesh.Positions) / 3
	if len(mesh.SkinIndices) != count*4 || len(mesh.SkinWeights) != count*4 {
		copy := *mesh
		return &copy
	}
	parents := make([]int, count)
	for i := range parents {
		parents[i] = i
	}
	find := func(vertex int) int {
		for parents[vertex] != vertex {
			parents[vertex] = parents[parents[vertex]]
			vertex = parents[vertex]
		}
		return vertex
	}
	for start := 0; start < len(mesh.Indices); start += 3 {
		a, b, c := mesh.Indices[start], mesh.Indices[start+1], mesh.Indices[start+2]
		parents[find(int(b))] = find(int(a))
		parents[find(int(c))] = find(int(a))
	}
	retained := make(map[int]bool)
	for i := 0; i < count; i++ {
		for j := 0; j < 4; j++ {
			if mesh.SkinWeights[i*4+j] > 0 && arms[int(mesh.SkinIndices[i*4+j])] {
				retained[find(i)] = true
			}
		}
	}
	indices := make([]uint32, 0, len(mesh.Indices))
	used := make([]bool, count)
	for start := 0; start < len(mesh.Indices); start += 3 {
		if retained[find(int(mesh.Indices[start]))] {
			for _, vertex := range mesh.Indices[start : start+3] {
				indices = append(indices, vertex)
				used[vertex] = true
			}
		}
	}
	if len(indices) == 0 {
		return nil
	}
	result := *mesh
	if len(indices) == len(mesh.Indices) {
		return &result
	}
	vertices := make([]int, 0)
	remap := make([]uint32, count)
	for i, keep := range used {
		if keep {
			remap[i] = uint32(len(vertices))
			vertices = append(vertices, i)
		}
	}
	for i, vertex := range indices {
		indices[i] = remap[vertex]
	}
	result.Indices = indices
	result.Positions = selectVertices(mesh.Positions, vertices, 3)
	result.Normals = selectVertices(mesh.Normals, vertices, 3)
	result.UVs = selectVertices(mesh.UVs, vertices, 2)
	result.UVs2 = selectVertices(mesh.UVs2, vertices, 2)
	result.SkinIndices = selectVertices(mesh.SkinIndices, vertices, 4)
	result.SkinWeights = selectVertices(mesh.SkinWeights, vertices, 4)
	return &result
}

func selectVertices[T any](values []T, vertices []int, width int) []T {
	if len(values) == 0 {
		return values
	}
	result := make([]T, 0, len(vertices)*width)
	for _, vertex := range vertices {
		result = append(result, values[vertex*width:(vertex+1)*width]...)
	}
	return result
}
