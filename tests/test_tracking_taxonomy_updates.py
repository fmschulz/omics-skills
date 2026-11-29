from __future__ import annotations

import csv
import fcntl
import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = REPO_ROOT / "skills" / "tracking-taxonomy-updates"
CONVERTER = SKILL_ROOT / "scripts" / "quickclade_to_routing.py"
FIXTURE = SKILL_ROOT / "fixtures" / "quickclade-machine.tsv"

BBTOOLS_4005_HEADER = (
    "#QueryName\tQ_GC\tQ_Bases\tQ_Contigs\tRefName\tR_TaxID\tR_GC\tR_Bases\t"
    "R_Contigs\tR_Level\tGCdif\tSTRdif\tHHdif\tCAGAdif\tk3dif\tk4dif\tk5dif\t"
    "ssuID\tlineage\tConfLevel\tConfidence"
)


def qc_row(
    name: str, bases: int, contigs: int, k3dif: float, lineage: str, conf: str = "d:100"
) -> str:
    return (
        f"{name}\t0.5\t{bases}\t{contigs}\tRef\t1\t0.5\t100000\t1\tspecies\t"
        f"0.01\t0.01\t0.01\t0.01\t{k3dif}\t0.05\t0.08\t0\t{lineage}\torder:95\t{conf}"
    )


def load_converter():
    spec = importlib.util.spec_from_file_location("quickclade_to_routing", CONVERTER)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TrackingTaxonomyUpdatesTests(unittest.TestCase):
    def test_route_sends_each_domain_to_its_tool(self) -> None:
        route = load_converter().route
        cases = {
            "Bacteriophage": ("prokaryotic_virus", "vcontact3"),
            "Bacterial virus": ("prokaryotic_virus", "vcontact3"),
            "Bacteria": ("prokaryote", "gtdbtk"),
            "Archaea": ("prokaryote", "gtdbtk"),
            "Nucleocytoviricota": ("giant_virus", "gvclass"),
            "Mirusviricota": ("giant_virus", "gvclass"),
            "Preplasmiviricota": ("giant_virus", "gvclass"),
            "Eukaryota": ("eukaryote", "eukcc"),
            "Mixed": ("manual_review", ""),
        }
        for domain, expected in cases.items():
            with self.subTest(domain=domain):
                self.assertEqual(route(domain)[:2], expected)

    def run_converter(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["uv", "run", "--script", str(CONVERTER), *args],
            cwd=REPO_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )

    def read_routing(self, path: Path) -> list[dict[str, str]]:
        with path.open(encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle, delimiter="\t"))

    def test_real_quickclade_fixture_filters_short_puc19(self) -> None:
        """pUC19 (2686 bp) is filtered as short despite Confidence d:99.3."""
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "domain_routing.tsv"
            result = self.run_converter(
                str(FIXTURE), "--sample-id", "sample-1", "--output", str(output)
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = self.read_routing(output)
        self.assertEqual(
            [row["contig_id"] for row in rows],
            ["NC_001422.1", "NC_001416.1", "L09137.2", "NC_001807.4"],
        )
        self.assertEqual(
            [row["quickclade_filter"] for row in rows],
            ["pass", "pass", "short", "pass"],
        )
        self.assertEqual(
            [row["route"] for row in rows],
            ["prokaryotic_virus", "prokaryotic_virus", "manual_review", "eukaryote"],
        )
        self.assertEqual(
            [row["downstream_tool"] for row in rows],
            ["vcontact3", "vcontact3", "", "eukcc"],
        )

    def test_bbtools_4005_21_columns_d_prefix_and_mirusviricota(self) -> None:
        lines = [
            BBTOOLS_4005_HEADER,
            qc_row("c_bac", 12000, 1, 0.02, "d__Bacteria;p__Pseudomonadota"),
            qc_row("c_gv", 50000, 1, 0.03, "d__Viruses;p__Mirusviricota"),
            qc_row("c_dist", 8000, 1, 0.09, "d__Bacteria"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            qc_path = Path(tmp) / "qc4005.tsv"
            qc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            output = Path(tmp) / "domain_routing.tsv"
            result = self.run_converter(
                str(qc_path), "--sample-id", "S40", "--output", str(output)
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = self.read_routing(output)
        self.assertEqual(
            [r["route"] for r in rows], ["prokaryote", "giant_virus", "manual_review"]
        )
        self.assertEqual(
            [r["downstream_tool"] for r in rows], ["gtdbtk", "gvclass", ""]
        )
        self.assertEqual(
            [r["quickclade_filter"] for r in rows], ["pass", "pass", "distant"]
        )

    def test_tiara_and_genomad_merge_confirm_rescue_and_flag_conflicts(self) -> None:
        lines = [
            BBTOOLS_4005_HEADER,
            qc_row("c_euk_rescue", 5000, 1, 0.08, "d__Bacteria"),
            qc_row("c_conflict", 10000, 1, 0.02, "d__Bacteria"),
            qc_row("c_provirus", 40000, 1, 0.02, "d__Bacteria"),
            qc_row("c_gv", 35000, 1, 0.09, "d__Eukaryota"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            qc_path = Path(tmp) / "qc.tsv"
            qc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            tiara_path = Path(tmp) / "tiara.tsv"
            tiara_path.write_text(
                "sequence_id\tclass_fst_stage\tclass_snd_stage\n"
                "c_euk_rescue\teukarya\tn/a\n"
                "c_conflict\teukarya\tn/a\n"
                "c_provirus\tbacteria\tn/a\n",
                encoding="utf-8",
            )
            genomad_path = Path(tmp) / "virus_summary.tsv"
            genomad_path.write_text(
                "seq_name\ttopology\ttaxonomy\n"
                "c_provirus|provirus_1_12000\tProvirus\tViruses;Uroviricota\n"
                "c_gv\tNo terminal repeats\tViruses;Nucleocytoviricota;Megaviricetes\n",
                encoding="utf-8",
            )
            output = Path(tmp) / "domain_routing.tsv"
            result = self.run_converter(
                str(qc_path),
                "--tiara",
                str(tiara_path),
                "--genomad",
                str(genomad_path),
                "--sample-id",
                "S_MERGE",
                "--output",
                str(output),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            rows = {r["contig_id"]: r for r in self.read_routing(output)}

        self.assertEqual(rows["c_euk_rescue"]["route"], "eukaryote")
        self.assertEqual(rows["c_euk_rescue"]["downstream_tool"], "eukcc")
        self.assertEqual(rows["c_euk_rescue"]["evidence_sources"], "tiara")
        self.assertEqual(rows["c_conflict"]["route"], "manual_review")
        self.assertEqual(rows["c_conflict"]["review_flag"], "true")
        self.assertIn("conflict", rows["c_conflict"]["notes"])
        self.assertEqual(rows["c_provirus"]["route"], "prokaryote")
        self.assertIn("provirus_excise_for_viromics", rows["c_provirus"]["notes"])
        self.assertEqual(rows["c_gv"]["route"], "giant_virus")
        self.assertEqual(rows["c_gv"]["downstream_tool"], "gvclass")

    def test_genomad_provirus_or_viral_hit_never_clears_existing_conflict(self) -> None:
        lines = [
            BBTOOLS_4005_HEADER,
            qc_row("c_conflict_prov", 20000, 1, 0.02, "d__Bacteria"),
            qc_row("c_conflict_vir", 20000, 1, 0.02, "d__Bacteria"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            qc_path = Path(tmp) / "qc.tsv"
            qc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            tiara_path = Path(tmp) / "tiara.tsv"
            tiara_path.write_text(
                "sequence_id\tclass_fst_stage\tclass_snd_stage\n"
                "c_conflict_prov\teukarya\tn/a\n"
                "c_conflict_vir\teukarya\tn/a\n",
                encoding="utf-8",
            )
            genomad_path = Path(tmp) / "virus_summary.tsv"
            genomad_path.write_text(
                "seq_name\ttopology\ttaxonomy\n"
                "c_conflict_prov|provirus_1_8000\tProvirus\tViruses;Uroviricota\n"
                "c_conflict_vir\tNo terminal repeats\tViruses;Uroviricota\n",
                encoding="utf-8",
            )
            output = Path(tmp) / "domain_routing.tsv"
            res = self.run_converter(
                str(qc_path),
                "--tiara",
                str(tiara_path),
                "--genomad",
                str(genomad_path),
                "--sample-id",
                "S_CONFLICT",
                "--output",
                str(output),
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            rows = {r["contig_id"]: r for r in self.read_routing(output)}

        for cid in ("c_conflict_prov", "c_conflict_vir"):
            self.assertEqual(rows[cid]["route"], "manual_review")
            self.assertEqual(rows[cid]["review_flag"], "true")
            self.assertIn("conflict:", rows[cid]["notes"])
        self.assertIn("provirus_excise_for_viromics", rows["c_conflict_prov"]["notes"])

    def test_per_bin_allows_multiple_contigs_and_skips_k3dif_cutoff(self) -> None:
        lines = [BBTOOLS_4005_HEADER, qc_row("bin_1", 2500000, 42, 0.08, "d__Bacteria")]
        with tempfile.TemporaryDirectory() as tmp:
            qc_path = Path(tmp) / "bins.tsv"
            qc_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out_fail = Path(tmp) / "fail.tsv"
            res_fail = self.run_converter(
                str(qc_path), "--sample-id", "S1", "--output", str(out_fail)
            )
            self.assertEqual(res_fail.returncode, 1)
            out_ok = Path(tmp) / "bins_routing.tsv"
            res = self.run_converter(
                str(qc_path), "--per-bin", "--sample-id", "S1", "--output", str(out_ok)
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            row = self.read_routing(out_ok)[0]
        self.assertEqual(row["quickclade_filter"], "pass")
        self.assertEqual(row["route"], "prokaryote")

    def test_domain_comes_from_the_lineage(self) -> None:
        domain_of = load_converter().domain_of
        self.assertEqual(domain_of("sk__Archaea;k__Thermoproteati"), "Archaea")
        self.assertEqual(domain_of("d__Bacteria;p__Bacillota"), "Bacteria")
        self.assertEqual(
            domain_of("sk__Viruses;p__Nucleocytoviricota;c__Megaviricetes"),
            "Nucleocytoviricota",
        )
        self.assertEqual(domain_of("k__Metazoa"), "")

    def test_append_adds_a_second_sample_and_refuses_duplicates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "domain_routing.tsv"
            first = ("--output", str(output))
            self.assertEqual(
                self.run_converter(
                    str(FIXTURE), "--sample-id", "S1", *first
                ).returncode,
                0,
            )
            plain = self.run_converter(str(FIXTURE), "--sample-id", "S2", *first)
            self.assertEqual(plain.returncode, 1)
            self.assertIn("refusing to overwrite", plain.stderr)

            appended = self.run_converter(
                str(FIXTURE), "--sample-id", "S2", "--append", *first
            )
            self.assertEqual(appended.returncode, 0, appended.stderr)
            rows = self.read_routing(output)
            self.assertEqual(len(rows), 8)
            self.assertEqual(
                [row["sample_id"] for row in rows], ["S1"] * 4 + ["S2"] * 4
            )
            again = self.run_converter(
                str(FIXTURE), "--sample-id", "S2", "--append", *first
            )
            self.assertEqual(again.returncode, 1)
            self.assertIn("NC_001422.1", again.stderr)

    def test_conversion_waits_for_the_output_lock_and_replaces_atomically(self) -> None:
        converter = load_converter()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "domain_routing.tsv"
            lock_path = output.with_name(output.name + ".lock")
            lock_path.touch()
            finished = threading.Event()

            def run_job() -> None:
                with patch.object(
                    Path, "replace", autospec=True, wraps=Path.replace
                ) as rep:
                    converter.convert(FIXTURE, output, "S1")
                self.assertEqual(rep.call_args.args[1], output)
                finished.set()

            worker = threading.Thread(target=run_job)
            with lock_path.open("a+") as lock:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
                worker.start()
                self.assertFalse(finished.wait(0.5), "converted without the lock")
                self.assertFalse(output.exists())
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            worker.join(timeout=30)
            self.assertTrue(finished.is_set())

    def test_concurrent_appends_of_one_sample_add_it_once(self) -> None:
        converter = load_converter()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "domain_routing.tsv"
            converter.convert(FIXTURE, output, "S0")
            outcomes: list[str] = []

            def append() -> None:
                try:
                    opts = converter.ConvertOptions(append=True)
                    converter.convert(FIXTURE, output, "S1", options=opts)
                    outcomes.append("added")
                except ValueError:
                    outcomes.append("refused")

            workers = [threading.Thread(target=append) for _ in range(6)]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=30)
            rows = self.read_routing(output)
        self.assertEqual(sorted(outcomes), ["added"] + ["refused"] * 5)
        self.assertEqual(len(rows), 8)

    def test_invalid_thresholds_and_missing_columns_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.tsv"
            for bad in ("-1", "1.5", "nan"):
                res = self.run_converter(
                    str(FIXTURE),
                    "--sample-id",
                    "S1",
                    f"--max-k3dif={bad}",
                    "--output",
                    str(out),
                )
                self.assertEqual(res.returncode, 1)
                self.assertIn("--max-k3dif", res.stderr)
            guess = Path(tmp) / "guess.tsv"
            guess.write_text(
                "query\tcontig\tdomain\nbin_1\tc1\tBacteria\n", encoding="utf-8"
            )
            res = self.run_converter(
                str(guess), "--sample-id", "S1", "--output", str(out)
            )
            self.assertEqual(res.returncode, 1)
            self.assertIn("#QueryName", res.stderr)

    def run_template(self, root: Path, tool: str, **extra: str) -> list[str]:
        fake_bin = root / "bin"
        fake_bin.mkdir()
        pixi = fake_bin / "pixi"
        pixi.write_text(
            '#!/usr/bin/env bash\nprintf "%s\\n" "$@" >> "$TAXONOMY_OUTPUT/pixi.txt"\n',
            encoding="utf-8",
        )
        pixi.chmod(0o755)
        (root / "bins").mkdir()
        env = (
            os.environ
            | {
                "PATH": f"{fake_bin}:{os.environ['PATH']}",
                "TAXONOMY_TOOL": tool,
                "TAXONOMY_INPUT": str(root / "bins"),
                "TAXONOMY_OUTPUT": str(root / "out"),
            }
            | extra
        )
        result = subprocess.run(
            ["bash", str(SKILL_ROOT / "templates" / "taxonomy-tool.sbatch")],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return (root / "out" / "pixi.txt").read_text(encoding="utf-8").split()

    def test_eukcc_job_runs_through_pixi_and_passes_the_bin_suffix(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            args = self.run_template(
                Path(tmp), "eukcc", EUKCC2_DB=f"{tmp}/db", EUKCC_SUFFIX=".fna"
            )
        self.assertEqual(args[:3], ["run", "--frozen", "eukcc"])
        self.assertEqual(args[args.index("--suffix") + 1], ".fna")

    def test_every_tool_runs_through_pixi(self) -> None:
        extra = {
            "gtdbtk": {"GTDBTK_DATA_PATH": "/db"},
            "vcontact3": {"VCONTACT3_DB": "/db"},
            "gvclass": {},
        }
        for tool, env in extra.items():
            with self.subTest(tool=tool), tempfile.TemporaryDirectory() as tmp:
                args = self.run_template(Path(tmp), tool, **env)
                self.assertEqual(args[:2], ["run", "--frozen"])
                self.assertIn(tool, args)

    def test_template_sets_log_paths(self) -> None:
        template = SKILL_ROOT / "templates" / "taxonomy-tool.sbatch"
        directives = [
            line
            for line in template.read_text(encoding="utf-8").splitlines()
            if line.startswith("#SBATCH")
        ]
        self.assertIn("#SBATCH --output=logs/taxonomy-%j.out", directives)
        self.assertIn("#SBATCH --error=logs/taxonomy-%j.err", directives)


if __name__ == "__main__":
    unittest.main()
