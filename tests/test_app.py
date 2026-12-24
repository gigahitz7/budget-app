"""실행: python -m unittest"""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import tracemalloc
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from budget_app import storage
from budget_app.cli import main
from budget_app.formatters import display_width, table
from budget_app.models import Transaction, TransactionFilter
from budget_app.service import BudgetService

EXAMPLE = Path(__file__).parent.parent / "examples" / "import.csv"


class AppTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.data = self.root / "data"

    def run_app(self, *argv: str, answers: list[str] | None = None) -> tuple[int, str, str]:
        """명령을 실행하고 (종료 코드, 표준 출력, 표준 오류)를 돌려준다."""
        out, err = io.StringIO(), io.StringIO()
        stdin = io.StringIO("".join(f"{line}\n" for line in answers or []))
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            with mock.patch("sys.stdin", stdin):
                try:
                    code = main(["--data-dir", str(self.data), *argv])
                except SystemExit as stop:  # argparse의 종료
                    code = int(stop.code or 0)
        self.assertNotIn("Traceback", out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def ok(self, *argv: str, answers: list[str] | None = None) -> str:
        code, out, err = self.run_app(*argv, answers=answers)
        self.assertEqual(code, 0, err)
        return out

    def fails(self, *argv: str, answers: list[str] | None = None) -> str:
        code, _, err = self.run_app(*argv, answers=answers)
        self.assertNotEqual(code, 0)
        self.assertIn("[오류]", err)
        self.assertIn("[힌트]", err)
        return err

    def add(self, date: str = "2024-01-15", type: str = "expense", category: str = "food",
            amount: str = "15000", memo: str = "", tags: str = "") -> str:
        out = self.ok("add", answers=[date, type, category, amount, memo, tags])
        return out.strip().split("id=")[1]

    def ids(self, *argv: str) -> list[str]:
        return [line.split()[0] for line in self.ok(*argv).splitlines() if line.startswith("TX-")]

    # ----- 추가/목록/검색 -----
    def test_add_persists_every_field(self) -> None:
        self.assertEqual(self.add(memo="점심", tags="meal, 회사, meal"), "TX-000001")
        [tx] = BudgetService(self.data).transactions.stream()
        self.assertEqual(
            tx, Transaction("TX-000001", "expense", "2024-01-15", 15000, "food", "점심",
                            ("meal", "회사")))

    def test_add_asks_again_until_valid(self) -> None:
        code, out, err = self.run_app("add", answers=[
            "2024-13-40", "2024-01-15", "gift", "income", "없는것", "salary",
            "0", "-5", "abc", "1,000", "", ""])
        self.assertEqual(code, 0)
        self.assertEqual(err.count("[오류]"), 6)
        self.assertIn("1,000", self.ok("list"))

    def test_interrupted_add_saves_nothing(self) -> None:
        code, _, err = self.run_app("add", answers=["2024-01-15"])
        self.assertEqual(code, 130)
        self.assertIn("[힌트]", err)
        self.assertIn("데이터 없음", self.ok("list"))

    def test_list_is_newest_first_even_if_added_out_of_order(self) -> None:
        for day in ("2024-01-10", "2024-03-01", "2024-01-20", "2024-03-01"):
            self.add(date=day)
        self.assertEqual(self.ids("list"), ["TX-000004", "TX-000002", "TX-000003", "TX-000001"])
        self.assertEqual(self.ids("list", "--limit", "2"), ["TX-000004", "TX-000002"])
        self.assertIn("전체 4건 중", self.ok("list", "--limit", "2"))

    def test_search_conditions(self) -> None:
        self.add("2024-01-10", "income", "salary", "100", "월급", "고정")
        self.add("2024-01-20", "expense", "food", "100", "Lunch 회식", "meal,회사")
        self.add("2024-02-01", "expense", "rent", "100", "월세", "고정")
        cases = {
            ("--from", "2024-01-20"): ["TX-000003", "TX-000002"],
            ("--to", "2024-01-20"): ["TX-000002", "TX-000001"],
            ("--category", "food"): ["TX-000002"],
            ("--type", "income"): ["TX-000001"],
            ("--q", "lunch"): ["TX-000002"],
            ("--tag", "고정"): ["TX-000003", "TX-000001"],
            ("--tag", "고정", "--type", "expense"): ["TX-000003"],
        }
        for options, expected in cases.items():
            with self.subTest(options):
                self.assertEqual(self.ids("search", *options), expected)
        self.fails("search", "--from", "2024-02-01", "--to", "2024-01-01")
        self.fails("search", "--category", "nope")

    # ----- 수정/삭제 -----
    def test_update_changes_only_given_fields(self) -> None:
        tx_id = self.add(memo="점심", tags="meal")
        self.ok("update", "--id", tx_id, "--amount", "9000", "--memo", "")
        tx = BudgetService(self.data).transactions.get(tx_id)
        self.assertEqual((tx.amount, tx.memo, tx.tags, tx.date), (9000, "", ("meal",), "2024-01-15"))
        self.fails("update", "--id", tx_id)
        self.fails("update", "--id", tx_id, "--category", "nope")
        self.assertIn("없는 데이터", self.fails("update", "--id", "TX-999999", "--amount", "1"))

    def test_delete_and_id_is_never_reused(self) -> None:
        self.add()
        last = self.add()
        self.ok("delete", "--id", last)
        self.assertIn("없는 데이터", self.fails("delete", "--id", last))
        self.assertEqual(self.ids("list"), ["TX-000001"])
        self.assertEqual(self.add(), "TX-000003")

    # ----- 요약/예산 -----
    def test_summary_budget_and_warning(self) -> None:
        self.ok("import", "--from", str(EXAMPLE))
        self.ok("budget", "set", "--month", "2024-01", "--amount", "500000")
        out = self.ok("summary", "--month", "2024-01", "--top", "2")
        for text in ("3,000,000원", "215,000원", "2,785,000원", "43.0%", "1) rent", "2) food 45,000원"):
            self.assertIn(text, out)
        self.assertNotIn("transport", out)
        self.assertNotIn("경고", out)
        self.ok("budget", "set", "--month", "2024-01", "--amount", "215000")
        self.assertNotIn("경고", self.ok("summary", "--month", "2024-01"))  # 딱 100%는 초과가 아님
        self.ok("budget", "set", "--month", "2024-01", "--amount", "200000")
        self.assertIn("15,000원 초과", self.ok("summary", "--month", "2024-01"))
        self.assertEqual(self.ok("budget", "show").strip(), "2024-01 예산 200,000원")
        self.assertIn("데이터 없음", self.ok("summary", "--month", "2023-01"))

    # ----- 카테고리 -----
    def test_category_lifecycle(self) -> None:
        self.ok("category", "add", answers=["Gift"])
        self.assertIn("- gift", self.ok("category", "list"))
        self.fails("category", "add", "gift")
        self.add(category="gift")
        self.assertIn("사용 중", self.fails("category", "remove", "gift"))
        self.fails("category", "remove", "gift", "--replace-with", "gift")
        self.assertIn("1건", self.ok("category", "remove", "gift", "--replace-with", "etc"))
        self.assertEqual(self.ids("search", "--category", "etc"), ["TX-000001"])
        self.ok("category", "remove", "shopping")
        self.fails("category", "remove", "shopping")

    # ----- CSV -----
    def test_import_reports_bad_rows_and_export_round_trips(self) -> None:
        out = self.ok("import", "--from", str(EXAMPLE))
        self.assertIn("imported=5, skipped=1", out)
        self.assertIn("7번째 줄", out)
        target = self.root / "out.csv"
        self.assertIn("5 records", self.ok("export", "--out", str(target), "--month", "2024-01"))
        expected = EXAMPLE.read_text(encoding="utf-8").splitlines()[:-1]
        self.assertEqual(target.read_text(encoding="utf-8").splitlines(), expected)
        self.assertIn("2 records", self.ok(
            "export", "--out", str(target), "--from", "2024-01-11", "--to", "2024-01-12"))

    def test_import_and_export_errors(self) -> None:
        bad = self.root / "bad.csv"
        bad.write_text("date,type\n2024-01-01,income\n", encoding="utf-8")
        self.assertIn("category, amount", self.fails("import", "--from", str(bad)))
        bad.write_bytes("date,type,category,amount,memo\n2024-01-01,income,etc,1,한글\n".encode("cp949"))
        self.assertIn("UTF-8", self.fails("import", "--from", str(bad)))
        self.fails("import", "--from", str(self.root / "missing.csv"))
        self.fails("export", "--out", str(self.root / "x.csv"))
        self.add()
        self.fails("export", "--month", "2024-01", "--out", str(self.data / "transactions.jsonl"))
        self.assertEqual(self.ids("list"), ["TX-000001"])

    # ----- 안전성 -----
    def test_failed_rewrite_keeps_original(self) -> None:
        tx_id = self.add()
        path = self.data / "transactions.jsonl"
        before = path.read_bytes()
        with mock.patch.object(storage.os, "replace", side_effect=OSError(28, "디스크 가득 참")):
            self.fails("update", "--id", tx_id, "--amount", "1")
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.data.glob(".*.tmp")), [])

    def test_data_survives_restart(self) -> None:
        """명령마다 파이썬을 새로 띄워, 메모리가 아니라 파일에 남았는지 확인한다."""
        def fresh(*argv: str) -> str:
            result = subprocess.run(
                [sys.executable, "-X", "utf8", "-m", "budget_app", "--data-dir", str(self.data), *argv],
                cwd=EXAMPLE.parent.parent, capture_output=True, encoding="utf-8", check=True)
            return result.stdout

        fresh("category", "add", "gift")
        fresh("budget", "set", "--month", "2024-01", "--amount", "500000")
        fresh("import", "--from", str(EXAMPLE))
        self.assertIn("- gift", fresh("category", "list"))
        self.assertIn("TX-000005", fresh("list"))
        self.assertIn("43.0%", fresh("summary", "--month", "2024-01"))

    def test_corrupted_line_stops_instead_of_losing_data(self) -> None:
        tx_id = self.add()
        path = self.data / "transactions.jsonl"
        path.write_bytes(path.read_bytes() + b'{"id": "TX-0000')
        before = path.read_bytes()
        self.assertIn("2번째 줄", self.fails("list"))
        self.fails("delete", "--id", tx_id)
        self.assertEqual(path.read_bytes(), before)

    def test_unexpected_error_hides_traceback_but_logs_it(self) -> None:
        with mock.patch.object(BudgetService, "latest", side_effect=RuntimeError("버그")):
            self.assertIn("RuntimeError", self.fails("list"))
        self.assertIn("Traceback", (self.data / "app.log").read_text(encoding="utf-8"))

    def test_list_does_not_load_whole_file(self) -> None:
        self.data.mkdir()
        with (self.data / "transactions.jsonl").open("w", encoding="utf-8") as file:
            for n in range(1, 20001):
                tx = Transaction(f"TX-{n:06d}", "expense", "2024-01-15", n, "food", "메모" * 20)
                file.write(json.dumps(tx.to_dict(), ensure_ascii=False) + "\n")
        service = BudgetService(self.data)
        tracemalloc.start()
        items, total = service.latest(TransactionFilter(), 10)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertEqual((items[0].id, len(items), total), ("TX-020000", 10, 20000))
        self.assertLess(peak, 1_000_000)  # 파일은 약 5MB

    # ----- CLI 규칙 -----
    def test_help_and_usage_errors(self) -> None:
        for command in ("add", "list", "search", "summary", "update", "delete", "budget",
                        "category", "import", "export", "recurring", "backup"):
            with self.subTest(command):
                self.assertIn("usage:", self.ok(command, "--help"))
        self.assertEqual(self.run_app("nope")[0], 2)
        self.fails("list", "--limit", "0")
        self.fails("summary", "--month", "2024-1")

    def test_data_dir_works_after_command(self) -> None:
        other = self.root / "other"
        self.ok("category", "add", "gift", "--data-dir", str(other))
        self.assertTrue((other / "categories.jsonl").exists())
        self.assertFalse(self.data.exists())

    # ----- 보너스 -----
    def test_recurring_is_idempotent_and_clamps_to_month_end(self) -> None:
        self.ok("recurring", "add", "--day", "31", "--type", "expense", "--category", "rent",
                "--amount", "500000", "--memo", "월세")
        self.assertIn("2024-02-29", self.ok("recurring", "apply", "--month", "2024-02"))
        self.assertIn("created=0, skipped=1", self.ok("recurring", "apply", "--month", "2024-02"))
        self.assertIn("사용 중", self.fails("category", "remove", "rent"))
        self.ok("recurring", "remove", "--id", "RC-0001")
        self.fails("recurring", "remove", "--id", "RC-0001")
        self.assertEqual(len(self.ids("list")), 1)

    def test_backup_contains_all_data(self) -> None:
        self.add()
        self.ok("budget", "set", "--month", "2024-01", "--amount", "1000")
        path = Path(self.ok("backup").strip().split("] ")[1])
        with zipfile.ZipFile(path) as archive:
            self.assertLessEqual(
                {"transactions.jsonl", "categories.jsonl", "budgets.jsonl"}, set(archive.namelist()))

    def test_table_aligns_korean(self) -> None:
        lines = table(("이름", "금액"), [("점심", "1"), ("ab", "10,000")], frozenset({1})).splitlines()
        self.assertEqual(len({display_width(line) for line in lines}), 1)


if __name__ == "__main__":
    unittest.main()
