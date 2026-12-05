"""Tests for the polars-dovmed local scan wrapper."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import call, patch

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "skills" / "polars-dovmed" / "scripts" / "query_literature.py"
SPEC = importlib.util.spec_from_file_location("query_literature", MODULE_PATH)
assert SPEC is not None
query_literature = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = query_literature
SPEC.loader.exec_module(query_literature)


def _args(tmp: Path, **overrides):
    query_file = tmp / "query.json"
    query_file.write_text(json.dumps({"anchor": [["mirusvirus"]]}) + "\n", encoding="utf-8")
    repo_dir = tmp / "polars-dovmed"
    repo_dir.mkdir()
    values = {
        "query": None,
        "details": None,
        "group": [],
        "queries_file": str(query_file),
        "local_repo_dir": str(repo_dir),
        "local_output_dir": str(tmp / "results"),
        "local_parquet_pattern": "/data/pmc/*.parquet",
        "year_band": "all",
        "search_columns": "title,abstract_text,full_text",
        "extract_matches": "primary",
        "add_group_counts": "primary",
        "verbose": False,
        "save_payload": None,
        "save_response": None,
        "max_results": 25,
        "corpus": "pmc",
        "local_corpus": "pmc",
        "mode": "discovery",
        "sync": False,
        "year_bands": None,
        "skip_details_rerank": False,
        "force_details_rerank": False,
        "timeout": None,
        "corpus_revision": "pmc-fixture-2026-07",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class PolarsDovmedLocalTests(unittest.TestCase):
    def test_authenticated_api_rejects_insecure_remote_url(self) -> None:
        with self.assertRaisesRegex(ValueError, "require HTTPS"):
            query_literature.make_request(
                "http://api.example.org",
                "/api/search_literature",
                "secret",
            )
        request = query_literature.make_request(
            "http://127.0.0.1:8000",
            "/api/search_literature",
            "secret",
        )
        self.assertEqual(request.full_url, "http://127.0.0.1:8000/api/search_literature")

    def test_search_consumes_cursors_and_preserves_raw_hits(self) -> None:
        for flags in ([], ["--all"], ["--max-results", "105"]):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "response.json"
                pages = [
                    {
                        "papers": [{"pmc_id": str(i)} for i in range(100)],
                        "next_cursor": "second",
                    },
                    {
                        "papers": [{"pmc_id": str(i)} for i in range(100, 132)],
                        "next_cursor": None,
                    },
                ]
                argv = [
                    "query",
                    "--group",
                    "anchor=alpha",
                    "--skip-details-rerank",
                    "--save-response",
                    str(path),
                    "--execution-mode",
                    "api",
                    *flags,
                ]
                with (
                    patch.object(sys, "argv", argv),
                    patch.object(
                        query_literature, "load_api_key", return_value="fixture"
                    ),
                    patch.object(
                        query_literature, "run_async_job", side_effect=pages
                    ) as job,
                    contextlib.redirect_stdout(io.StringIO()),
                ):
                    query_literature.main()
                first, second = [item.args[3] for item in job.call_args_list]
                self.assertEqual(second, {**first, "cursor": "second"})
                expected = 105 if "--max-results" in flags else 132
                self.assertEqual(len(json.loads(path.read_text())["papers"]), expected)

    def test_repeated_cursor_and_failed_band_abort(self) -> None:
        for flags, pages in (
            ([], [{"papers": [], "next_cursor": "loop"}] * 2),
            ([], [{"papers": [{"pmc_id": str(i)} for i in range(100)]}]),
            (
                ["--year-bands", "2024_plus,pre_2010"],
                [
                    {"papers": [{"pmc_id": "1"}], "next_cursor": None},
                    {"error": "Database not found"},
                ],
            ),
        ):
            argv = [
                "query",
                "--group",
                "anchor=alpha",
                "--sync",
                "--execution-mode",
                "api",
                *flags,
            ]
            with (
                patch.object(sys, "argv", argv),
                patch.object(query_literature, "load_api_key", return_value="fixture"),
                patch.object(query_literature, "post_json", side_effect=pages),
                self.assertRaisesRegex(SystemExit, "cursor|Database not found"),
            ):
                query_literature.main()

    def test_auth_rejection_does_not_retry_as_discovery(self) -> None:
        argv = [
            "query",
            "--group",
            "anchor=alpha",
            "--discovery-fallback",
            "--mode",
            "advanced",
            "--execution-mode",
            "api",
        ]
        for code in (401, 403):
            error = query_literature.urllib.error.HTTPError(
                "https://api.example.org", code, "", {}, None
            )
            with (
                patch.object(sys, "argv", argv),
                patch.object(query_literature, "load_api_key", return_value="fixture"),
                patch.object(
                    query_literature.urllib.request, "urlopen", side_effect=error
                ) as request,
                self.assertRaisesRegex(SystemExit, str(code)),
            ):
                query_literature.main()
            request.assert_called_once()

    def test_details_rerank_preserves_full_discovery_on_disk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "raw.json"
            argv = [
                "query",
                "--group",
                "anchor=alpha",
                "--execution-mode",
                "api",
                "--save-response",
                str(output),
                "--details-rerank-limit",
                "1",
            ]
            hits = [{"pmc_id": str(i), "title": "alpha"} for i in range(4)]
            with (
                patch.object(sys, "argv", argv),
                patch.object(query_literature, "load_api_key", return_value="fixture"),
                patch.object(
                    query_literature,
                    "run_async_job",
                    return_value={"papers": hits, "next_cursor": None},
                ),
                patch.object(
                    query_literature, "post_json", return_value={"papers": hits[:1]}
                ),
                contextlib.redirect_stdout(io.StringIO()) as stdout,
            ):
                query_literature.main()
            self.assertEqual(json.loads(output.read_text())["papers"], hits)
            summary = json.loads(stdout.getvalue())
            self.assertEqual(summary["retrieved_before_triage"], 4)
            self.assertEqual(
                [paper["pmc_id"] for paper in summary["papers"]], ["0", "1", "2", "3"]
            )
            self.assertIsNotNone(summary["papers"][0]["triage_score"])
            self.assertEqual(summary["returned"], 4)

    def test_refinement_retains_discovery_hits_with_year_and_total_limit(self) -> None:
        args = [
            "query",
            "--group",
            "anchor=alpha",
            "--execution-mode",
            "api",
            "--auto-advanced-refinement",
            "--skip-details-rerank",
        ]
        original = [
            {"pmc_id": key, "year": year}
            for key, year in [("1", 2023), ("2", 2024), ("3", 2024)]
        ]
        refined = [{"pmc_id": "4", "year": 2024}, {"pmc_id": "2"}]
        for flags, expected, excluded in [
            (["--all", "--year", "2024"], ["4", "2", "3"], 1),
            (["--max-results", "2"], ["4", "2"], 0),
        ]:
            with (
                patch.object(sys, "argv", [*args, *flags]),
                patch.object(query_literature, "load_api_key", return_value="fixture"),
                patch.object(
                    query_literature,
                    "run_async_job",
                    side_effect=[
                        {
                            "papers": original,
                            "next_cursor": None,
                            "strategy_used": "discovery_fallback",
                        },
                        {"papers": refined, "next_cursor": None},
                    ],
                ),
                contextlib.redirect_stdout(io.StringIO()) as stdout,
            ):
                query_literature.main()
            summary = json.loads(stdout.getvalue())
            self.assertEqual([hit["pmc_id"] for hit in summary["papers"]], expected)
            self.assertEqual(summary["returned"], len(expected))
            self.assertEqual(summary["excluded_nonmatching_year"], excluded)

    def test_exhausted_empty_bands_are_successful(self) -> None:
        argv = [
            "query",
            "--group",
            "anchor=alpha",
            "--year-bands",
            "pre_2010,2024_plus",
            "--execution-mode",
            "api",
            "--raw",
        ]
        with (
            patch.object(sys, "argv", argv),
            patch.object(query_literature, "load_api_key", return_value="fixture"),
            patch.object(
                query_literature,
                "post_json",
                return_value={"papers": [], "next_cursor": None},
            ),
            contextlib.redirect_stdout(io.StringIO()) as stdout,
        ):
            query_literature.main()
        response = json.loads(stdout.getvalue())
        self.assertEqual(response["papers"], [])
        self.assertEqual(response["year_band_errors"], [])
        self.assertEqual(len(response["year_band_results"]), 2)

    def test_limit_is_global_across_year_bands(self) -> None:
        argv = [
            "query",
            "--group",
            "anchor=alpha",
            "--year-bands",
            "pre_2010,2024_plus",
            "--max-results",
            "2",
            "--execution-mode",
            "api",
            "--raw",
        ]

        def search(
            base: str, endpoint: str, key: str, payload: dict, timeout: int
        ) -> dict:
            band = payload["year_band"]
            return {
                "papers": [{"pmc_id": band + str(i)} for i in range(2)],
                "next_cursor": None,
            }

        with (
            patch.object(sys, "argv", argv),
            patch.object(query_literature, "load_api_key", return_value="fixture"),
            patch.object(query_literature, "post_json", side_effect=search),
            contextlib.redirect_stdout(io.StringIO()) as stdout,
        ):
            query_literature.main()
        response = json.loads(stdout.getvalue())
        self.assertEqual(
            [hit["pmc_id"] for hit in response["papers"]], ["pre_20100", "pre_20101"]
        )
        self.assertTrue(response["result_limit_applied"])

    def test_api_key_is_environment_only(self) -> None:
        help_result = subprocess.run(
            [sys.executable, str(MODULE_PATH), "--help"],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertNotIn("--api-key", help_result.stdout)

    def test_hosted_request_requires_key(self) -> None:
        with self.assertRaisesRegex(SystemExit, "POLARS_DOVMED_API_KEY"):
            query_literature.make_request("https://api.example.org", "/api/usage", None)
        keyed = query_literature.make_request(
            "https://api.example.org", "/api/usage", "secret"
        )
        self.assertEqual(keyed.get_header("X-api-key"), "secret")

    def test_the_api_key_is_required(self) -> None:
        with (
            patch.dict(query_literature.os.environ, {}, clear=True),
            self.assertRaisesRegex(SystemExit, "POLARS_DOVMED_API_KEY"),
        ):
            query_literature.load_api_key()
        with patch.dict(
            query_literature.os.environ, {"POLARS_DOVMED_API_KEY": "secret"}, clear=True
        ):
            self.assertEqual(query_literature.load_api_key(), "secret")

    def test_auto_mode_selects_configured_parquet_without_a_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(
                Path(tmp_name), execution_mode="auto", local_parquet_pattern=None
            )
        with patch.dict(query_literature.os.environ, {}, clear=True):
            self.assertEqual(query_literature.determine_execution_mode(args), "api")
        with patch.dict(
            query_literature.os.environ,
            {"DOVMED_PMC_PARQUET": "/data/*.parquet"},
            clear=True,
        ):
            self.assertEqual(query_literature.determine_execution_mode(args), "local")

    def test_local_scan_reports_a_missing_repo_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(Path(tmp_name), local_repo_dir="/nonexistent/repo")
            with self.assertRaisesRegex(SystemExit, "/nonexistent/repo"):
                query_literature.execute_local_scan(args)

    def test_local_scan_uses_upstream_parquet_pattern_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(Path(tmp_name))
            with patch.object(
                query_literature,
                "resolve_pixi_executable",
                return_value="/usr/bin/pixi",
            ), patch.object(query_literature.subprocess, "run") as run:
                run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
                response = query_literature.execute_local_scan(args)

        command = run.call_args.args[0]
        self.assertIn("--parquet-pattern", command)
        self.assertIn("/data/pmc/*.parquet", command)
        self.assertNotIn("--corpus", command)
        self.assertEqual(response["parquet_pattern"], "/data/pmc/*.parquet")
        self.assertEqual(run.call_args.kwargs["timeout"], 900)

    def test_local_scan_resolves_pixi_from_path(self) -> None:
        with patch.object(query_literature.shutil, "which", return_value="/opt/pixi/bin/pixi"):
            executable = query_literature.resolve_pixi_executable()

        self.assertEqual(executable, "/opt/pixi/bin/pixi")

    def test_local_scan_reads_flattened_csv_without_polars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            args = _args(tmp)
            output_dir = Path(args.local_output_dir)
            output_dir.mkdir(parents=True)
            (output_dir / "flattened.csv").write_text(
                "pmc_id,doi,title,journal,publication_date,source,total_matches\n"
                "PMC1,10.1/example,Example paper,Example Journal,2025-01-02,pmc,3\n",
                encoding="utf-8",
            )
            with patch.object(
                query_literature,
                "resolve_pixi_executable",
                return_value="/usr/bin/pixi",
            ), patch.object(query_literature.subprocess, "run") as run:
                run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
                response = query_literature.execute_local_scan(args)

        self.assertEqual(response["papers"][0]["pmc_id"], "PMC1")
        self.assertEqual(response["papers"][0]["year"], 2025)
        self.assertEqual(response["paper_source_artifact"], "flattened_csv")
        self.assertEqual(response["corpus_revision"], "pmc-fixture-2026-07")

    def test_local_scan_falls_back_to_processed_parquet(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            args = _args(tmp)
            output_dir = Path(args.local_output_dir)
            output_dir.mkdir(parents=True)
            (output_dir / "processed.parquet").write_bytes(b"fixture parquet sentinel")

            class Frame:
                def to_dicts(self):
                    return [{"pmc_id": "PMC2", "doi": "10.1/processed", "title": "Processed paper", "journal": "Fixture", "publication_date": "2024-03-04", "source": "pmc", "total_matches": 2}]

            fake_polars = SimpleNamespace(read_parquet=lambda _path, *, n_rows: Frame())
            with patch.dict(sys.modules, {"polars": fake_polars}), patch.object(query_literature, "resolve_pixi_executable", return_value="/usr/bin/pixi"), patch.object(query_literature.subprocess, "run") as run:
                run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
                response = query_literature.execute_local_scan(args)

        self.assertEqual(response["papers"][0]["pmc_id"], "PMC2")
        self.assertEqual(response["paper_source_artifact"], "processed_parquet")
        self.assertEqual(response["corpus_revision"], "pmc-fixture-2026-07")

    def test_local_scan_enforces_subprocess_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(Path(tmp_name), timeout=7)
            with patch.object(
                query_literature,
                "resolve_pixi_executable",
                return_value="/usr/bin/pixi",
            ), patch.object(
                query_literature.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired(["pixi"], 7),
            ):
                with self.assertRaisesRegex(SystemExit, "timed out after 7 seconds"):
                    query_literature.execute_local_scan(args)

    def test_local_scan_resolves_paths_before_changing_cwd(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(
                Path(tmp_name),
                queries_file="tasks/example-query.json",
                local_output_dir="tasks/local-output",
            )
            with patch.object(
                query_literature,
                "load_queries_file",
                return_value={"anchor": [["mirusvirus"]]},
            ):
                with patch.object(
                    query_literature,
                    "resolve_pixi_executable",
                    return_value="/usr/bin/pixi",
                ), patch.object(query_literature.subprocess, "run") as run:
                    run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
                    query_literature.execute_local_scan(args)

        command = run.call_args.args[0]
        self.assertIn(str((REPO_ROOT / "tasks/example-query.json").resolve()), command)
        self.assertIn(str((REPO_ROOT / "tasks/local-output").resolve()), command)
        self.assertEqual(run.call_args.kwargs["cwd"], Path(args.local_repo_dir).resolve())

    def test_local_scan_can_use_corpus_env_var(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(
                Path(tmp_name),
                corpus="biorxiv",
                local_parquet_pattern=None,
            )
            with patch.dict(
                query_literature.os.environ,
                {"DOVMED_BIORXIV_PARQUET": "/data/biorxiv/*.parquet"},
                clear=True,
            ):
                with patch.object(
                    query_literature,
                    "resolve_pixi_executable",
                    return_value="/usr/bin/pixi",
                ), patch.object(query_literature.subprocess, "run") as run:
                    run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
                    response = query_literature.execute_local_scan(args)

        self.assertEqual(response["parquet_pattern"], "/data/biorxiv/*.parquet")

    def test_local_scan_reports_missing_parquet_pattern(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(Path(tmp_name), local_parquet_pattern=None)
            with patch.dict(query_literature.os.environ, {}, clear=True):
                with self.assertRaisesRegex(SystemExit, "DOVMED_PMC_PARQUET"):
                    query_literature.execute_local_scan(args)

    def test_pmc_year_band_discovery_uses_sync_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(Path(tmp_name), year_bands=["2024_plus"])
            payload = {"corpus": "pmc", "mode": "discovery"}

        self.assertFalse(
            query_literature.should_use_async_jobs(
                args,
                "/api/scan_literature_advanced",
                payload,
            )
        )

    def test_non_pmc_discovery_keeps_async_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(Path(tmp_name), corpus="biorxiv", year_bands=None)
            payload = {"corpus": "biorxiv", "mode": "discovery"}

        self.assertTrue(
            query_literature.should_use_async_jobs(
                args,
                "/api/scan_literature_advanced",
                payload,
            )
        )

    def test_pmc_year_band_discovery_skips_details_unless_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_name:
            args = _args(Path(tmp_name), year_bands=["2024_plus"])
            payload = {
                "corpus": "pmc",
                "mode": "discovery",
                "primary_queries": {"anchor": [["mirusvirus"]]},
            }
            result = {"papers": [{"pmc_id": "PMC10827195"}]}

        self.assertFalse(
            query_literature.should_run_details_rerank(
                args,
                "/api/scan_literature_advanced",
                payload,
                result,
            )
        )
        args.force_details_rerank = True
        self.assertTrue(
            query_literature.should_run_details_rerank(
                args,
                "/api/scan_literature_advanced",
                payload,
                result,
            )
        )

    def test_crossref_email_comes_only_from_the_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_dir = Path(tmp) / ".config" / "polars-dovmed"
            env_dir.mkdir(parents=True)
            (env_dir / ".env").write_text("CROSSREF_EMAIL=from-file@example.org\n", encoding="utf-8")
            environ = {"HOME": tmp, "CROSSREF_EMAIL": "from-env@example.org"}
            with patch.dict("os.environ", environ), patch.object(
                sys, "argv", ["query_literature.py", "--queries-file", "q.json"]
            ):
                self.assertEqual(query_literature.parse_args().crossref_email, "")
            with patch.dict("os.environ", environ), patch.object(
                sys,
                "argv",
                ["query_literature.py", "--queries-file", "q.json", "--crossref-email", "flag@example.org"],
            ):
                self.assertEqual(query_literature.parse_args().crossref_email, "flag@example.org")

    def test_crossref_metadata_enrichment_fills_missing_fields(self) -> None:
        papers = [
            {
                "title": "Example environmental genomics paper",
                "doi": None,
                "year": None,
                "journal": None,
            }
        ]
        item = {
            "DOI": "10.1234/example",
            "title": ["Example environmental genomics paper"],
            "container-title": ["Journal of Examples"],
            "issued": {"date-parts": [[2025, 1, 2]]},
        }

        with patch.object(
            query_literature,
            "best_crossref_match",
            return_value=(item, 0.99),
        ) as lookup:
            enriched, metadata = query_literature.enrich_compact_with_crossref(
                papers,
                limit=1,
                email="test@example.org",
            )

        self.assertEqual(enriched[0]["doi"], "10.1234/example")
        self.assertEqual(enriched[0]["doi_source"], "crossref")
        self.assertEqual(enriched[0]["year"], 2025)
        self.assertEqual(enriched[0]["journal"], "Journal of Examples")
        self.assertEqual(metadata["lookups"], 1)
        self.assertEqual(metadata["matches"], 1)
        lookup.assert_called_once_with(
            "Example environmental genomics paper",
            email="test@example.org",
        )

    def test_crossref_metadata_enrichment_respects_limit(self) -> None:
        papers = [
            {"title": "Paper one", "doi": None, "year": None, "journal": None},
            {"title": "Paper two", "doi": None, "year": None, "journal": None},
        ]

        with patch.object(
            query_literature,
            "best_crossref_match",
            return_value=(None, 0.0),
        ) as lookup:
            _enriched, metadata = query_literature.enrich_compact_with_crossref(
                papers,
                limit=1,
            )

        self.assertEqual(metadata["lookups"], 1)
        lookup.assert_called_once()

    def test_analyze_paper_keeps_its_scores_when_it_reuses_the_context_analysis(
        self,
    ) -> None:
        paper = {
            "title": "Mirusvirus host range",
            "abstract_text": "Mirusvirus infection of protists.",
            "full_text": "The host range of mirusvirus was tested in detail.",
        }
        queries = {
            "anchor_entity": [["mirusvirus"]],
            "host_relation": [["host range"], ["infection"]],
            "disqualifying_terms": [["plant"]],
        }
        analysis = query_literature.analyze_paper_against_queries(paper, queries)
        self.assertEqual(
            analysis,
            {
                "matched_group_counts": {"anchor_entity": 1, "host_relation": 2},
                "matched_group_scores": {"anchor_entity": 1.8, "host_relation": 4.2},
                "matched_concepts": ["anchor_entity", "host_relation"],
                "concept_coverage": 2,
                "support_concept_coverage": 1,
                "support_specificity_score": 4.2,
                "specific_support_group_hits": 1,
                "title_support_hits": 1,
                "abstract_support_hits": 1,
                "full_text_support_hits": 1,
                "total_group_matches": 3,
            },
        )

    def test_requests_over_twenty_need_no_pacing_state(self) -> None:
        """Keyed calls proceed without sleeps or cache writes."""
        with (
            patch.object(
                query_literature.Path,
                "mkdir",
                side_effect=AssertionError("cache write"),
            ),
            patch.object(query_literature.time, "sleep") as sleep,
            patch.object(
                query_literature.urllib.request,
                "urlopen",
                side_effect=[io.BytesIO(b"{}") for _ in range(50)],
            ) as urlopen,
        ):
            for _ in range(50):
                self.assertEqual(
                    query_literature.request_json(
                        "https://api.example.org", "/api/usage", "secret", timeout=5
                    ),
                    {},
                )
        self.assertEqual(urlopen.call_count, 50)
        sleep.assert_not_called()

    def test_request_json_retries_503_then_returns_payload(self) -> None:
        error = query_literature.urllib.error.HTTPError(
            "https://api.example.org/api/jobs", 503, "Async job queue is full", {}, None
        )
        stderr = io.StringIO()
        with (
            patch.object(
                query_literature.urllib.request,
                "urlopen",
                side_effect=[error, io.BytesIO(b'{"job_id": "example"}')],
            ) as urlopen,
            patch.object(query_literature.time, "sleep") as sleep,
            contextlib.redirect_stderr(stderr),
        ):
            payload = query_literature.request_json(
                "https://api.example.org",
                "/api/jobs",
                "secret",
                timeout=5,
                method="POST",
                payload={"query": "mirusvirus"},
            )
        self.assertEqual(payload, {"job_id": "example"})
        sleep.assert_called_once_with(2)
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(urlopen.call_args_list[0], urlopen.call_args_list[1])
        request = urlopen.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(json.loads(request.data), {"query": "mirusvirus"})
        self.assertEqual(len(stderr.getvalue().splitlines()), 1)
        self.assertIn("503", stderr.getvalue())
        self.assertIn("2s", stderr.getvalue())
        self.assertIn("1/5", stderr.getvalue())

    def test_request_json_honors_numeric_retry_after_with_a_cap(self) -> None:
        for retry_after, expected_wait in (("7", 7), ("120", 60)):
            with self.subTest(retry_after=retry_after):
                error = query_literature.urllib.error.HTTPError(
                    "https://api.example.org/api/usage",
                    503,
                    "busy",
                    {"Retry-After": retry_after},
                    None,
                )
                with (
                    patch.object(
                        query_literature.urllib.request,
                        "urlopen",
                        side_effect=[error, io.BytesIO(b"{}")],
                    ),
                    patch.object(query_literature.time, "sleep") as sleep,
                ):
                    query_literature.request_json(
                        "https://api.example.org", "/api/usage", "secret", timeout=5
                    )
                sleep.assert_called_once_with(expected_wait)

    def test_request_json_stops_after_five_503_retries(self) -> None:
        errors = [
            query_literature.urllib.error.HTTPError(
                "https://api.example.org/api/usage", 503, f"busy {attempt}", {}, None
            )
            for attempt in range(6)
        ]
        stderr = io.StringIO()
        with (
            patch.object(
                query_literature.urllib.request, "urlopen", side_effect=errors
            ) as urlopen,
            patch.object(query_literature.time, "sleep") as sleep,
            contextlib.redirect_stderr(stderr),
            self.assertRaises(query_literature.urllib.error.HTTPError) as raised,
        ):
            query_literature.request_json(
                "https://api.example.org", "/api/usage", "secret", timeout=5
            )
        self.assertIs(raised.exception, errors[-1])
        self.assertEqual(urlopen.call_count, 6)
        self.assertEqual(
            sleep.call_args_list, [call(2), call(4), call(8), call(16), call(30)]
        )
        self.assertEqual(len(stderr.getvalue().splitlines()), 5)
        self.assertIn("5/5", stderr.getvalue())

    def test_request_json_does_not_retry_500(self) -> None:
        error = query_literature.urllib.error.HTTPError(
            "https://api.example.org/api/usage", 500, "server error", {}, None
        )
        with (
            patch.object(
                query_literature.urllib.request, "urlopen", side_effect=error
            ) as urlopen,
            patch.object(query_literature.time, "sleep") as sleep,
            self.assertRaises(query_literature.urllib.error.HTTPError) as raised,
        ):
            query_literature.request_json(
                "https://api.example.org", "/api/usage", "secret", timeout=5
            )
        self.assertIs(raised.exception, error)
        urlopen.assert_called_once()
        sleep.assert_not_called()

    def test_keyed_job_retries_and_polls_need_no_pacing_state(self) -> None:
        """Keep capacity backoff and job polling without a quota cache."""
        error = query_literature.urllib.error.HTTPError(
            "https://api.example.org/api/jobs", 503, "busy", {}, None
        )
        with (
            patch.object(
                query_literature.Path,
                "mkdir",
                side_effect=AssertionError("cache write"),
            ),
            patch.object(
                query_literature.urllib.request,
                "urlopen",
                side_effect=[
                    error,
                    io.BytesIO(b'{"job_id": "example"}'),
                    io.BytesIO(b'{"status": "running", "poll_after_sec": 3}'),
                    io.BytesIO(b'{"status": "succeeded", "result": {"papers": []}}'),
                ],
            ) as urlopen,
            patch.object(query_literature.time, "sleep") as sleep,
        ):
            payload = query_literature.run_async_job(
                "https://api.example.org",
                "/api/search_literature",
                "secret",
                {"query": "mirusvirus"},
                poll_timeout=75,
                poll_interval=1,
            )
        self.assertEqual(payload, {"papers": []})
        self.assertEqual(urlopen.call_count, 4)
        self.assertEqual(sleep.call_args_list, [call(2), call(3)])
        self.assertEqual(
            urlopen.call_args.args[0].full_url,
            "https://api.example.org/api/jobs/example/result",
        )

    def test_corpus_both_is_rejected_with_a_clear_message(self) -> None:
        stderr = io.StringIO()
        with (
            patch.object(
                sys,
                "argv",
                ["query_literature.py", "--queries-file", "q.json", "--corpus", "both"],
            ),
            contextlib.redirect_stderr(stderr),
            self.assertRaises(SystemExit) as raised,
        ):
            query_literature.parse_args()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("separate calls", stderr.getvalue())

    def test_no_code_path_names_a_missing_endpoint(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        self.assertNotIn("discover_literature", source)

    def test_the_smoke_query_uses_bare_words_as_the_skill_requires(self) -> None:
        fixture = MODULE_PATH.parents[1] / "fixtures" / "smoke_query.json"
        concepts = json.loads(fixture.read_text(encoding="utf-8"))
        terms = [t for groups in concepts.values() for group in groups for t in group]
        self.assertTrue(terms)
        for term in terms:
            self.assertRegex(term, r"^[A-Za-z0-9][A-Za-z0-9 -]*$")

    def test_the_recipes_do_not_pass_the_legacy_sync_flag(self) -> None:
        skill_dir = MODULE_PATH.parents[1]
        for name in ("SKILL.md", "references/commands.md"):
            text = (skill_dir / name).read_text(encoding="utf-8")
            self.assertNotIn("--sync", text, name)


if __name__ == "__main__":
    unittest.main()
