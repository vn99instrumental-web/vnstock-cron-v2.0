import json
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
N8N_EXPORT = ROOT / "n8n" / "shared-raw-ssi-fhsc-schedule.json"
DISPATCHER = ROOT / ".github" / "workflows" / "unified_raw_gen6_ssi.yml"
GEN6 = ROOT / ".github" / "workflows" / "gen6_e2e_production.yml"
SSI = ROOT / ".github" / "workflows" / "ssi_e2e_production.yml"
LEGACY_DISPATCHER = ROOT / ".github" / "workflows" / "shared_raw_ssi_fhsc.yml"
WORKFLOW_ARCHIVE = ROOT / ".github" / "workflows-archive"
# ADR-053: v2/v4 ledgers, their dashboard release and the first shared raw store.
# Nothing wrote them after 01/12/2026; they live in Git history only.
RETIRED_FOLDERS = (
    "output/history/performance", "output/history/predictions", "output/history/v2f_",
    "output/serving/current", "output/serving/latest.json", "output/shared-raw",
)
# ADR-056: the only screen left on main; two live n8n flows (Zalo) read it there.
ZALO_SCREEN = "output/serving/ssi/current/today/ssi-v4.17-independent.json"


class N8nScheduleContractTests(unittest.TestCase):
    def test_live_legacy_fanout_attempts_ssi_when_gen6_dispatch_fails(self):
        workflow = LEGACY_DISPATCHER.read_text(encoding="utf-8")
        shell = textwrap.dedent(workflow.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            calls = root / "calls.txt"
            stub = root / "gh"
            stub.write_text(
                '#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS"\n'
                'case "$*" in *gen6_e2e_production.yml*) exit 1;; esac\n',
                encoding="utf-8",
            )
            stub.chmod(0o755)
            env = {
                **os.environ,
                "PATH": f"{root}{os.pathsep}{os.environ['PATH']}",
                "CALLS": str(calls),
                "GITHUB_REPOSITORY": "owner/repo",
                "ENGINE": "both",
                "CADENCE": "intraday",
                "RAW_RELEASE_ID": "20261211T042637Z-3780f891",
            }
            result = subprocess.run(["bash", "-e", "-c", shell], env=env,
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1)
            dispatched = calls.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(dispatched), 2)
            self.assertIn("ssi_e2e_production.yml", dispatched[0])
            self.assertIn("raw_release_id=20261211T042637Z-3780f891", dispatched[0])
            self.assertIn("gen6_e2e_production.yml", dispatched[1])

    def test_cadences_dispatch_only_canonical_orchestrator(self):
        value = json.loads(N8N_EXPORT.read_text(encoding="utf-8"))
        self.assertFalse(value["active"])
        self.assertEqual(value["settings"]["timezone"], "Asia/Ho_Chi_Minh")
        nodes = {node["name"]: node for node in value["nodes"]}
        expected = {
            "Intraday ICT weekdays": [
                "25 9 * * 1-5", "25 10 * * 1-5", "25 11 * * 1-5",
                "25 13 * * 1-5", "25 14 * * 1-5",
            ],
            "Daily ICT weekdays": ["30 18 * * 1-5", "30 23 * * 1-5"],
            "Weekly ICT Sunday": ["15 7 * * 0"],
            "Trade tape ICT weekdays": ["5 9 * * 1-5"],
        }
        for name, expressions in expected.items():
            actual = [item["expression"] for item in nodes[name]["parameters"]["rule"]["interval"]]
            self.assertEqual(actual, expressions)
        for cadence in ("intraday", "daily", "weekly"):
            params = nodes[f"Dispatch unified {cadence}"]["parameters"]
            self.assertEqual(params["method"], "POST")
            self.assertTrue(params["url"].endswith("/unified_raw_gen6_ssi.yml/dispatches"))
            self.assertEqual(json.loads(params["body"]), {
                "ref": "main", "inputs": {"cadence": cadence, "engine": "both"},
            })
            self.assertEqual(params["authentication"], "predefinedCredentialType")
            self.assertEqual(params["nodeCredentialType"], "githubApi")
            self.assertNotIn("token", json.dumps(params).lower())

    def test_trade_tape_trigger_dispatches_shadow_collector_only(self):
        value = json.loads(N8N_EXPORT.read_text(encoding="utf-8"))
        nodes = {node["name"]: node for node in value["nodes"]}
        self.assertEqual(len(value["nodes"]), 10)
        self.assertEqual(
            value["connections"]["Trade tape ICT weekdays"]["main"][0][0]["node"],
            "Dispatch SSI trade tape",
        )
        params = nodes["Dispatch SSI trade tape"]["parameters"]
        self.assertEqual(params["method"], "POST")
        self.assertTrue(params["url"].endswith("/ssi_trade_tape.yml/dispatches"))
        self.assertEqual(json.loads(params["body"]), {
            "ref": "main",
            "inputs": {
                "stop_at_ict": "14:50", "max_minutes": "345",
                "persist": "true", "store_ticks": "true",
            },
        })
        self.assertEqual(params["authentication"], "predefinedCredentialType")
        self.assertEqual(params["nodeCredentialType"], "githubApi")
        self.assertNotIn("token", json.dumps(params).lower())
        # The collector stays dispatch-only: n8n remains the single schedule owner.
        tape = (ROOT / ".github" / "workflows" / "ssi_trade_tape.yml").read_text(encoding="utf-8")
        self.assertNotIn("\n  schedule:", tape)
        self.assertIn("group: ssi-trade-tape", tape)

    def test_data_check_trigger_starts_the_read_only_check_and_nothing_else(self):
        """ADR-070. Its times are tied to the runs in test_ssi_data_check.py."""
        value = json.loads(N8N_EXPORT.read_text(encoding="utf-8"))
        nodes = {node["name"]: node for node in value["nodes"]}
        self.assertEqual(value["connections"]["Data check ICT"]["main"],
                         [[{"node": "Dispatch SSI data check", "type": "main", "index": 0}]])
        node = nodes["Dispatch SSI data check"]
        params = node["parameters"]
        self.assertEqual(params["method"], "POST")
        self.assertTrue(params["url"].endswith("/ssi_data_check.yml/dispatches"))
        self.assertEqual(json.loads(params["body"]), {"ref": "main", "inputs": {}})
        self.assertEqual(params["headerParameters"], nodes["Dispatch unified daily"]["parameters"]["headerParameters"])
        self.assertEqual(params["authentication"], "predefinedCredentialType")
        self.assertEqual(params["nodeCredentialType"], "githubApi")
        self.assertNotIn("token", json.dumps(params).lower())
        # Asking twice is harmless: the check reads, and calls the owner once per gap.
        self.assertEqual((node["retryOnFail"], node["maxTries"]), (True, 3))

    def test_orchestrator_runs_gen6_on_ssi_observation_without_gating_ssi(self):
        text = DISPATCHER.read_text(encoding="utf-8")
        self.assertIn("name: Dispatch independent Gen 6 and SSI", text)
        self.assertIn("options: [both, gen6, ssi]", text)
        self.assertIn("  ssi:\n    if: inputs.engine == 'both' || inputs.engine == 'ssi'", text)
        # ADR-018: Gen 6 runs after SSI whatever SSI's outcome; SSI has no needs.
        self.assertIn("    needs: ssi\n    if: always() && (inputs.engine == 'both' || inputs.engine == 'gen6')", text)
        self.assertEqual(text.count("needs:"), 1)
        self.assertLess(text.index("  ssi:\n"), text.index("  gen6:\n"))
        self.assertIn("gh workflow run gen6_e2e_production.yml", text)
        self.assertIn("gh workflow run ssi_e2e_production.yml", text)
        self.assertIn("actions: write", text)
        self.assertIn("-n ssi-raw-release", text)
        self.assertIn("SHARED_RAW_RELEASE_ID: ${{ needs.ssi.outputs.raw_release_id || inputs.raw_release_id }}", text)
        self.assertIn('args+=(-f "raw_release_id=$SHARED_RAW_RELEASE_ID")', text)
        self.assertIn('args+=(-f "raw_release_id=$RAW_RELEASE_ID")', text)
        self.assertNotIn("scripts.ssi_direct_collector", text)
        self.assertNotIn("enforce_parity", text)
        self.assertNotIn("\n  schedule:", text)

    @staticmethod
    def _job_script(start_marker: str, end_marker: str | None = None) -> str:
        text = DISPATCHER.read_text(encoding="utf-8")
        body = text.split(start_marker, 1)[1]
        if end_marker:
            body = body.split(end_marker, 1)[0]
        return textwrap.dedent(body)

    def _run_job(self, script: str, gh_script: str, env: dict[str, str]) -> tuple[subprocess.CompletedProcess, list[str], Path]:
        directory = tempfile.mkdtemp()
        root = Path(directory)
        calls = root / "calls.txt"
        output = root / "output.txt"
        stub = root / "gh"
        stub.write_text("#!/bin/bash\nprintf '%s\\n' \"$*\" >> \"$CALLS\"\n" + gh_script, encoding="utf-8")
        stub.chmod(0o755)
        (root / "sleep").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (root / "sleep").chmod(0o755)
        result = subprocess.run(
            ["bash", "-e", "-c", script],
            env={
                **os.environ, "PATH": f"{root}{os.pathsep}{os.environ['PATH']}",
                "CALLS": str(calls), "GITHUB_OUTPUT": str(output), "RUNNER_TEMP": str(root),
                "GITHUB_REPOSITORY": "owner/repo", "CADENCE": "intraday", **env,
            },
            capture_output=True, text=True, check=False,
        )
        lines = calls.read_text(encoding="utf-8").splitlines() if calls.exists() else []
        return result, lines, output

    def test_ssi_job_hands_its_persisted_release_to_gen6_even_when_ssi_fails(self):
        script = self._job_script(
            "        id: observe\n        run: |\n", "\n\n  gen6:\n",
        )
        gh = textwrap.dedent("""\
            case "$*" in
              "run list"*"--limit 1"*) echo 100;;
              "run list"*) printf '101\\tcompleted\\tfailure\\n';;
              "run download"*) d=$(echo "$*" | sed 's/.*-D //'); mkdir -p "$d"; echo 20261221T072708Z-4aa48cfd > "$d/ssi-raw-release.txt";;
            esac
        """)
        result, calls, output = self._run_job(script, gh, {"RAW_RELEASE_ID": ""})
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("workflow run ssi_e2e_production.yml", calls[1])
        self.assertTrue(any(call.startswith("run download 101") for call in calls))
        self.assertIn("raw_release_id=20261221T072708Z-4aa48cfd", output.read_text(encoding="utf-8"))

    def test_ssi_job_without_artifact_leaves_gen6_native(self):
        script = self._job_script(
            "        id: observe\n        run: |\n", "\n\n  gen6:\n",
        )
        gh = textwrap.dedent("""\
            case "$*" in
              "run list"*"--limit 1"*) echo 100;;
              "run list"*) printf '101\\tcompleted\\tsuccess\\n';;
              "run download"*) exit 1;;
            esac
        """)
        result, _, output = self._run_job(script, gh, {"RAW_RELEASE_ID": ""})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("raw_release_id=", output.read_text(encoding="utf-8") if output.exists() else "")

    def test_gen6_job_dispatches_shared_release_or_native(self):
        script = self._job_script(
            "      - name: Dispatch and observe Gen 6 on the same observation\n        run: |\n",
        )
        for shared, title in (
            ("20261221T072708Z-4aa48cfd", "Gen6 intraday 20261221T072708Z-4aa48cfd"),
            ("", "Gen6 intraday native"),
        ):
            gh = textwrap.dedent(f"""\
                case "$*" in
                  "run list"*"--limit 1"*) echo 200;;
                  "run list"*) if echo "$*" | grep -q '{title}'; then printf '201\\tcompleted\\tsuccess\\n'; fi;;
                esac
            """)
            result, calls, _ = self._run_job(script, gh, {"SHARED_RAW_RELEASE_ID": shared})
            self.assertEqual(result.returncode, 0, result.stderr)
            dispatch = [call for call in calls if call.startswith("workflow run gen6_e2e_production.yml")]
            self.assertEqual(len(dispatch), 1)
            if shared:
                self.assertIn(f"raw_release_id={shared}", dispatch[0])
            else:
                self.assertNotIn("raw_release_id", dispatch[0])

    def test_canonical_workflows_have_independent_concurrency_and_storage(self):
        gen6 = GEN6.read_text(encoding="utf-8")
        ssi = SSI.read_text(encoding="utf-8")
        self.assertIn("group: gen6-e2e-production", gen6)
        self.assertIn("group: ssi-e2e-production", ssi)
        self.assertIn("scripts/vnstock6_native_pipeline.py", gen6)
        self.assertIn("scripts/verify_vnstock_account.py", gen6)
        self.assertIn("VNSTOCK_API_KEY", gen6)
        # vnstock's SSI/FHSC adapters need provider credentials. Sharing a
        # source key does not share SSI-collected raw or calculated artifacts.
        self.assertIn("SSI_API_KEY: ${{ secrets.SSI_API_KEY }}", gen6)
        self.assertIn("SSI_API_SECRET: ${{ secrets.SSI_API_SECRET }}", gen6)
        self.assertIn("FHSC_API_KEY: ${{ secrets.FINHAY_API_KEY }}", gen6)
        # ADR-018: Gen6 may read the shared SSI raw release, but it never
        # collects it, and never runs SSI's feature or scoring code.
        self.assertIn('--raw-release-id "$SHARED_RAW_RELEASE_ID"', gen6)
        self.assertIn("run-name: Gen6 ${{ inputs.cadence }} ${{ inputs.raw_release_id || 'native' }}", gen6)
        self.assertNotIn("scripts.ssi_direct_collector", gen6)
        self.assertNotIn("ssi_independent_pipeline", gen6)
        self.assertNotIn("ssi_raw_features", gen6)
        self.assertIn("scripts.ssi_direct_collector collect", ssi)
        self.assertIn("scripts.ssi_independent_pipeline build", ssi)
        self.assertNotIn("vnstock6_native_pipeline.py", ssi)
        self.assertNotIn("enforce_parity", ssi)
        self.assertNotIn("validate_gen6_ssi_parity", ssi)
        self.assertIn("output/serving/vnstock6", gen6)
        self.assertIn("output/serving/ssi", ssi)
        self.assertIn("output/calculation-status/gen6.json", gen6)
        self.assertIn("output/calculation-status/ssi.json", ssi)
        self.assertNotIn("output/calculation-status comparison", gen6)
        self.assertNotIn("output/calculation-status comparison", ssi)
        self.assertNotIn("output/calculation-status/gen6.json", ssi)
        self.assertNotIn("output/calculation-status/ssi.json", gen6)

    def test_ssi_collects_once_and_retry_reuses_requested_release(self):
        text = SSI.read_text(encoding="utf-8")
        self.assertIn('if [ -n "$REQUESTED_RAW_RELEASE_ID" ]', text)
        self.assertIn('release_id="$REQUESTED_RAW_RELEASE_ID"', text)
        self.assertIn('echo "collected=false"', text)
        self.assertIn('python -m scripts.ssi_direct_collector collect --cadence "$RAW_CADENCE"', text)
        self.assertIn("if: steps.raw.outputs.collected == 'true'", text)
        self.assertIn('python -m scripts.ssi_raw_features --raw-release-id "$RAW_RELEASE_ID"', text)
        self.assertEqual(text.count("scripts.ssi_direct_collector collect"), 1)

    def test_independent_health_never_claims_shared_raw(self):
        gen6 = GEN6.read_text(encoding="utf-8")
        ssi = SSI.read_text(encoding="utf-8")
        self.assertIn("scripts.calculation_status standalone", gen6)
        self.assertIn("--engine gen6", gen6)
        self.assertIn("scripts.calculation_status standalone", ssi)
        self.assertIn("--engine ssi", ssi)
        self.assertIn("scripts.calculation_status independent-pair", ssi)
        self.assertNotIn("SSI_V2_CONSUMER_ID", ssi)
        self.assertNotIn("SSI_V2_CONSUMER_SECRET", ssi)
        self.assertIn("- name: Monitor independent pair health\n        if: steps.freshness.outputs.publish == 'true'\n        continue-on-error: true", ssi)
        self.assertIn("output/calculation-status", gen6)
        self.assertIn("output/calculation-status", ssi)
        self.assertIn("scripts.calculation_status standalone", gen6)
        self.assertIn("scripts.calculation_status standalone", ssi)

    def test_ssi_stores_stale_raw_but_never_regresses_serving_observation(self):
        text = SSI.read_text(encoding="utf-8")
        self.assertIn("Enforce monotonic SSI serving observation", text)
        self.assertIn('python -m scripts.ssi_serving_freshness --raw-release-id "$RAW_RELEASE_ID"', text)
        self.assertEqual(text.count("if: steps.freshness.outputs.publish == 'true'"), 6)
        self.assertLess(
            text.index("Persist SSI raw before calculation"),
            text.index("Enforce monotonic SSI serving observation"),
        )
        self.assertLess(
            text.index("Enforce monotonic SSI serving observation"),
            text.index("Calculate and validate SSI independently"),
        )

    def test_gen6_keeps_a_closed_session_final_like_ssi(self):
        # ADR-043: the guard runs before any vnstock call, and every step that
        # calculates, measures parity or publishes waits for it.
        text = GEN6.read_text(encoding="utf-8")
        guard = "steps.freshness.outputs.publish == 'true'"
        self.assertIn('python -m scripts.gen6_serving_freshness --raw-release-id "$SHARED_RAW_RELEASE_ID"', text)
        self.assertLess(text.index("Keep a closed session final like SSI"), text.index("Ensure vnstock Gen6 environment"))
        for step in (
            "Ensure vnstock Gen6 environment", "Refresh Gen6 fundamentals", "Collect and calculate Gen6 through vnstock",
            "Measure same-observation Gen6/SSI parity", "Record parity in the Gen 6 retirement ledger",
            "Monitor independent Gen6/SSI drift", "Record Gen6 independent run health",
            "Publish only Gen6 storage", "Revalidate Gen6 dashboard",
        ):
            block = text.split(f"- name: {step}", 1)[1].split("\n      - ", 1)[0]
            self.assertIn(guard, block, step)

    def test_final_session_rewrite_is_off_unless_the_owner_asks(self):
        for path in (DISPATCHER, SSI, GEN6):
            text = path.read_text(encoding="utf-8")
            block = text.split("      rewrite_final_session:\n", 1)[1].split("\n\n", 1)[0]
            self.assertIn("type: boolean", block, path.name)
            self.assertIn("default: false", block, path.name)
        dispatcher = DISPATCHER.read_text(encoding="utf-8")
        self.assertEqual(dispatcher.count('args+=(-f "rewrite_final_session=true")'), 2)
        self.assertIn("--allow-final-session-rewrite", SSI.read_text(encoding="utf-8"))
        self.assertIn("--allow-final-session-rewrite", GEN6.read_text(encoding="utf-8"))

    # ADR-051: both workflows start from the previous run's repository download.
    REPO_STORE_STEPS = (
        "Pick this week's repository download",
        "Restore the previous repository download",
        "Hand the previous download to checkout",
        "Keep this download for the next runs",
    )

    @staticmethod
    def _step(text: str, name: str) -> str:
        return text.split(f"      - name: {name}\n", 1)[1].split("\n      - ", 1)[0]

    def test_repository_download_is_reused_the_same_way_by_both_engines(self):
        ssi = SSI.read_text(encoding="utf-8")
        gen6 = GEN6.read_text(encoding="utf-8")
        for name in self.REPO_STORE_STEPS[:3]:
            self.assertEqual(self._step(ssi, name), self._step(gen6, name), name)
        for text in (ssi, gen6):
            order = [text.index(marker) for marker in (
                *self.REPO_STORE_STEPS[:3], "uses: actions/checkout@v4", "- name: Sync latest main",
                self.REPO_STORE_STEPS[3], "uses: actions/cache/save@v4",
            )]
            self.assertEqual(order, sorted(order))
            # A cache problem may cost time, never a run.
            for name in self.REPO_STORE_STEPS[1:]:
                self.assertIn("continue-on-error: true", self._step(text, name), name)
            save = text.split("uses: actions/cache/save@v4\n", 1)[1].split("\n      - ", 1)[0]
            self.assertIn("continue-on-error: true", save)
            self.assertIn("steps.repo-cache.outputs.cache-hit != 'true'", save)
            # The job token lives in .git/config, so only objects are stored.
            keep = self._step(text, self.REPO_STORE_STEPS[3])
            self.assertIn('cp -al .git/objects "$store/objects" && cp .git/shallow "$store/shallow"', keep)
            self.assertNotIn("config", keep)
        self.assertIn("&& inputs.publish", self._step(gen6, self.REPO_STORE_STEPS[3]))

    def test_repository_download_store_round_trip(self):
        text = SSI.read_text(encoding="utf-8")
        keep = textwrap.dedent(self._step(text, self.REPO_STORE_STEPS[3]).split("run: |\n", 1)[1])
        hand = textwrap.dedent(self._step(text, self.REPO_STORE_STEPS[2]).split("run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env = {
                **os.environ, "RUNNER_TEMP": str(root / "temp"), "GITHUB_REPOSITORY": "origin.git",
                "GITHUB_SERVER_URL": f"file://{root}", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                **{f"GIT_{role}_{field}": value for role in ("AUTHOR", "COMMITTER")
                   for field, value in (("NAME", "t"), ("EMAIL", "t@example.invalid"))},
            }
            (root / "temp").mkdir()

            def run(script: str, cwd: Path, *, ok: bool = True) -> str:
                result = subprocess.run(["bash", "-e", "-c", script], cwd=cwd, env=env,
                                        capture_output=True, text=True, check=False)
                if ok:
                    self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout

            def fresh(name: str) -> Path:
                (root / name).mkdir()
                return root / name

            author = fresh("author")
            run("git init -q -b main . && mkdir data && echo one > data/a && echo keep > data/b"
                " && git add . && git commit -qm one && git clone -q --bare . ../origin.git", author)
            url = f"file://{root}/origin.git"

            # No store yet: nothing is touched, checkout downloads everything.
            empty = fresh("empty")
            self.assertIn("No previous download", run(hand, empty))
            self.assertEqual(list(empty.iterdir()), [])

            first = fresh("first")
            run(f"git init -q . && git remote add origin {url} && git config http.extraheader SECRET"
                " && git fetch -q --depth=1 origin main:refs/remotes/origin/main"
                " && git checkout -q -B main origin/main", first)
            run(keep, first)
            store = root / "temp" / "repo-store"
            self.assertEqual(sorted(item.name for item in store.iterdir()), ["objects", "shallow", "tip"])
            self.assertFalse(any(b"SECRET" in path.read_bytes() for path in store.rglob("*") if path.is_file()))

            run("echo two > data/a && git commit -qam two && git push -q ../origin.git main", author)
            second = fresh("second")
            self.assertIn("Reusing the download at", run(hand, second))
            run("git reset -q --hard HEAD && git fetch -q --depth=1 origin +main:refs/remotes/origin/main"
                " && git checkout -q -B main origin/main && git fsck --connectivity-only", second)
            self.assertEqual((second / "data" / "a").read_text(encoding="utf-8"), "two\n")
            self.assertEqual((second / "data" / "b").read_text(encoding="utf-8"), "keep\n")
            self.assertEqual(run("git status --porcelain", second), "")

            # A store that cannot be read leaves no half-made repository behind.
            (store / "tip").write_text("not a commit\n", encoding="utf-8")
            broken = fresh("broken")
            self.assertIn("Unusable previous download", run(hand, broken))
            self.assertFalse((broken / ".git").exists())

    def test_ledger_and_screens_are_published_in_one_push(self):
        # ADR-056: the ledger goes to main and the screens to their branch, both or neither.
        for path, engine, name, screens_on_main in (
            (SSI, "ssi", "Publish only SSI calculation storage", [ZALO_SCREEN]),
            (GEN6, "gen6", "Publish only Gen6 storage", []),
        ):
            step = self._step(path.read_text(encoding="utf-8"), name)
            staged = next(line for line in step.splitlines() if "git add -- " in line).split()
            self.assertIn("output/history/ssi-independent" if engine == "ssi" else "output/history/vnstock6", staged)
            self.assertEqual([item for item in staged if item.startswith("output/serving")], screens_on_main, name)
            self.assertLess(step.index("git commit -m"), step.index(f"python -m scripts.serving_branch publish {engine} "))
            self.assertNotIn("git push", step)

    def test_steps_that_read_the_other_engine_get_its_screens_first(self):
        ssi, gen6 = SSI.read_text(encoding="utf-8"), GEN6.read_text(encoding="utf-8")
        # SSI never waits for Gen 6: only the non-blocking monitor fetches its screens.
        monitor = self._step(ssi, "Monitor independent Gen6/SSI drift")
        self.assertLess(monitor.index("serving_branch restore gen6"), monitor.index("scripts.monitor_gen6_ssi_drift"))
        self.assertIn("- name: Monitor independent Gen6/SSI drift\n        if: steps.freshness.outputs.publish == 'true'\n"
                      "        continue-on-error: true", ssi)
        self.assertEqual(ssi.count("serving_branch restore"), 1)
        self.assertLess(gen6.index("serving_branch restore gen6 ssi"), gen6.index("Collect and calculate Gen6 through vnstock"))
        self.assertLess(gen6.index("serving_branch restore gen6 ssi"), gen6.index("scripts.validate_gen6_ssi_parity"))

    def test_main_carries_no_screen_but_the_one_zalo_reads(self):
        tracked = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "output/serving/ssi/current", "output/serving/vnstock6",
             "web/data/ssi-independent-dashboard.json"],
            check=True, capture_output=True, text=True,
        ).stdout.split()
        self.assertEqual(tracked, [ZALO_SCREEN])

    def test_legacy_workflows_are_unscheduled(self):
        workflow = (ROOT / ".github" / "workflows" / "ssi_independent_production.yml").read_text(encoding="utf-8")
        self.assertNotIn("\n  schedule:", workflow)
        # GitHub runs nothing outside .github/workflows. The first two could only
        # recompute a release of output/shared-raw (ADR-053); the third published Gen 6
        # screens straight to main, without the closed-session rule (ADR-056).
        for filename in ("vnstock6_daily_maintenance.yml", "vnstock6_fundamental_refresh.yml", "vnstock6_native_production.yml"):
            self.assertFalse((ROOT / ".github" / "workflows" / filename).exists(), filename)
            self.assertTrue((WORKFLOW_ARCHIVE / filename).exists(), filename)

    def test_no_live_workflow_uses_a_retired_folder(self):
        workflows = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
        self.assertTrue(workflows)
        for path in workflows:
            workflow = path.read_text(encoding="utf-8")
            for folder in RETIRED_FOLDERS:
                self.assertNotIn(folder, workflow, f"{path.name} still uses {folder}")

    def test_retired_folders_and_screens_cannot_be_committed_by_accident(self):
        # The Gen 6 builder still writes output/serving/current as a work folder, an
        # analyst may bring an old ledger back from the archive commit, and every run
        # leaves its screens in the work folder.
        for path in (
            "output/serving/current/manifest.json", "output/serving/latest.json",
            "output/history/v2f_predictions_v4/2026-10.jsonl", "output/history/v2f_outcomes/2026-10.jsonl",
            "output/history/predictions/2026-06.jsonl", "output/shared-raw/ssi-fhsc/current.json",
            "output/serving/vnstock6/current/manifest.json", "output/serving/ssi/current/metadata.json",
            "output/serving/ssi/current/today/ssi-v4.18-independent.json", "web/data/ssi-independent-dashboard.json",
        ):
            self.assertEqual(self._ignored(path), 0, path)
        for path in (
            "output/history/vnstock6/predictions/2026-12.jsonl", "output/history/ssi-independent/predictions/x.jsonl",
            "output/ssi/raw/current.json", "output/serving/ssi/history-bootstrap/current.json", ZALO_SCREEN,
        ):
            self.assertEqual(self._ignored(path), 1, path)

    @staticmethod
    def _ignored(path):
        """Exit code of `git check-ignore`: 0 is ignored, 1 is not."""
        return subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", path], check=False).returncode


if __name__ == "__main__":
    unittest.main()
