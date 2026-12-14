#!/usr/bin/env python3
"""Pre-deploy verification for the consultation form and human verification check.

Verifies without modifying any site files:
1. index.js passes `node --check`.
2. Every form/verification element ID queried in index.js exists in all HTML
   pages containing `#consultation-form` (and in build_locations.py).
3. The math check container is visible (not `hidden`) and no hCaptcha markup remains.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {".git", "node_modules", ".wrangler", "holding-site", "scratch"}
OPTIONAL_IDS = {"hcaptcha-wrapper"}
INDEX_ONLY_IDS = {"sms-consent-yes", "sms-consent-no", "sms-error"}


def extract_form_ids(js_path: str) -> list[str]:
    with open(js_path, "r", encoding="utf-8") as fh:
        js = fh.read()

    start = js.find("const form = document.getElementById('consultation-form');")
    end = js.find("function showToast()", start)
    if start == -1 or end == -1:
        raise RuntimeError("Could not locate consultation-form block in index.js")

    block = js[start:end]
    ids = sorted(set(re.findall(r"document\.getElementById\(['\"]([^'\"]+)['\"]\)", block)))
    return [el_id for el_id in ids if el_id not in OPTIONAL_IDS]


def find_target_files() -> list[str]:
    targets = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            if fname.endswith(".html") or fname == "build_locations.py":
                fpath = os.path.join(dirpath, fname)
                with open(fpath, "r", encoding="utf-8") as fh:
                    content = fh.read()
                if 'id="consultation-form"' in content:
                    targets.append(fpath)
    return sorted(targets)


def main() -> int:
    js_path = os.path.join(ROOT, "index.js")
    res = subprocess.run(["node", "--check", js_path], capture_output=True, text=True)
    if res.returncode != 0:
        print(f"FAIL: node --check index.js failed:\n{res.stderr}", file=sys.stderr)
        return 1

    required_ids = extract_form_ids(js_path)
    targets = find_target_files()
    if not targets:
        print("FAIL: No files with id=\"consultation-form\" found.", file=sys.stderr)
        return 1

    errors = []
    for fpath in targets:
        rel = os.path.relpath(fpath, ROOT)
        with open(fpath, "r", encoding="utf-8") as fh:
            content = fh.read()

        for el_id in required_ids:
            if el_id in INDEX_ONLY_IDS and rel != "index.html":
                continue
            if f'id="{el_id}"' not in content:
                errors.append(f"{rel}: missing id=\"{el_id}\"")

        if re.search(r'<div[^>]*id="math-captcha-fallback"[^>]*\bhidden\b', content):
            errors.append(f"{rel}: #math-captcha-fallback still has hidden attribute")

        if 'id="hcaptcha-wrapper"' in content or 'id="hcaptcha-container"' in content:
            errors.append(f"{rel}: leftover hCaptcha markup found")

    if errors:
        print(f"FAIL: {len(errors)} issue(s) found:", file=sys.stderr)
        for err in errors[:25]:
            print(f"  - {err}", file=sys.stderr)
        if len(errors) > 25:
            print(f"  ... and {len(errors) - 25} more", file=sys.stderr)
        return 1

    print(
        f"OK: index.js syntax valid; verified {len(required_ids)} form/verification IDs "
        f"across {len(targets)} files."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
