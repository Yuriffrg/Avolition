package api

import (
	"path/filepath"
	"testing"

	"avolition/gocore/internal/formats"
)

func TestModelExportUsesRestHierarchyWithoutReadingClipsOrChangingQueue(t *testing.T) {
	f := newQueueFixture(t)
	f.save(t, nil)
	before := f.queue(t, nil)
	f.api.deps.LoadClip = func(string) (*formats.Clip, error) { t.Fatal("model export read a clip"); return nil, nil }
	result := okMap(t, call(t, f.api, "export_model", f.entity, "Rest model.c4d", nil, with(f.options, "includeMesh", false)))
	if result["path"] != filepath.Join(f.output, "Rest model.c4d") || result["lastFrame"] != float64(0) || len(l(result["assignments"])) != 0 {
		t.Fatal(result)
	}
	p := f.bridge.last(t).Payload
	if p["includeMesh"] != true || p["motionClip"] != false || len(l(m(p["animation"])["tracks"])) != 0 || m(p["animation"])["fps"] != float64(30) {
		t.Fatal(p)
	}
	loaded, err := f.api.deps.LoadAsset(f.entity, f.root)
	if err != nil {
		t.Fatal(err)
	}
	assertJSON(t, m(p["asset"])["exportHierarchy"], loaded.ExportHierarchy)
	if len(l(m(p["asset"])["models"])) != 3 {
		t.Fatal("lost attached models")
	}
	assertJSON(t, before, f.queue(t, nil))
	files, _ := filepath.Glob(filepath.Join(f.output, "*"))
	if len(files) != 1 {
		t.Fatal(files)
	}
}

func TestModelExportNeedsNoQueueAndSupportsDirectModel(t *testing.T) {
	f := newQueueFixture(t)
	model := filepath.Join(f.root, "Body.owmdl")
	okMap(t, call(t, f.api, "export_model", model, "Body", f.output, f.options))
	p := f.bridge.last(t).Payload
	if len(l(m(p["asset"])["models"])) != 1 || len(f.queue(t, nil)) != 0 {
		t.Fatal("model export added setup or attachment")
	}
}

func TestModelExportHonorsObjectNamesAndTextureChoice(t *testing.T) {
	f := newC4DFixture(t)
	requireBake(t, f.api)
	for _, bake := range []bool{true, false} {
		folder := filepath.Join(f.output, map[bool]string{true: "textured", false: "neutral"}[bake])
		opts := with(f.options, "bakeTextures", bake, "includeMesh", false, "objectNames", map[string]any{"model:model-0": "Custom body"})
		result := okMap(t, call(t, f.api, "export_model", f.entity, "Model", folder, opts))
		p := f.bridge.last(t).Payload
		found := false
		for _, row := range l(m(p["asset"])["exportHierarchy"]) {
			if m(row)["id"] == "model-0:model" && m(row)["name"] == "Custom body" {
				found = true
			}
		}
		if !found {
			t.Fatal("object name lost")
		}
		if (result["textureCount"].(float64) > 0) != bake {
			t.Fatal(result)
		}
	}
}

func TestModelExportCollisionAndFailureDoNotOverwriteFiles(t *testing.T) {
	f := newQueueFixture(t)
	existing := writeFile(t, filepath.Join(f.output, "Rest.c4d"), []byte("artist scene"))
	result := okMap(t, call(t, f.api, "export_model", f.entity, "Rest", f.output, f.options))
	if result["path"] != filepath.Join(f.output, "Rest (2).c4d") || string(readBytes(t, existing)) != "artist scene" {
		t.Fatal(result)
	}
	before := snapshotFiles(t, f.output)
	f.bridge.fail = true
	failed(t, call(t, f.api, "export_model", f.entity, "Failed", f.output, f.options))
	assertJSON(t, snapshotFiles(t, f.output), before)
	stages, _ := filepath.Glob(filepath.Join(f.output, ".whitehound-export-*"))
	if len(stages) != 0 {
		t.Fatal(stages)
	}
}

func TestModelExportRejectsInvalidInputBeforeCreatingOutput(t *testing.T) {
	f := newQueueFixture(t)
	for _, args := range [][]any{{"relative.owmdl", "Rest", f.output, f.options}, {f.entity, "../bad", f.output, f.options}, {f.entity, "Rest", f.output, 42}, {f.entity, "Rest", f.output, with(f.options, "rootPath", "relative")}} {
		failed(t, call(t, f.api, "export_model", args...))
	}
	if exists(f.output) || len(f.bridge.calls) > 0 {
		t.Fatal("invalid request performed export")
	}
}
