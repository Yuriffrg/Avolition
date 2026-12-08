"""Clean newly built Gameplay3P hierarchies before skin binding or animation."""


def _children(obj):
    child = obj.GetDown()
    while child is not None:
        yield child
        child = child.GetNext()


def _values(matrix):
    return tuple(value for vector in (matrix.off, matrix.v1, matrix.v2, matrix.v3)
                 for value in (vector.x, vector.y, vector.z))


def _source_matrix(matrix):
    """Convert a native matrix to the export validator's metres/Z reflection."""
    x, y, z, p = matrix.v1, matrix.v2, matrix.v3, matrix.off
    return [x.x, x.y, -x.z, 0, y.x, y.y, -y.z, 0, -z.x, -z.y, z.z, 0,
            p.x / 100, p.y / 100, -p.z / 100, 1]


def clean_gameplay3p(c4d, doc, payload, graph, objects, warnings):
    """Remove empty helpers and promote the primary model without losing children.

    Only the detached builder calls this; registered rigs already in a project
    retain their hierarchy and identities. Source graph children matter even
    when geometry is omitted for a Stager action, so action-only builds produce
    the same retained object identities as the initial skinned rig.
    """
    from .c4d_scene import _check_poses, _matrix_values

    asset = payload['asset']
    parts = str(asset.get('path') or '').replace('\\', '/').split('/')
    if not parts or parts[-1].lower() != 'gameplay3p.owentity':
        return objects, {}
    roots = [node for node in graph if not node.get('parentId')]
    if len(roots) != 1 or roots[0]['type'] != 'entity':
        # A manually selected model is an independent object export, not the
        # complete character. Maps and direct models retain their structure.
        return objects, {}
    root_node = roots[0]
    primary = [node for node in graph if node['type'] == 'model'
               and node.get('parentId') == root_node['id']
               and node['modelId'] == root_node['modelId']]
    if len(primary) != 1:
        return objects, {}
    primary_id = primary[0]['id']
    children = {}
    for node in graph:
        children.setdefault(node.get('parentId'), []).append(node['id'])
    remaining = dict(objects)
    removed = set()
    for node in reversed(graph):
        ident = node['id']
        obj = remaining.get(ident)
        if (obj is None or not node.get('parentId') or ident == primary_id
                or node['type'] not in ('entity', 'model')
                or not obj.CheckType(c4d.Onull) or obj.GetDown() is not None
                or obj.GetFirstTag() is not None or obj.GetFirstCTrack() is not None
                or any(child not in removed for child in children.get(ident, ()))):
            continue
        obj.Remove()
        del remaining[ident]
        removed.add(ident)

    report = dict(removedEmptyNulls=len(removed))
    wrapper, model = remaining[root_node['id']], remaining[primary_id]
    siblings = [child for child in _children(wrapper) if child != model]
    # Expressions or animation on a moved ancestor require baking. Generated
    # wrappers have neither; preserve any such authored data if this changes.
    if any(obj.GetFirstTag() is not None or obj.GetFirstCTrack() is not None
           for obj in [wrapper, model, *siblings]):
        warnings.append('Gameplay3P retained its entity wrapper because it contains tags or animation.')
        return remaining, report
    model_world = model.GetMg()
    sibling_world = [obj.GetMg() for obj in siblings]
    try:
        _matrix_values(_source_matrix(model_world), model.GetName())
        for obj, matrix in zip(siblings, sibling_world):
            _matrix_values(_source_matrix(~model_world * matrix), obj.GetName())
    except ValueError:
        warnings.append('Gameplay3P retained its entity wrapper to preserve nonuniform transforms.')
        return remaining, report

    retained = [obj for ident, obj in remaining.items() if ident != root_node['id']]
    before = [_values(obj.GetMg()) for obj in retained]
    model.Remove()
    doc.InsertObject(model, pred=wrapper)
    model.SetMg(model_world)
    for obj, matrix in zip(siblings, sibling_world):
        obj.Remove()
        obj.InsertUnderLast(model)
        obj.SetMg(matrix)
    wrapper.Remove()
    del remaining[root_node['id']]
    _check_poses([before], [[_values(obj.GetMg()) for obj in retained]],
                 'Gameplay3P hierarchy cleanup changed a retained object transform.')
    hero = str(payload.get('heroName') or '')
    if not hero:
        for index in range(len(parts) - 2, -1, -1):
            if parts[index].lower() == 'heroes' and parts[index + 1] not in ('', '.', '..'):
                hero = parts[index + 1]
                break
    name = f'{hero}_Gameplay3P' if hero else 'Gameplay3P'
    model.SetName(name)
    report.update(characterRootName=name, removedEntityWrappers=1,
                  hierarchyWorldTransformsPreserved=True)
    return remaining, report
