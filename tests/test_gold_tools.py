"""Test cho evaluation/make_gold_skeleton.py và evaluation/check_gold.py.

Dữ liệu trong test là nhãn giả lập viết tay để kiểm tra định dạng, không phải nhãn vàng thật.
"""
from __future__ import annotations

import json

from evaluation import check_gold, make_gold_skeleton
from evaluation.gold_schema import CV_FILE, JD_FILE, PAIRS_FILE, QUERIES_FILE


def _read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _write(path, records):
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")


def _check(tmp_path):
    return check_gold.check_all(tmp_path, tmp_path / "khong_co.csv", tmp_path / "khong_co")


def test_skeleton_has_expected_counts(tmp_path):
    make_gold_skeleton.create_missing(tmp_path)
    assert len(_read(tmp_path / JD_FILE)) == 30
    assert len(_read(tmp_path / CV_FILE)) == 9
    assert len(_read(tmp_path / PAIRS_FILE)) == 27
    assert len(_read(tmp_path / QUERIES_FILE)) == 30


def test_pairs_use_distinct_jds_of_same_position():
    pairs = make_gold_skeleton.build_pairs()
    assert pairs == make_gold_skeleton.build_pairs()
    for position in ("backend", "data_analyst", "digital_mkt"):
        jds = [jd for cv, jd in pairs if cv.startswith(position + "_")]
        assert len(jds) == 9 and len(set(jds)) == 9
        assert all(jd.startswith(position + "_") for jd in jds)


def test_skeleton_never_overwrites(tmp_path):
    (tmp_path / JD_FILE).write_text("nhãn đã gán\n", encoding="utf-8")
    created = make_gold_skeleton.create_missing(tmp_path)
    assert JD_FILE not in created
    assert (tmp_path / JD_FILE).read_text(encoding="utf-8") == "nhãn đã gán\n"


def test_fresh_skeleton_has_no_errors_but_zero_progress(tmp_path):
    make_gold_skeleton.create_missing(tmp_path)
    report = _check(tmp_path)
    assert report.errors == []
    assert report.progress[JD_FILE] == (0, 30)
    assert report.progress[PAIRS_FILE] == (0, 27)


def _label_jd(tmp_path, jd_id, skills):
    records = _read(tmp_path / JD_FILE)
    for record in records:
        if record["jd_id"] == jd_id:
            record["skills"] = skills
    _write(tmp_path / JD_FILE, records)


def test_fill_match_pairs_copies_jd_skills_and_keeps_labeled(tmp_path):
    make_gold_skeleton.create_missing(tmp_path)
    cv_id, jd_id = make_gold_skeleton.build_pairs()[0]
    _label_jd(tmp_path, jd_id, [
        {"canonical": "Python", "raw": "Python", "level": "required"},
        {"canonical": "Docker", "raw": "Docker", "level": "preferred"},
    ])
    assert make_gold_skeleton.fill_match_pairs(tmp_path) == 1
    pair = next(p for p in _read(tmp_path / PAIRS_FILE) if p["jd_id"] == jd_id)
    assert [label["canonical"] for label in pair["labels"]] == ["Python", "Docker"]
    assert all(label["evidence"] == "" for label in pair["labels"])
    assert make_gold_skeleton.fill_match_pairs(tmp_path) == 0


def test_detects_bad_level_missing_raw_and_duplicate(tmp_path):
    make_gold_skeleton.create_missing(tmp_path)
    _label_jd(tmp_path, "backend_01", [
        {"canonical": "Python", "raw": "Python", "level": "must"},
        {"canonical": "Python", "raw": "", "level": "required"},
    ])
    errors = "\n".join(_check(tmp_path).errors)
    assert "'level' phải là required hoặc preferred" in errors
    assert "thiếu 'raw'" in errors
    assert "'Python' xuất hiện 2 lần" in errors


def test_detects_broken_json_and_blank_line(tmp_path):
    make_gold_skeleton.create_missing(tmp_path)
    with (tmp_path / CV_FILE).open("a", encoding="utf-8") as handle:
        handle.write("\n{hỏng\n")
    errors = "\n".join(_check(tmp_path).errors)
    assert "dòng trống" in errors
    assert "JSON hỏng" in errors


def test_detects_pair_mismatch_and_quote_rules(tmp_path):
    make_gold_skeleton.create_missing(tmp_path)
    cv_id, jd_id = make_gold_skeleton.build_pairs()[0]
    _label_jd(tmp_path, jd_id, [{"canonical": "Python", "raw": "Python", "level": "required"}])
    pairs = _read(tmp_path / PAIRS_FILE)
    for pair in pairs:
        if pair["jd_id"] == jd_id:
            pair["labels"] = [
                {"canonical": "Python", "evidence": "evidenced", "quote": ""},
                {"canonical": "Go", "evidence": "missing", "quote": "có trích dẫn"},
            ]
    _write(tmp_path / PAIRS_FILE, pairs)
    errors = "\n".join(_check(tmp_path).errors)
    assert "không khớp jd_skills: thừa Go" in errors
    assert "nhãn evidenced cần 'quote'" in errors
    assert "nhãn missing thì 'quote' phải để trống" in errors


def test_checks_canonical_against_taxonomy(tmp_path):
    make_gold_skeleton.create_missing(tmp_path)
    taxonomy = tmp_path / "skill_taxonomy.csv"
    taxonomy.write_text("canonical,aliases\nPython,py\n", encoding="utf-8")
    _label_jd(tmp_path, "backend_01", [
        {"canonical": "Python", "raw": "py", "level": "required"},
        {"canonical": "ReactJS", "raw": "ReactJS", "level": "required"},
    ])
    report = check_gold.check_all(tmp_path, taxonomy, tmp_path / "khong_co")
    assert report.errors == ["jd_skills.jsonl:1 [backend_01, kỹ năng 2]: 'ReactJS' không có trong skill_taxonomy.csv"]


def test_strict_mode_fails_on_unlabeled(tmp_path, capsys):
    make_gold_skeleton.create_missing(tmp_path)
    assert check_gold.main(["--gold-dir", str(tmp_path)]) == 0
    assert check_gold.main(["--gold-dir", str(tmp_path), "--strict"]) == 1
    assert "còn 30/30 bản ghi chưa gán xong" in capsys.readouterr().out
