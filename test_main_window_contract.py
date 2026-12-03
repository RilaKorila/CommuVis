import subprocess
import tempfile
import unittest
from pathlib import Path


class MainWindowPipelineContractTest(unittest.TestCase):
    def test_main_gradle_properties_use_window_pipeline_contract(self) -> None:
        """The Gradle property path used by the pipeline passes only the current CLI options to Main."""
        repository = Path(__file__).parent
        kotlin_project = repository / "visualizeDynamicGraph"
        with tempfile.TemporaryDirectory(prefix="window-main-contract-") as temporary:
            root = Path(temporary)
            input_directory = root / "input"
            output_directory = root / "output"
            input_directory.mkdir()
            (input_directory / "communities-0.txt").write_text(
                'c0\t["n1", "n2"]\n',
                encoding="utf-8",
            )
            (input_directory / "graph-0.txt").write_text("n1\tn2\n", encoding="utf-8")
            completed = subprocess.run(
                [
                    str(kotlin_project / "gradlew"),
                    "run",
                    f"-PtransitionInputPath={input_directory}",
                    f"-PtransitionOutputPath={output_directory}",
                    "-PtransitionMinOverlapCount=1",
                    "-PtransitionMinDirectionalInclusion=0",
                    "-PtransitionMinJaccard=null",
                    "-PboneBudget=0.5",
                    "-PboneBoundaryPolicy=strict",
                    # Verify that legacy properties are never forwarded as CLI options.
                    # Remove this test when support for the legacy properties is dropped.
                    "-PboneMode=event-centric",
                    "-PboneTimestampStart=1",
                    "-PboneTimestampEnd=2",
                    "--no-daemon",
                    "--console=plain",
                ],
                cwd=kotlin_project,
                text=True,
                capture_output=True,
                timeout=120,
            )
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
            self.assertTrue((output_directory / "community-transition-graph.json").is_file())
            self.assertTrue((output_directory / "window-manifest.json").is_file())
            overview_directory = output_directory / "windows/window-index-0__range-0-0/overview"
            self.assertTrue((overview_directory / "graph-0.json").is_file())
            self.assertTrue((overview_directory / "graph-global-before.json").is_file())
            self.assertTrue((overview_directory / "graph-global-after.json").is_file())


if __name__ == "__main__":
    unittest.main()
