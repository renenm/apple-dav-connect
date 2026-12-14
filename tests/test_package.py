"""Verify the locally checkable parts of HACS and Marketplace packaging."""

import json
import os
import re
import struct
from pathlib import Path

from awesomeversion import AwesomeVersion

ROOT = Path(__file__).resolve().parents[1]
NAME = "apple_dav_connect"


def test_release_metadata_and_brand():
    folder = ROOT / "custom_components" / NAME
    manifest = json.loads((folder / "manifest.json").read_text())
    hacs = json.loads((ROOT / "hacs.json").read_text())
    assert [
        item.name
        for item in folder.parent.iterdir()
        if item.is_dir() and not item.name.startswith("__")
    ] == [NAME]
    assert manifest["domain"] == NAME and manifest["name"] == hacs["name"]
    assert manifest["config_flow"] is True
    assert set(manifest) >= {"documentation", "issue_tracker", "codeowners", "version"}
    version = manifest["version"]
    assert re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version)
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    current_release = re.search(r"^## ([0-9.]+) · ", changelog, re.MULTILINE)
    assert current_release and current_release[1] == version
    assert AwesomeVersion(hacs["homeassistant"]).valid
    if os.environ.get("GITHUB_REF_TYPE") == "tag":
        assert os.environ["GITHUB_REF_NAME"] == f"v{version}"
    for filename, size in (("icon.png", 256), ("icon@2x.png", 512)):
        data = (folder / "brand" / filename).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack_from(">II", data, 16) == (size, size)
