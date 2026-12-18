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
print("[OK] Patched:", p)
