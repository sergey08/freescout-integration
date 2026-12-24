"""Load the integration modules without executing its HA-dependent __init__."""

import importlib
import pathlib
import sys
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "freescout"

package = types.ModuleType("freescout")
package.__path__ = [str(COMPONENT)]
sys.modules.setdefault("freescout", package)

for name in ("const", "detection", "api"):
    importlib.import_module(f"freescout.{name}")
