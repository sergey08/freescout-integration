"""Metadata and translation audits."""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "freescout"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def flatten(obj, prefix=""):
    keys = set()
    for key, value in obj.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            keys |= flatten(value, path)
        else:
            keys.add(path)
    return keys


def test_manifest_and_hacs_are_consistent():
    manifest = load_json(COMPONENT / "manifest.json")
    hacs = load_json(ROOT / "hacs.json")
    assert manifest["domain"] == "freescout"
    assert manifest["config_flow"] is True
    assert manifest["iot_class"] == "cloud_polling"
    assert hacs["zip_release"] is True
    assert hacs["filename"] == "freescout.zip"


def test_translations_complete_in_both_languages():
    strings = flatten(load_json(COMPONENT / "strings.json"))
    english = flatten(load_json(COMPONENT / "translations" / "en.json"))
    spanish = flatten(load_json(COMPONENT / "translations" / "es.json"))
    assert strings == english == spanish


def test_every_used_translation_key_exists():
    english = load_json(COMPONENT / "translations" / "en.json")

    sensor_source = (COMPONENT / "sensor.py").read_text(encoding="utf-8")
    for key in re.findall(r'translation_key="([^"]+)"', sensor_source):
        assert key in english["entity"]["sensor"], key

    flow_source = (COMPONENT / "config_flow.py").read_text(encoding="utf-8")
    for key in re.findall(r'return "([a-z_]+)"', flow_source):
        if key in {"invalid_url", "invalid_auth", "cannot_connect", "unknown"}:
            assert key in english["config"]["error"], key
