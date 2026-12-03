"""Guard against imports from the evaluation package in the Python implementation of the method."""

import ast
import unittest
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROPOSAL_PYTHON_ROOT = REPOSITORY_ROOT / "dashboard_pipeline"


class RepositoryBoundaryTests(unittest.TestCase):
    def test_proposal_python_modules_do_not_import_evaluation(self) -> None:
        """Check that the standard pipeline and visualization modules are independent of the evaluation package."""
        for source_path in PROPOSAL_PYTHON_ROOT.rglob("*.py"):
            if "tests" in source_path.relative_to(PROPOSAL_PYTHON_ROOT).parts:
                continue
            with self.subTest(source=str(source_path.relative_to(REPOSITORY_ROOT))):
                tree = ast.parse(source_path.read_text(encoding="utf-8"))
                imported_modules: list[str] = []
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imported_modules.extend(alias.name for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        imported_modules.append(node.module)
                imported_roots = {module.split(".", maxsplit=1)[0] for module in imported_modules}
                self.assertNotIn("evaluation", imported_roots)
