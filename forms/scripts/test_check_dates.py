"""Tests for check_dates.py.  Run: cd forms/scripts && python3 -m unittest test_check_dates"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from check_dates import scan, scan_text  # noqa: E402


def codes(src: str) -> list[str]:
    return [f.code for f in scan_text(src)]


class Findings(unittest.TestCase):
    def test_date_only_string_parsed_as_utc(self):
        self.assertEqual(codes('const due = new Date("2026-12-24")'), ["D1"])
        self.assertEqual(codes("const t = Date.parse('2026-12-24')"), ["D1b"])
        self.assertEqual(codes('const t = new Date("2026-12-24T15:00:00+01:00")'), [])

    def test_today_from_iso_string(self):
        self.assertEqual(codes("const today = new Date().toISOString().slice(0, 10)"), ["D2"])
        self.assertEqual(codes("const d = now.toISOString().split('T')[0]"), ["D2"])
        # some other Date: worth a look, not a verdict
        self.assertEqual(codes("return day.toISOString().slice(0, 10)"), ["D2b"])

    def test_explicit_utc_arithmetic_is_quiet(self):
        src = "const next = new Date(Date.parse(`${iso}T12:00:00Z`) + days * 86400000).toISOString().slice(0, 10)"
        self.assertEqual(codes(src), [])
        self.assertEqual(codes("const d = new Date(Date.UTC(2026, 3, 1)).toISOString().slice(0, 10)"), [])

    def test_numeric_month_day_formats(self):
        self.assertEqual(codes("format(d, 'MM/dd/yyyy')"), ["D3"])
        self.assertEqual(codes("dayjs(d).format('DD/MM/YYYY')"), ["D3"])
        self.assertEqual(codes('d.strftime("%d/%m/%Y")'), ["D3"])
        # ISO is year-first and unambiguous
        self.assertEqual(codes("format(d, 'yyyy-MM-dd')"), [])
        self.assertEqual(codes("dayjs(d).format('YYYY-MM-DD')"), [])
        self.assertEqual(codes("format(d, 'MMM d, yyyy')"), [])
        self.assertEqual(codes("format(d, 'HH:mm')"), [])

    def test_intl_numeric_month_and_bare_locale_calls(self):
        self.assertEqual(codes("new Intl.DateTimeFormat(l, { month: '2-digit', day: '2-digit' })"), ["D4"])
        self.assertEqual(codes("new Intl.DateTimeFormat(l, { month: 'short', day: 'numeric' })"), [])
        self.assertEqual(codes("d.toLocaleDateString()"), ["D5"])
        self.assertEqual(codes("d.toLocaleDateString('it-IT', { month: 'long' })"), [])

    def test_month_overflow(self):
        self.assertEqual(codes("d.setMonth(d.getMonth() + 1)"), ["D6"])

    def test_day_in_milliseconds(self):
        self.assertEqual(codes("const DAY = 24 * 60 * 60 * 1000"), ["D7"])
        self.assertEqual(codes("const tomorrow = Date.now() + 86_400_000"), ["D7"])

    def test_relative_labels(self):
        self.assertEqual(codes("<span>{formatDistanceToNow(at)}</span>"), ["D8"])
        self.assertEqual(codes("dayjs(at).fromNow()"), ["D8"])
        self.assertEqual(codes("const rtf = new Intl.RelativeTimeFormat(locale)"), ["D8"])

    def test_typed_text_to_new_date(self):
        self.assertEqual(codes("onChange={(e) => setDue(new Date(e.target.value))}"), ["D9"])
        self.assertEqual(codes("Date.parse(event.currentTarget.value)"), ["D9"])

    def test_time_without_datetime(self):
        self.assertEqual(codes("<time>{item.date}</time>"), ["D10"])
        self.assertEqual(codes('<time className="x">{d}</time>'), ["D10"])
        self.assertEqual(codes("<time dateTime={iso}>{label}</time>"), [])

    def test_zoneless_inputs_and_times(self):
        self.assertEqual(codes('<input type="datetime-local" />'), ["D11"])
        self.assertEqual(codes("d.toLocaleTimeString(l, { hour: 'numeric' })"), ["D12"])
        self.assertEqual(codes("d.toLocaleTimeString(l, { hour: 'numeric', timeZoneName: 'short' })"), [])


class Suppression(unittest.TestCase):
    def test_ok_mark_on_the_line_or_above(self):
        self.assertEqual(codes('new Date("2026-12-24") // date-check: ok fixture in UTC'), [])
        self.assertEqual(codes('// date-check: ok shown in UTC on purpose\nnew Date("2026-12-24")'), [])

    def test_comments_are_not_code(self):
        self.assertEqual(codes('// never write new Date("2026-12-24")'), [])
        self.assertEqual(codes(' * e.g. format(d, "MM/dd/yyyy")'), [])


class Tree(unittest.TestCase):
    def test_skips_dependencies_builds_and_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app").mkdir()
            (root / "app" / "page.tsx").write_text('const d = new Date("2026-12-24")\n')
            for skipped in ("node_modules/x/index.js", ".next/server/page.js", "app/page.test.tsx",
                            "test/setup.ts"):
                (root / skipped).parent.mkdir(parents=True, exist_ok=True)
                (root / skipped).write_text('const d = new Date("2026-12-24")\n')
            (root / "app" / "notes.md").write_text('new Date("2026-12-24")\n')
            found = scan(root)
            self.assertEqual([(f.path, f.code) for f in found], [("app/page.tsx", "D1")])
            self.assertEqual(len(scan(root, include_tests=True)), 3)

    def test_cli_exit_codes_and_json(self):
        script = Path(__file__).parent / "check_dates.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.ts").write_text("const DAY = 24 * 60 * 60 * 1000\n")
            r = subprocess.run([sys.executable, str(script), tmp], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout)  # only a "?"
            (root / "b.ts").write_text("const today = new Date().toISOString().slice(0, 10)\n")
            r = subprocess.run([sys.executable, str(script), tmp, "--json"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            report = json.loads(r.stdout)
            self.assertEqual((report["errors"], report["reviews"]), (1, 1))
            r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
