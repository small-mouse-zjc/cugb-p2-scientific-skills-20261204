"""Apply guarded text or presentation-only edits to existing SVG element IDs."""

import argparse
import hashlib
import io
import json
import os
import re
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET


SAFE_ATTRIBUTES = {"fill", "stroke", "stroke-width", "font-family", "font-size", "font-weight",
                   "text-anchor", "opacity", "stroke-dasharray", "dominant-baseline"}


def edit(original, operations):
    if re.search(br"<!ENTITY", original, flags=re.I):
        raise ValueError("SVG entity definitions are unsupported")
    for _, (prefix, uri) in ET.iterparse(io.BytesIO(original), events=["start-ns"]):
        if not re.fullmatch(r"ns\d+", prefix):
            ET.register_namespace(prefix, uri)
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    root = ET.fromstring(original, parser=parser)
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("Expected an SVG root")
    lookup = {}
    for node in root.iter():
        if (identifier := node.get("id")) is not None:
            if identifier in lookup:
                raise ValueError(f"Duplicate source element ID {identifier!r}")
            lookup[identifier] = node
    for operation in operations:
        if "expect" not in operation or not operation.get("source"):
            raise ValueError("Every change requires expect and source")
        identifier = operation["id"]
        target = lookup[identifier]
        if "text" in operation:
            if target.tag.split("}")[-1] not in {"text", "tspan", "title", "desc"} or len(target):
                raise ValueError(f"{identifier}: target leaf text or a specific tspan")
            if target.text != operation["expect"]:
                raise ValueError(f"{identifier}: starting content differs from expect")
            target.text = str(operation["text"])
        else:
            attribute = operation["attribute"]
            if attribute not in SAFE_ATTRIBUTES or target.get(attribute) != operation["expect"]:
                raise ValueError(f"{identifier}: unsupported attribute or unexpected starting value")
            value = operation["value"]
            if value is None:
                target.attrib.pop(attribute, None)
            else:
                if re.search(r"url\s*\(", str(value), flags=re.I):
                    raise ValueError("A patch cannot add a URL reference")
                target.set(attribute, str(value))
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("changes", type=Path)
    parser.add_argument("revised", type=Path)
    args = parser.parse_args()
    if args.original.resolve() == args.revised.resolve():
        parser.error("Write the revision to a separate file")
    original = args.original.read_bytes()
    changes = json.loads(args.changes.read_text(encoding="utf-8-sig"))
    revised = edit(original, changes)
    args.revised.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.revised.parent) as stage:
        patch = Path(stage) / args.revised.name
        patch.write_bytes(revised)
        audit = patch.with_suffix(".edit.json")
        audit.write_text(json.dumps({"source": str(args.original),
                                     "original_sha256": hashlib.sha256(original).hexdigest(),
                                     "revised_sha256": hashlib.sha256(revised).hexdigest(),
                                     "changes": changes}, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(patch, args.revised)
        os.replace(audit, args.revised.with_suffix(".edit.json"))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, ET.ParseError) as error:
        raise SystemExit(str(error))
