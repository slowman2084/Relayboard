from __future__ import annotations

import subprocess
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class UrlStateTests(unittest.TestCase):
    def run_node_assertions(self, script: str) -> None:
      subprocess.run(
          ["node", "--input-type=module", "--eval", script],
          cwd=ROOT,
          check=True,
      )

    def test_parse_view_state_prefers_query_over_storage_defaults(self) -> None:
        script = textwrap.dedent(
            """
            import assert from "node:assert/strict";
            import { parseViewState } from "./web/url_state.js";

            assert.deepEqual(
              parseViewState("?project=%2Ftmp%2Fdemo&tool=codex-cli&risk=1&lang=ja&theme=ink", {
                language: "en",
                theme: "washi",
              }),
              {
                tool: "codex-cli",
                project: "/tmp/demo",
                riskOnly: true,
                language: "ja",
                theme: "ink",
              },
            );
            """
        )
        self.run_node_assertions(script)

    def test_build_query_string_keeps_non_default_project_filter(self) -> None:
        script = textwrap.dedent(
            """
            import assert from "node:assert/strict";
            import { buildQueryString } from "./web/url_state.js";

            assert.equal(
              buildQueryString("?project=%2Ftmp%2Fdemo", {
                tool: "all",
                project: "/tmp/demo",
                riskOnly: false,
                language: "zh-CN",
                theme: "washi",
              }),
              "project=%2Ftmp%2Fdemo&lang=zh-CN&theme=washi",
            );
            """
        )
        self.run_node_assertions(script)


if __name__ == "__main__":
    unittest.main()
