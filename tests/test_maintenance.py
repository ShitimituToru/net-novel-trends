import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("maintenance", Path(__file__).parent.parent / "scripts/maintenance.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def run(i, c, s="completed"):
    return {"id": i, "status": s, "conclusion": c}


def test_consecutive_failures():
    runs = [run(9, None, "in_progress"), run(8, "failure"), run(7, "failure"), run(6, "success"), run(5, "failure")]
    assert m.consecutive_failures(runs, 9) == 3
    assert m.consecutive_failures([run(9, None, "in_progress"), run(8, "success")], 9) == 1


def test_set_status(tmp_path):
    p = tmp_path / "README.md"
    p.write_text(f"a\n{m.START}\n稼働中\n{m.END}\nb\n", encoding="utf-8")
    m.set_status(p, "停止中")
    assert p.read_text(encoding="utf-8") == f"a\n{m.START}\n停止中\n{m.END}\nb\n"
