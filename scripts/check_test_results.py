"""Reject missing, empty or unsuccessful native test reports regardless of CLI exit code."""

import argparse
import re
import xml.etree.ElementTree as ET
from pathlib import Path


def check(path):
	text = Path(path).read_text(encoding="utf-8-sig")
	text = re.sub(r"<\?xml\b[^?]*\?>", "", text)
	root = ET.fromstring("<reports>" + text + "</reports>")
	if not len(root) or any(child.tag not in {"testsuite", "testsuites"} for child in root):
		raise ValueError("unsupported test report root")
	cases = list(root.iter("testcase"))
	executed = [case for case in cases if case.find("skipped") is None]
	failures = list(root.iter("failure")) + list(root.iter("error"))
	declared = any(
		int(suite.get(name, "0"))
		for suite in root.iter()
		if suite.tag in {"testsuite", "testsuites"}
		for name in ("errors", "failures")
	)
	if not executed or failures or declared:
		raise ValueError(
			f"native tests unsuccessful: {len(executed)} executed, {len(failures)} failure/error entries"
		)
	print(f"Verified {len(executed)} successful native test cases")


if __name__ == "__main__":
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("report", type=Path)
	check(parser.parse_args().report)
