from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "Setup-Augusta.ps1"
QT_SMOKE_SCRIPT = ROOT / "scripts" / "qt_smoke.py"
INITIAL_SUBJECT = "feat: initialize NLabSim Qt desktop app"
V015_TREE = "5191bd2bc091680450dbacbc8847b2ccf7e4747f"


def git(*arguments: str, cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments],
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
    )


def make_commit(repository: Path, filename: str, content: str, subject: str) -> str:
    (repository / filename).write_text(content, encoding="utf-8")
    git("config", "user.name", "NLabSim Test", cwd=repository)
    git("config", "user.email", "nlabsim-test@example.invalid", cwd=repository)
    git("add", "--", filename, cwd=repository)
    git("commit", "--no-gpg-sign", "-m", subject, cwd=repository)
    return git("rev-parse", "HEAD", cwd=repository).stdout.strip()


@unittest.skipUnless(shutil.which("git"), "Git is required for bootstrap regression tests")
class SetupScriptTests(unittest.TestCase):
    def test_installer_removes_known_failure_patterns(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("gh.exe", source)
        self.assertNotIn("Test-Native", source)
        self.assertNotIn("rev-parse', '--verify', 'HEAD", source)
        self.assertNotIn("& git.exe", source)
        self.assertIn("'status', '--porcelain=v2', '--branch'", source)
        self.assertIn("'for-each-ref', '--format=%(objectname)', 'refs/remotes/origin/main'", source)
        self.assertIn("function Test-TrackedPayload", source)
        self.assertIn("(@('-C', $SourceDirectory, 'ls-files', '--') + $TrackedRoots)", source)
        self.assertIn("Get-FileHash -LiteralPath $RepositoryFile -Algorithm SHA256", source)
        self.assertIn("'commit', '--no-gpg-sign', '-m', $InitialCommitSubject", source)
        self.assertIn("$ErrorActionPreference = 'Continue'", source)
        self.assertIn("git@github.com:Etymodes/NLabSim.git", source)
        self.assertIn('return ($Output -join "`n").Trim()', source)
        self.assertIn("$BranchOidLines = @($StatusLines | Where-Object { $_.StartsWith('# branch.oid ') })", source)
        self.assertIn("if ($BranchOidLines.Count -ne 1)", source)
        self.assertIn("$HasLocalHead = $BranchOidLines[0] -ne '# branch.oid (initial)'", source)
        self.assertIn("function Assert-NativeArguments", source)
        self.assertIn("function Copy-TrackedPayload", source)
        self.assertIn("LAUNCH=FAILED_NONFATAL", source)
        self.assertNotIn("$HasLocalHead = $StatusText -notmatch", source)
        self.assertNotRegex(source, r"(?m)^\s*(?:else|elseif)\b")

    def test_python_native_boundary_uses_no_inline_code(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("'-c'", source)
        self.assertIn("@($PythonPrefix + @('--version'))", source)
        self.assertIn("$PythonVersionMatch = [regex]::Match", source)
        self.assertNotIn("[Version]$Matches", source)
        self.assertIn("Assert-NativeArguments -Arguments $Arguments", source)
        self.assertIn("Join-Path $RepoDirectory 'scripts\\qt_smoke.py'", source)
        self.assertTrue(QT_SMOKE_SCRIPT.is_file())
        compile(QT_SMOKE_SCRIPT.read_text(encoding="utf-8"), str(QT_SMOKE_SCRIPT), "exec")
        python_check = source.index("$PythonVersionText =")
        first_repository_mutation = source.index("New-Item -ItemType Directory -Path $RepoParent")
        self.assertLess(python_check, first_repository_mutation)

    def test_v015_upgrade_is_exact_guarded_and_amended_once(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(V015_TREE, source)
        self.assertIn("'show', '-s', '--format=%T', 'HEAD'", source)
        self.assertIn("$IsLegacyBootstrap = $BootstrapMetadataMatches -and $LegacyBootstrapTrees -contains $Tree", source)
        legacy_branch = source.index("if ($IsLegacyBootstrap -and -not $IsRecognizedBootstrap)")
        remote_check = source.index("$LegacyRemoteMain =", legacy_branch)
        copy_payload = source.index("Copy-TrackedPayload", remote_check)
        amend = source.index("'commit', '--amend', '--no-edit', '--no-gpg-sign'", copy_payload)
        verify = source.index("The upgraded bootstrap commit does not match", amend)
        build = source.index("$VenvDirectory =", verify)
        self.assertLess(remote_check, copy_payload)
        self.assertLess(copy_payload, amend)
        self.assertLess(amend, verify)
        self.assertLess(verify, build)

    def test_local_setup_precedes_remote_write(self) -> None:
        source = SCRIPT.read_text(encoding="utf-8")
        local_pass = source.index("Write-Output 'NLABSIM_LOCAL_SETUP=PASS'")
        remote_check = source.index("$RemoteMainBeforePush =")
        push = source.index("'push', '-u', 'origin', 'main'")
        self.assertLess(local_pass, remote_check)
        self.assertLess(remote_check, push)
        self.assertNotIn("--force", source)

    def test_empty_repository_state_has_no_failing_head_probe(self) -> None:
        with tempfile.TemporaryDirectory(prefix="NLabSim state ") as directory:
            repository = Path(directory) / "empty repo"
            git("init", "--initial-branch=main", str(repository))
            status = git("status", "--porcelain=v2", "--branch", cwd=repository)
            self.assertEqual(status.returncode, 0)
            self.assertIn("# branch.oid (initial)", status.stdout)

    def test_windows_crlf_unborn_branch_is_not_misclassified(self) -> None:
        with tempfile.TemporaryDirectory(prefix="NLabSim CRLF ") as directory:
            repository = Path(directory) / "empty repo"
            git("init", "--initial-branch=main", str(repository))
            status = git("status", "--porcelain=v2", "--branch", cwd=repository).stdout
            windows_status = status.replace("\n", "\r\n")
            status_lines = re.split(r"\r?\n", windows_status.strip())
            branch_oid_lines = [line for line in status_lines if line.startswith("# branch.oid ")]
            self.assertEqual(branch_oid_lines, ["# branch.oid (initial)"])
            self.assertFalse(branch_oid_lines[0] != "# branch.oid (initial)")

    def test_git_source_file_list_excludes_ignored_build_artifacts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="NLabSim tracked source ") as directory:
            repository = Path(directory) / "source repo"
            git("init", "--initial-branch=main", str(repository))
            (repository / ".gitignore").write_text("__pycache__/\n*.pyc\n", encoding="utf-8")
            git("add", "--", ".gitignore", cwd=repository)
            (repository / "tests").mkdir()
            make_commit(repository, "tests/test_sample.py", "VALUE = 1\n", INITIAL_SUBJECT)
            cache = repository / "tests" / "__pycache__" / "test_sample.pyc"
            cache.parent.mkdir()
            cache.write_bytes(b"generated")
            tracked = git("ls-files", "--", ".gitignore", "tests", cwd=repository).stdout.splitlines()
            self.assertEqual(tracked, [".gitignore", "tests/test_sample.py"])
            self.assertNotIn("tests/__pycache__/test_sample.pyc", tracked)

    def test_empty_remote_initial_push_and_clean_rerun(self) -> None:
        with tempfile.TemporaryDirectory(prefix="NLabSim remote ") as directory:
            root = Path(directory)
            remote = root / "bare remote with spaces.git"
            repository = root / "working copy with spaces"
            git("init", "--bare", "--initial-branch=main", str(remote))
            git("clone", str(remote), str(repository))

            initial_status = git("status", "--porcelain=v2", "--branch", cwd=repository).stdout
            self.assertIn("# branch.oid (initial)", initial_status)
            self.assertIn("# branch.upstream origin/main", initial_status)
            tracked_before_push = git(
                "for-each-ref",
                "--format=%(objectname)",
                "refs/remotes/origin/main",
                cwd=repository,
            )
            self.assertEqual(tracked_before_push.returncode, 0)
            self.assertEqual(tracked_before_push.stdout, "")

            empty_main = git("ls-remote", "--heads", "origin", "main", cwd=repository)
            self.assertEqual(empty_main.returncode, 0)
            self.assertEqual(empty_main.stdout, "")

            local_head = make_commit(repository, "README.md", "NLabSim\n", INITIAL_SUBJECT)
            self.assertEqual(git("branch", "--show-current", cwd=repository).stdout.strip(), "main")
            self.assertEqual(git("log", "-1", "--format=%s", cwd=repository).stdout.strip(), INITIAL_SUBJECT)
            self.assertEqual(git("rev-list", "--count", "HEAD", cwd=repository).stdout.strip(), "1")
            git("push", "-u", "origin", "main", cwd=repository)
            remote_head = git("ls-remote", "--heads", "origin", "main", cwd=repository).stdout.split()[0]
            self.assertEqual(local_head, remote_head)
            tracked_after_push = git(
                "for-each-ref",
                "--format=%(objectname)",
                "refs/remotes/origin/main",
                cwd=repository,
            ).stdout.strip()
            self.assertEqual(local_head, tracked_after_push)
            git("pull", "--ff-only", "origin", "main", cwd=repository)
            self.assertEqual(git("status", "--porcelain", cwd=repository).stdout, "")
            self.assertEqual(git("rev-list", "--count", "HEAD", cwd=repository).stdout.strip(), "1")

    def test_remote_race_rejects_unrelated_root_commit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="NLabSim race ") as directory:
            root = Path(directory)
            remote = root / "remote.git"
            first = root / "first"
            second = root / "second"
            git("init", "--bare", "--initial-branch=main", str(remote))
            for repository in (first, second):
                git("init", "--initial-branch=main", str(repository))
                git("remote", "add", "origin", str(remote), cwd=repository)

            first_head = make_commit(first, "first.txt", "first\n", "first root")
            make_commit(second, "second.txt", "second\n", "second root")
            git("push", "-u", "origin", "main", cwd=first)
            rejected = git("push", "-u", "origin", "main", cwd=second, check=False)
            self.assertNotEqual(rejected.returncode, 0)
            remote_head = git("ls-remote", "--heads", "origin", "main", cwd=second).stdout.split()[0]
            self.assertEqual(first_head, remote_head)


if __name__ == "__main__":
    unittest.main()
