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
    sse2 = bdir / "src_c" / "simd_blitters_sse2.c"
    if not sse2.exists():
        print("[SIMD-PATCH] missing:", sse2)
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
        if "src_c/simd_blitters_sse2.c" in txt:
            continue
        new, n = re.subn(
            r"(?m)^(surface\\s+.*src_c/alphablit\\.c\\b)",
            r"\\1 src_c/simd_blitters_sse2.c",
            txt,
            count=1,
        )
        if n == 1:
            t.write_text(new, encoding="utf-8")
            print("[SIMD-PATCH] patched:", t)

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
print("[OK] Patched:", p)
