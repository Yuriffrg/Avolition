package api

import (
	"avolition/gocore/internal/c4dexport"
	"avolition/gocore/internal/exportbundle"
	"avolition/gocore/internal/formats"
	"avolition/gocore/internal/ordered"
	"avolition/gocore/internal/pycompat"
	"avolition/gocore/internal/pypath"
)

// ExportModel publishes the loaded entity/model at rest, independently of the
// preview clip and saved animation setups. Geometry is always included.
func (a *API) ExportModel(entityPath, sceneName, outputFolder, options any) (any, error) {
	if options != nil {
		if _, ok := dictOf(options); !ok {
			return nil, newValueError("Invalid scene export options.")
		}
	}
	opts := ordered.New[any]()
	if dict, ok := dictOf(options); ok {
		opts = cloneDict(dict)
	}
	forced := cloneDict(opts)
	forced.Set("clipEnabled", false)
	forced.Set("enabled", false)
	forced.Set("c4dEnabled", true)
	forced.Set("includeMesh", true)
	settings, err := exportbundle.FBXOptions(forced)
	if err != nil {
		return nil, err
	}
	if !isAbsArg(entityPath) {
		return nil, newValueError("Load an entity or model before exporting a model.")
	}
	rootValue := get(opts, "rootPath")
	if !pycompat.Truthy(rootValue) {
		rootValue = a.Root()
	}
	root := ""
	if pycompat.Truthy(rootValue) {
		if root, err = pathOf(rootValue); err != nil {
			return nil, err
		}
		if !pycompat.IsAbs(root) {
			return nil, newValueError("Invalid export root.")
		}
	}
	name := pycompat.Strip(strOrEmpty(sceneName))
	if len(name) >= 4 && pyLower(name[len(name)-4:]) == ".c4d" {
		name = name[:len(name)-4]
	}
	filename, err := copyName(name)
	if err != nil {
		return nil, err
	}
	destination := outputFolder
	if outputFolder == nil {
		a.mu.Lock()
		destination = pycompat.Clone(a.outputFolderLocked())
		a.mu.Unlock()
	}
	folder, err := folderPath(destination)
	if err != nil {
		return nil, err
	}
	entity := entityPath.(string)
	asset, err := a.deps.LoadAsset(entity, root)
	if err != nil {
		return nil, err
	}
	var names any
	if value, ok := opts.Get("objectNames"); ok {
		names = value
	} else {
		if err := a.registerNames(entity, asset); err != nil {
			return nil, err
		}
		names = asset.ObjectNames
	}
	if asset, err = a.deps.ObjectNames.Apply(asset, names); err != nil {
		return nil, err
	}
	payload, err := c4dexport.MakeModelPayload(asset, ordered.New[*ordered.Map[*formats.Material]](), pypath.Stem(filename))
	if err != nil {
		return nil, err
	}
	if err := a.bridgeReady(); err != nil {
		return nil, err
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	folderExisted := pycompat.Exists(folder)
	build := func(destinations map[string]string, textureFolder string) (*exportbundle.Details, error) {
		materials := neutralMaterials(asset)
		var bakeWarnings []string
		if settings.BakeTextures {
			if materials, bakeWarnings, err = a.bake(asset, textureFolder); err != nil {
				return nil, err
			}
		}
		payload.Materials = materials
		bridgeWarnings, err := a.bridge.Export(payload, destinations["c4d"], textureFolder)
		if err != nil {
			return nil, err
		}
		warnings := append(append(append([]string{}, payload.Warnings...), bakeWarnings...), bridgeWarnings...)
		return &exportbundle.Details{Warnings: dedupe(warnings)}, nil
	}
	result, err := exportbundle.ExportBundle(entity, folder, filename, build, []string{"c4d"})
	if err != nil {
		return nil, err
	}
	extra := ordered.New[any]()
	extra.Set("assignments", []c4dexport.AssignmentSummary{})
	extra.Set("fps", payload.Animation.FPS)
	extra.Set("lastFrame", payload.Animation.LastFrame)
	result.Extra = extra
	if err := a.recordExportLocked(folder, folderExisted, result.Files); err != nil {
		return nil, err
	}
	return result, nil
}
