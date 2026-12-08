"""Select first-person geometry without changing retained skin influences."""


def filter_gameplay1p(model, look_keys, warnings):
    bones = model['bones']
    roots = [i for i, bone in enumerate(bones)
             if bone['name'].casefold() in ('bone_0050', 'bone_0035')]
    if look_keys is None or len(roots) != 2:
        warnings.append('Gameplay1P geometry selection needs a readable material look and both clavicles; source geometry was retained.')
        return
    arms = set(roots)
    for i in range(len(bones)):
        current, seen = i, set()
        while 0 <= current < len(bones) and current not in seen:
            if current in arms:
                arms.add(i)
                break
            seen.add(current)
            current = bones[current]['parent']
    meshes = []
    for source_index, mesh in enumerate(model['meshes']):
        if mesh['materialKey'] not in look_keys:
            continue
        selected = _arm_components(mesh, arms)
        if selected is not None:
            selected['sourceMeshIndex'] = mesh.get('sourceMeshIndex', source_index)
            meshes.append(selected)
    if not meshes:
        warnings.append('Gameplay1P geometry selection found no arm geometry; source geometry was retained.')
        return
    model['meshes'] = meshes


def _arm_components(mesh, arms):
    count = len(mesh['positions']) // 3
    joints, weights = mesh.get('skinIndices', []), mesh.get('skinWeights', [])
    if len(joints) != count * 4 or len(weights) != count * 4:
        return dict(mesh)
    parents = list(range(count))

    def find(vertex):
        while parents[vertex] != vertex:
            parents[vertex] = parents[parents[vertex]]
            vertex = parents[vertex]
        return vertex

    triangles = mesh['indices']
    for start in range(0, len(triangles), 3):
        a, b, c = triangles[start:start+3]
        parents[find(b)] = find(a)
        parents[find(c)] = find(a)
    retained = {find(i) for i in range(count)
                if any(weights[i*4+j] > 0 and joints[i*4+j] in arms for j in range(4))}
    indices = [vertex for start in range(0, len(triangles), 3)
               if find(triangles[start]) in retained for vertex in triangles[start:start+3]]
    if not indices:
        return None
    if len(indices) == len(triangles):
        return dict(mesh)
    vertices = sorted(set(indices))
    remap = {old: new for new, old in enumerate(vertices)}
    result = dict(mesh, indices=[remap[i] for i in indices])
    for field, width in (('positions', 3), ('normals', 3), ('uvs', 2), ('uvs2', 2),
                         ('skinIndices', 4), ('skinWeights', 4)):
        values = mesh.get(field, [])
        result[field] = [value for vertex in vertices for value in values[vertex*width:(vertex+1)*width]]
    return result
