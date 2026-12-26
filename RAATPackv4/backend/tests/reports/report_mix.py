"""A mix with version 3's sample files in it, for the report tests."""
from raatpack.config import samples as v3_samples
from raatpack4.library import catalog, runs, samples
from raatpack4.library.store import Library


def new_mix(folder):
    library = Library(folder)
    return library, library.create_mix("Sam", {"name": "Mix A", "project": "Route 1", "mix_type": "12.5M64"})["id"]


def loader(mix, templates):
    def save(test, which=0, used=(), path=None, voids=None, **under):
        s = v3_samples.get(test)
        path = path or s.file_path(s.specimens()[which])
        entered = {"conditions": under, "dimensions": {k: v for k, v in s.dimensions.items() if k != "air_voids"}, "air_voids_pct": voids,
                   **({"samples": list(used)} if catalog.has_several(test) else {"sample": used[0] if used else None})}
        return runs.load(*mix, "Sam", test, templates.get(s.template) if s.template else None, [(path.name, path.read_bytes())], [entered])[-1]
    return save


def putter(mix):
    def one(sample_type, number, air_voids=7.0, kind="cut", tab="62"):
        return samples.add(*mix, "Sam", {"tab": tab, "kind": kind, "type": sample_type, "number": number, "air_voids_pct": air_voids})[-1]["id"]
    return one
