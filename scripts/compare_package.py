#!/usr/bin/env python3
"""Compare installed inert plugin package files with a public source tree."""
import hashlib
import pathlib
import sys

if len(sys.argv)!=3:
    raise SystemExit('usage: compare_package.py SOURCE_DIR INSTALLED_DIR')
source,installed=map(pathlib.Path,sys.argv[1:])
expected={p.relative_to(source).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*.py') if '__pycache__' not in p.parts}
actual={p.relative_to(installed).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in installed.rglob('*.py') if '__pycache__' not in p.parts}
if expected!=actual:
    raise SystemExit('Package mismatch; do not enable automation')
print('PACKAGE_MATCH',len(expected),'Python files')
