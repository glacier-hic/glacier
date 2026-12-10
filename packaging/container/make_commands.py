#!/usr/bin/env python3
"""
packaging/container/make_commands.py [PYPROJECT] [BINDIR]

The image has pyglacier on PYTHONPATH, not pip-installed, so pip never writes its commands
([project.scripts] of python/pyproject.toml: glacier-to-root, glacier-to-hepmc3,
glacier-rehadronize, glacier-run-jobs, ...).  This writes each one into BINDIR as pip's
console script would: a small launcher that calls the entry point with the command's name as
argv[0].  Commands that already exist in BINDIR (glacier-examples and glacier-utils, the
image's own helpers) are kept.  Defaults: /opt/glacier/python/pyproject.toml, /usr/local/bin.
"""

import os
import sys
import tomllib

LAUNCHER = """#!/usr/bin/env python3
# {name}: pyglacier's command ({target}), written by packaging/container/make_commands.py
import sys
sys.argv[0] = "{name}"
from {module} import {func}
sys.exit({func}())
"""


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    pyproject = argv[0] if argv else "/opt/glacier/python/pyproject.toml"
    bindir = argv[1] if len(argv) > 1 else "/usr/local/bin"
    with open(pyproject, "rb") as f:
        scripts = tomllib.load(f)["project"]["scripts"]
    for name, target in sorted(scripts.items()):
        path = os.path.join(bindir, name)
        if os.path.lexists(path):
            print(f"make_commands: {name}: kept ({os.path.realpath(path)})")
            continue
        module, func = target.split(":")
        with open(path, "w") as f:
            f.write(LAUNCHER.format(name=name, target=target, module=module, func=func))
        os.chmod(path, 0o755)
        print(f"make_commands: {name} -> {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
