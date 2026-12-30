from sqlalchemy import text

import simulator


def test_first_start_opens_the_shop_once(conn, monkeypatch):
    monkeypatch.setattr(simulator, "HISTORY_DAYS", 2)
    assert simulator.set_up() > 1000
    assert simulator.set_up() is None


def test_failed_setup_leaves_nothing_behind(conn, monkeypatch):
    def fail(*_, **__):
        raise RuntimeError
    monkeypatch.setattr(simulator, "fill_history", fail)
    try:
        simulator.set_up()
    except RuntimeError:
        pass
    assert conn.execute(text("SELECT to_regclass('sku_master')")).scalar() is None


def test_only_one_server_trades(conn, monkeypatch):
    monkeypatch.setattr(simulator, "HISTORY_DAYS", 0)
    simulator.set_up()
    monkeypatch.setattr(simulator, "SERVER", "one")
    assert simulator.hold_lease(60) and simulator.hold_lease(60)
    monkeypatch.setattr(simulator, "SERVER", "two")
    assert not simulator.hold_lease(60)
    monkeypatch.setattr(simulator, "SERVER", "one")
    simulator.release_lease()
    monkeypatch.setattr(simulator, "SERVER", "two")
    assert simulator.hold_lease(60)
