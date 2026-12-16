
import pytest

from src.storage.database import Database


@pytest.fixture
def database(tmp_path):
    with Database(str(tmp_path / "test.db")) as db:
        yield db


@pytest.fixture
def session_id(database):
    return database.create_session(
        strategy="test",
        seed_urls=["https://example.com"],
        max_pages=10,
        max_depth=2
    )


def save_test_page(database, session_id, url="https://example.com"):
    return database.save_page(
        session_id=session_id,
        url=url,
        title="Example",
        text="Test content",
        links=["https://example.com/about"],
        metadata={"description": "Test"},
        status_code=200,
        fetch_duration=0.5,
        depth=0
    )


def test_save_page(database, session_id):
    assert save_test_page(database, session_id) is True


def test_duplicate_url(database, session_id):
    save_test_page(database, session_id)
    assert save_test_page(database, session_id) is False


def test_same_url_in_different_sessions(database):
    first = database.create_session("sequential", [], 10, 2)
    second = database.create_session("threaded", [], 10, 2)

    assert save_test_page(database, first) is True
    assert save_test_page(database, second) is True


def test_get_page(database, session_id):
    save_test_page(database, session_id)

    page = database.get_page("https://example.com", session_id)

    assert page is not None
    assert page["title"] == "Example"


def test_get_nonexistent_page(database):
    assert database.get_page("https://missing.com") is None


def test_get_all_pages(database, session_id):
    save_test_page(database, session_id)
    save_test_page(database, session_id, "https://example.com/about")

    pages = database.get_all_pages(session_id)

    assert len(pages) == 2


def test_json_serialization(database, session_id):
    save_test_page(database, session_id)

    page = database.get_page("https://example.com", session_id)

    assert page["links"] == '["https://example.com/about"]'
    assert page["metadata"] == '{"description": "Test"}'


def test_statistics(database, session_id):
    save_test_page(database, session_id)

    stats = database.get_stats(session_id)

    assert stats["total_pages"] == 1
    assert stats["successful_pages"] == 1
    assert stats["failed_pages"] == 0
    assert stats["average_fetch_time"] == 0.5


def test_empty_database_stats(database):
    stats = database.get_stats()

    assert stats["total_pages"] == 0
    assert stats["successful_pages"] == 0
    assert stats["failed_pages"] == 0
    assert stats["average_fetch_time"] is None


def test_session_persistence(database, session_id):
    save_test_page(database, session_id)

    database.finish_session(
        session_id,
        {
            "processed_pages": 1,
            "successful_pages": 1,
            "failed_pages": 0,
            "scheduled": 1,
            "visited": 1,
            "pending": 0
        },
        duration=0.5
    )

    session = database.get_session(session_id)

    assert session["status"] == "completed"
    assert session["processed_pages"] == 1
    assert session["duration"] == 0.5


def test_sessions_are_separate(database):
    first = database.create_session("sequential", [], 10, 2)
    second = database.create_session("threaded", [], 10, 2)

    assert first != second
    assert len(database.get_sessions()) == 2
