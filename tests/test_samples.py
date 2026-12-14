from helpdesk.agent import Result
import run_samples


def test_failed_run_preserves_previous_evidence(tmp_path, monkeypatch):
    output = tmp_path / "buoi1.txt"
    output.write_text("previous successful run", encoding="utf-8")
    monkeypatch.setattr(run_samples, "answer", lambda question: Result("llm_error", "Thử lại sau."))
    assert run_samples.main(output) == 1
    assert output.read_text(encoding="utf-8") == "previous successful run"


def test_successful_run_writes_all_three_questions(tmp_path, monkeypatch):
    output = tmp_path / "runs" / "buoi1.txt"
    monkeypatch.setattr(run_samples, "answer", lambda question: Result("done", "Đã trả lời."))
    assert run_samples.main(output) == 0
    text = output.read_text(encoding="utf-8")
    assert text.count("=== Câu") == 3
    assert all(question in text for question in run_samples.QUESTIONS)
    assert not output.with_suffix(".txt.tmp").exists()
