import pathlib
import ast
from pathlib import Path

p = Path(
    "/tmp/p4a/pythonforandroid/recipes/pygame/__init__.py"
)
s = p.read_text(encoding="utf-8")
assert "recipe" in s, "recipe variable missing"

addon = '''

def _simd_patch_dir(build_dir):
    import pathlib, re
    bdir = pathlib.Path(build_dir)
    extras = [
        f"src_c/{name}"
        for name in ("simd_blitters_sse2.c", "simd_blitters_avx2.c")
        if (bdir / "src_c" / name).exists()
    ]
    if not extras:
        print("[SIMD-PATCH] no simd blitters in:", bdir)
        return
    for rel in (
        "buildconfig/Setup.Android.SDL2.in",
        "buildconfig/Setup.SDL2.in",
        "Setup",
    ):
        t = bdir / rel
        if not t.exists():
            continue
        txt = t.read_text(encoding="utf-8")
        missing = [e for e in extras if e not in txt]
        if not missing:
            continue
        ins = " ".join(missing)
        new, n = re.subn(
            r"(?m)^(surface\\s+.*src_c/alphablit\\.c\\b)",
            lambda m: f"{m.group(1)} {ins}",
            txt,
            count=1,
        )
        if n == 1:
            t.write_text(new, encoding="utf-8")
            print("[SIMD-PATCH] patched:", t, "->", ins)

_orig_pre = recipe.prebuild_arch
def _new_pre(arch):
    _simd_patch_dir(recipe.get_build_dir(arch.arch))
    _orig_pre(arch)
    _simd_patch_dir(recipe.get_build_dir(arch.arch))
recipe.prebuild_arch = _new_pre

_orig_bld = recipe.build_arch
def _new_bld(arch):
    _simd_patch_dir(recipe.get_build_dir(arch.arch))
    return _orig_bld(arch)
recipe.build_arch = _new_bld
'''

out = s.rstrip() + addon
ast.parse(out)
p.write_text(out, encoding="utf-8")

def _patch_fileprovider():
    patched = 0
    for bname in ("_sdl_common", "sdl2", "common"):
        root = pathlib.Path(f"/tmp/p4a/pythonforandroid/bootstraps/{bname}/build")
        mf = root / "templates/AndroidManifest.tmpl.xml"
        if not mf.exists():
            continue
        xml_dir = root / "src/main/res/xml"
        xml_dir.mkdir(parents=True, exist_ok=True)
        (xml_dir / "file_paths.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n<paths><cache-path name="upd" path="."/>'
            '<files-path name="upd2" path="."/></paths>\n', encoding="utf-8")
        mt = mf.read_text(encoding="utf-8")
        if "fileprovider" not in mt:
            assert "</application>" in mt, f"No </application> in {mf}"
            prov = ('<provider android:name="androidx.core.content.FileProvider" '
                    'android:authorities="com.vortexgen.stellararena.fileprovider" '
                    'android:exported="false" android:grantUriPermissions="true">'
                    '<meta-data android:name="android.support.FILE_PROVIDER_PATHS" '
                    'android:resource="@xml/file_paths"/></provider>')
            mf.write_text(mt.replace("</application>", prov + "\n    </application>", 1), encoding="utf-8")
        patched += 1
    assert patched > 0, "Missing AndroidManifest.tmpl.xml in p4a bootstraps"

_patch_fileprovider()

print("[OK] Patched:", p)
