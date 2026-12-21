import contextlib

from app.official.collectors import job_board
from app.official.collectors.job_board import BoardBlocked, JobBoardCollector, board_row


def _row(job_id, title, location="上海"):
    return board_row(job_id, "某运动品牌", title, location, "", f"https://example.com/{job_id}", None)


class FakeBoard(JobBoardCollector):
    def __init__(self, pages):
        super().__init__("liepin", parser_name="fake")
        self.pages = pages
        self.calls = []

    def queries(self):
        return [("招商总监", "上海", "sh"), ("买手", "上海", "sh")]

    def open_session(self):
        return contextlib.nullcontext()

    def search_page(self, session, keyword, city_code, page):
        self.calls.append((keyword, page))
        result = self.pages.get((keyword, page), ([], False))
        if isinstance(result, Exception):
            raise result
        return result


def test_board_loop_filters_dedupes_and_pages(monkeypatch):
    monkeypatch.setattr(job_board.time, "sleep", lambda seconds: None)
    board = FakeBoard({
        ("招商总监", 0): ([_row("1", "招商总监"), _row("2", "Java开发工程师"), _row("3", "招商经理", "香港")], True),
        ("招商总监", 1): ([_row("4", "品牌招商经理")], False),
        ("买手", 0): ([_row("1", "招商总监"), _row("5", "鞋服买手")], True),
        ("买手", 1): ([_row("6", "店员")], True),
    })

    rows = board.fetch_raw()

    assert [row["source_job_id"] for row in rows] == ["1", "4", "5"]
    # A page with nothing in profile ends that query.
    assert board.calls == [("招商总监", 0), ("招商总监", 1), ("买手", 0), ("买手", 1)]


def test_board_block_keeps_collected_rows(monkeypatch):
    monkeypatch.setattr(job_board.time, "sleep", lambda seconds: None)
    board = FakeBoard({
        ("招商总监", 0): ([_row("1", "招商总监")], False),
        ("买手", 0): BoardBlocked("HTTP 429"),
    })

    assert [row["source_job_id"] for row in board.fetch_raw()] == ["1"]


class FlakyBoard(FakeBoard):
    """Fails the first ``failures`` calls of each query, then answers."""

    def __init__(self, pages, failures, queries):
        super().__init__(pages)
        self.failures = failures
        self._queries = queries

    def queries(self):
        return self._queries

    def search_page(self, session, keyword, city_code, page):
        self.calls.append((keyword, page))
        if sum(1 for call in self.calls if call == (keyword, page)) <= self.failures:
            raise ValueError("Liepin flag=0 msg=None")
        return self.pages.get((keyword, page), ([], False))


def test_board_retries_a_throttled_page(monkeypatch):
    pauses = []
    monkeypatch.setattr(job_board.time, "sleep", pauses.append)
    board = FlakyBoard({("招商总监", 0): ([_row("1", "招商总监")], False)}, failures=2,
                       queries=[("招商总监", "上海", "sh")])

    assert [row["source_job_id"] for row in board.fetch_raw()] == ["1"]
    assert pauses == list(job_board.RETRY_DELAYS_SECONDS)


def test_board_stops_after_repeated_failed_searches(monkeypatch):
    monkeypatch.setattr(job_board.time, "sleep", lambda seconds: None)
    keywords = [f"k{index}" for index in range(6)]
    board = FlakyBoard({}, failures=99, queries=[(keyword, "上海", "sh") for keyword in keywords])

    assert board.fetch_raw() == []
    attempts = len(job_board.RETRY_DELAYS_SECONDS) + 1
    assert len(board.calls) == job_board.MAX_CONSECUTIVE_FAILED_QUERIES * attempts


def test_board_queries_follow_profile_city_order(monkeypatch):
    queries = job_board.board_queries({"杭州": "hz", "上海": "sh"})

    assert queries[0][1:] == ("上海", "sh")
    assert {city for _, city, _ in queries} == {"上海", "杭州"}
