package c4dexport

import "avolition/gocore/internal/formats"

// MakeModelPayload exports the original rest hierarchy without sampling a clip.
// It also supports rigid meshes that have no skeleton. The native bridge binds
// skins at rest and creates no Motion System when both tracks and MotionClip are empty.
func MakeModelPayload(asset *formats.Asset, materials *Materials, name string) (*Payload, error) {
	if asset == nil || len(asset.ExportHierarchy) == 0 {
		return nil, valueError("Entity hierarchy metadata is missing. Reload the entity before C4D export.")
	}
	if _, err := OrderedGraph(asset.ExportHierarchy); err != nil {
		return nil, err
	}
	if _, err := AssetModels(asset); err != nil {
		return nil, err
	}
	native, err := NormalizedNormalAsset(asset)
	if err != nil {
		return nil, err
	}
	gameplay1P, hero := SourceIdentity(asset.Path)
	return &Payload{Version: 1, Asset: native, Materials: orEmpty(materials),
		Warnings: copyStrings(native.Warnings), IncludeMesh: true, Name: name,
		Gameplay1P: gameplay1P, HeroName: hero,
		Animation: Animation{FPS: 30, LastFrame: 0, Tracks: []Track{}}}, nil
}
